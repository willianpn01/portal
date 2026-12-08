"""Gerenciador de arquivos preso a `files_root`.

Nada é apagado direto: exclusões e sobrescritas vão para a lixeira
(`<raiz>/.portal/lixeira`). Conflitos de nome devolvem 409 com a lista de nomes,
e o cliente repete a chamada com `overwrite=true` depois de confirmar.
"""
from __future__ import annotations

import hashlib
import mimetypes
import subprocess
import os
import shutil
import stat
import uuid
import zipfile
from pathlib import Path, PurePosixPath

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import deps
from .config import Settings
from .db import Database
from .safepath import PathError, clean_rel, is_inside, resolve, to_rel, valid_name

router = APIRouter(prefix="/api/files", tags=["arquivos"])

VIDEO = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".ts", ".flv", ".wmv", ".mpg", ".mpeg", ".3gp"}
AUDIO = {".mp3", ".m4a", ".flac", ".wav", ".ogg", ".opus", ".aac", ".wma"}
IMAGE = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".avif", ".heic", ".tif", ".tiff", ".svg"}
ARCHIVE = {".zip"}
TEXT = {".txt", ".md", ".srt", ".vtt", ".log", ".json", ".csv", ".nfo", ".ini"}


def kind_of(name: str) -> str:
    ext = PurePosixPath(name).suffix.lower()
    for kind, exts in (("video", VIDEO), ("audio", AUDIO), ("image", IMAGE), ("archive", ARCHIVE), ("text", TEXT)):
        if ext in exts:
            return kind
    return "other"


def conflict(names: list[str]):
    raise HTTPException(409, {"code": "exists", "message": "Já existe item com esse nome.", "names": names})


def bad(msg: str):
    raise HTTPException(400, msg)


class Ctx:
    """Atalhos para as rotas: raiz, banco e resolução validada."""

    def __init__(self, s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
        self.s, self.db, self.root = s, db, s.files_root

    def path(self, rel: str, *, must_exist: bool = True) -> Path:
        try:
            return resolve(self.root, rel, must_exist=must_exist)
        except PathError as e:
            bad(str(e))
        except FileNotFoundError:
            raise HTTPException(404, "Arquivo ou pasta não encontrado.")

    def dir(self, rel: str) -> Path:
        p = self.path(rel)
        if not p.is_dir():
            bad("Não é uma pasta.")
        return p

    def rel(self, p: Path) -> str:
        return to_rel(self.root, p)

    # ── lixeira ──────────────────────────────────────────────────────────
    def to_trash(self, p: Path) -> None:
        self.s.trash_dir.mkdir(parents=True, exist_ok=True)
        trash_name = uuid.uuid4().hex
        is_dir = p.is_dir() and not p.is_symlink()
        size = dir_size(p) if is_dir else p.lstat().st_size
        original = self.rel(p)
        os.rename(p, self.s.trash_dir / trash_name) if same_fs(p, self.s.trash_dir) else shutil.move(str(p), self.s.trash_dir / trash_name)
        self.db.run(
            "INSERT INTO trash_item(original_path, trash_name, is_dir, size) VALUES (?,?,?,?)",
            original, trash_name, int(is_dir), size,
        )
        self.db.run(
            "DELETE FROM media_position WHERE path=? OR path LIKE ? ESCAPE '\\'", original, like_prefix(original)
        )

    def tmp_path(self, near: Path) -> Path:
        """Arquivo temporário oculto na mesma pasta de destino (rename atômico)."""
        return near / f".{uuid.uuid4().hex}.partial"


def like_prefix(rel: str) -> str:
    return rel.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "/%"


def same_fs(a: Path, b: Path) -> bool:
    try:
        return a.lstat().st_dev == b.stat().st_dev
    except OSError:
        return False


def dir_size(p: Path) -> int:
    total = 0
    for dirpath, _dirs, files in os.walk(p):
        for f in files:
            try:
                total += os.lstat(os.path.join(dirpath, f)).st_size
            except OSError:
                pass
    return total


def entry(root: Path, p: Path) -> dict:
    st = p.lstat()
    is_link = stat.S_ISLNK(st.st_mode)
    outside = is_link and not is_inside(root, p)
    is_dir = (not outside) and p.is_dir()
    size = 0
    if not is_dir and not outside:
        try:
            size = p.stat().st_size
        except OSError:
            pass
    return {
        "name": p.name,
        "path": to_rel(root, p),
        "is_dir": is_dir,
        "size": size,
        "mtime": st.st_mtime,
        "kind": "dir" if is_dir else kind_of(p.name),
        "link_outside": outside,
    }


# ── leitura ──────────────────────────────────────────────────────────────────

@router.get("/list")
def list_dir(path: str = "", dirs_only: bool = False, c: Ctx = Depends()):
    d = c.dir(path)
    items = []
    with os.scandir(d) as it:
        for de in it:
            if d == c.root and de.name == c.s.internal_dir.name:
                continue
            if de.name.startswith(".") and ".partial" in de.name:
                continue
            try:
                e = entry(c.root, Path(de.path))
            except OSError:
                continue
            if dirs_only and not e["is_dir"]:
                continue
            items.append(e)
    items.sort(key=lambda e: (not e["is_dir"], e["name"].casefold()))
    usage = shutil.disk_usage(c.root)
    return {"path": c.rel(d), "items": items, "free": usage.free, "total": usage.total}


@router.get("/raw")
def raw(path: str, download: bool = False, c: Ctx = Depends()):
    p = c.path(path)
    if not p.is_file():
        bad("Não é um arquivo.")
    media_type = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    return FileResponse(
        p,
        media_type=media_type,
        filename=p.name,
        content_disposition_type="attachment" if download else "inline",
    )


# ── upload ───────────────────────────────────────────────────────────────────

@router.put("/upload")
async def upload(request: Request, dir: str = "", name: str = "", overwrite: bool = False, c: Ctx = Depends()):
    """Corpo da requisição = bytes do arquivo (sem multipart, sem cópia extra)."""
    try:
        name = valid_name(name)
    except PathError as e:
        bad(str(e))
    d = c.dir(dir)
    target = c.path(f"{c.rel(d)}/{name}" if c.rel(d) else name, must_exist=False)
    if (target.exists() or target.is_symlink()) and not overwrite:
        conflict([name])
    if target.is_dir():
        bad("Já existe uma pasta com esse nome.")
    tmp = c.tmp_path(d)
    try:
        with open(tmp, "wb") as f:
            async for chunk in request.stream():
                await anyio.to_thread.run_sync(f.write, chunk)
        if target.exists() or target.is_symlink():
            c.to_trash(target)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return entry(c.root, target)


# ── operações ────────────────────────────────────────────────────────────────

class MkdirIn(BaseModel):
    dir: str = ""
    name: str


class RenameIn(BaseModel):
    path: str
    new_name: str
    overwrite: bool = False


class MoveIn(BaseModel):
    paths: list[str] = Field(min_length=1)
    dest: str = ""
    overwrite: bool = False
    as_copy: bool = False


class PathsIn(BaseModel):
    paths: list[str] = Field(min_length=1)


class ZipIn(BaseModel):
    paths: list[str] = Field(min_length=1)
    dest: str = ""
    name: str
    overwrite: bool = False


class UnzipIn(BaseModel):
    path: str
    dest: str | None = None  # padrão: pasta com o nome do zip ao lado dele
    overwrite: bool = False


def child(c: Ctx, d: Path, name: str) -> Path:
    try:
        name = valid_name(name)
    except PathError as e:
        bad(str(e))
    rel = c.rel(d)
    return c.path(f"{rel}/{name}" if rel else name, must_exist=False)


@router.post("/mkdir", status_code=201)
def mkdir(body: MkdirIn, c: Ctx = Depends()):
    target = child(c, c.dir(body.dir), body.name)
    if target.exists() or target.is_symlink():
        conflict([target.name])
    target.mkdir()
    return entry(c.root, target)


def move_positions(c: Ctx, old: str, new: str) -> None:
    c.db.run("UPDATE OR REPLACE media_position SET path=? WHERE path=?", new, old)
    c.db.run(
        "UPDATE OR REPLACE media_position SET path=? || substr(path, ?) WHERE path LIKE ? ESCAPE '\\'",
        new, len(old) + 1, like_prefix(old),
    )


@router.post("/rename")
def rename(body: RenameIn, c: Ctx = Depends()):
    src = c.path(body.path)
    if src == c.root:
        bad("Não é possível renomear a raiz.")
    target = child(c, src.parent, body.new_name)
    if target == src:
        return entry(c.root, src)
    # Mudar só maiúsculas/minúsculas num FS que não diferencia: não é conflito.
    exists = (target.exists() or target.is_symlink()) and not (
        target.exists() and os.path.samefile(target, src)
    )
    if exists:
        if not body.overwrite:
            conflict([target.name])
        c.to_trash(target)
    old_rel = c.rel(src)
    os.rename(src, target)
    move_positions(c, old_rel, c.rel(target))
    return entry(c.root, target)


@router.post("/move")
def move(body: MoveIn, c: Ctx = Depends()):
    dest = c.dir(body.dest)
    sources = [c.path(p) for p in body.paths]
    plan = []
    for src in sources:
        if src == c.root:
            bad("Não é possível mover a raiz.")
        if src.is_dir() and not src.is_symlink() and (dest == src or dest.resolve().is_relative_to(src.resolve())):
            bad(f"Não é possível mover '{src.name}' para dentro dela mesma.")
        plan.append((src, dest / src.name))
    names = [t.name for _, t in plan]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        bad(f"Mais de um item selecionado com o mesmo nome: {', '.join(dupes)}.")
    clashes = [t.name for s, t in plan if (t.exists() or t.is_symlink()) and s != t]
    if clashes and not body.overwrite:
        conflict(clashes)
    done = []
    for src, target in plan:
        if src == target:
            continue
        if target.exists() or target.is_symlink():
            c.to_trash(target)
        if body.as_copy:
            if src.is_dir() and not src.is_symlink():
                shutil.copytree(src, target, symlinks=True)
            else:
                shutil.copy2(src, target, follow_symlinks=False)
        else:
            old_rel = c.rel(src)
            shutil.move(str(src), target)
            move_positions(c, old_rel, c.rel(target))
        done.append(entry(c.root, target))
    return {"items": done}


@router.post("/trash")
def trash(body: PathsIn, c: Ctx = Depends()):
    paths = [c.path(p) for p in body.paths]
    if any(p == c.root for p in paths):
        bad("Não é possível apagar a raiz.")
    for p in paths:
        c.to_trash(p)
    return {"trashed": len(paths)}


@router.get("/trash")
def trash_list(c: Ctx = Depends()):
    return c.db.all("SELECT id, original_path, is_dir, size, deleted_at FROM trash_item ORDER BY deleted_at DESC, id DESC")


class IdsIn(BaseModel):
    ids: list[int] = Field(default_factory=list)
    overwrite: bool = False


@router.post("/trash/restore")
def trash_restore(body: IdsIn, c: Ctx = Depends()):
    rows = [c.db.one("SELECT * FROM trash_item WHERE id=?", i) for i in body.ids]
    rows = [r for r in rows if r]
    targets = []
    for r in rows:
        try:
            target = resolve(c.root, r["original_path"])
        except PathError as e:
            bad(str(e))
        targets.append((r, target))
    clashes = [r["original_path"] for r, t in targets if t.exists() or t.is_symlink()]
    if clashes and not body.overwrite:
        conflict(clashes)
    for r, target in targets:
        src = c.s.trash_dir / r["trash_name"]
        if target.exists() or target.is_symlink():
            c.to_trash(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not is_inside(c.root, target.parent):
            bad("Destino fora da pasta permitida.")
        shutil.move(str(src), target)
        c.db.run("DELETE FROM trash_item WHERE id=?", r["id"])
    return {"restored": len(targets)}


@router.post("/trash/purge")
def trash_purge(body: IdsIn, all: bool = False, c: Ctx = Depends()):
    """Apaga de vez (o cliente pede confirmação explícita)."""
    rows = c.db.all("SELECT * FROM trash_item") if all else [
        r for r in (c.db.one("SELECT * FROM trash_item WHERE id=?", i) for i in body.ids) if r
    ]
    for r in rows:
        p = c.s.trash_dir / r["trash_name"]
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        else:
            p.unlink(missing_ok=True)
        c.db.run("DELETE FROM trash_item WHERE id=?", r["id"])
    return {"purged": len(rows)}


# ── zip ──────────────────────────────────────────────────────────────────────

@router.post("/zip", status_code=201)
def make_zip(body: ZipIn, c: Ctx = Depends()):
    name = body.name if body.name.lower().endswith(".zip") else body.name + ".zip"
    dest = c.dir(body.dest)
    target = child(c, dest, name)
    sources = [c.path(p) for p in body.paths]
    if (target.exists() or target.is_symlink()) and not body.overwrite:
        conflict([target.name])
    tmp = c.tmp_path(dest)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
            for src in sources:
                if src.is_file() and is_inside(c.root, src):
                    zf.write(src, src.name, compress_type=store_or_deflate(src.name))
                    continue
                for dirpath, dirs, files in os.walk(src):  # não segue links de pasta
                    base = Path(dirpath)
                    arc_base = PurePosixPath(src.name) / base.relative_to(src).as_posix()
                    if not dirs and not files:
                        zf.writestr(str(arc_base) + "/", "")
                    for f in files:
                        fp = base / f
                        if fp == tmp or not is_inside(c.root, fp):
                            continue  # links que saem da raiz ficam de fora
                        zf.write(fp, str(arc_base / f), compress_type=store_or_deflate(f))
        if target.exists() or target.is_symlink():
            c.to_trash(target)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return entry(c.root, target)


def store_or_deflate(name: str) -> int:
    """Mídia já comprimida não ganha nada com deflate."""
    return zipfile.ZIP_STORED if kind_of(name) in ("video", "audio", "image", "archive") else zipfile.ZIP_DEFLATED


def check_members(zf: zipfile.ZipFile) -> list[tuple[zipfile.ZipInfo, PurePosixPath]]:
    out = []
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if (info.external_attr >> 16) & 0o170000 == stat.S_IFLNK:
            bad(f"O zip contém um link simbólico ({name}); extração recusada.")
        try:
            rel = clean_rel(name)
        except PathError:
            bad(f"O zip contém um caminho inseguro ({name}); extração recusada.")
        if rel.parts:
            out.append((info, rel))
    return out


@router.post("/unzip", status_code=201)
def unzip(body: UnzipIn, c: Ctx = Depends()):
    src = c.path(body.path)
    if not src.is_file():
        bad("Não é um arquivo.")
    try:
        zf = zipfile.ZipFile(src)
    except zipfile.BadZipFile:
        bad("Arquivo zip inválido ou corrompido.")
    with zf:
        members = check_members(zf)
        if body.dest is None:
            dest = child(c, src.parent, src.stem)
            if dest.exists() or dest.is_symlink():
                if not body.overwrite:
                    conflict([dest.name])
                c.to_trash(dest)
            dest.mkdir()
        else:
            dest = c.dir(body.dest)
            clashes = sorted({rel.parts[0] for _, rel in members if (dest / rel.parts[0]).exists()})
            if clashes and not body.overwrite:
                conflict(clashes)
            for name in clashes:
                c.to_trash(dest / name)
        total = sum(i.file_size for i, _ in members)
        if total > shutil.disk_usage(dest).free:
            bad("Espaço em disco insuficiente para extrair.")
        dest_rel = c.rel(dest)
        for info, rel in members:
            target = c.path(f"{dest_rel}/{rel}" if dest_rel else str(rel), must_exist=False)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            if not is_inside(c.root, target.parent):
                bad("Destino fora da pasta permitida.")
            with zf.open(info) as fsrc, open(target, "wb") as fdst:
                shutil.copyfileobj(fsrc, fdst, 1024 * 1024)
    return entry(c.root, dest)


# ── posição de reprodução ────────────────────────────────────────────────────

class PositionIn(BaseModel):
    path: str
    position: float = Field(ge=0)
    duration: float | None = None


@router.get("/position")
def get_position(path: str, pid: int = Depends(deps.require_profile), c: Ctx = Depends()):
    row = c.db.one("SELECT position, duration, updated_at FROM media_position WHERE profile_id=? AND path=?", pid, path)
    return row or {"position": 0, "duration": None, "updated_at": None}


@router.put("/position")
def put_position(body: PositionIn, pid: int = Depends(deps.require_profile), c: Ctx = Depends()):
    c.path(body.path)
    c.db.run(
        """INSERT INTO media_position(profile_id, path, position, duration) VALUES (?,?,?,?)
           ON CONFLICT(profile_id, path) DO UPDATE SET position=excluded.position,
           duration=excluded.duration, updated_at=datetime('now')""",
        pid, c.rel(c.path(body.path)), body.position, body.duration,
    )
    return {"ok": True}


@router.get("/recent-media")
def recent_media(limit: int = Query(20, le=100), pid: int = Depends(deps.require_profile), c: Ctx = Depends()):
    """'Continuar assistindo': itens com posição salva que ainda existem."""
    rows = c.db.all(
        "SELECT path, position, duration, updated_at FROM media_position WHERE profile_id=? ORDER BY updated_at DESC LIMIT ?",
        pid, limit,
    )
    out = []
    for r in rows:
        try:
            if resolve(c.root, r["path"]).is_file():
                out.append(r)
        except PathError:
            pass
    return out


# ── miniatura de vídeo/áudio (cartão Continuar do Início) ────────────────────

def media_thumb(s: Settings, src: Path) -> Path | None:
    """Um quadro do vídeo (ou a capa embutida do áudio) em WebP de 320px, guardado em data/thumbs/media."""
    st = src.stat()
    key = hashlib.sha1(f"{src}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()
    dst = s.thumbs_dir / "media" / f"{key}.webp"
    fail = dst.with_suffix(".fail")
    if dst.exists():
        return dst
    if fail.exists():
        return None  # já tentou e não tem imagem (áudio sem capa, arquivo estranho)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{key}.tmp.webp")
    is_video = kind_of(src.name) == "video"
    # Vídeo: quadro aos 20 s (pula vinhetas); se o vídeo for curto, o 1º quadro.
    for seek in (["-ss", "20"] if is_video else []), []:
        r = subprocess.run(
            [s.ffmpeg, "-loglevel", "error", "-y", *seek, "-i", str(src), "-an", "-frames:v", "1",
             "-vf", "scale=320:-2", "-c:v", "libwebp", "-quality", "75", str(tmp)],
            capture_output=True, timeout=60,
        )
        # Com -ss além do fim o ffmpeg sai com 0 e grava só o cabeçalho (8 bytes): conferir o conteúdo.
        if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 64 and tmp.read_bytes()[8:15] == b"WEBPVP8":
            os.replace(tmp, dst)
            return dst
        tmp.unlink(missing_ok=True)
        if not is_video:
            break
    fail.touch()
    return None


@router.get("/thumb")
async def thumb(path: str, c: Ctx = Depends()):
    p = c.path(path)
    if not p.is_file() or kind_of(p.name) not in ("video", "audio"):
        bad("Só vídeo ou áudio.")
    try:
        out = await anyio.to_thread.run_sync(media_thumb, c.s, p)
    except (OSError, subprocess.SubprocessError):
        out = None
    if not out:
        raise HTTPException(404, "Sem miniatura.")
    return FileResponse(out, media_type="image/webp", headers={"Cache-Control": "private, max-age=86400"})
