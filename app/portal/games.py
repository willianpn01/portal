"""Jogos: biblioteca de ROMs, capas, dados por perfil, save states e SRAM.

- A varredura nunca apaga ROM: o que sumiu fica `missing=1` (saves continuam).
  Se a pasta não existir ou vier sem nenhuma ROM (disco desmontado), nada muda.
- Saves ficam em `data/saves/<perfil>/<rom>/` (states 1–9 + screenshot, SRAM
  com uma cópia da versão anterior).
- O emulador roda numa página própria (`/play/<id>`, HTML + play.js), fora do
  React, com o EmulatorJS 4.2.3 servido localmente em `/emulatorjs/`.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import subprocess
import threading
from pathlib import Path, PurePosixPath

import anyio
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response

from . import deps
from .config import Settings
from .db import Database
from .safepath import PathError, is_inside, resolve

router = APIRouter(prefix="/api/games", tags=["jogos"])
play_router = APIRouter(tags=["jogos"])

# slug → nome, sistema do EmulatorJS (EJS_core), extensões
PLATFORMS: dict[str, dict] = {
    "snes": {"name": "Super Nintendo", "core": "snes", "exts": {".smc", ".sfc", ".fig", ".swc"}},
    "megadrive": {"name": "Mega Drive", "core": "segaMD", "exts": {".md", ".gen", ".smd", ".bin"}},
    "nes": {"name": "NES", "core": "nes", "exts": {".nes"}},
    "gb": {"name": "Game Boy", "core": "gb", "exts": {".gb"}},
    "gbc": {"name": "Game Boy Color", "core": "gb", "exts": {".gbc"}},
    "gba": {"name": "Game Boy Advance", "core": "gba", "exts": {".gba"}},
}
EXT_TO_PLATFORM = {ext: slug for slug, p in PLATFORMS.items() for ext in p["exts"]}
COVER_EXTS = (".png", ".jpg", ".jpeg", ".webp")
MAX_STATE = 64 * 1024 * 1024
MAX_SRAM = 2 * 1024 * 1024
MAX_SHOT = 4 * 1024 * 1024


# ── varredura ────────────────────────────────────────────────────────────────

_scan_lock = threading.Lock()


def scan_library(s: Settings, db: Database) -> dict:
    with _scan_lock:
        root = s.roms_dir
        if not root.is_dir():
            return {"ok": False, "message": f"Pasta de ROMs não encontrada: {root}. Nada foi alterado."}
        found: dict[str, tuple[str, str, int]] = {}
        for dirpath, dirs, files in os.walk(root):  # não segue links de pasta
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                ext = PurePosixPath(f).suffix.lower()
                platform = EXT_TO_PLATFORM.get(ext)
                if not platform:
                    continue
                full = Path(dirpath) / f
                if not is_inside(root, full):
                    continue
                try:
                    size = full.stat().st_size
                except OSError:
                    continue
                found[full.relative_to(root).as_posix()] = (platform, PurePosixPath(f).stem, size)
        if not found:
            return {"ok": False, "message": "Nenhuma ROM encontrada (disco desmontado?). Nada foi alterado."}

        covers: dict[str, dict[str, str]] = {}
        for slug in PLATFORMS:
            d = s.covers_dir / slug
            if d.is_dir():
                covers[slug] = {
                    PurePosixPath(n).stem: n for n in os.listdir(d) if PurePosixPath(n).suffix.lower() in COVER_EXTS
                }

        existing = {r["path"]: r for r in db.all("SELECT id, path, missing FROM rom")}
        added = 0
        with db.tx() as conn:
            for rel, (platform, title, size) in found.items():
                cover = covers.get(platform, {}).get(title)
                if rel in existing:
                    conn.execute(
                        "UPDATE rom SET platform=?, title=?, size=?, cover=?, missing=0 WHERE path=?",
                        (platform, title, size, cover, rel),
                    )
                else:
                    conn.execute(
                        "INSERT INTO rom(path, platform, title, size, cover) VALUES (?,?,?,?,?)",
                        (rel, platform, title, size, cover),
                    )
                    added += 1
            gone = [p for p in existing if p not in found]
            conn.executemany("UPDATE rom SET missing=1 WHERE path=?", [(p,) for p in gone])
        return {"ok": True, "total": len(found), "added": added, "missing": len(gone),
                "covers": sum(1 for p, (pl, t, _) in found.items() if t in covers.get(pl, {}))}


stop_background = threading.Event()  # ligado no desligamento do app


def warm_thumbnails(s: Settings, db: Database) -> int:
    """Gera, uma por vez e com prioridade baixa, as miniaturas que faltam."""
    made = 0
    for r in db.all("SELECT platform, cover FROM rom WHERE cover IS NOT NULL AND missing=0"):
        if stop_background.is_set():
            break
        dst = thumb_path(s, r["platform"], r["cover"])
        if dst.exists():
            continue
        src = s.covers_dir / r["platform"] / r["cover"]
        try:
            if src.is_file() and make_thumb(s, src, dst, low_priority=True):
                made += 1
        except (OSError, subprocess.SubprocessError):
            continue
    return made


# ── helpers ──────────────────────────────────────────────────────────────────

def get_rom(db: Database, rom_id: int) -> dict:
    rom = db.one("SELECT * FROM rom WHERE id=?", rom_id)
    if not rom:
        raise HTTPException(404, "Jogo não encontrado.")
    return rom


def rom_file(s: Settings, rom: dict) -> Path:
    try:
        p = resolve(s.roms_dir, rom["path"], must_exist=True)
    except (PathError, FileNotFoundError):
        raise HTTPException(404, "Arquivo da ROM não encontrado (disco desmontado ou arquivo removido).")
    return p


def save_dir(s: Settings, pid: int, rom_id: int) -> Path:
    return s.saves_dir / str(pid) / str(rom_id)


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


async def read_body(request: Request, limit: int) -> bytes:
    chunks, total = [], 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise HTTPException(413, "Arquivo grande demais.")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(400, "Corpo vazio.")
    return data


def touch_profile_rom(db: Database, pid: int, rom_id: int) -> None:
    db.run("INSERT OR IGNORE INTO rom_profile(profile_id, rom_id) VALUES (?,?)", pid, rom_id)


# ── biblioteca ───────────────────────────────────────────────────────────────

@router.get("")
def list_games(pid: int | None = Depends(deps.profile_id), db: Database = Depends(deps.db)):
    rows = db.all(
        """SELECT r.id, r.title, r.platform, r.size, r.cover IS NOT NULL AS has_cover, r.missing,
                  COALESCE(rp.favorite, 0) AS favorite, rp.last_played, COALESCE(rp.play_count, 0) AS play_count
           FROM rom r LEFT JOIN rom_profile rp ON rp.rom_id = r.id AND rp.profile_id = ?
           ORDER BY r.title COLLATE NOCASE""",
        pid,
    )
    for r in rows:
        r["has_cover"], r["missing"], r["favorite"] = bool(r["has_cover"]), bool(r["missing"]), bool(r["favorite"])
    return rows


@router.get("/recent")
def recent_games(limit: int = 3, pid: int = Depends(deps.require_profile), db: Database = Depends(deps.db)):
    """Últimos jogos do perfil (cartão Continuar do Início)."""
    rows = db.all(
        """SELECT r.id, r.title, r.platform, r.cover IS NOT NULL AS has_cover, rp.last_played, rp.play_count
           FROM rom_profile rp JOIN rom r ON r.id = rp.rom_id
           WHERE rp.profile_id=? AND rp.last_played IS NOT NULL AND r.missing=0
           ORDER BY rp.last_played DESC LIMIT ?""",
        pid, max(1, min(limit, 20)),
    )
    for r in rows:
        r["has_cover"] = bool(r["has_cover"])
    return rows


@router.get("/platforms")
def platforms(db: Database = Depends(deps.db)):
    counts = {r["platform"]: r["n"] for r in db.all("SELECT platform, COUNT(*) AS n FROM rom WHERE missing=0 GROUP BY platform")}
    return [{"slug": k, "name": v["name"], "count": counts.get(k, 0)} for k, v in PLATFORMS.items() if counts.get(k)]


@router.post("/scan")
async def scan(s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    return await anyio.to_thread.run_sync(scan_library, s, db)


@router.post("/{rom_id}/favorite")
def favorite(rom_id: int, value: bool, pid: int = Depends(deps.require_profile), db: Database = Depends(deps.db)):
    get_rom(db, rom_id)
    touch_profile_rom(db, pid, rom_id)
    db.run("UPDATE rom_profile SET favorite=? WHERE profile_id=? AND rom_id=?", int(value), pid, rom_id)
    return {"favorite": value}


@router.post("/{rom_id}/played")
def played(rom_id: int, pid: int = Depends(deps.require_profile), db: Database = Depends(deps.db)):
    get_rom(db, rom_id)
    touch_profile_rom(db, pid, rom_id)
    db.run(
        "UPDATE rom_profile SET play_count=play_count+1, last_played=datetime('now') WHERE profile_id=? AND rom_id=?",
        pid, rom_id,
    )
    return {"ok": True}


_thumb_locks: dict[str, threading.Lock] = {}
_thumb_guard = threading.Lock()


def thumb_path(s: Settings, platform: str, cover: str) -> Path:
    return s.thumbs_dir / platform / f"{PurePosixPath(cover).stem}.webp"


def make_thumb(s: Settings, src: Path, dst: Path, low_priority: bool = False) -> bool:
    with _thumb_guard:
        lock = _thumb_locks.setdefault(str(dst), threading.Lock())
    with lock:
        if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
            return True
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(f".{dst.stem}.tmp.webp")
        r = subprocess.run(
            [s.ffmpeg, "-loglevel", "error", "-y", "-i", str(src), "-vf", "scale=320:-2",
             "-c:v", "libwebp", "-quality", "80", "-frames:v", "1", str(tmp)],
            capture_output=True, timeout=60,
            preexec_fn=(lambda: os.nice(19)) if low_priority and hasattr(os, "nice") else None,
        )
        if r.returncode != 0 or not tmp.exists():
            tmp.unlink(missing_ok=True)
            return False
        os.replace(tmp, dst)
        return True


@router.get("/{rom_id}/cover")
def cover(rom_id: int, full: bool = False, s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    rom = get_rom(db, rom_id)
    if not rom["cover"]:
        raise HTTPException(404, "Sem capa.")
    try:
        src = resolve(s.covers_dir, f"{rom['platform']}/{rom['cover']}", must_exist=True)
    except (PathError, FileNotFoundError):
        raise HTTPException(404, "Capa não encontrada.")
    headers = {"Cache-Control": "public, max-age=86400"}
    if not full:
        dst = thumb_path(s, rom["platform"], rom["cover"])
        if make_thumb(s, src, dst):
            return FileResponse(dst, media_type="image/webp", headers=headers)
    return FileResponse(src, headers=headers)


# HEAD: o EmulatorJS compara o content-length para reaproveitar a ROM do cache do navegador.
@router.api_route("/{rom_id}/rom/{filename}", methods=["GET", "HEAD"])
def rom_download(rom_id: int, filename: str, s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    """O nome no fim da URL vira o nome do arquivo dentro do emulador (e da SRAM local)."""
    return FileResponse(rom_file(s, get_rom(db, rom_id)), media_type="application/octet-stream",
                        headers={"Cache-Control": "no-cache"})


# ── save states ──────────────────────────────────────────────────────────────

def check_slot(slot: int) -> int:
    if not 1 <= slot <= 9:
        raise HTTPException(400, "Slot deve ser de 1 a 9.")
    return slot


@router.get("/{rom_id}/states")
def list_states(rom_id: int, pid: int = Depends(deps.require_profile), db: Database = Depends(deps.db)):
    return db.all(
        "SELECT slot, size, has_screenshot, updated_at FROM save_state WHERE profile_id=? AND rom_id=? ORDER BY slot",
        pid, rom_id,
    )


@router.put("/{rom_id}/states/{slot}")
async def put_state(rom_id: int, slot: int, request: Request, pid: int = Depends(deps.require_profile),
                    s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    check_slot(slot)
    get_rom(db, rom_id)
    data = await read_body(request, MAX_STATE)
    d = save_dir(s, pid, rom_id)
    await anyio.to_thread.run_sync(write_atomic, d / f"state-{slot}.bin", data)
    (d / f"state-{slot}.png").unlink(missing_ok=True)  # screenshot vem em seguida, se houver
    db.run(
        """INSERT INTO save_state(profile_id, rom_id, slot, size, has_screenshot) VALUES (?,?,?,?,0)
           ON CONFLICT(profile_id, rom_id, slot) DO UPDATE SET size=excluded.size, has_screenshot=0,
           updated_at=datetime('now')""",
        pid, rom_id, slot, len(data),
    )
    return {"slot": slot, "size": len(data)}


@router.put("/{rom_id}/states/{slot}/screenshot")
async def put_state_shot(rom_id: int, slot: int, request: Request, pid: int = Depends(deps.require_profile),
                         s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    check_slot(slot)
    if not db.one("SELECT 1 FROM save_state WHERE profile_id=? AND rom_id=? AND slot=?", pid, rom_id, slot):
        raise HTTPException(404, "Esse slot está vazio.")
    data = await read_body(request, MAX_SHOT)
    if not data.startswith(b"\x89PNG"):
        raise HTTPException(400, "Screenshot deve ser PNG.")
    await anyio.to_thread.run_sync(write_atomic, save_dir(s, pid, rom_id) / f"state-{slot}.png", data)
    db.run("UPDATE save_state SET has_screenshot=1 WHERE profile_id=? AND rom_id=? AND slot=?", pid, rom_id, slot)
    return {"ok": True}


def state_file(s: Settings, db: Database, pid: int, rom_id: int, slot: int, ext: str) -> Path:
    check_slot(slot)
    p = save_dir(s, pid, rom_id) / f"state-{slot}.{ext}"
    if not p.is_file():
        raise HTTPException(404, "Esse slot está vazio.")
    return p


# Perfil via query (?profile=) porque <img src> não manda cabeçalho.
@router.get("/{rom_id}/states/{slot}")
def get_state(rom_id: int, slot: int, profile: int, s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    return FileResponse(state_file(s, db, profile, rom_id, slot, "bin"), media_type="application/octet-stream",
                        headers={"Cache-Control": "no-store"})


@router.get("/{rom_id}/states/{slot}/screenshot")
def get_state_shot(rom_id: int, slot: int, profile: int, s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    return FileResponse(state_file(s, db, profile, rom_id, slot, "png"), media_type="image/png",
                        headers={"Cache-Control": "no-cache"})


@router.delete("/{rom_id}/states/{slot}")
def delete_state(rom_id: int, slot: int, pid: int = Depends(deps.require_profile),
                 s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    check_slot(slot)
    d = save_dir(s, pid, rom_id)
    # Não apaga de vez: guarda como .deleted (sobrescrito no próximo delete do mesmo slot).
    for ext in ("bin", "png"):
        p = d / f"state-{slot}.{ext}"
        if p.exists():
            os.replace(p, d / f"state-{slot}.{ext}.deleted")
    db.run("DELETE FROM save_state WHERE profile_id=? AND rom_id=? AND slot=?", pid, rom_id, slot)
    return {"ok": True}


# ── SRAM (save interno do jogo) ──────────────────────────────────────────────

@router.get("/{rom_id}/sram")
def get_sram(rom_id: int, pid: int = Depends(deps.require_profile), s: Settings = Depends(deps.settings)):
    p = save_dir(s, pid, rom_id) / "sram.srm"
    if not p.is_file():
        return Response(status_code=204)
    return FileResponse(p, media_type="application/octet-stream", headers={"Cache-Control": "no-store"})


@router.put("/{rom_id}/sram")
async def put_sram(rom_id: int, request: Request, pid: int = Depends(deps.require_profile),
                   s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    get_rom(db, rom_id)
    data = await read_body(request, MAX_SRAM)
    digest = hashlib.sha256(data).hexdigest()
    row = db.one("SELECT sha256 FROM sram WHERE profile_id=? AND rom_id=?", pid, rom_id)
    if row and row["sha256"] == digest:
        return {"changed": False}
    d = save_dir(s, pid, rom_id)
    cur = d / "sram.srm"
    if cur.exists():
        os.replace(cur, d / "sram.srm.bak")  # versão anterior fica guardada
    await anyio.to_thread.run_sync(write_atomic, cur, data)
    db.run(
        """INSERT INTO sram(profile_id, rom_id, size, sha256) VALUES (?,?,?,?)
           ON CONFLICT(profile_id, rom_id) DO UPDATE SET size=excluded.size, sha256=excluded.sha256,
           updated_at=datetime('now')""",
        pid, rom_id, len(data), digest,
    )
    return {"changed": True, "size": len(data)}


# ── página do emulador ───────────────────────────────────────────────────────

PLAY_HTML = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,user-scalable=no">
<meta name="theme-color" content="#000"><title>{title}</title>
<link rel="stylesheet" href="/play-static/play.css">
</head><body>
<div id="game"></div>
<script>window.PORTAL_GAME = {config};</script>
<script src="/play-static/play.js"></script>
</body></html>"""


@play_router.get("/play/{rom_id}", response_class=HTMLResponse)
def play_page(rom_id: int, s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    rom = get_rom(db, rom_id)
    if not (s.emulatorjs_dir / "loader.js").is_file():
        raise HTTPException(503, "EmulatorJS não instalado (veja deploy/install_emulatorjs.sh).")
    ext = PurePosixPath(rom["path"]).suffix.lower()
    config = {
        "id": rom["id"],
        "title": rom["title"],
        "platform": rom["platform"],
        "core": PLATFORMS[rom["platform"]]["core"],
        "ext": ext,
        "missing": bool(rom["missing"]),
    }
    # json.dumps não escapa "</script>": troca "<" para não fechar a tag.
    cfg = json.dumps(config, ensure_ascii=False).replace("<", "\\u003c")
    return HTMLResponse(PLAY_HTML.format(title=html.escape(rom["title"]), config=cfg),
                        headers={"Cache-Control": "no-cache"})
