"""SQLite com sqlite3 da biblioteca padrão. Migrações por PRAGMA user_version."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

MIGRATIONS: list[str] = [
    # 1 — perfis, posição de mídia, lixeira, downloads
    """
    CREATE TABLE profile (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        color TEXT NOT NULL DEFAULT '#4a7a4a',
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE media_position (
        profile_id INTEGER NOT NULL REFERENCES profile(id) ON DELETE CASCADE,
        path TEXT NOT NULL,
        position REAL NOT NULL,
        duration REAL,
        updated_at TEXT NOT NULL DEFAULT (datetime('now')),
        PRIMARY KEY (profile_id, path)
    );
    CREATE TABLE trash_item (
        id INTEGER PRIMARY KEY,
        original_path TEXT NOT NULL,
        trash_name TEXT NOT NULL UNIQUE,
        is_dir INTEGER NOT NULL,
        size INTEGER NOT NULL DEFAULT 0,
        deleted_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE download_job (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        profile_id INTEGER REFERENCES profile(id) ON DELETE SET NULL,
        url TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('video', 'audio')),
        max_height INTEGER,
        subtitles INTEGER NOT NULL DEFAULT 0,
        playlist INTEGER NOT NULL DEFAULT 0,
        subfolder TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'queued'
            CHECK (status IN ('queued', 'running', 'done', 'error', 'cancelled')),
        title TEXT,
        progress REAL NOT NULL DEFAULT 0,
        speed TEXT,
        eta TEXT,
        files TEXT NOT NULL DEFAULT '[]',
        error TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX download_job_status ON download_job(status);
    """,
    # 2 — jogos: biblioteca, dados por perfil, save states e SRAM
    """
    CREATE TABLE rom (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path TEXT NOT NULL UNIQUE,            -- relativo a roms_dir
        platform TEXT NOT NULL,
        title TEXT NOT NULL,
        size INTEGER NOT NULL DEFAULT 0,
        cover TEXT,                           -- nome do arquivo em covers/<platform>/
        missing INTEGER NOT NULL DEFAULT 0,   -- não apagamos ROM sumida (mantém saves)
        added_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX rom_platform ON rom(platform);
    CREATE TABLE rom_profile (
        profile_id INTEGER NOT NULL REFERENCES profile(id) ON DELETE CASCADE,
        rom_id INTEGER NOT NULL REFERENCES rom(id) ON DELETE CASCADE,
        favorite INTEGER NOT NULL DEFAULT 0,
        play_count INTEGER NOT NULL DEFAULT 0,
        last_played TEXT,
        PRIMARY KEY (profile_id, rom_id)
    );
    CREATE TABLE save_state (
        profile_id INTEGER NOT NULL REFERENCES profile(id) ON DELETE CASCADE,
        rom_id INTEGER NOT NULL REFERENCES rom(id) ON DELETE CASCADE,
        slot INTEGER NOT NULL CHECK (slot BETWEEN 1 AND 9),
        size INTEGER NOT NULL,
        has_screenshot INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL DEFAULT (datetime('now')),
        PRIMARY KEY (profile_id, rom_id, slot)
    );
    CREATE TABLE sram (
        profile_id INTEGER NOT NULL REFERENCES profile(id) ON DELETE CASCADE,
        rom_id INTEGER NOT NULL REFERENCES rom(id) ON DELETE CASCADE,
        size INTEGER NOT NULL,
        sha256 TEXT NOT NULL,
        updated_at TEXT NOT NULL DEFAULT (datetime('now')),
        PRIMARY KEY (profile_id, rom_id)
    );
    """,
    # 3 — fase 4: Início por perfil, clima, notícias, rádio
    """
    CREATE TABLE profile_pref (
        profile_id INTEGER NOT NULL REFERENCES profile(id) ON DELETE CASCADE,
        key TEXT NOT NULL,
        value TEXT NOT NULL,              -- JSON
        updated_at TEXT NOT NULL DEFAULT (datetime('now')),
        PRIMARY KEY (profile_id, key)
    );
    CREATE TABLE weather_cache (
        city TEXT PRIMARY KEY,
        data TEXT NOT NULL,               -- JSON já normalizado
        fetched_at REAL NOT NULL,         -- epoch da última busca boa
        last_error TEXT,
        last_try REAL
    );
    CREATE TABLE news_feed (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT NOT NULL UNIQUE,
        label TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 1,
        position INTEGER NOT NULL DEFAULT 0,
        last_error TEXT,
        last_ok REAL,
        last_try REAL
    );
    CREATE TABLE news_item (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        feed_id INTEGER NOT NULL REFERENCES news_feed(id) ON DELETE CASCADE,
        link TEXT NOT NULL,
        title TEXT NOT NULL,
        summary TEXT NOT NULL DEFAULT '',
        image TEXT,
        published REAL NOT NULL,          -- epoch (data do feed ou da 1ª vez visto)
        seen_at REAL NOT NULL,
        UNIQUE (feed_id, link)
    );
    CREATE INDEX news_item_published ON news_item(published DESC);
    CREATE TABLE radio_favorite (
        profile_id INTEGER NOT NULL REFERENCES profile(id) ON DELETE CASCADE,
        uuid TEXT NOT NULL,
        name TEXT NOT NULL,
        url TEXT NOT NULL,
        icon TEXT,
        codec TEXT,
        bitrate INTEGER,
        hls INTEGER NOT NULL DEFAULT 0,
        country TEXT,
        tags TEXT,
        position INTEGER NOT NULL DEFAULT 0,
        added_at TEXT NOT NULL DEFAULT (datetime('now')),
        PRIMARY KEY (profile_id, uuid)
    );
    INSERT INTO news_feed(url, label, position) VALUES
        ('https://news.ycombinator.com/rss', 'Hacker News', 0),
        ('https://techcrunch.com/feed/', 'TechCrunch', 1),
        ('https://g1.globo.com/rss/g1/', 'G1', 2),
        ('https://feeds.bbci.co.uk/portuguese/rss.xml', 'BBC Brasil', 3);
    """,
]


class Database:
    def __init__(self, path: Path):
        self.path = path
        self._local = threading.local()
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            self._migrate(conn)

    def _new_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    @contextmanager
    def connect(self):
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._local.conn = self._new_conn()
        yield conn

    @contextmanager
    def tx(self):
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    def _migrate(self, conn: sqlite3.Connection) -> None:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        for i, sql in enumerate(MIGRATIONS[version:], start=version + 1):
            conn.executescript(f"BEGIN; {sql}; PRAGMA user_version={i}; COMMIT;")

    def all(self, sql: str, *args) -> list[dict]:
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]

    def one(self, sql: str, *args) -> dict | None:
        with self.connect() as conn:
            row = conn.execute(sql, args).fetchone()
            return dict(row) if row else None

    def run(self, sql: str, *args) -> int:
        """Executa e devolve lastrowid (INSERT) ou rowcount."""
        with self.connect() as conn:
            cur = conn.execute(sql, args)
            return cur.lastrowid if sql.lstrip().upper().startswith("INSERT") else cur.rowcount
