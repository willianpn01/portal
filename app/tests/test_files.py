import io
import os
import zipfile


def mk(root, rel, data="x"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data)
    return p


def test_list_hides_internal(client):
    mk(client.root, "a/b.mp4")
    r = client.get("/api/files/list")
    assert r.status_code == 200
    names = [i["name"] for i in r.json()["items"]]
    assert names == ["a"]
    assert client.get("/api/files/list", params={"path": ".portal"}).status_code == 400


def test_traversal_and_absolute_blocked(client, tmp_path):
    (tmp_path / "segredo.txt").write_text("s")
    for bad in ("../segredo.txt", "/etc/passwd", "a/../../segredo.txt", "a\\..\\x"):
        r = client.get("/api/files/raw", params={"path": bad})
        assert r.status_code == 400, bad


def test_symlink_outside_blocked(client, tmp_path):
    (tmp_path / "fora").mkdir()
    (tmp_path / "fora" / "s.txt").write_text("s")
    client.root.mkdir(parents=True, exist_ok=True)
    os.symlink(tmp_path / "fora", client.root / "link")
    os.symlink(tmp_path / "fora" / "s.txt", client.root / "flink")
    assert client.get("/api/files/raw", params={"path": "link/s.txt"}).status_code == 400
    assert client.get("/api/files/raw", params={"path": "flink"}).status_code == 400
    items = {i["name"]: i for i in client.get("/api/files/list").json()["items"]}
    assert items["link"]["link_outside"] and not items["link"]["is_dir"]
    # upload através do link também não pode
    assert client.put("/api/files/upload", params={"dir": "link", "name": "x"}, content=b"1").status_code == 400


def test_upload_conflict_and_overwrite_goes_to_trash(client):
    r = client.put("/api/files/upload", params={"name": "f.txt"}, content=b"v1")
    assert r.status_code == 200
    r = client.put("/api/files/upload", params={"name": "f.txt"}, content=b"v2")
    assert r.status_code == 409 and r.json()["detail"]["names"] == ["f.txt"]
    r = client.put("/api/files/upload", params={"name": "f.txt", "overwrite": True}, content=b"v2")
    assert r.status_code == 200
    assert (client.root / "f.txt").read_bytes() == b"v2"
    trash = client.get("/api/files/trash").json()
    assert [t["original_path"] for t in trash] == ["f.txt"]


def test_raw_supports_range(client):
    mk(client.root, "v.mp4", "0123456789")
    r = client.get("/api/files/raw", params={"path": "v.mp4"}, headers={"Range": "bytes=2-5"})
    assert r.status_code == 206 and r.content == b"2345"
    assert r.headers["content-type"] == "video/mp4"


def test_rename_move_trash_restore(client):
    mk(client.root, "a.txt", "A")
    mk(client.root, "dir/a.txt", "B")
    client.post("/api/files/mkdir", json={"name": "dest"}).raise_for_status()
    assert client.post("/api/files/rename", json={"path": "a.txt", "new_name": "../x"}).status_code == 400
    r = client.post("/api/files/move", json={"paths": ["a.txt", "dir/a.txt"], "dest": "dest"})
    assert r.status_code == 400 and "mesmo nome" in r.text  # um sobrescreveria o outro
    client.post("/api/files/move", json={"paths": ["a.txt"], "dest": "dest"}).raise_for_status()
    assert (client.root / "dest/a.txt").read_text() == "A"
    r = client.post("/api/files/move", json={"paths": ["dir/a.txt"], "dest": "dest"})
    assert r.status_code == 409
    client.post("/api/files/move", json={"paths": ["dir/a.txt"], "dest": "dest", "overwrite": True}).raise_for_status()
    assert (client.root / "dest/a.txt").read_text() == "B"
    assert client.post("/api/files/move", json={"paths": ["dest"], "dest": "dest"}).status_code == 400
    client.post("/api/files/trash", json={"paths": ["dest/a.txt"]}).raise_for_status()
    assert not (client.root / "dest/a.txt").exists()
    trash = client.get("/api/files/trash").json()
    assert len(trash) == 2  # o "A" sobrescrito + o "B" apagado
    newest = trash[0]
    client.post("/api/files/trash/restore", json={"ids": [newest["id"]]}).raise_for_status()
    assert (client.root / "dest/a.txt").read_text() == "B"
    r = client.post("/api/files/trash/restore", json={"ids": [trash[1]["id"]]})
    assert r.status_code == 409
    client.post("/api/files/trash/purge", params={"all": True}, json={}).raise_for_status()
    assert client.get("/api/files/trash").json() == []


def test_zip_and_unzip_roundtrip(client):
    mk(client.root, "p/x.txt", "x")
    mk(client.root, "p/sub/y.txt", "y")
    client.post("/api/files/zip", json={"paths": ["p"], "name": "pac"}).raise_for_status()
    assert client.post("/api/files/zip", json={"paths": ["p"], "name": "pac"}).status_code == 409
    r = client.post("/api/files/unzip", json={"path": "pac.zip"})
    assert r.status_code == 201, r.text
    assert (client.root / "pac/p/sub/y.txt").read_text() == "y"
    assert client.post("/api/files/unzip", json={"path": "pac.zip"}).status_code == 409


def zip_bytes(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data, mode in entries:
            info = zipfile.ZipInfo(name)
            if mode:
                info.external_attr = mode << 16
            zf.writestr(info, data)
    return buf.getvalue()


def test_unzip_rejects_traversal_absolute_and_symlinks(client):
    cases = {
        "trav.zip": [("../../fora.txt", "x", 0)],
        "abs.zip": [("/tmp/abs.txt", "x", 0)],
        "link.zip": [("l", "/etc/passwd", 0o120777)],
    }
    for name, entries in cases.items():
        client.put("/api/files/upload", params={"name": name}, content=zip_bytes(entries)).raise_for_status()
        r = client.post("/api/files/unzip", json={"path": name})
        assert r.status_code == 400, (name, r.text)
    assert not (client.root.parent / "fora.txt").exists()


def test_position_per_profile_and_follows_rename(client, profile):
    mk(client.root, "f.mkv")
    assert client.put("/api/files/position", json={"path": "f.mkv", "position": 12.5}).status_code == 400
    client.put("/api/files/position", json={"path": "f.mkv", "position": 12.5, "duration": 100}, headers=profile).raise_for_status()
    client.post("/api/files/rename", json={"path": "f.mkv", "new_name": "g.mkv"}).raise_for_status()
    r = client.get("/api/files/position", params={"path": "g.mkv"}, headers=profile).json()
    assert r["position"] == 12.5
    assert client.get("/api/files/recent-media", headers=profile).json()[0]["path"] == "g.mkv"


def test_nao_cria_pasta_de_arquivos_sem_disco(settings, monkeypatch, tmp_path):
    """Disco não montado no boot: falha (systemd tenta de novo) em vez de criar a pasta no disco do sistema."""
    import dataclasses

    import pytest
    from fastapi.testclient import TestClient

    from portal import main

    monkeypatch.setattr(main, "FILES_ROOT_WAIT", 1)
    s = dataclasses.replace(settings, files_root=tmp_path / "disco" / "Portal")
    with pytest.raises(RuntimeError, match="disco montado"):
        with TestClient(main.create_app(s)):
            pass
    assert not (tmp_path / "disco").exists()
