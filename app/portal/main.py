"""App FastAPI: API + build do frontend num único processo."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from . import downloads, files, profiles
from .config import Settings, get_settings
from .db import Database


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        s.files_root.mkdir(parents=True, exist_ok=True)
        s.trash_dir.mkdir(parents=True, exist_ok=True)
        s.tmp_dir.mkdir(parents=True, exist_ok=True)
        app.state.downloads.start()
        yield
        await app.state.downloads.stop()

    app = FastAPI(title="Portal Frieren v2", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.settings = s
    app.state.db = Database(s.db_path)
    app.state.downloads = downloads.DownloadManager(s, app.state.db)

    for r in (profiles.router, files.router, downloads.router, downloads.share_router):
        app.include_router(r)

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
