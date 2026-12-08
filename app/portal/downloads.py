"""Fila de downloads com yt-dlp dentro do próprio processo (asyncio).

- Cada job roda num grupo de processos próprio: cancelar mata o grupo na hora.
- Arquivos intermediários ficam em `<raiz>/.portal/tmp/dl-<id>` (`--paths temp:`)
  e são apagados ao cancelar/falhar; o arquivo final só aparece pronto.
- Caminho final vem de `--print after_move:` (vale também para "já baixado").
- O erro guardado é a saída real do yt-dlp (linhas ERROR:, ou o fim do stderr).
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import signal
from html import escape
from urllib.parse import parse_qsl
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from . import deps
from .config import Settings
from .db import Database
from .safepath import PathError, resolve, to_rel

router = APIRouter(prefix="/api/downloads", tags=["downloads"])

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
PROG = "[PROG]"
FILE = "[FILE]"
TITLE = "[TITLE]"
HEIGHTS = (2160, 1440, 1080, 720, 480, 360, 240, 144)


def extract_urls(text: str) -> list[str]:
    seen, out = set(), []
    for u in URL_RE.findall(text or ""):
        u = u.rstrip(").,;]}")
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def format_args(kind: str, max_height: int | None) -> list[str]:
    if kind == "audio":
        return ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", "0"]
    # Maior resolução permitida primeiro; dentro dela, H.264/AAC (toca em qualquer celular).
    compat = ["-S", "res,vcodec:h264,acodec:m4a", "--merge-output-format", "mp4/mkv"]
    if max_height:
        h = int(max_height)
        # O limite vale também nos formatos reserva; `<=?` aceita formato sem altura informada.
        return ["-f", f"bv*[height<=?{h}]+ba/b[height<=?{h}]", *compat]
    return ["-f", "bv*+ba/b", *compat]


def build_cmd(s: Settings, job: dict, out_dir: Path, tmp_dir: Path) -> list[str]:
    name = "%(title).150B [%(id)s].%(ext)s"
    tpl = f"%(playlist_title|Playlist).100B/%(playlist_index)03d - {name}" if job["playlist"] else name
    cmd = [
        s.yt_dlp,
        "--ignore-config",
        "--newline",
        "--progress",
        "--no-colors",
        "--paths", f"home:{out_dir}",
        "--paths", f"temp:{tmp_dir}",
        "-o", tpl,
        "--progress-template",
        f"download:{PROG} %(progress.downloaded_bytes)s|%(progress.total_bytes)s|%(progress.total_bytes_estimate)s"
        "|%(progress.speed)s|%(progress.eta)s|%(info.playlist_index)s|%(info.n_entries)s",
        "--print", f"before_dl:{TITLE} %(title)s",
        "--print", f"after_move:{FILE} %(filepath)s",
        "--yes-playlist" if job["playlist"] else "--no-playlist",
    ]
    if job["playlist"]:
        cmd.append("--ignore-errors")
    cmd += format_args(job["kind"], job["max_height"])
    if job["subtitles"]:
        cmd += ["--write-subs", "--write-auto-subs", "--sub-langs", "pt.*,en.*", "--convert-subs", "srt"]
    cmd += ["--", job["url"]]
    return cmd


def num(v: str) -> float | None:
    try:
        return float(v)
    except ValueError:
        return None


def human_speed(b: float | None) -> str:
    if not b:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return f"{b:.1f} {unit}/s"
        b /= 1024
    return f"{b:.1f} TB/s"


def human_eta(sec: float | None) -> str:
    if sec is None:
        return ""
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def parse_progress(line: str) -> dict | None:
    parts = line[len(PROG):].strip().split("|")
    if len(parts) != 7:
        return None
    done, total, est, speed, eta, idx, n = (num(p) for p in parts)
    total = total or est
    frac = (done / total) if (done is not None and total) else None
    if frac is not None and idx and n and n > 1:
        frac = ((idx - 1) + frac) / n
    return {
        "progress": round(min(frac, 1.0) * 100, 1) if frac is not None else None,
        "speed": human_speed(speed),
        "eta": human_eta(eta),
    }


def error_text(stderr_lines: list[str]) -> str:
    errors = [l for l in stderr_lines if l.startswith("ERROR:")]
    return "\n".join(errors or stderr_lines[-15:])[-4000:] or "yt-dlp terminou com erro sem mensagem."


class DownloadManager:
    def __init__(self, s: Settings, db: Database):
        self.s, self.db = s, db
        self.procs: dict[int, asyncio.subprocess.Process] = {}
        self.tasks: set[asyncio.Task] = set()
        self.wake = asyncio.Event()
        self.loop_task: asyncio.Task | None = None

    # ── ciclo de vida ────────────────────────────────────────────────────
    def start(self) -> None:
        # Jobs interrompidos por reinício voltam para a fila (o yt-dlp retoma).
        self.db.run("UPDATE download_job SET status='queued', speed='', eta='' WHERE status='running'")
        self.loop_task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self.loop_task:
            self.loop_task.cancel()
        for jid in list(self.procs):
            self._kill(jid)
        for t in list(self.tasks):
            t.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        # Ao desligar o serviço, o que estava rodando volta para a fila.
        self.db.run("UPDATE download_job SET status='queued' WHERE status='running'")

    async def _loop(self) -> None:
        while True:
            self.wake.clear()
            while sum(not t.done() for t in self.tasks) < self.s.concurrency:
                job = self.db.one("SELECT * FROM download_job WHERE status='queued' ORDER BY id LIMIT 1")
                if not job:
                    break
                claimed = self.db.run(
                    "UPDATE download_job SET status='running', updated_at=datetime('now') "
                    "WHERE id=? AND status='queued'", job["id"],
                )
                if not claimed:
                    continue
                t = asyncio.create_task(self._run(job))
                self.tasks.add(t)
                t.add_done_callback(self._done)
            await self.wake.wait()

    def _done(self, t: asyncio.Task) -> None:
        self.tasks.discard(t)
        self.wake.set()

    # ── execução ─────────────────────────────────────────────────────────
    def _tmp(self, jid: int) -> Path:
        return self.s.tmp_dir / f"dl-{jid}"

    def _update(self, jid: int, **fields) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        self.db.run(f"UPDATE download_job SET {cols}, updated_at=datetime('now') WHERE id=?", *fields.values(), jid)

    async def _run(self, job: dict) -> None:
        jid = job["id"]
        tmp = self._tmp(jid)
        try:
            out_dir = resolve(self.s.files_root, job["subfolder"])
            out_dir.mkdir(parents=True, exist_ok=True)
            tmp.mkdir(parents=True, exist_ok=True)
            free = shutil.disk_usage(out_dir).free
            if free < self.s.min_free_gb * 1024**3:
                raise RuntimeError(f"Pouco espaço livre no disco ({free / 1024**3:.1f} GB).")
            cmd = build_cmd(self.s, job, out_dir, tmp)
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
            )
        except (PathError, OSError, RuntimeError) as e:
            self._update(jid, status="error", error=str(e))
            shutil.rmtree(tmp, ignore_errors=True)
            return
        self.procs[jid] = proc
        files: list[str] = []
        stderr_lines: list[str] = []

        async def read_stdout():
            last_write = 0.0
            async for raw in proc.stdout:
                line = raw.decode("utf-8", "replace").rstrip()
                if line.startswith(PROG):
                    p = parse_progress(line)
                    now = asyncio.get_running_loop().time()
                    if p and now - last_write >= 0.5:
                        last_write = now
                        fields = {"speed": p["speed"], "eta": p["eta"]}
                        if p["progress"] is not None:
                            fields["progress"] = p["progress"]
                        self._update(jid, **fields)
                elif line.startswith(TITLE):
                    if not job["playlist"] or not files:
                        self._update(jid, title=line[len(TITLE):].strip()[:500])
                elif line.startswith(FILE):
                    path = Path(line[len(FILE):].strip())
                    try:
                        rel = to_rel(self.s.files_root, path)
                    except ValueError:
                        rel = str(path)
                    if rel not in files:
                        files.append(rel)
                        self._update(jid, files=json.dumps(files, ensure_ascii=False))

        async def read_stderr():
            async for raw in proc.stderr:
                stderr_lines.append(raw.decode("utf-8", "replace").rstrip())
                del stderr_lines[:-200]

        try:
            await asyncio.gather(read_stdout(), read_stderr())
            code = await proc.wait()
        finally:
            self.procs.pop(jid, None)
            shutil.rmtree(tmp, ignore_errors=True)

        current = self.db.one("SELECT status FROM download_job WHERE id=?", jid)
        if current and current["status"] == "cancelled":
            return
        if code == 0:
            self._update(jid, status="done", progress=100, speed="", eta="", error=None)
        elif files:
            # Playlist com itens que falharam: o que baixou fica, o erro aparece.
            self._update(jid, status="done", progress=100, speed="", eta="", error=error_text(stderr_lines))
        else:
            self._update(jid, status="error", speed="", eta="", error=error_text(stderr_lines))

    def _kill(self, jid: int) -> None:
        proc = self.procs.get(jid)
        if not proc or proc.returncode is not None:
            return
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    # ── API interna ──────────────────────────────────────────────────────
    def enqueue(self, *, urls: list[str], kind: str, max_height: int | None, subtitles: bool,
                playlist: bool, subfolder: str, profile_id: int | None) -> list[int]:
        ids = [
            self.db.run(
                """INSERT INTO download_job(profile_id, url, kind, max_height, subtitles, playlist, subfolder)
                   VALUES (?,?,?,?,?,?,?)""",
                profile_id, u, kind, max_height, int(subtitles), int(playlist), subfolder,
            )
            for u in urls
        ]
        self.wake.set()
        return ids

    def cancel(self, jid: int) -> bool:
        n = self.db.run(
            "UPDATE download_job SET status='cancelled', speed='', eta='', updated_at=datetime('now') "
            "WHERE id=? AND status IN ('queued','running')", jid,
        )
        self._kill(jid)
        return bool(n)

    def retry(self, jid: int) -> bool:
        n = self.db.run(
            "UPDATE download_job SET status='queued', progress=0, error=NULL, files='[]', updated_at=datetime('now') "
            "WHERE id=? AND status IN ('error','cancelled')", jid,
        )
        self.wake.set()
        return bool(n)


def manager(request: Request) -> DownloadManager:
    return request.app.state.downloads


# ── rotas ────────────────────────────────────────────────────────────────────

class EnqueueIn(BaseModel):
    urls: str = Field(min_length=1, description="Um ou mais links (texto livre)")
    kind: str = Field("video", pattern="^(video|audio)$")
    max_height: int | None = None
    subtitles: bool = False
    playlist: bool = False
    subfolder: str | None = None


def validate_subfolder(s: Settings, sub: str | None) -> str:
    sub = s.default_subfolder if sub is None else sub
    try:
        p = resolve(s.files_root, sub)
    except PathError as e:
        raise HTTPException(400, str(e))
    if p.exists() and not p.is_dir():
        raise HTTPException(400, "O destino não é uma pasta.")
    return to_rel(s.files_root, p)


def check_space(s: Settings) -> None:
    s.files_root.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(s.files_root).free
    if free < s.min_free_gb * 1024**3:
        raise HTTPException(507, f"Pouco espaço livre no disco ({free / 1024**3:.1f} GB; mínimo {s.min_free_gb:g} GB).")


@router.post("", status_code=201)
def enqueue(body: EnqueueIn, s: Settings = Depends(deps.settings), m: DownloadManager = Depends(manager),
            pid: int | None = Depends(deps.profile_id)):
    urls = extract_urls(body.urls)
    if not urls:
        raise HTTPException(400, "Nenhum link http(s) encontrado.")
    if body.max_height is not None and body.max_height not in HEIGHTS:
        raise HTTPException(400, "Resolução inválida.")
    check_space(s)
    sub = validate_subfolder(s, body.subfolder)
    ids = m.enqueue(urls=urls, kind=body.kind, max_height=body.max_height, subtitles=body.subtitles,
                    playlist=body.playlist, subfolder=sub, profile_id=pid)
    return {"ids": ids}


def row_out(r: dict) -> dict:
    r["files"] = json.loads(r["files"] or "[]")
    r["subtitles"], r["playlist"] = bool(r["subtitles"]), bool(r["playlist"])
    return r


@router.get("")
def list_jobs(limit: int = 100, db: Database = Depends(deps.db)):
    rows = db.all("SELECT * FROM download_job ORDER BY id DESC LIMIT ?", min(limit, 500))
    return [row_out(r) for r in rows]


@router.post("/{jid}/cancel")
def cancel(jid: int, m: DownloadManager = Depends(manager)):
    if not m.cancel(jid):
        raise HTTPException(409, "Esse download não está na fila nem rodando.")
    return {"ok": True}


@router.post("/{jid}/retry")
def retry(jid: int, m: DownloadManager = Depends(manager)):
    if not m.retry(jid):
        raise HTTPException(409, "Só é possível repetir downloads com erro ou cancelados.")
    return {"ok": True}


@router.delete("/{jid}")
def forget(jid: int, db: Database = Depends(deps.db)):
    """Remove do histórico (o arquivo baixado não é tocado)."""
    if not db.run("DELETE FROM download_job WHERE id=? AND status NOT IN ('queued','running')", jid):
        raise HTTPException(409, "Cancele o download antes de removê-lo do histórico.")
    return {"ok": True}


# ── yt-dlp: versão e atualização ─────────────────────────────────────────────

async def run_capture(cmd: list[str], timeout: float) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, start_new_session=True
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        os.killpg(proc.pid, signal.SIGKILL)
        await proc.wait()
        return -1, "Tempo esgotado."
    return proc.returncode, out.decode("utf-8", "replace")


async def ytdlp_info(s: Settings) -> dict:
    try:
        # Sem URL o yt-dlp imprime o cabeçalho [debug] (versão, runtimes JS) e sai com erro.
        _, out = await run_capture([s.yt_dlp, "-v", "--ignore-config"], 30)
    except OSError as e:
        return {"version": None, "js_runtimes": None, "error": str(e), "path": s.yt_dlp}
    version = runtimes = ejs_version = None
    for line in out.splitlines():
        if "yt-dlp version" in line:
            m = re.search(r"version \S*?@?([\d.]+)", line)
            version = m.group(1) if m else line
        elif "Optional libraries:" in line:
            ejs = re.search(r"yt_dlp_ejs-([\w.]+)", line)
            ejs_version = ejs.group(1) if ejs else None
        elif "JS runtimes:" in line:
            runtimes = line.split("JS runtimes:", 1)[1].strip()
    if version is None:
        version = out.strip().splitlines()[-1] if out.strip() else None
    if runtimes in ("none", ""):
        runtimes = None
    return {"version": version, "js_runtimes": runtimes, "ejs": ejs_version, "path": s.yt_dlp}


@router.get("/ytdlp")
async def ytdlp_status(s: Settings = Depends(deps.settings)):
    return await ytdlp_info(s)


@router.post("/ytdlp/update")
async def ytdlp_update(s: Settings = Depends(deps.settings)):
    before = (await ytdlp_info(s))["version"]
    try:
        code, out = await run_capture(list(s.pip_update_cmd), 600)
    except OSError as e:
        raise HTTPException(500, f"Não foi possível rodar a atualização: {e}")
    after = await ytdlp_info(s)
    return {"ok": code == 0, "before": before, "after": after["version"],
            "js_runtimes": after["js_runtimes"], "output": out[-3000:]}


# ── compartilhar do celular ──────────────────────────────────────────────────

share_router = APIRouter(tags=["compartilhar"])

SHARE_PAGE = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Portal — enviado</title>
<style>body{{font-family:system-ui,sans-serif;background:#f5f0e8;color:#3d3028;display:grid;place-items:center;
min-height:100vh;margin:0;padding:1rem;text-align:center}}a{{color:#4a7a4a;font-size:1.2rem}}
.box{{background:#faf7f2;border:1px solid #e0d8cc;border-radius:16px;padding:1.5rem;max-width:30rem}}</style>
</head><body><div class="box"><h1>{title}</h1><p>{body}</p><p><a href="/downloads">Abrir fila de downloads</a></p></div></body></html>"""


@share_router.api_route("/api/share", methods=["GET", "POST"])
async def share(request: Request, s: Settings = Depends(deps.settings), m: DownloadManager = Depends(manager)):
    """Recebe link vindo do celular. Aceita query string, formulário, JSON ou texto puro.

    Campos: url / text / title (qualquer um com links), tipo=video|audio, res=720, pasta=Downloads/X,
    perfil=<nome>. Responde HTML (navegador) ou JSON (atalhos), conforme `Accept`.
    """
    data: dict = dict(request.query_params)
    if request.method == "POST":
        ctype = request.headers.get("content-type", "")
        if "json" in ctype:
            body = await request.json()
            if isinstance(body, dict):
                data.update({k: str(v) for k, v in body.items() if v is not None})
        elif "x-www-form-urlencoded" in ctype:
            data.update(parse_qsl((await request.body()).decode("utf-8", "replace")))
        else:
            data["text"] = (data.get("text", "") + " " + (await request.body()).decode("utf-8", "replace"))
    urls = extract_urls(" ".join(str(data.get(k, "")) for k in ("url", "text", "title", "link")))
    wants_html = "text/html" in request.headers.get("accept", "")

    def reply(status: int, title: str, body: str, **extra):
        if wants_html:
            return HTMLResponse(SHARE_PAGE.format(title=escape(title), body=escape(body)), status_code=status)
        return JSONResponse({"ok": status < 400, "message": body, **extra}, status_code=status)

    if not urls:
        return reply(400, "Nenhum link", "Não encontrei nenhum link http(s) no que foi compartilhado.")
    kind = data.get("tipo", data.get("kind", "video"))
    kind = kind if kind in ("video", "audio") else "video"
    try:
        h = int(data.get("res", data.get("max_height", "")) or 0) or None
    except ValueError:
        h = None
    h = h if h in HEIGHTS else None
    pid = None
    if data.get("perfil"):
        row = request.app.state.db.one("SELECT id FROM profile WHERE name=? COLLATE NOCASE", data["perfil"])
        pid = row["id"] if row else None
    try:
        check_space(s)
        sub = validate_subfolder(s, data.get("pasta"))
    except HTTPException as e:
        return reply(e.status_code, "Não foi possível", str(e.detail))
    ids = m.enqueue(urls=urls, kind=kind, max_height=h, subtitles=False, playlist=False, subfolder=sub, profile_id=pid)
    n = len(ids)
    return reply(201, "Na fila ✓", f"{n} link{'s' if n > 1 else ''} adicionado{'s' if n > 1 else ''} à fila ({kind}).", ids=ids)
