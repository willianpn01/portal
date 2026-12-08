"""Saúde da Nyx para o Início: discos, memória, CPU, carga, uptime, lixeira e yt-dlp.

Sem psutil: lê `/proc` (pasta configurável, simulada nos testes).
"""
from __future__ import annotations

import os
import re
import shutil
import threading
import time
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, Request

from . import deps
from .config import Settings
from .db import Database

router = APIRouter(prefix="/api/system", tags=["sistema"])

WARN_PCT, CRIT_PCT = 90, 95
YTDLP_OLD_DAYS = 60
YTDLP_CACHE_S = 3600

_cpu_lock = threading.Lock()
_cpu_last: dict[str, tuple[int, int]] = {}  # proc_dir -> (ocioso, total)


def _cpu_sample(proc: Path) -> tuple[int, int]:
    line = (proc / "stat").read_text().splitlines()[0]
    vals = [int(v) for v in line.split()[1:]]
    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)  # idle + iowait
    return idle, sum(vals[:8])


def cpu_percent(proc: Path) -> float | None:
    """Uso desde a leitura anterior (guardada no processo). Na 1ª vez, mede 0,2 s."""
    key = str(proc)
    try:
        with _cpu_lock:
            prev = _cpu_last.get(key)
        if prev is None:
            prev = _cpu_sample(proc)
            time.sleep(0.2)
        cur = _cpu_sample(proc)
        with _cpu_lock:
            _cpu_last[key] = cur
        d_total, d_idle = cur[1] - prev[1], cur[0] - prev[0]
        if d_total <= 0:
            return None
        return round(max(0.0, min(100.0, 100 * (1 - d_idle / d_total))), 1)
    except (OSError, ValueError, IndexError):
        return None


def cpu_count(proc: Path) -> int | None:
    try:
        return sum(1 for ln in (proc / "stat").read_text().splitlines() if re.match(r"cpu\d+\s", ln)) or None
    except OSError:
        return None


def memory(proc: Path) -> dict | None:
    try:
        info = {}
        for ln in (proc / "meminfo").read_text().splitlines():
            k, _, v = ln.partition(":")
            info[k.strip()] = int(v.split()[0]) * 1024
        total, avail = info["MemTotal"], info.get("MemAvailable", info.get("MemFree", 0))
        return {"total": total, "used": total - avail, "available": avail, "percent": round(100 * (total - avail) / total, 1)}
    except (OSError, KeyError, ValueError, IndexError, ZeroDivisionError):
        return None


def uptime(proc: Path) -> float | None:
    try:
        return float((proc / "uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def loadavg(proc: Path) -> list[float] | None:
    try:
        return [float(x) for x in (proc / "loadavg").read_text().split()[:3]]
    except (OSError, ValueError):
        try:
            return list(os.getloadavg())
        except OSError:
            return None


def level(pct: float) -> str:
    return "crit" if pct >= CRIT_PCT else "warn" if pct >= WARN_PCT else "ok"


def disks(s: Settings) -> list[dict]:
    """Disco de Arquivos em destaque; ROMs juntam-se a ele se for o mesmo disco; depois o do sistema."""
    wanted = [("files", "Arquivos", s.files_root), ("roms", "ROMs", s.roms_dir), ("system", "Sistema", s.data_dir)]
    out: list[dict] = []
    seen: dict[int, dict] = {}
    for key, label, path in wanted:
        try:
            dev = path.stat().st_dev
            u = shutil.disk_usage(path)
        except OSError:
            continue
        if dev in seen:
            seen[dev]["labels"].append(label)
            continue
        pct = round(100 * u.used / u.total, 1) if u.total else 0.0
        d = {"key": key, "labels": [label], "total": u.total, "used": u.used, "free": u.free,
             "percent": pct, "level": level(pct)}
        seen[dev] = d
        out.append(d)
    return out


def trash_size(db: Database) -> dict:
    # O tamanho de cada item é gravado ao ir para a lixeira: soma no banco, sem percorrer a pasta.
    r = db.one("SELECT COUNT(*) AS n, COALESCE(SUM(size), 0) AS size FROM trash_item")
    return {"count": r["n"], "size": r["size"]}


_VERSION_DATE = re.compile(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})")


def ytdlp_age_days(version: str | None, today: date | None = None) -> int | None:
    m = _VERSION_DATE.match(version or "")
    if not m:
        return None
    try:
        d = date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None
    return ((today or date.today()) - d).days


async def ytdlp_cached(request: Request, s: Settings) -> dict:
    from .downloads import ytdlp_info

    cache = getattr(request.app.state, "ytdlp_cache", None)
    if cache and time.time() - cache[0] < YTDLP_CACHE_S:
        return cache[1]
    info = await ytdlp_info(s)
    request.app.state.ytdlp_cache = (time.time(), info)
    return info


@router.get("")
async def system(request: Request, s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    import anyio

    proc = s.proc_dir

    def read():
        return {
            "cpu": {"percent": cpu_percent(proc), "count": cpu_count(proc)},
            "memory": memory(proc),
            "load": loadavg(proc),
            "uptime": uptime(proc),
            "disks": disks(s),
            "trash": trash_size(db),
        }

    out = await anyio.to_thread.run_sync(read)
    yt = await ytdlp_cached(request, s)
    age = ytdlp_age_days(yt.get("version"))
    out["ytdlp"] = {"version": yt.get("version"), "age_days": age, "old": age is not None and age > YTDLP_OLD_DAYS}
    out["thresholds"] = {"warn": WARN_PCT, "crit": CRIT_PCT}
    return out
