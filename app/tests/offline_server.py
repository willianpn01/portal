"""Sobe o portal para teste de interface SEM nenhuma requisição externa.

Clima, feeds e radio-browser respondem com os arquivos gravados em tests/fixtures.
Uso: PORTAL_CONFIG=<config.toml> uv run python -m tests.offline_server
"""
from __future__ import annotations

import os
import time

from portal import net, radio
from portal.config import get_settings
from portal.main import create_app

from .conftest import FIXTURES

RECORDED = {
    "https://api.open-meteo.com/": FIXTURES / "openmeteo.json",
    "https://news.ycombinator.com/": FIXTURES / "feeds" / "hn.xml",
    "https://techcrunch.com/": FIXTURES / "feeds" / "broken.xml",
    "https://g1.globo.com/": FIXTURES / "feeds" / "rss_g1.xml",
    "https://feeds.bbci.co.uk/": FIXTURES / "feeds" / "rss_bbc.xml",
    "https://r1.api.radio-browser.info/": FIXTURES / "radio_search.json",
}
SLOW = os.environ.get("OFFLINE_SLOW_WEATHER")  # simula clima fora do ar


def fake_fetch(url, **kw):
    if SLOW and url.startswith("https://api.open-meteo.com/"):
        time.sleep(0.5)
        raise net.FetchError("Sem resposta (simulado)")
    for prefix, path in RECORDED.items():
        if url.startswith(prefix):
            return path.read_bytes()
    raise net.FetchError(f"offline: {url}")


def main() -> None:
    import uvicorn

    net.fetch = fake_fetch
    radio.resolve_servers = lambda: ["r1.api.radio-browser.info"]
    s = get_settings()
    uvicorn.run(create_app(s), host=s.host, port=s.port, access_log=False)


if __name__ == "__main__":
    main()
