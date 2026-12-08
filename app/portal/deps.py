from __future__ import annotations

from fastapi import Header, HTTPException, Request

from .config import Settings
from .db import Database


def settings(request: Request) -> Settings:
    return request.app.state.settings


def db(request: Request) -> Database:
    return request.app.state.db


def profile_id(request: Request, x_profile: str | None = Header(default=None)) -> int | None:
    """Perfil escolhido no navegador (sem senha). Opcional na maioria das rotas."""
    if not x_profile:
        return None
    try:
        pid = int(x_profile)
    except ValueError:
        raise HTTPException(400, "Cabeçalho X-Profile inválido.")
    if not request.app.state.db.one("SELECT 1 FROM profile WHERE id=?", pid):
        raise HTTPException(404, "Perfil não encontrado.")
    return pid


def require_profile(request: Request, x_profile: str | None = Header(default=None)) -> int:
    pid = profile_id(request, x_profile)
    if pid is None:
        raise HTTPException(400, "Escolha um perfil.")
    return pid
