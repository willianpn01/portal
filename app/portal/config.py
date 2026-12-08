"""Configuração lida de um arquivo TOML (caminho em PORTAL_CONFIG ou ./config.toml)."""
from __future__ import annotations

import os
import shutil
import sys
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


INTERNAL_DIR = ".portal"

# Cidades do clima (decisão do Willian, 2026-12-08), todas em MG. Coordenadas das sedes municipais
# (Três Corações 21°41′S 45°15′W; Cambuquira 21°51′S 45°17′W; Campanha 21°50′S 45°24′W).
DEFAULT_CITIES = (
    {"id": "tres-coracoes", "name": "Três Corações", "lat": -21.69556, "lon": -45.25361},
    {"id": "cambuquira", "name": "Cambuquira", "lat": -21.85389, "lon": -45.29167},
    {"id": "campanha", "name": "Campanha", "lat": -21.83611, "lon": -45.40028},
)


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    files_root: Path
    roms_dir: Path
    covers_dir: Path
    data_dir: Path
    frontend_dist: Path
    emulatorjs_dir: Path
    yt_dlp: str
    ffmpeg: str
    default_subfolder: str
    min_free_gb: float
    concurrency: int
    pip_update_cmd: list[str]
    scan_on_start: bool = True
    # Fase 4 (todos com padrão: a v2 sobe igual sem essas seções no config.toml)
    weather_cities: tuple = DEFAULT_CITIES
    news_refresh_minutes: int = 30
    radio_country: str = "BR"
    proc_dir: Path = Path("/proc")
    background_jobs: bool = True  # atualização de notícias em segundo plano

    @property
    def db_path(self) -> Path:
        return self.data_dir / "portal.sqlite3"

    @property
    def saves_dir(self) -> Path:
        return self.data_dir / "saves"

    @property
    def thumbs_dir(self) -> Path:
        return self.data_dir / "thumbs"

    @property
    def internal_dir(self) -> Path:
        """Pasta interna (oculta e inacessível pela API de arquivos)."""
        return self.files_root / INTERNAL_DIR

    @property
    def trash_dir(self) -> Path:
        return self.internal_dir / "lixeira"

    @property
    def tmp_dir(self) -> Path:
        return self.internal_dir / "tmp"


def _resolve_tool(value: str, name: str) -> str:
    if value:
        return value
    # Prefere o executável do mesmo venv do app (yt-dlp instalado via pip).
    local = Path(sys.executable).parent / name
    if local.exists():
        return str(local)
    return shutil.which(name) or name


def load_settings(path: Path | None = None) -> Settings:
    path = path or Path(os.environ.get("PORTAL_CONFIG", "config.toml"))
    raw = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    base = path.resolve().parent
    srv, paths = raw.get("server", {}), raw.get("paths", {})
    tools, dl = raw.get("tools", {}), raw.get("downloads", {})
    weather, news, radio = raw.get("weather", {}), raw.get("news", {}), raw.get("radio", {})

    def p(key: str, default: str) -> Path:
        return (base / paths.get(key, default)).resolve()

    return Settings(
        host=srv.get("host", "127.0.0.1"),
        port=int(srv.get("port", 8070)),
        files_root=p("files_root", "data/arquivos"),
        roms_dir=p("roms", "data/roms"),
        covers_dir=p("covers", "data/covers"),
        data_dir=p("data_dir", "data"),
        frontend_dist=p("frontend_dist", "web/dist"),
        emulatorjs_dir=p("emulatorjs", "data/emulatorjs/4.2.3"),
        yt_dlp=_resolve_tool(tools.get("yt_dlp", ""), "yt-dlp"),
        ffmpeg=_resolve_tool(tools.get("ffmpeg", ""), "ffmpeg"),
        default_subfolder=dl.get("default_subfolder", "Downloads"),
        min_free_gb=float(dl.get("min_free_gb", 5)),
        concurrency=max(1, int(dl.get("concurrency", 1))),
        pip_update_cmd=dl.get(
            "update_cmd",
            [sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"],
        ),
        weather_cities=_cities(weather.get("cities")),
        news_refresh_minutes=max(5, int(news.get("refresh_minutes", 30))),
        radio_country=str(radio.get("country", "BR")).upper()[:2],
    )


def _cities(raw) -> tuple:
    if not raw:
        return DEFAULT_CITIES
    out = []
    for c in raw:
        name = str(c["name"])
        cid = c.get("id") or "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-")
        out.append({"id": cid, "name": name, "lat": float(c["lat"]), "lon": float(c["lon"])})
    return tuple(out)


@lru_cache
def get_settings() -> Settings:
    return load_settings()
