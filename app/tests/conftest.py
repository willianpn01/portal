from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from portal.config import load_settings
from portal.main import create_app

FAKE_YTDLP = Path(__file__).parent / "fake_ytdlp.py"
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def settings(tmp_path: Path):
    s = load_settings(tmp_path / "nao-existe.toml")
    (tmp_path / "arquivos").mkdir()
    return dataclasses.replace(
        s,
        files_root=tmp_path / "arquivos",
        roms_dir=tmp_path / "roms",
        covers_dir=tmp_path / "covers",
        emulatorjs_dir=tmp_path / "ejs",
        data_dir=tmp_path / "data",
        frontend_dist=tmp_path / "dist",
        yt_dlp=str(FAKE_YTDLP),
        min_free_gb=0,
        scan_on_start=False,
        pip_update_cmd=[sys.executable, "-c", "print('atualizado')"],
        background_jobs=False,
        proc_dir=FIXTURES / "proc",
    )


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Nenhuma requisição real nos testes: quem precisar de rede usa `fake_net`."""
    from portal import net, radio

    def blocked(url, **kw):
        raise AssertionError(f"requisição real bloqueada no teste: {url}")

    monkeypatch.setattr(net, "fetch", blocked)
    monkeypatch.setattr(radio, "resolve_servers", lambda: ["r1.api.radio-browser.info", "r2.api.radio-browser.info"])
    radio._cache.clear()
    radio._servers = (0.0, [])


@pytest.fixture
def fake_net(monkeypatch):
    """Rotas → bytes gravados (ou exceção). Guarda as URLs pedidas."""
    from portal import net

    class Fake:
        def __init__(self):
            self.routes: dict[str, object] = {}
            self.calls: list[str] = []

        def add(self, prefix: str, result):
            self.routes[prefix] = result

        def __call__(self, url, **kw):
            self.calls.append(url)
            for prefix, result in self.routes.items():
                if url.startswith(prefix):
                    if isinstance(result, Exception):
                        raise result
                    if len(result) > kw.get("max_bytes", 1 << 30):
                        raise net.FetchError("grande demais")
                    return result
            raise net.FetchError(f"sem resposta gravada para {url}")

    fake = Fake()
    monkeypatch.setattr(net, "fetch", fake)
    return fake


@pytest.fixture
def client(settings):
    app = create_app(settings)
    with TestClient(app) as c:
        c.root = settings.files_root
        c.settings = settings
        yield c


@pytest.fixture
def profile(client):
    r = client.post("/api/profiles", json={"name": "will"})
    assert r.status_code == 201
    return {"X-Profile": str(r.json()["id"])}
