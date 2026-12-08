"""Início: ordem e visibilidade dos cartões, por perfil (decisão §11.7)."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from . import deps
from .db import Database

router = APIRouter(prefix="/api/home", tags=["início"])

# Ordem padrão (decisão de 2026-12-08: destaque do mock + cartões da especificação).
CARDS = ["destaque", "atalhos", "continuar", "downloads", "radio", "nyx"]


def normalize(saved: list | None) -> list[dict]:
    """Mantém a ordem salva, ignora cartões que não existem mais e põe os novos no fim, visíveis."""
    out, seen = [], set()
    for c in saved or []:
        cid = c.get("id") if isinstance(c, dict) else None
        if cid in CARDS and cid not in seen:
            seen.add(cid)
            out.append({"id": cid, "visible": bool(c.get("visible", True))})
    out += [{"id": cid, "visible": True} for cid in CARDS if cid not in seen]
    return out


def get_layout(db: Database, pid: int) -> list[dict]:
    row = db.one("SELECT value FROM profile_pref WHERE profile_id=? AND key='home'", pid)
    try:
        saved = json.loads(row["value"]) if row else None
    except ValueError:
        saved = None
    return normalize(saved)


@router.get("/layout")
def layout(pid: int = Depends(deps.require_profile), db: Database = Depends(deps.db)):
    return {"cards": get_layout(db, pid)}


class Card(BaseModel):
    id: str
    visible: bool = True


class LayoutIn(BaseModel):
    cards: list[Card]


@router.put("/layout")
def save_layout(body: LayoutIn, pid: int = Depends(deps.require_profile), db: Database = Depends(deps.db)):
    cards = normalize([c.model_dump() for c in body.cards])
    db.run(
        """INSERT INTO profile_pref(profile_id, key, value) VALUES (?, 'home', ?)
           ON CONFLICT(profile_id, key) DO UPDATE SET value=excluded.value, updated_at=datetime('now')""",
        pid, json.dumps(cards),
    )
    return {"cards": cards}


@router.delete("/layout")
def reset_layout(pid: int = Depends(deps.require_profile), db: Database = Depends(deps.db)):
    db.run("DELETE FROM profile_pref WHERE profile_id=? AND key='home'", pid)
    return {"cards": normalize(None)}
