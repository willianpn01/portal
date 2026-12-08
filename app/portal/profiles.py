from __future__ import annotations

import re
import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import deps
from .db import Database

router = APIRouter(prefix="/api/profiles", tags=["perfis"])

COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    color: str = "#4a7a4a"


@router.get("")
def list_profiles(db: Database = Depends(deps.db)):
    return db.all("SELECT id, name, color FROM profile ORDER BY name COLLATE NOCASE")


@router.post("", status_code=201)
def create_profile(body: ProfileIn, db: Database = Depends(deps.db)):
    if not COLOR_RE.match(body.color):
        raise HTTPException(400, "Cor inválida.")
    try:
        pid = db.run("INSERT INTO profile(name, color) VALUES (?, ?)", body.name.strip(), body.color)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Já existe um perfil com esse nome.")
    return {"id": pid, "name": body.name.strip(), "color": body.color}


@router.patch("/{pid}")
def update_profile(pid: int, body: ProfileIn, db: Database = Depends(deps.db)):
    if not COLOR_RE.match(body.color):
        raise HTTPException(400, "Cor inválida.")
    try:
        n = db.run("UPDATE profile SET name=?, color=? WHERE id=?", body.name.strip(), body.color, pid)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Já existe um perfil com esse nome.")
    if not n:
        raise HTTPException(404, "Perfil não encontrado.")
    return {"id": pid, "name": body.name.strip(), "color": body.color}
