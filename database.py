"""PostgreSQL compatibility for the application's existing SQL interface."""
import os
import sqlite3
import re
import tempfile
from pathlib import Path

class Row:
    def __init__(self, names, values):
        self.names, self.values = names, values
    def keys(self):
        return self.names
    def __getitem__(self, key):
        return self.values[self.names.index(key)] if isinstance(key, str) else self.values[key]
    def __iter__(self):
        return iter(self.values)
    def __len__(self):
        return len(self.values)

def row_factory(cursor):
    names = [c.name for c in cursor.description] if cursor.description else []
    return lambda values: Row(names, values)

class Connection:
    def __init__(self, raw):
        self.raw = raw
    def execute(self, query, params=()):
        import psycopg
        if query.startswith("PRAGMA table_info(matches)"):
            query = "SELECT ordinal_position,column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='matches'"
        elif query.startswith("PRAGMA"):
            return self.raw.execute("SELECT 1")
        elif query == "BEGIN IMMEDIATE":
            return self.raw.execute("SELECT pg_advisory_xact_lock(726271)")
        query = query.replace("?", "%s").replace(" BLOB ", " BYTEA ")
        query = query.replace("CREATE TABLE IF NOT EXISTS lightning_tournaments (id TEXT PRIMARY KEY, payload TEXT NOT NULL)", "CREATE TABLE IF NOT EXISTS lightning_tournaments (id TEXT PRIMARY KEY, payload TEXT NOT NULL, rowid BIGSERIAL UNIQUE)")
        query = query.replace("INSERT INTO lightning_tournaments VALUES", "INSERT INTO lightning_tournaments(id,payload) VALUES")
        if "INSERT OR IGNORE INTO" in query:
            query = query.replace("INSERT OR IGNORE INTO", "INSERT INTO") + " ON CONFLICT DO NOTHING"
        if "INSERT OR REPLACE INTO captain_links" in query:
            query = query.replace("INSERT OR REPLACE INTO", "INSERT INTO") + " ON CONFLICT(username) DO UPDATE SET club_id=excluded.club_id,club_name=excluded.club_name,approved=excluded.approved"
        if "INSERT OR REPLACE INTO captain_reports" in query:
            query = query.replace("INSERT OR REPLACE INTO", "INSERT INTO") + " ON CONFLICT(tid,cup,r,i,side) DO UPDATE SET ga=excluded.ga,gb=excluded.gb"
        try:
            return self.raw.execute(query, params)
        except psycopg.IntegrityError as exc:
            raise sqlite3.IntegrityError(str(exc)) from exc
    def executemany(self, query, params):
        for row in params:
            self.execute(query, row)
    def commit(self):
        self.raw.commit()
    def rollback(self):
        self.raw.rollback()
    def close(self):
        self.raw.close()
    def __enter__(self):
        return self
    def __exit__(self, typ, val, tb):
        try:
            if typ is None:
                self.commit()
            else:
                self.rollback()
        finally:
            self.close()

def connect(path):
    url = os.getenv("DATABASE_URL")
    if not url:
        if os.getenv("REQUIRE_POSTGRES") == "1":
            raise RuntimeError("DATABASE_URL is required")
        return sqlite3.connect(path, timeout=30)
    import psycopg
    raw = psycopg.connect(url, connect_timeout=10, row_factory=row_factory)
    raw.execute("SELECT pg_advisory_xact_lock(726271)")
    return Connection(raw)
