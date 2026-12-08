"""App FastAPI: API + build do frontend num único processo."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

import anyio
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import downloads, files, games, home, imagetools, news, profiles, radio, system, weather
from .config import Settings, get_settings
from .db import Database


FILES_ROOT_WAIT = 120  # segundos esperando o disco no boot


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # A pasta de Arquivos fica num disco montado no boot (nofail). Se ele ainda não
        # montou, NÃO criar a pasta no disco do sistema: espera e, se não aparecer,
        # sai com erro para o systemd tentar de novo.
        import asyncio
        for _ in range(FILES_ROOT_WAIT):
            if s.files_root.is_dir():
                break
            await asyncio.sleep(1)
        if not s.files_root.is_dir():
            raise RuntimeError(f"Pasta de Arquivos não encontrada (disco montado?): {s.files_root}")
        s.trash_dir.mkdir(parents=True, exist_ok=True)
        s.tmp_dir.mkdir(parents=True, exist_ok=True)
        games.stop_background.clear()
        app.state.downloads.start()
        # Varredura da biblioteca em segundo plano (não atrasa a subida).
        async def initial_scan():
            try:
                r = await anyio.to_thread.run_sync(games.scan_library, s, app.state.db)
                print(f"[jogos] varredura inicial: {r}", flush=True)
                n = await anyio.to_thread.run_sync(games.warm_thumbnails, s, app.state.db)
                print(f"[jogos] miniaturas geradas: {n}", flush=True)
            except Exception as e:  # noqa: BLE001 — só registra
                print(f"[jogos] varredura inicial falhou: {e!r}", flush=True)
        scan_task = asyncio.create_task(initial_scan()) if s.scan_on_start else None
        news_task = asyncio.create_task(news.background_loop(s, app.state.db)) if s.background_jobs else None

        async def warm_ytdlp():  # a versão do yt-dlp (cartão Nyx) roda um processo: guarda já na subida
            import time
            try:
                app.state.ytdlp_cache = (time.time(), await downloads.ytdlp_info(s))
            except Exception as e:  # noqa: BLE001
                print(f"[sistema] versão do yt-dlp: {e!r}", flush=True)
        warm_task = asyncio.create_task(warm_ytdlp()) if s.background_jobs else None
        yield
        games.stop_background.set()
        if warm_task:  # não cancelar com o subprocesso do yt-dlp aberto: espera ele terminar
            try:
                await asyncio.wait_for(warm_task, 10)
            except (asyncio.TimeoutError, Exception):  # noqa: BLE001
                pass
        for t in (scan_task, news_task):
            if t:
                t.cancel()
        await app.state.downloads.stop()

    app = FastAPI(title="Portal Frieren v2", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.settings = s
    app.state.db = Database(s.db_path)
    app.state.downloads = downloads.DownloadManager(s, app.state.db)

    for r in (profiles.router, files.router, downloads.router, downloads.share_router, games.router, games.play_router, imagetools.router,
              home.router, system.router, weather.router, news.router, radio.router):
        app.include_router(r)

    app.mount("/play-static", StaticFiles(directory=Path(__file__).parent / "static"), name="play-static")
    app.mount("/emulatorjs", StaticFiles(directory=s.emulatorjs_dir, check_dir=False), name="emulatorjs")

    @app.get("/api/health")
    def health():
        return {"ok": True}

    dist = s.frontend_dist

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404)
        if full_path:
            candidate = (dist / full_path).resolve()
            if candidate.is_file() and candidate.is_relative_to(dist.resolve()):
                cache = "public, max-age=31536000, immutable" if full_path.startswith("assets/") else "no-cache"
                return FileResponse(candidate, headers={"Cache-Control": cache})
        index = dist / "index.html"
        if not index.is_file():
            raise HTTPException(503, "Frontend não compilado (web/dist).")
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app


def run() -> None:
    import uvicorn

    s = get_settings()
    uvicorn.run(create_app(s), host=s.host, port=s.port, proxy_headers=False, access_log=False)


if __name__ == "__main__":
    run()
