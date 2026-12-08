from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from portal.config import load_settings
from portal.main import create_app

FAKE_YTDLP = Path(__file__).parent / "fake_ytdlp.py"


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
    )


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
