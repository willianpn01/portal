"""Fase 4: Início, sistema, clima, notícias e rádio. Nenhuma requisição real (ver conftest)."""
from __future__ import annotations

import dataclasses
import shutil
import time
from datetime import date

import pytest
from fastapi.testclient import TestClient

from portal import net, news, radio, system, weather
from portal.main import create_app

from .conftest import FIXTURES

FEEDS = FIXTURES / "feeds"
OPEN_METEO = "https://api.open-meteo.com/"


def feed_bytes(name: str) -> bytes:
    return (FEEDS / name).read_bytes()


# ── rede bloqueada ───────────────────────────────────────────────────────────

def test_rede_real_bloqueada_nos_testes():
    with pytest.raises(AssertionError, match="bloqueada"):
        net.fetch("https://example.com")


def test_net_recusa_esquema_nao_http():
    with pytest.raises(net.FetchError):
        net._fetch("file:///etc/passwd")


# ── Início ───────────────────────────────────────────────────────────────────

def test_layout_padrao_salvar_e_normalizar(client, profile):
    r = client.get("/api/home/layout", headers=profile).json()
    ids = [c["id"] for c in r["cards"]]
    assert ids[0] == "destaque" and "nyx" in ids and all(c["visible"] for c in r["cards"])

    body = {"cards": [{"id": "nyx", "visible": True}, {"id": "radio", "visible": False},
                      {"id": "inexistente", "visible": True}, {"id": "nyx", "visible": False}]}
    saved = client.put("/api/home/layout", json=body, headers=profile).json()["cards"]
    assert [c["id"] for c in saved][:2] == ["nyx", "radio"]
    assert saved[1]["visible"] is False
    assert "inexistente" not in [c["id"] for c in saved]
    assert len(saved) == len(ids)  # os que faltaram voltam no fim

    assert client.get("/api/home/layout", headers=profile).json()["cards"] == saved
    # Perfil é obrigatório e separado.
    assert client.get("/api/home/layout").status_code == 400
    other = {"X-Profile": str(client.post("/api/profiles", json={"name": "aya"}).json()["id"])}
    assert client.get("/api/home/layout", headers=other).json()["cards"][0]["id"] == "destaque"
    assert client.delete("/api/home/layout", headers=profile).json()["cards"][0]["id"] == "destaque"


def test_jogos_recentes_do_perfil(client, profile):
    db = client.app.state.db
    a = db.run("INSERT INTO rom(path, platform, title) VALUES ('a.sfc','snes','A')")
    b = db.run("INSERT INTO rom(path, platform, title) VALUES ('b.sfc','snes','B')")
    db.run("INSERT INTO rom(path, platform, title, missing) VALUES ('c.sfc','snes','C', 1)")
    pid = int(profile["X-Profile"])
    db.run("INSERT INTO rom_profile(profile_id, rom_id, last_played) VALUES (?, ?, '2026-12-01 10:00:00')", pid, a)
    db.run("INSERT INTO rom_profile(profile_id, rom_id, last_played) VALUES (?, ?, '2026-12-05 10:00:00')", pid, b)
    db.run("INSERT INTO rom_profile(profile_id, rom_id, last_played) VALUES (?, 3, '2026-12-07 10:00:00')", pid)
    r = client.get("/api/games/recent", headers=profile).json()
    assert [g["title"] for g in r] == ["B", "A"]  # ausente fica de fora


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sem ffmpeg")
def test_miniatura_de_video(client):
    import subprocess

    vid = client.root / "v.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=5:duration=2",
                    "-pix_fmt", "yuv420p", str(vid)], check=True)
    r = client.get("/api/files/thumb", params={"path": "v.mp4"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert r.content[:4] == b"RIFF"
    # Áudio sem capa: 404 (e não tenta de novo).
    (client.root / "a.mp3").write_bytes(b"\x00" * 100)
    assert client.get("/api/files/thumb", params={"path": "a.mp3"}).status_code == 404
    assert client.get("/api/files/thumb", params={"path": "a.mp3"}).status_code == 404
    assert client.get("/api/files/thumb", params={"path": "../x.mp4"}).status_code == 400
    (client.root / "t.txt").write_text("x")
    assert client.get("/api/files/thumb", params={"path": "t.txt"}).status_code == 400


# ── sistema ──────────────────────────────────────────────────────────────────

def test_system_le_proc_simulado(client, tmp_path):
    proc = tmp_path / "proc"
    shutil.copytree(FIXTURES / "proc", proc)
    client.app.state.settings = dataclasses.replace(client.settings, proc_dir=proc)
    client.app.state.db.run("INSERT INTO trash_item(original_path, trash_name, is_dir, size) VALUES ('x','t1',0,1500)")
    client.app.state.db.run("INSERT INTO trash_item(original_path, trash_name, is_dir, size) VALUES ('y','t2',1,500)")

    system._cpu_last.clear()
    system._cpu_last[str(proc)] = (8000 + 500 - 400, 10000 - 1000)  # leitura "anterior": 1000 jiffies atrás, 400 ociosos
    r = client.get("/api/system").json()
    assert r["cpu"]["percent"] == 60.0 and r["cpu"]["count"] == 2
    assert r["memory"]["total"] == 32000000 * 1024
    assert r["memory"]["percent"] == 25.0
    assert r["uptime"] == pytest.approx(93784.52)
    assert r["load"] == [0.52, 0.61, 0.70]
    assert r["trash"] == {"count": 2, "size": 2000}
    disk = r["disks"][0]
    assert disk["labels"][0] == "Arquivos" and disk["level"] in ("ok", "warn", "crit")
    # Arquivos, ROMs e dados estão no mesmo disco no teste → um só, com os três rótulos.
    assert len(r["disks"]) == 1 or "ROMs" not in disk["labels"]
    assert r["ytdlp"]["version"] is not None


def test_system_sem_proc_nao_quebra(client, tmp_path):
    client.app.state.settings = dataclasses.replace(client.settings, proc_dir=tmp_path / "vazio")
    system._cpu_last.clear()
    r = client.get("/api/system")
    assert r.status_code == 200
    assert r.json()["cpu"]["percent"] is None and r.json()["memory"] is None


def test_niveis_de_disco_e_idade_do_ytdlp():
    assert system.level(89.9) == "ok" and system.level(90) == "warn" and system.level(95) == "crit"
    assert system.ytdlp_age_days("2026.10.01", date(2026, 12, 8)) == 68
    assert system.ytdlp_age_days("2026.12.06.232702", date(2026, 12, 8)) == 2
    assert system.ytdlp_age_days("nightly", date(2026, 12, 8)) is None


# ── clima ────────────────────────────────────────────────────────────────────

def test_clima_normaliza_e_usa_cache(client, fake_net):
    fake_net.add(OPEN_METEO, (FIXTURES / "openmeteo.json").read_bytes())
    r = client.get("/api/weather").json()
    assert r["ok"] and r["name"] == "Três Corações" and not r["stale"]
    cur = r["data"]["current"]
    assert cur["temp"] == 23.4 and cur["desc"] == "Parcialmente nublado" and cur["icon"] == "cloud-sun"
    assert cur["max"] == 25.1 and cur["min"] == 16.8 and cur["sunrise"].endswith("05:17")
    assert r["data"]["hours"][0]["time"] == "2026-12-08T14:00" and len(r["data"]["hours"]) == 24
    assert len(r["data"]["days"]) == 7 and r["data"]["days"][6]["icon"] == "storm"
    assert "latitude=-21.69556" in fake_net.calls[0] and "timezone=America%2FSao_Paulo" in fake_net.calls[0]

    client.get("/api/weather")
    assert len(fake_net.calls) == 1  # dentro dos 30 min: não busca de novo

    cities = client.get("/api/weather/cities").json()
    assert [c["name"] for c in cities] == ["Três Corações", "Cambuquira", "Campanha"]
    assert client.get("/api/weather", params={"city": "campanha"}).json()["name"] == "Campanha"
    assert client.get("/api/weather", params={"city": "lisboa"}).status_code == 404


def test_clima_fora_do_ar_entrega_ultimo_dado_bom(client, fake_net):
    fake_net.add(OPEN_METEO, (FIXTURES / "openmeteo.json").read_bytes())
    assert client.get("/api/weather").json()["ok"]
    db = client.app.state.db
    db.run("UPDATE weather_cache SET fetched_at = fetched_at - 3600")  # cache vencido
    fake_net.routes.clear()
    fake_net.add(OPEN_METEO, net.FetchError("Sem resposta (timed out)"))
    r = client.get("/api/weather").json()
    assert r["ok"] and r["stale"] and r["data"]["current"]["temp"] == 23.4
    assert "timed out" in r["error"]
    n = len(fake_net.calls)
    client.get("/api/weather")
    assert len(fake_net.calls) == n  # depois de falhar, espera 5 min antes de tentar de novo


def test_clima_sem_cache_e_api_fora(client, fake_net):
    fake_net.add(OPEN_METEO, net.FetchError("HTTP 503"))
    r = client.get("/api/weather")
    assert r.status_code == 200
    assert r.json()["ok"] is False and r.json()["data"] is None and "503" in r.json()["error"]


def test_clima_formato_inesperado(client, fake_net):
    fake_net.add(OPEN_METEO, b'{"error": true, "reason": "x"}')
    r = client.get("/api/weather").json()
    assert r["ok"] is False and "Formato inesperado" in r["error"]


# ── notícias ─────────────────────────────────────────────────────────────────

def test_parse_rss_texto_puro_imagem_e_links():
    f = news.parse_feed(feed_bytes("rss_g1.xml"))
    assert f["title"] == "g1 > Todas as notícias"
    titles = [i["title"] for i in f["items"]]
    assert titles == ["Chuva forte atinge o Sul de Minas", "Notícia sem data"]  # sem link e javascript: fora
    it = f["items"][0]
    assert it["summary"] == "A Defesa Civil emitiu alerta & pede atenção."  # sem HTML nem <script>
    assert it["image"] == "https://s2.glbimg.com/foto.jpg"
    assert it["published"] == pytest.approx(time.mktime((2026, 12, 8, 13, 0, 0, 0, 0, 0)) - time.timezone, abs=3600 * 24)


def test_parse_bbc_media_thumbnail_e_atom():
    bbc = news.parse_feed(feed_bytes("rss_bbc.xml"))["items"][0]
    assert bbc["image"] == "https://ichef.bbci.co.uk/thumb.jpg"
    assert bbc["link"] == "https://www.bbc.com/portuguese/articles/abc123"
    atom = news.parse_feed(feed_bytes("atom.xml"))
    assert atom["title"] == "Blog Atom"
    assert atom["items"][0] == {"link": "https://blog.example/um", "title": "Post um", "summary": "Primeiro post",
                                "image": None, "published": pytest.approx(1796637600.0)}


def test_parse_recusa_entity_e_xml_quebrado():
    with pytest.raises(news.FeedError, match="DOCTYPE"):
        news.parse_feed(feed_bytes("entity.xml"))
    with pytest.raises(news.FeedError, match="XML inválido"):
        news.parse_feed(feed_bytes("broken.xml"))
    with pytest.raises(news.FeedError, match="Não é RSS"):
        news.parse_feed(b"<html><body>oi</body></html>")


def test_feeds_iniciais_sao_os_4_do_antigo(client):
    feeds = client.get("/api/news/feeds").json()
    assert [f["label"] for f in feeds] == ["Hacker News", "TechCrunch", "G1", "BBC Brasil"]
    assert all(f["active"] for f in feeds)


def test_atualizar_feeds_com_um_quebrado_e_timeout(client, fake_net):
    fake_net.add("https://news.ycombinator.com/", net.FetchError("Sem resposta (timed out)"))
    fake_net.add("https://techcrunch.com/", feed_bytes("broken.xml"))
    fake_net.add("https://g1.globo.com/", feed_bytes("rss_g1.xml"))
    fake_net.add("https://feeds.bbci.co.uk/", feed_bytes("rss_bbc.xml"))
    r = client.post("/api/news/refresh").json()
    ok = {f["id"]: f["ok"] for f in r["feeds"]}
    assert list(ok.values()) == [False, False, True, True]

    items = client.get("/api/news", params={"limit": 10}).json()["items"]
    assert {i["source"] for i in items} == {"G1", "BBC Brasil"}
    assert items[0]["published"] >= items[-1]["published"]  # mais novas primeiro

    feeds = {f["label"]: f for f in client.get("/api/news/feeds").json()}
    assert "timed out" in feeds["Hacker News"]["last_error"]
    assert "XML inválido" in feeds["TechCrunch"]["last_error"]
    assert feeds["G1"]["last_error"] is None and feeds["G1"]["items"] == 2

    # De novo, sem repetir link; feed fora do ar mantém as notícias antigas.
    fake_net.add("https://g1.globo.com/", net.FetchError("HTTP 500"))
    client.post("/api/news/refresh")
    assert len(client.get("/api/news").json()["items"]) == 3
    g1 = next(f for f in client.get("/api/news/feeds").json() if f["label"] == "G1")
    assert g1["items"] == 2 and g1["last_error"] == "HTTP 500"

    # Filtro por feed e limite.
    assert all(i["source"] == "BBC Brasil" for i in client.get("/api/news", params={"feed": feeds["BBC Brasil"]["id"]}).json()["items"])
    assert len(client.get("/api/news", params={"limit": 1}).json()["items"]) == 1


def test_feed_maior_que_2mb_recusado(client, fake_net):
    fake_net.add("https://g1.globo.com/", b"<rss>" + b" " * (2 * 1024 * 1024))
    r = client.post("/api/news/refresh").json()
    g1 = next(f for f in r["feeds"] if f["id"] == 3)
    assert g1["ok"] is False and "grande" in g1["error"]


def test_gerenciar_feeds(client, fake_net):
    fake_net.add("https://blog.example/feed", feed_bytes("atom.xml"))
    fake_net.add("https://ruim.example/", feed_bytes("entity.xml"))
    r = client.post("/api/news/feeds", json={"url": "https://blog.example/feed"})
    assert r.status_code == 201 and r.json()["label"] == "Blog Atom" and r.json()["items"] == 1
    fid = r.json()["id"]
    assert client.post("/api/news/feeds", json={"url": "https://blog.example/feed"}).status_code == 409
    bad = client.post("/api/news/feeds", json={"url": "https://ruim.example/x"})
    assert bad.status_code == 400 and "DOCTYPE" in bad.json()["detail"]
    assert client.post("/api/news/feeds", json={"url": "ftp://x.example/feed"}).status_code == 400

    assert client.patch(f"/api/news/feeds/{fid}", json={"label": "Meu blog", "active": False}).json()["active"] is False
    assert all(i["feed_id"] != fid for i in client.get("/api/news").json()["items"])  # inativo some da lista

    ids = [f["id"] for f in client.get("/api/news/feeds").json()]
    client.post("/api/news/feeds/order", json={"ids": list(reversed(ids))})
    assert [f["id"] for f in client.get("/api/news/feeds").json()] == list(reversed(ids))

    assert client.delete(f"/api/news/feeds/{fid}").json()["ok"]
    assert client.delete(f"/api/news/feeds/{fid}").status_code == 404


def test_noticias_antigas_saem_do_cache(client, fake_net):
    db = client.app.state.db
    old = time.time() - 40 * 86400
    db.run("INSERT INTO news_item(feed_id, link, title, published, seen_at) VALUES (1, 'https://a/velha', 'velha', ?, ?)", old, old)
    fake_net.add("https://g1.globo.com/", feed_bytes("rss_g1.xml"))
    client.post("/api/news/refresh")
    assert db.one("SELECT 1 FROM news_item WHERE link='https://a/velha'") is None


def test_loop_de_noticias_no_servico(settings, fake_net):
    """Com segundo plano ligado, o serviço atualiza sozinho ao subir (sem travar requisições)."""
    import portal.news as n

    fake_net.add("https://g1.globo.com/", feed_bytes("rss_g1.xml"))
    s = dataclasses.replace(settings, background_jobs=True)
    orig = n.asyncio.sleep

    async def fast_sleep(t):
        await orig(min(t, 0.01))

    n.asyncio.sleep = fast_sleep
    try:
        with TestClient(create_app(s)) as c:
            for _ in range(200):
                if c.get("/api/news").json()["items"]:
                    break
                time.sleep(0.02)
            assert any(i["source"] == "G1" for i in c.get("/api/news").json()["items"])
    finally:
        n.asyncio.sleep = orig


# ── rádio ────────────────────────────────────────────────────────────────────

def test_busca_de_radio_filtra_e_usa_cache(client, fake_net):
    fake_net.add("https://r1.api.radio-browser.info/", (FIXTURES / "radio_search.json").read_bytes())
    fake_net.add("https://r2.api.radio-browser.info/", (FIXTURES / "radio_search.json").read_bytes())
    r = client.get("/api/radio/search", params={"name": "teste"}).json()
    assert [s["uuid"] for s in r] == ["aaaa-1", "cccc-3"]  # quebrada e duplicada fora
    assert r[0]["url"] == "http://stream.example/teste.mp3" and r[0]["icon"] == "https://example.org/i.png"
    assert r[1]["hls"] is True and r[1]["icon"] is None  # favicon javascript: descartado
    url = fake_net.calls[0]
    assert "countrycode=BR" in url and "hidebroken=true" in url and "name=teste" in url
    client.get("/api/radio/search", params={"name": "teste"})
    assert len(fake_net.calls) == 1  # cache de 10 min
    client.get("/api/radio/top")
    assert "order=clickcount" in fake_net.calls[-1]


def test_radio_tenta_proximo_servidor_e_api_fora(client, fake_net):
    fake_net.add("https://r1.api.radio-browser.info/", net.FetchError("HTTP 502"))
    fake_net.add("https://r2.api.radio-browser.info/", (FIXTURES / "radio_search.json").read_bytes())
    radio._servers = (time.time(), ["r1.api.radio-browser.info", "r2.api.radio-browser.info"])
    assert len(client.get("/api/radio/top").json()) == 2
    assert [c.split("/")[2] for c in fake_net.calls] == ["r1.api.radio-browser.info", "r2.api.radio-browser.info"]

    fake_net.add("https://r2.api.radio-browser.info/", net.FetchError("timed out"))
    r = client.get("/api/radio/search", params={"tag": "rock"})
    assert r.status_code == 502 and "favoritas continuam" in r.json()["detail"]


def test_servidores_pelo_dns_com_reserva(monkeypatch):
    radio._servers = (0.0, [])
    monkeypatch.setattr(radio, "resolve_servers", lambda: [])
    assert set(radio.servers()) == set(radio.FALLBACK_SERVERS)


def test_favoritas_por_perfil(client, profile):
    st = {"uuid": "aaaa-1", "name": "Rádio Teste FM", "url": "http://stream.example/teste.mp3", "codec": "MP3",
          "bitrate": 128, "hls": False, "icon": "https://example.org/i.png"}
    assert client.post("/api/radio/favorites", json=st, headers=profile).status_code == 201
    assert client.post("/api/radio/favorites", json={**st, "uuid": "b", "name": "B"}, headers=profile).status_code == 201
    assert client.post("/api/radio/favorites", json={**st, "name": "Renomeada"}, headers=profile).status_code == 201  # sem duplicar
    favs = client.get("/api/radio/favorites", headers=profile).json()
    assert [f["name"] for f in favs] == ["Renomeada", "B"]

    client.post("/api/radio/favorites/order", json={"uuids": ["b", "aaaa-1"]}, headers=profile)
    assert [f["uuid"] for f in client.get("/api/radio/favorites", headers=profile).json()] == ["b", "aaaa-1"]

    other = {"X-Profile": str(client.post("/api/profiles", json={"name": "aya"}).json()["id"])}
    assert client.get("/api/radio/favorites", headers=other).json() == []
    assert client.post("/api/radio/favorites", json={**st, "url": "javascript:x"}, headers=profile).status_code == 400
    assert client.delete("/api/radio/favorites/b", headers=profile).json()["ok"]
    assert client.delete("/api/radio/favorites/b", headers=profile).status_code == 404
    assert client.get("/api/radio/favorites").status_code == 400


def test_hacker_news_sem_resumo_falso():
    it = news.parse_feed(feed_bytes("hn.xml"))["items"][0]
    assert it["title"] == "Vega" and it["summary"] == "" and it["link"] == "https://vega.example/"


def test_inicio_mistura_fontes(client):
    db = client.app.state.db
    now = time.time()
    for i in range(6):
        db.run("INSERT INTO news_item(feed_id, link, title, published, seen_at) VALUES (3, ?, ?, ?, ?)", f"https://g1/{i}", f"g1 {i}", now - i, now)
    db.run("INSERT INTO news_item(feed_id, link, title, published, seen_at) VALUES (4, 'https://bbc/1', 'bbc', ?, ?)", now - 100, now)
    assert {i["source"] for i in client.get("/api/news", params={"limit": 3}).json()["items"]} == {"G1"}
    mixed = client.get("/api/news", params={"limit": 3, "mix": 2}).json()["items"]
    assert [i["title"] for i in mixed] == ["g1 0", "g1 1", "bbc"]
