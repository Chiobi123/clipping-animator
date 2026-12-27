from __future__ import annotations
import os, sqlite3, threading, time
from pathlib import Path
from typing import Any, Optional
from .config import settings

_lock = threading.Lock()
DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
USE_PG = DATABASE_URL.startswith("postgres")


def _connect_sqlite() -> sqlite3.Connection:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(settings.db_path), check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _connect_pg():
    import psycopg2
    import psycopg2.extras
    # Require SSL unless explicitly specified.
    dsn = DATABASE_URL
    if "sslmode=" not in dsn.lower():
        sep = "&" if "?" in dsn else "?"
        dsn = dsn + sep + "sslmode=require"
    conn = psycopg2.connect(dsn)
    conn.autocommit = True
    return conn


CONN = _connect_pg() if USE_PG else _connect_sqlite()


def _pg_conn():
    global CONN
    # reconnect if closed/broken
    try:
        closed = getattr(CONN, "closed", 0)
    except Exception:
        closed = 1
    if closed:
        CONN = _connect_pg()
    return CONN


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'user',
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  token_hash TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  revoked INTEGER NOT NULL DEFAULT 0,
  FOREIGN KEY(user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS videos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  filename TEXT NOT NULL,
  source_path TEXT NOT NULL,
  source_type TEXT NOT NULL,
  duration_s REAL,
  width INTEGER,
  height INTEGER,
  fps REAL,
  codec TEXT,
  size_bytes INTEGER,
  status TEXT NOT NULL DEFAULT 'new',
  error TEXT,
  created_at TEXT NOT NULL,
  meta_json TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id INTEGER NOT NULL,
  kind TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'queued',
  progress REAL NOT NULL DEFAULT 0,
  stage TEXT,
  message TEXT,
  cancel_requested INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT,
  result_json TEXT,
  FOREIGN KEY(video_id) REFERENCES videos(id)
);
CREATE TABLE IF NOT EXISTS transcripts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id INTEGER NOT NULL,
  job_id INTEGER,
  model TEXT,
  is_mock INTEGER NOT NULL DEFAULT 0,
  language TEXT,
  text TEXT,
  srt_path TEXT,
  json_path TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY(video_id) REFERENCES videos(id)
);
CREATE TABLE IF NOT EXISTS scenes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id INTEGER NOT NULL,
  job_id INTEGER,
  start_s REAL NOT NULL,
  end_s REAL NOT NULL,
  score REAL,
  created_at TEXT NOT NULL,
  FOREIGN KEY(video_id) REFERENCES videos(id)
);
CREATE TABLE IF NOT EXISTS clips (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id INTEGER NOT NULL,
  job_id INTEGER,
  idx INTEGER NOT NULL,
  start_s REAL NOT NULL,
  end_s REAL NOT NULL,
  duration_s REAL NOT NULL,
  score REAL,
  reason TEXT,
  status TEXT NOT NULL DEFAULT 'generated',
  preview_path TEXT,
  srt_path TEXT,
  handoff_dir TEXT,
  meta_json TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY(video_id) REFERENCES videos(id)
);
CREATE TABLE IF NOT EXISTS exports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  clip_id INTEGER NOT NULL,
  path TEXT NOT NULL,
  size_bytes INTEGER,
  sha256 TEXT,
  mtime_ns INTEGER,
  imported_at TEXT NOT NULL,
  is_final INTEGER NOT NULL DEFAULT 1,
  FOREIGN KEY(clip_id) REFERENCES clips(id)
);
CREATE TABLE IF NOT EXISTS approvals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  clip_id INTEGER NOT NULL,
  export_id INTEGER,
  decision TEXT NOT NULL,
  note TEXT,
  approved_render_hash TEXT,
  approved_render_mtime_ns INTEGER,
  created_at TEXT NOT NULL,
  FOREIGN KEY(clip_id) REFERENCES clips(id)
);
CREATE TABLE IF NOT EXISTS logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER,
  level TEXT NOT NULL,
  message TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clip_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  clip_id INTEGER NOT NULL,
  version_no INTEGER NOT NULL,
  start_s REAL,
  end_s REAL,
  duration_s REAL,
  preview_path TEXT,
  srt_path TEXT,
  handoff_dir TEXT,
  meta_json TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY(clip_id) REFERENCES clips(id)
);
CREATE TABLE IF NOT EXISTS social_accounts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER,
  provider TEXT NOT NULL,
  label TEXT,
  status TEXT NOT NULL DEFAULT 'not_connected',
  config_json TEXT,
  created_at TEXT NOT NULL,
  FOREIGN KEY(user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS audit_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  actor_user_id INTEGER,
  action TEXT NOT NULL,
  target_type TEXT,
  target_id TEXT,
  detail_json TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT
);
"""


def _ensure_columns():
    wanted = {
        "clips": [
            ("score_breakdown_json", "TEXT"),
            ("explanation", "TEXT"),
            ("confidence", "REAL"),
            ("weaknesses_json", "TEXT"),
            ("hook_type", "TEXT"),
            ("transcript_excerpt", "TEXT"),
            ("owner_user_id", "INTEGER"),
            ("version_no", "INTEGER DEFAULT 1"),
        ],
        "jobs": [("preference", "TEXT"), ("owner_user_id", "INTEGER")],
        "videos": [("owner_user_id", "INTEGER")],
        "exports": [("owner_user_id", "INTEGER")],
        "approvals": [("owner_user_id", "INTEGER")],
    }
    for table, cols in wanted.items():
        existing = {r[1] for r in CONN.execute(f"PRAGMA table_info({table})").fetchall()}
        for name, typ in cols:
            if name not in existing:
                CONN.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")


def init_db():
    if USE_PG:
        # Schema is managed via Supabase migrations.
        return
    with _lock:
        CONN.executescript(SCHEMA)
        _ensure_columns()
        CONN.commit()


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sql(sql: str) -> str:
    # convert sqlite qmark placeholders to psycopg2 %s
    if not USE_PG:
        return sql
    out = []
    in_str = False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            in_str = not in_str
            out.append(ch)
        elif ch == "?" and not in_str:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def log(job_id: Optional[int], level: str, message: str):
    ex("INSERT INTO logs(job_id,level,message,created_at) VALUES (?,?,?,?)",
       (job_id, level, str(message)[:4000], now()))


def q(sql: str, args: tuple = ()) -> list[dict[str, Any]]:
    with _lock:
        if USE_PG:
            import psycopg2.extras
            conn = _pg_conn()
            try:
                cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
                cur.execute(_sql(sql), args)
                rows = cur.fetchall()
                return [dict(r) for r in rows]
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass
                raise
        cur = CONN.execute(sql, args)
        return [dict(r) for r in cur.fetchall()]


def q1(sql: str, args: tuple = ()) -> Optional[dict[str, Any]]:
    rows = q(sql, args)
    return rows[0] if rows else None


def ex(sql: str, args: tuple = ()) -> int:
    with _lock:
        if USE_PG:
            import psycopg2.extras
            conn = _pg_conn()
            try:
                cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
                s = _sql(sql)
                low = s.lstrip().lower()
                is_insert = low.startswith("insert")
                has_returning = "returning" in low
                # settings table has no id column
                is_settings = low.startswith("insert into settings") or low.startswith("insert into public.settings")
                if is_insert and not has_returning and not is_settings:
                    s = s + " RETURNING id"
                cur.execute(s, args)
                if cur.description:
                    row = cur.fetchone()
                    if row and "id" in row:
                        v = row["id"]
                        return int(v) if v is not None else 0
                return 0
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass
                raise
        cur = CONN.execute(sql, args)
        CONN.commit()
        return cur.lastrowid


def exmany(sql: str, args: tuple = ()) -> None:
    with _lock:
        if USE_PG:
            conn = _pg_conn()
            try:
                cur = conn.cursor()
                cur.execute(_sql(sql), args)
                return
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass
                raise
        CONN.execute(sql, args)
        CONN.commit()


def get_setting(key: str, default: str = "") -> str:
    row = q1("SELECT value FROM settings WHERE key=?", (key,))
    return row["value"] if row else default


def set_setting(key: str, value: str):
    ex("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
