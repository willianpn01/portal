"""Único ponto de saída para a internet (clima, notícias, rádio).

Só a stdlib (`urllib`). User-Agent genérico, timeout e limite de tamanho sempre.
Os testes trocam `fetch` por respostas gravadas: nenhuma requisição real.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

USER_AGENT = "PortalFrieren/2"


class FetchError(Exception):
    """Falha de rede, HTTP != 2xx, resposta grande demais ou ilegível."""


def _fetch(url: str, *, timeout: float = 10, max_bytes: int = 2 * 1024 * 1024) -> bytes:
    if not url.startswith(("http://", "https://")):
        raise FetchError("Só links http(s).")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 — esquema conferido acima
            data = r.read(max_bytes + 1)
    except urllib.error.HTTPError as e:
        raise FetchError(f"HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        reason = getattr(e, "reason", e)
        raise FetchError(f"Sem resposta ({reason})") from e
    if len(data) > max_bytes:
        raise FetchError(f"Resposta maior que {max_bytes // 1024} KB.")
    return data


# Indireção para os testes: `monkeypatch.setattr(net, "fetch", ...)`.
fetch = _fetch


def fetch_json(url: str, *, timeout: float = 10, max_bytes: int = 2 * 1024 * 1024):
    data = fetch(url, timeout=timeout, max_bytes=max_bytes)
    try:
        return json.loads(data)
    except ValueError as e:
        raise FetchError("Resposta não é JSON.") from e
