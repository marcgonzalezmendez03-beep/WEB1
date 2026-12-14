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
            # A nested transaction creates a savepoint so a handled constraint
            # violation does not poison the caller's outer transaction.
            with self.raw.transaction():
                cursor = self.raw.execute(query, params)
            return cursor
        except psycopg.IntegrityError as exc:
            raise sqlite3.IntegrityError(str(exc)) from exc
    def executemany(self, query, params):
        for row in params:
            self.execute(query, row)
    def commit(self):
        self.raw.commit()
        self.raw.execute("SELECT pg_advisory_xact_lock(726271)")
    def rollback(self):
        self.raw.rollback()
    def close(self):
        self.raw.close()
    def __enter__(self):
        return self
    def __exit__(self, typ, val, tb):
        try:
            if typ is None:
                self.raw.commit()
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
    try:
        restore_backup(raw)
    except Exception:
        raw.close()
        raise
    return Connection(raw)

def restore_backup(raw):
    """Import the preserved SQLite snapshot once, in a single transaction."""
    from psycopg import sql
    raw.execute("CREATE TABLE IF NOT EXISTS migration_state (id INTEGER PRIMARY KEY)")
    if raw.execute("SELECT id FROM migration_state WHERE id=1").fetchone():
        return
    if not raw.execute("SELECT to_regclass('migration_backup')").fetchone()[0]:
        raise RuntimeError("Persistent migration backup missing")
    row = raw.execute("SELECT data FROM migration_backup WHERE id=1").fetchone()
    if not row:
        raise RuntimeError("Persistent migration backup empty")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "backup.sqlite3"
        path.write_bytes(bytes(row[0]))
        source = sqlite3.connect(str(path))
        try:
            if source.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("SQLite backup integrity check failed")
            tables = source.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
            for name, ddl in tables:
                if raw.execute("SELECT to_regclass(%s)", (name,)).fetchone()[0]:
                    raise RuntimeError("Target table already exists: " + name)
                ddl = re.sub(r"\bBLOB\b", "BYTEA", ddl, flags=re.I)
                raw.execute(ddl)
                ident = sql.Identifier(name)
                columns = [r[1] for r in source.execute('PRAGMA table_info("' + name.replace('"','""') + '")')]
                if name == "lightning_tournaments":
                    raw.execute("ALTER TABLE lightning_tournaments ADD COLUMN rowid BIGSERIAL UNIQUE")
                query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(ident, sql.SQL(",").join(map(sql.Identifier,columns)), sql.SQL(",").join(sql.Placeholder() for _ in columns))
                rows = source.execute('SELECT * FROM "' + name.replace('"','""') + '" ORDER BY rowid').fetchall()
                with raw.cursor() as cur:
                    cur.executemany(query, rows)
                if raw.execute(sql.SQL("SELECT count(*) FROM {}").format(ident)).fetchone()[0] != len(rows):
                    raise RuntimeError("Row count mismatch: " + name)
            for name, ddl in source.execute("SELECT name,sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"):
                raw.execute(ddl)
            raw.execute("INSERT INTO migration_state VALUES(1)")
        finally:
            source.close()
