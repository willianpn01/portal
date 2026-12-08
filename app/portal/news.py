"""Notícias por RSS/Atom, só com a stdlib (sem feedparser).

Proteções: recusa documentos com DOCTYPE/ENTITY (sem expansão de entidades), limite de
2 MB e timeout de 10 s por feed, título/resumo viram texto puro. A atualização roda em
segundo plano (a cada `refresh_minutes`) e pelo botão; a página só lê o banco.
"""
from __future__ import annotations

import asyncio
import html
import re
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from . import deps, net
from .config import Settings
from .db import Database

router = APIRouter(prefix="/api/news", tags=["notícias"])

MAX_BYTES = 2 * 1024 * 1024
TIMEOUT_S = 10
KEEP_PER_FEED = 50
MAX_AGE_S = 30 * 86400
SUMMARY_CHARS = 400

NS_MEDIA = "{http://search.yahoo.com/mrss/}"
NS_CONTENT = "{http://purl.org/rss/1.0/modules/content/}"
_UNSAFE = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)
_IMG = re.compile(r"""<img\b[^>]*?\bsrc\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_WS = re.compile(r"\s+")
# Resumos que são só o texto de um link (o Hacker News manda "Comments" em todo item).
_NOT_SUMMARY = {"comments", "comentários", "read more", "leia mais"}


class FeedError(Exception):
    pass


# ── texto puro ───────────────────────────────────────────────────────────────

class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in ("br", "p", "div", "li"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def plain(value: str | None, limit: int | None = None) -> str:
    if not value:
        return ""
    p = _Text()
    try:
        p.feed(value)
        p.close()
        text = "".join(p.parts)
    except Exception:  # noqa: BLE001 — HTML muito quebrado: tira as tags no grosso
        text = re.sub(r"<[^>]*>", " ", value)
    text = _WS.sub(" ", html.unescape(text)).strip()
    if limit and len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0] + "…"
    return text


def _http(url: str | None) -> str | None:
    url = (url or "").strip()
    return url if url.startswith(("http://", "https://")) and len(url) < 2000 else None


# ── leitura do feed ──────────────────────────────────────────────────────────

def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child(el, name: str):
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _text(el, name: str) -> str | None:
    c = _child(el, name)
    return (c.text or "").strip() if c is not None and c.text else None


def _date(value: str | None) -> float | None:
    if not value:
        return None
    value = value.strip()
    try:
        d = parsedate_to_datetime(value)  # RSS (RFC 822)
    except (TypeError, ValueError, IndexError):
        try:
            d = datetime.fromisoformat(value.replace("Z", "+00:00"))  # Atom (ISO 8601)
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


def _image(item, *html_fields: str | None) -> str | None:
    for c in item.iter():
        tag = c.tag if isinstance(c.tag, str) else ""
        if tag in (f"{NS_MEDIA}thumbnail",):
            if u := _http(c.get("url")):
                return u
        if tag == f"{NS_MEDIA}content":
            medium, typ = c.get("medium", ""), c.get("type", "")
            if (medium == "image" or typ.startswith("image/") or not (medium or typ)) and (u := _http(c.get("url"))):
                return u
        if _local(tag) == "enclosure" and c.get("type", "").startswith("image/") and (u := _http(c.get("url"))):
            return u
    for h in html_fields:
        if h and (m := _IMG.search(h)) and (u := _http(html.unescape(m.group(1)))):
            return u
    return None


def parse_feed(data: bytes) -> dict:
    """Devolve {'title', 'items': [{link,title,summary,image,published}]}."""
    if _UNSAFE.search(data):
        raise FeedError("Feed recusado: contém DOCTYPE/ENTITY.")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise FeedError(f"XML inválido ({e}).") from e
    kind = _local(root.tag)
    if kind == "rss":
        channel = _child(root, "channel")
        if channel is None:
            raise FeedError("RSS sem <channel>.")
        title, entries = _text(channel, "title"), [c for c in channel if _local(c.tag) == "item"]
    elif kind == "feed":  # Atom
        title, entries = _text(root, "title"), [c for c in root if _local(c.tag) == "entry"]
    elif kind == "RDF":  # RSS 1.0
        ch = _child(root, "channel")
        title, entries = (_text(ch, "title") if ch is not None else None), [c for c in root if _local(c.tag) == "item"]
    else:
        raise FeedError("Não é RSS nem Atom.")

    items = []
    for e in entries:
        if kind == "feed":
            link = None
            for l in e:
                if _local(l.tag) == "link" and l.get("rel", "alternate") == "alternate":
                    link = l.get("href")
                    break
            summary_html = _text(e, "summary") or _text(e, "content")
            published = _date(_text(e, "published") or _text(e, "updated"))
        else:
            link = _text(e, "link") or (_text(e, "guid") if (_child(e, "guid") is not None and _child(e, "guid").get("isPermaLink", "true") != "false") else None)
            summary_html = _text(e, "description")
            published = _date(_text(e, "pubDate") or _text(e, "date") or _text(e, "published") or _text(e, "updated"))
        content_html = None
        c = e.find(f"{NS_CONTENT}encoded")
        if c is not None:
            content_html = c.text
        link = _http(link)
        t = plain(_text(e, "title"), 300)
        if not link or not t:
            continue
        summary = plain(summary_html or content_html, SUMMARY_CHARS)
        if summary.lower().strip(" .…") in _NOT_SUMMARY:
            summary = ""
        items.append({
            "link": link, "title": t,
            "summary": summary,
            "image": _image(e, summary_html, content_html),
            "published": published,
        })
    return {"title": plain(title, 80) or None, "items": items}


def fetch_feed(url: str) -> dict:
    try:
        data = net.fetch(url, timeout=TIMEOUT_S, max_bytes=MAX_BYTES)
    except net.FetchError as e:
        raise FeedError(str(e)) from e
    return parse_feed(data)


# ── banco ────────────────────────────────────────────────────────────────────

def store(db: Database, feed_id: int, items: list[dict]) -> None:
    now = time.time()
    with db.tx() as conn:
        for it in items:
            pub = it["published"] if it["published"] and it["published"] <= now + 3600 else None
            conn.execute(
                """INSERT INTO news_item(feed_id, link, title, summary, image, published, seen_at)
                   VALUES (?,?,?,?,?,?,?) ON CONFLICT(feed_id, link) DO UPDATE SET
                   title=excluded.title, summary=excluded.summary, image=COALESCE(excluded.image, image)""",
                (feed_id, it["link"], it["title"], it["summary"], it["image"], pub or now, now),
            )
        # Cache, não dado do usuário: guarda as 50 mais novas por feed e nada com mais de 30 dias.
        conn.execute(
            """DELETE FROM news_item WHERE feed_id=? AND id NOT IN
               (SELECT id FROM news_item WHERE feed_id=? ORDER BY published DESC LIMIT ?)""",
            (feed_id, feed_id, KEEP_PER_FEED),
        )
        conn.execute("DELETE FROM news_item WHERE published < ?", (now - MAX_AGE_S,))


def refresh_feed(db: Database, feed: dict) -> dict:
    now = time.time()
    try:
        parsed = fetch_feed(feed["url"])
    except FeedError as e:
        db.run("UPDATE news_feed SET last_error=?, last_try=? WHERE id=?", str(e), now, feed["id"])
        return {"id": feed["id"], "ok": False, "error": str(e)}
    store(db, feed["id"], parsed["items"])
    db.run("UPDATE news_feed SET last_error=NULL, last_ok=?, last_try=? WHERE id=?", now, now, feed["id"])
    return {"id": feed["id"], "ok": True, "items": len(parsed["items"])}


_refresh_lock = threading.Lock()


def refresh_all(db: Database) -> dict:
    """Uma atualização por vez (como a varredura de jogos)."""
    if not _refresh_lock.acquire(blocking=False):
        return {"ok": False, "busy": True, "feeds": []}
    try:
        feeds = db.all("SELECT * FROM news_feed WHERE active=1 ORDER BY position, id")
        results = [refresh_feed(db, f) for f in feeds]
        return {"ok": True, "busy": False, "feeds": results}
    finally:
        _refresh_lock.release()


async def background_loop(s: Settings, db: Database) -> None:
    """Atualiza ao subir (se o último sucesso for antigo) e depois a cada `refresh_minutes`."""
    period = s.news_refresh_minutes * 60
    await asyncio.sleep(5)  # deixa o serviço subir primeiro
    while True:
        last = db.one("SELECT MAX(last_try) AS t FROM news_feed WHERE active=1")["t"] or 0
        wait = last + period - time.time()
        if wait > 0:
            await asyncio.sleep(min(wait, period))
            continue
        try:
            r = await anyio.to_thread.run_sync(refresh_all, db)
            bad = [f for f in r["feeds"] if not f["ok"]]
            print(f"[notícias] atualizado: {len(r['feeds']) - len(bad)} ok, {len(bad)} com erro", flush=True)
        except Exception as e:  # noqa: BLE001 — nunca derruba o laço
            print(f"[notícias] falhou: {e!r}", flush=True)
            await asyncio.sleep(60)


# ── API ──────────────────────────────────────────────────────────────────────

def _feed_out(f: dict) -> dict:
    f["active"] = bool(f["active"])
    return f


@router.get("")
def list_news(limit: int = Query(50, ge=1, le=200), feed: int | None = None, offset: int = Query(0, ge=0),
              mix: int | None = Query(None, ge=1, le=10), db: Database = Depends(deps.db)):
    """`mix=N`: no máximo N por fonte (Início: o G1 sozinho publica ~50 por hora e tomaria tudo)."""
    sql = """SELECT i.id, i.feed_id, f.label AS source, i.link, i.title, i.summary, i.image, i.published
             FROM news_item i JOIN news_feed f ON f.id = i.feed_id WHERE f.active=1"""
    args: list = []
    if feed is not None:
        sql += " AND i.feed_id=?"
        args.append(feed)
    sql += " ORDER BY i.published DESC, i.id DESC LIMIT ? OFFSET ?"
    if mix:
        items, per = [], {}
        for it in db.all(sql, *args, 300, 0):
            if per.get(it["feed_id"], 0) < mix:
                per[it["feed_id"]] = per.get(it["feed_id"], 0) + 1
                items.append(it)
                if len(items) == limit:
                    break
    else:
        items = db.all(sql, *args, limit, offset)
    upd = db.one("SELECT MAX(last_ok) AS ok, MAX(last_try) AS tried FROM news_feed WHERE active=1")
    return {"items": items, "updated_at": upd["ok"], "tried_at": upd["tried"], "busy": _refresh_lock.locked()}


@router.get("/feeds")
def list_feeds(db: Database = Depends(deps.db)):
    rows = db.all(
        """SELECT f.*, (SELECT COUNT(*) FROM news_item i WHERE i.feed_id=f.id) AS items
           FROM news_feed f ORDER BY position, id"""
    )
    return [_feed_out(r) for r in rows]


class FeedIn(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    label: str | None = Field(default=None, max_length=60)


@router.post("/feeds", status_code=201)
async def add_feed(body: FeedIn, db: Database = Depends(deps.db)):
    url = _http(body.url)
    if not url:
        raise HTTPException(400, "Informe um link http(s).")
    if db.one("SELECT 1 FROM news_feed WHERE url=?", url):
        raise HTTPException(409, "Esse feed já está na lista.")
    try:
        parsed = await anyio.to_thread.run_sync(fetch_feed, url)  # testa na hora
    except FeedError as e:
        raise HTTPException(400, f"Não deu para ler o feed: {e}")
    if not parsed["items"]:
        raise HTTPException(400, "O feed foi lido, mas não tem notícias.")
    label = (body.label or "").strip() or parsed["title"] or url.split("/")[2]
    pos = db.one("SELECT COALESCE(MAX(position), -1) + 1 AS p FROM news_feed")["p"]
    fid = db.run("INSERT INTO news_feed(url, label, position, last_ok, last_try) VALUES (?,?,?,?,?)",
                 url, label[:60], pos, time.time(), time.time())
    store(db, fid, parsed["items"])
    return _feed_out(db.one("SELECT *, (SELECT COUNT(*) FROM news_item WHERE feed_id=?) AS items FROM news_feed WHERE id=?", fid, fid))


class FeedPatch(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=60)
    active: bool | None = None


@router.patch("/feeds/{fid}")
def patch_feed(fid: int, body: FeedPatch, db: Database = Depends(deps.db)):
    if not db.one("SELECT 1 FROM news_feed WHERE id=?", fid):
        raise HTTPException(404, "Feed não encontrado.")
    if body.label is not None:
        db.run("UPDATE news_feed SET label=? WHERE id=?", body.label.strip(), fid)
    if body.active is not None:
        db.run("UPDATE news_feed SET active=? WHERE id=?", int(body.active), fid)
    return _feed_out(db.one("SELECT * FROM news_feed WHERE id=?", fid))


class OrderIn(BaseModel):
    ids: list[int]


@router.post("/feeds/order")
def order_feeds(body: OrderIn, db: Database = Depends(deps.db)):
    with db.tx() as conn:
        for pos, fid in enumerate(body.ids):
            conn.execute("UPDATE news_feed SET position=? WHERE id=?", (pos, fid))
    return {"ok": True}


@router.delete("/feeds/{fid}")
def delete_feed(fid: int, db: Database = Depends(deps.db)):
    # A interface pede confirmação antes. As notícias guardadas dele (cache) saem junto.
    if not db.run("DELETE FROM news_feed WHERE id=?", fid):
        raise HTTPException(404, "Feed não encontrado.")
    return {"ok": True}


@router.post("/refresh")
async def refresh(db: Database = Depends(deps.db)):
    r = await anyio.to_thread.run_sync(refresh_all, db)
    if r["busy"]:
        raise HTTPException(409, "Já está atualizando.")
    return r
