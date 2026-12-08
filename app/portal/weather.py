"""Clima pelo Open-Meteo (sem chave). Cidades no config.toml.

Busca no máximo a cada 30 min por cidade (cache no SQLite). Com cache vencido,
entrega o dado antigo na hora e atualiza em segundo plano; se a busca falhar,
continua entregando o último dado bom com o horário dele. Nunca derruba a página.
"""
from __future__ import annotations

import json
import threading
import time
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException

from . import deps, net
from .config import Settings
from .db import Database

router = APIRouter(prefix="/api/weather", tags=["clima"])

API = "https://api.open-meteo.com/v1/forecast"
TTL_S = 30 * 60
RETRY_AFTER_ERROR_S = 5 * 60
TZ = "America/Sao_Paulo"

# Códigos WMO → (descrição, ícone). O ícone é um nome que a interface desenha com SVG próprio.
WMO = {
    0: ("Céu limpo", "sun"), 1: ("Quase limpo", "sun"), 2: ("Parcialmente nublado", "cloud-sun"),
    3: ("Nublado", "cloud"), 45: ("Neblina", "fog"), 48: ("Neblina com geada", "fog"),
    51: ("Garoa fraca", "drizzle"), 53: ("Garoa", "drizzle"), 55: ("Garoa forte", "drizzle"),
    56: ("Garoa congelante", "drizzle"), 57: ("Garoa congelante", "drizzle"),
    61: ("Chuva fraca", "rain"), 63: ("Chuva", "rain"), 65: ("Chuva forte", "rain"),
    66: ("Chuva congelante", "rain"), 67: ("Chuva congelante", "rain"),
    71: ("Neve fraca", "snow"), 73: ("Neve", "snow"), 75: ("Neve forte", "snow"), 77: ("Grãos de neve", "snow"),
    80: ("Pancadas fracas", "rain"), 81: ("Pancadas de chuva", "rain"), 82: ("Pancadas fortes", "rain"),
    85: ("Pancadas de neve", "snow"), 86: ("Pancadas de neve", "snow"),
    95: ("Trovoada", "storm"), 96: ("Trovoada com granizo", "storm"), 99: ("Trovoada com granizo", "storm"),
}

_locks: dict[str, threading.Lock] = {}
_guard = threading.Lock()


def describe(code) -> tuple[str, str]:
    try:
        return WMO.get(int(code), ("—", "cloud"))
    except (TypeError, ValueError):
        return ("—", "cloud")


def url_for(city: dict) -> str:
    q = {
        "latitude": city["lat"], "longitude": city["lon"], "timezone": TZ, "forecast_days": 7,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,"
                   "wind_speed_10m,wind_direction_10m,is_day,precipitation",
        "hourly": "temperature_2m,weather_code,precipitation_probability,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset",
        "wind_speed_unit": "kmh",
    }
    return f"{API}?{urlencode(q)}"


def _num(v):
    return None if v is None else round(float(v), 1)


def normalize(raw: dict) -> dict:
    """Formato próprio, pequeno e estável (a interface não depende do JSON do fornecedor)."""
    try:
        cur, hourly, daily = raw["current"], raw["hourly"], raw["daily"]
        now_hour = cur["time"][:13]  # "2026-12-08T14"
        times = hourly["time"]
        start = next((i for i, t in enumerate(times) if t[:13] >= now_hour), 0)
        hours = []
        for i in range(start, min(start + 24, len(times))):
            desc, icon = describe(hourly["weather_code"][i])
            hours.append({
                "time": times[i], "temp": _num(hourly["temperature_2m"][i]),
                "rain": hourly.get("precipitation_probability", [None] * len(times))[i],
                "icon": icon, "desc": desc, "day": bool(hourly.get("is_day", [1] * len(times))[i]),
            })
        days = []
        for i, d in enumerate(daily["time"]):
            desc, icon = describe(daily["weather_code"][i])
            days.append({
                "date": d, "max": _num(daily["temperature_2m_max"][i]), "min": _num(daily["temperature_2m_min"][i]),
                "rain": daily.get("precipitation_probability_max", [None] * len(daily["time"]))[i],
                "icon": icon, "desc": desc,
                "sunrise": daily.get("sunrise", [None] * len(daily["time"]))[i],
                "sunset": daily.get("sunset", [None] * len(daily["time"]))[i],
            })
        desc, icon = describe(cur["weather_code"])
        today = days[0] if days else {}
        return {
            "current": {
                "time": cur["time"], "temp": _num(cur["temperature_2m"]), "feels": _num(cur.get("apparent_temperature")),
                "humidity": cur.get("relative_humidity_2m"), "wind": _num(cur.get("wind_speed_10m")),
                "wind_dir": cur.get("wind_direction_10m"), "precip": _num(cur.get("precipitation")),
                "day": bool(cur.get("is_day", 1)), "icon": icon, "desc": desc,
                "max": today.get("max"), "min": today.get("min"), "rain": today.get("rain"),
                "sunrise": today.get("sunrise"), "sunset": today.get("sunset"),
            },
            "hours": hours,
            "days": days,
        }
    except (KeyError, IndexError, TypeError, ValueError) as e:
        raise net.FetchError(f"Formato inesperado do Open-Meteo ({e.__class__.__name__}: {e}).") from e


def refresh(db: Database, city: dict) -> None:
    """Busca e grava. Falha fica registrada em last_error, o dado bom anterior é mantido."""
    with _guard:
        lock = _locks.setdefault(city["id"], threading.Lock())
    if not lock.acquire(blocking=False):
        return  # já tem uma busca desta cidade em andamento
    try:
        now = time.time()
        try:
            data = normalize(net.fetch_json(url_for(city), timeout=10, max_bytes=512 * 1024))
        except net.FetchError as e:
            db.run(
                """INSERT INTO weather_cache(city, data, fetched_at, last_error, last_try) VALUES (?, 'null', 0, ?, ?)
                   ON CONFLICT(city) DO UPDATE SET last_error=excluded.last_error, last_try=excluded.last_try""",
                city["id"], str(e), now,
            )
            print(f"[clima] {city['name']}: {e}", flush=True)
            return
        db.run(
            """INSERT INTO weather_cache(city, data, fetched_at, last_error, last_try) VALUES (?, ?, ?, NULL, ?)
               ON CONFLICT(city) DO UPDATE SET data=excluded.data, fetched_at=excluded.fetched_at,
               last_error=NULL, last_try=excluded.last_try""",
            city["id"], json.dumps(data), now, now,
        )
    finally:
        lock.release()


def get(s: Settings, db: Database, city: dict) -> dict:
    row = db.one("SELECT * FROM weather_cache WHERE city=?", city["id"])
    now = time.time()
    has_data = bool(row and row["fetched_at"])
    fresh = has_data and now - row["fetched_at"] < TTL_S
    recently_failed = bool(row and row["last_error"] and row["last_try"] and now - row["last_try"] < RETRY_AFTER_ERROR_S)
    if not fresh and not recently_failed:
        if has_data and s.background_jobs:
            threading.Thread(target=refresh, args=(db, city), daemon=True, name=f"clima-{city['id']}").start()
        else:
            refresh(db, city)  # sem nada guardado: espera a 1ª busca (timeout de 10 s)
        row = db.one("SELECT * FROM weather_cache WHERE city=?", city["id"])
    has_data = bool(row and row["fetched_at"])
    return {
        "city": city["id"], "name": city["name"],
        "ok": has_data,
        "data": json.loads(row["data"]) if has_data else None,
        "fetched_at": row["fetched_at"] if has_data else None,
        "stale": has_data and now - row["fetched_at"] >= TTL_S,
        "error": row["last_error"] if row else None,
    }


def find_city(s: Settings, cid: str | None) -> dict:
    if not cid:
        return s.weather_cities[0]
    for c in s.weather_cities:
        if c["id"] == cid:
            return c
    raise HTTPException(404, "Cidade não configurada.")


@router.get("/cities")
def cities(s: Settings = Depends(deps.settings)):
    return [{"id": c["id"], "name": c["name"]} for c in s.weather_cities]


@router.get("")
def weather(city: str | None = None, s: Settings = Depends(deps.settings), db: Database = Depends(deps.db)):
    return get(s, db, find_city(s, city))
