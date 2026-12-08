"""Rádio: catálogo do radio-browser.info e favoritas por perfil.

Servidores vêm do DNS `all.api.radio-browser.info` (se um falhar, tenta o próximo).
Respostas ficam 10 min em memória. O stream toca direto do celular; o servidor
só consulta o catálogo. O aviso de "clique" à API fica desligado (decisão da espec.).
"""
from __future__ import annotations

import random
import socket
import threading
import time
from urllib.parse import urlencode

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from . import deps, net
from .config import Settings
from .db import Database

router = APIRouter(prefix="/api/radio", tags=["rádio"])

DNS_NAME = "all.api.radio-browser.info"
# Reserva se o DNS falhar. Em 2026-12-08 o DNS só devolvia de1 (de2 = mesmo IP; fi1/nl1/at1 não existem mais).
FALLBACK_SERVERS = ("de1.api.radio-browser.info", "de2.api.radio-browser.info")
CACHE_S = 10 * 60
SERVERS_CACHE_S = 60 * 60
TIMEOUT_S = 8

_cache: dict[str, tuple[float, list]] = {}
_servers: tuple[float, list[str]] = (0.0, [])
_lock = threading.Lock()


def resolve_servers() -> list[str]:
    """Nomes dos servidores a partir do DNS (IP → nome reverso, que o HTTPS exige)."""
    names = set()
    for info in socket.getaddrinfo(DNS_NAME, 443, proto=socket.IPPROTO_TCP):
        ip = info[4][0]
        try:
            name = socket.gethostbyaddr(ip)[0]
        except OSError:
            continue
        if name.endswith(".radio-browser.info"):
            names.add(name)
    return sorted(names)


def servers() -> list[str]:
    global _servers
    with _lock:
        t, cached = _servers
    if cached and time.time() - t < SERVERS_CACHE_S:
        return cached
    try:
        found = resolve_servers()
    except OSError:
        found = []
    found = found or list(FALLBACK_SERVERS)
    random.shuffle(found)  # espalha a carga, como pede a documentação deles
    with _lock:
        _servers = (time.time(), found)
    return found


def call(path: str, params: dict) -> list:
    """Consulta com cache; tenta cada servidor. Sem nenhum, usa o cache vencido se houver."""
    key = f"{path}?{urlencode(sorted(params.items()))}"
    with _lock:
        hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_S:
        return hit[1]
    errors = []
    for host in servers():
        try:
            data = net.fetch_json(f"https://{host}{path}?{urlencode(params)}", timeout=TIMEOUT_S, max_bytes=2 * 1024 * 1024)
        except net.FetchError as e:
            errors.append(f"{host}: {e}")
            continue
        if not isinstance(data, list):
            errors.append(f"{host}: formato inesperado")
            continue
        with _lock:
            _cache[key] = (time.time(), data)
        return data
    if hit:
        return hit[1]
    print(f"[rádio] catálogo fora do ar: {'; '.join(errors)}", flush=True)
    raise HTTPException(502, "O catálogo de rádios (radio-browser.info) não respondeu. Suas favoritas continuam tocando.")


def _http(u: str | None) -> str | None:
    u = (u or "").strip()
    return u if u.startswith(("http://", "https://")) and len(u) < 2000 else None


def station(raw: dict) -> dict | None:
    if not raw.get("lastcheckok", 1):
        return None
    url = _http(raw.get("url_resolved")) or _http(raw.get("url"))
    uuid = str(raw.get("stationuuid") or "")
    if not url or not uuid:
        return None
    tags = [t.strip() for t in (raw.get("tags") or "").split(",") if t.strip()][:4]
    return {
        "uuid": uuid[:64], "name": (raw.get("name") or "Sem nome").strip()[:120], "url": url,
        "icon": _http(raw.get("favicon")), "codec": (raw.get("codec") or "")[:16] or None,
        "bitrate": int(raw.get("bitrate") or 0) or None, "hls": bool(raw.get("hls")) or url.lower().split("?")[0].endswith(".m3u8"),
        "country": (raw.get("countrycode") or "")[:2] or None, "tags": ", ".join(tags) or None,
        "votes": raw.get("votes"),
    }


def stations(raw: list) -> list[dict]:
    out, seen = [], set()
    for r in raw:
        s = station(r) if isinstance(r, dict) else None
        if s and s["uuid"] not in seen:
            seen.add(s["uuid"])
            out.append(s)
    return out


# ── catálogo ─────────────────────────────────────────────────────────────────

@router.get("/search")
async def search(name: str = "", tag: str = "", country: str | None = None, limit: int = Query(40, ge=1, le=100),
                 s: Settings = Depends(deps.settings)):
    params = {"hidebroken": "true", "order": "clickcount", "reverse": "true", "limit": limit}
    if name.strip():
        params["name"] = name.strip()[:80]
    if tag.strip():
        params["tag"] = tag.strip().lower()[:40]
        params["tagExact"] = "false"
    cc = (country if country is not None else s.radio_country).strip().upper()[:2]
    if cc:
        params["countrycode"] = cc
    raw = await anyio.to_thread.run_sync(call, "/json/stations/search", params)
    return stations(raw)


@router.get("/top")
async def top(limit: int = Query(40, ge=1, le=100), s: Settings = Depends(deps.settings)):
    params = {"countrycode": s.radio_country, "hidebroken": "true", "order": "clickcount", "reverse": "true", "limit": limit}
    raw = await anyio.to_thread.run_sync(call, "/json/stations/search", params)
    return stations(raw)


# ── favoritas (copiam os dados da estação: tocam mesmo com a API fora) ─────────

class StationIn(BaseModel):
    uuid: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=8, max_length=2000)
    icon: str | None = None
    codec: str | None = Field(default=None, max_length=16)
    bitrate: int | None = None
    hls: bool = False
    country: str | None = Field(default=None, max_length=2)
    tags: str | None = Field(default=None, max_length=200)


def _fav_out(r: dict) -> dict:
    r["hls"] = bool(r["hls"])
    return r


@router.get("/favorites")
def favorites(pid: int = Depends(deps.require_profile), db: Database = Depends(deps.db)):
    rows = db.all(
        "SELECT uuid, name, url, icon, codec, bitrate, hls, country, tags FROM radio_favorite WHERE profile_id=? ORDER BY position, added_at",
        pid,
    )
    return [_fav_out(r) for r in rows]


@router.post("/favorites", status_code=201)
def add_favorite(body: StationIn, pid: int = Depends(deps.require_profile), db: Database = Depends(deps.db)):
    url = _http(body.url)
    if not url:
        raise HTTPException(400, "Link do stream inválido.")
    pos = db.one("SELECT COALESCE(MAX(position), -1) + 1 AS p FROM radio_favorite WHERE profile_id=?", pid)["p"]
    db.run(
        """INSERT INTO radio_favorite(profile_id, uuid, name, url, icon, codec, bitrate, hls, country, tags, position)
           VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(profile_id, uuid) DO UPDATE SET
           name=excluded.name, url=excluded.url, icon=excluded.icon, codec=excluded.codec,
           bitrate=excluded.bitrate, hls=excluded.hls, country=excluded.country, tags=excluded.tags""",
        pid, body.uuid, body.name.strip(), url, _http(body.icon), body.codec, body.bitrate, int(body.hls),
        body.country, body.tags, pos,
    )
    return {"ok": True}


@router.delete("/favorites/{uuid}")
def remove_favorite(uuid: str, pid: int = Depends(deps.require_profile), db: Database = Depends(deps.db)):
    if not db.run("DELETE FROM radio_favorite WHERE profile_id=? AND uuid=?", pid, uuid):
        raise HTTPException(404, "Não está nas favoritas.")
    return {"ok": True}


class OrderIn(BaseModel):
    uuids: list[str]


@router.post("/favorites/order")
def order_favorites(body: OrderIn, pid: int = Depends(deps.require_profile), db: Database = Depends(deps.db)):
    with db.tx() as conn:
        for pos, u in enumerate(body.uuids):
            conn.execute("UPDATE radio_favorite SET position=? WHERE profile_id=? AND uuid=?", (pos, pid, u))
    return {"ok": True}
