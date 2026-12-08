import time


def wait(client, jid, statuses=("done", "error", "cancelled"), timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        job = next(j for j in client.get("/api/downloads").json() if j["id"] == jid)
        if job["status"] in statuses:
            return job
        time.sleep(0.05)
    raise AssertionError(f"timeout: {job}")


def test_extracts_several_links(client):
    r = client.post("/api/downloads", json={"urls": "veja http://fake.test/ok/a.mp4 e\nhttp://fake.test/ok/b.mp4."})
    assert r.status_code == 201 and len(r.json()["ids"]) == 2
    for jid in r.json()["ids"]:
        assert wait(client, jid)["status"] == "done"
    assert (client.root / "Downloads/a.mp4").exists() and (client.root / "Downloads/b.mp4").exists()


def test_done_keeps_path_title_and_cleans_tmp(client):
    jid = client.post("/api/downloads", json={"urls": "http://fake.test/ok/v.mp4", "subfolder": "Videos/X"}).json()["ids"][0]
    job = wait(client, jid)
    assert job["status"] == "done", job
    assert job["files"] == ["Videos/X/v.mp4"]
    assert job["title"] == "Título de teste" and job["progress"] == 100
    assert not (client.settings.tmp_dir / f"dl-{jid}").exists()


def test_real_error_is_kept(client):
    jid = client.post("/api/downloads", json={"urls": "http://fake.test/fail"}).json()["ids"][0]
    job = wait(client, jid)
    assert job["status"] == "error"
    assert "This video is private" in job["error"] and "WARNING" not in job["error"]
    client.post(f"/api/downloads/{jid}/retry").raise_for_status()


def test_cancel_is_immediate(client):
    jid = client.post("/api/downloads", json={"urls": "http://fake.test/slow"}).json()["ids"][0]
    wait(client, jid, ("running",))
    time.sleep(0.3)
    t0 = time.time()
    client.post(f"/api/downloads/{jid}/cancel").raise_for_status()
    job = wait(client, jid, ("cancelled",))
    assert time.time() - t0 < 2
    time.sleep(0.3)
    assert not (client.settings.tmp_dir / f"dl-{jid}").exists()
    assert wait(client, jid)["status"] == "cancelled"


def test_subfolder_validation(client):
    assert client.post("/api/downloads", json={"urls": "http://x.test/a", "subfolder": "../fora"}).status_code == 400
    assert client.post("/api/downloads", json={"urls": "sem link"}).status_code == 400
    assert client.post("/api/downloads", json={"urls": "http://x.test/a", "max_height": 721}).status_code == 400


def test_share_endpoint(client):
    r = client.get("/api/share", params={"text": "Olha isso https://youtu.be/abc?si=1"}, headers={"Accept": "text/html"})
    assert r.status_code == 201 and "Na fila" in r.text
    r = client.post("/api/share", content="http://fake.test/ok/s.mp4", headers={"Content-Type": "text/plain"})
    assert r.status_code == 201 and r.json()["ok"]
    r = client.post("/api/share", data={"text": "nada aqui"})
    assert r.status_code == 400


def test_format_respects_height_in_fallback():
    from portal.downloads import format_args
    f = format_args("video", 720)[1]
    assert all("height<=?720" in alt for alt in f.split("/"))


def test_ytdlp_status_and_update(client):
    r = client.get("/api/downloads/ytdlp").json()
    assert r["version"] == "2099.01.01" and r["js_runtimes"] == "deno-9.9" and r["ejs"] == "0.9.0"
    r = client.post("/api/downloads/ytdlp/update").json()
    assert r["ok"] and "atualizado" in r["output"]
