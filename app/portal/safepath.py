"""Resolução de caminhos relativos presos a uma raiz.

Regras: sem caminho absoluto, sem componente `..`, sem NUL/barra invertida, e o
caminho final (seguindo links simbólicos) tem de continuar dentro da raiz.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath


RESERVED = ".portal"  # pasta interna do app dentro da raiz


class PathError(ValueError):
    """Caminho inválido ou fora da raiz."""


def clean_rel(rel: str) -> PurePosixPath:
    rel = (rel or "").strip()
    if "\x00" in rel or "\\" in rel:
        raise PathError("Caractere inválido no caminho.")
    p = PurePosixPath(rel)
    if p.is_absolute():
        raise PathError("Caminho absoluto não é permitido.")
    parts = [part for part in p.parts if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise PathError("'..' não é permitido.")
    if parts and parts[0] == RESERVED:
        raise PathError("Pasta reservada.")
    return PurePosixPath(*parts) if parts else PurePosixPath()


def is_inside(root: Path, target: Path) -> bool:
    root = root.resolve()
    target = target.resolve()
    return target == root or target.is_relative_to(root)


def resolve(root: Path, rel: str, *, must_exist: bool = False) -> Path:
    """Devolve o caminho absoluto (sem resolver o último link) validado."""
    clean = clean_rel(rel)
    candidate = root / clean
    # Verifica o pai resolvido e o alvo resolvido: links no meio ou no fim
    # que apontem para fora são recusados.
    if not is_inside(root, candidate.parent if clean.parts else root):
        raise PathError("Caminho fora da pasta permitida.")
    if candidate.exists() or candidate.is_symlink():
        if not is_inside(root, candidate):
            raise PathError("Link simbólico aponta para fora da pasta permitida.")
    elif must_exist:
        raise FileNotFoundError(str(clean))
    return candidate


def to_rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix() if path != root else ""


def valid_name(name: str) -> str:
    name = (name or "").strip()
    if not name or name in (".", "..") or "/" in name or "\\" in name or "\x00" in name:
        raise PathError("Nome inválido.")
    if len(name.encode()) > 255:
        raise PathError("Nome longo demais.")
    return name
