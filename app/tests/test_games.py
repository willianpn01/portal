import shutil
import subprocess

import pytest

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


def make_library(s):
    (s.roms_dir / "Sega").mkdir(parents=True)
    (s.roms_dir / "Super Mario World.smc").write_bytes(b"S" * 100)
    (s.roms_dir / "Sega" / "Sonic.bin").write_bytes(b"M" * 50)
    (s.roms_dir / "leia-me.txt").write_text("x")
    (s.covers_dir / "snes").mkdir(parents=True)
    if shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=red:s=640x480",
                        "-frames:v", "1", str(s.covers_dir / "snes" / "Super Mario World.png")], check=True)


def scan(client):
    r = client.post("/api/games/scan")
    assert r.status_code == 200
    return r.json()


def by_title(client, headers=None):
    return {g["title"]: g for g in client.get("/api/games", headers=headers or {}).json()}


def test_scan_platforms_and_covers(client):
    make_library(client.settings)
    r = scan(client)
    assert r["ok"] and r["total"] == 2 and r["added"] == 2
    games = by_title(client)
    assert games["Super Mario World"]["platform"] == "snes"
    assert games["Sonic"]["platform"] == "megadrive"
    assert games["Super Mario World"]["has_cover"] and not games["Sonic"]["has_cover"]
    plats = {p["slug"]: p["count"] for p in client.get("/api/games/platforms").json()}
    assert plats == {"snes": 1, "megadrive": 1}


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg ausente")
def test_cover_thumbnail(client):
    make_library(client.settings)
    scan(client)
    gid = by_title(client)["Super Mario World"]["id"]
    r = client.get(f"/api/games/{gid}/cover")
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert client.get(f"/api/games/{gid}/cover", params={"full": True}).headers["content-type"] == "image/png"
    assert client.get(f"/api/games/{by_title(client)['Sonic']['id']}/cover").status_code == 404


def test_scan_never_deletes(client):
    s = client.settings
    make_library(s)
    scan(client)
    (s.roms_dir / "Sega" / "Sonic.bin").unlink()
    r = scan(client)
    assert r["missing"] == 1
    assert by_title(client)["Sonic"]["missing"] is True
    # disco "desmontado": pasta vazia ou ausente → nada muda
    shutil.rmtree(s.roms_dir)
    assert scan(client)["ok"] is False
    s.roms_dir.mkdir()
    assert scan(client)["ok"] is False
    games = by_title(client)
    assert len(games) == 2 and games["Super Mario World"]["missing"] is False


def test_favorites_and_recent_are_per_profile(client, profile):
    make_library(client.settings)
    scan(client)
    other = {"X-Profile": str(client.post("/api/profiles", json={"name": "visita"}).json()["id"])}
    gid = by_title(client)["Sonic"]["id"]
    client.post(f"/api/games/{gid}/favorite", params={"value": True}, headers=profile).raise_for_status()
    client.post(f"/api/games/{gid}/played", headers=profile).raise_for_status()
    mine, theirs = by_title(client, profile)["Sonic"], by_title(client, other)["Sonic"]
    assert mine["favorite"] and mine["play_count"] == 1 and mine["last_played"]
    assert not theirs["favorite"] and theirs["play_count"] == 0
    assert client.post(f"/api/games/{gid}/favorite", params={"value": True}).status_code == 400


def test_rom_download(client):
    make_library(client.settings)
    scan(client)
    gid = by_title(client)["Super Mario World"]["id"]
    r = client.get(f"/api/games/{gid}/rom/p1-r{gid}.smc")
    assert r.status_code == 200 and r.content == b"S" * 100
    h = client.head(f"/api/games/{gid}/rom/p1-r{gid}.smc")
    assert h.status_code == 200 and h.headers["content-length"] == "100" and h.content == b""


def test_states_per_profile_and_rom(client, profile):
    make_library(client.settings)
    scan(client)
    gid = by_title(client)["Sonic"]["id"]
    pid = profile["X-Profile"]
    assert client.put(f"/api/games/{gid}/states/0", content=b"x", headers=profile).status_code == 400
    assert client.put(f"/api/games/{gid}/states/1", content=b"", headers=profile).status_code == 400
    client.put(f"/api/games/{gid}/states/3", content=b"STATE", headers=profile).raise_for_status()
    assert client.put(f"/api/games/{gid}/states/3/screenshot", content=b"nope", headers=profile).status_code == 400
    client.put(f"/api/games/{gid}/states/3/screenshot", content=PNG, headers=profile).raise_for_status()
    st = client.get(f"/api/games/{gid}/states", headers=profile).json()
    assert [(x["slot"], x["size"], x["has_screenshot"]) for x in st] == [(3, 5, 1)]
    assert client.get(f"/api/games/{gid}/states/3", params={"profile": pid}).content == b"STATE"
    assert client.get(f"/api/games/{gid}/states/3/screenshot", params={"profile": pid}).content == PNG
    # outro perfil não vê
    other = {"X-Profile": str(client.post("/api/profiles", json={"name": "visita"}).json()["id"])}
    assert client.get(f"/api/games/{gid}/states", headers=other).json() == []
    assert client.get(f"/api/games/{gid}/states/3", params={"profile": other["X-Profile"]}).status_code == 404
    # regravar apaga a screenshot antiga até chegar a nova
    client.put(f"/api/games/{gid}/states/3", content=b"NOVO", headers=profile).raise_for_status()
    assert client.get(f"/api/games/{gid}/states", headers=profile).json()[0]["has_screenshot"] == 0
    client.delete(f"/api/games/{gid}/states/3", headers=profile).raise_for_status()
    assert client.get(f"/api/games/{gid}/states", headers=profile).json() == []
    d = client.settings.saves_dir / pid / str(gid)
    assert (d / "state-3.bin.deleted").read_bytes() == b"NOVO"


def test_sram_roundtrip_with_backup(client, profile):
    make_library(client.settings)
    scan(client)
    gid = by_title(client)["Super Mario World"]["id"]
    assert client.get(f"/api/games/{gid}/sram", headers=profile).status_code == 204
    assert client.put(f"/api/games/{gid}/sram", content=b"A" * 2048, headers=profile).json()["changed"]
    assert not client.put(f"/api/games/{gid}/sram", content=b"A" * 2048, headers=profile).json()["changed"]
    assert client.put(f"/api/games/{gid}/sram", content=b"B" * 2048, headers=profile).json()["changed"]
    assert client.get(f"/api/games/{gid}/sram", headers=profile).content == b"B" * 2048
    d = client.settings.saves_dir / profile["X-Profile"] / str(gid)
    assert (d / "sram.srm.bak").read_bytes() == b"A" * 2048
    assert client.get(f"/api/games/{gid}/sram").status_code == 400  # sem perfil


def test_play_page(client):
    s = client.settings
    make_library(s)
    scan(client)
    gid = by_title(client)["Sonic"]["id"]
    assert client.get(f"/play/{gid}").status_code == 503  # EmulatorJS não instalado
    s.emulatorjs_dir.mkdir()
    (s.emulatorjs_dir / "loader.js").write_text("//")
    r = client.get(f"/play/{gid}")
    assert r.status_code == 200
    assert '"core": "segaMD"' in r.text and '"ext": ".bin"' in r.text
    assert client.get("/emulatorjs/loader.js").text == "//"
    assert client.get("/play-static/play.js").status_code == 200


def test_play_page_escapes_title(client):
    s = client.settings
    s.roms_dir.mkdir(parents=True)
    (s.roms_dir / "x<script>alert(1)<b>.smc").write_bytes(b"1")
    scan(client)
    s.emulatorjs_dir.mkdir()
    (s.emulatorjs_dir / "loader.js").write_text("//")
    gid = client.get("/api/games").json()[0]["id"]
    r = client.get(f"/play/{gid}")
    assert "<script>alert" not in r.text and "\\u003cscript>alert" in r.text


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg ausente")
def test_warm_thumbnails(client):
    from portal.games import warm_thumbnails
    make_library(client.settings)
    scan(client)
    app_db = client.app.state.db
    assert warm_thumbnails(client.settings, app_db) == 1
    assert warm_thumbnails(client.settings, app_db) == 0
