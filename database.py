"""PostgreSQL compatibility for the application's existing SQL interface."""
import os
import sqlite3
import re
import tempfile
import hashlib
import hmac
from collections import Counter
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
        elif query == "SELECT 1 FROM sqlite_master WHERE type='table' AND name='captain_reports'":
            query = "SELECT 1 FROM information_schema.tables WHERE table_schema=current_schema() AND table_name='captain_reports'"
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

def database_url():
    return os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URI") or os.getenv("NF_INTOCABLES_DB_POSTGRES_URI")

def connect(path):
    url = database_url()
    if not url:
        if os.getenv("REQUIRE_POSTGRES") == "1":
            raise RuntimeError("DATABASE_URL is required")
        return sqlite3.connect(path, timeout=30)
    import psycopg
    from psycopg import sql
    schema = os.getenv("INTOCABLES_PG_SCHEMA", "intocables_app")
    if not re.fullmatch(r"intocables_[a-z0-9_]{1,48}", schema):
        raise RuntimeError("Invalid application database schema")
    raw = psycopg.connect(url, connect_timeout=10, row_factory=row_factory)
    try:
        raw.execute("SELECT pg_advisory_xact_lock(726271)")
        # On Northflank the pre-provisioned schema is owned by the application
        # role, which intentionally has no CREATE privilege on the database.
        if not raw.execute("SELECT 1 FROM pg_namespace WHERE nspname=%s", (schema,)).fetchone():
            raw.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        raw.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
        restore_backup(raw)
    except Exception:
        raw.close()
        raise
    return Connection(raw)

def restore_backup(raw):
    """Import the preserved SQLite snapshot once, in a single transaction."""
    from psycopg import sql
    raw.execute("CREATE TABLE IF NOT EXISTS migration_state (id INTEGER PRIMARY KEY, snapshot_id TEXT NOT NULL, sha256 TEXT NOT NULL)")
    if raw.execute("SELECT id FROM migration_state WHERE id=1").fetchone():
        return
    snapshot = os.getenv("SQLITE_MIGRATION_SNAPSHOT_ID")
    if not snapshot:
        # A migration operator may select the verified snapshot in the private
        # database itself; no secret/environment restart is necessary.
        if not raw.execute("SELECT to_regclass('public.intocables_migration_plan')").fetchone()[0]:
            raise RuntimeError("No verified SQLite migration snapshot selected")
        plan=raw.execute("SELECT snapshot_id FROM public.intocables_migration_plan WHERE id=1").fetchone()
        if not plan:
            raise RuntimeError("No verified SQLite migration snapshot selected")
        snapshot=plan[0]
    row = raw.execute("SELECT sha256,payload FROM public.intocables_sqlite_snapshots WHERE snapshot_id=%s", (snapshot,)).fetchone()
    if not row:
        raise RuntimeError("Persistent migration backup missing")
    payload=bytes(row[1])
    if not hmac.compare_digest(hashlib.sha256(payload).hexdigest(),row[0]):
        raise RuntimeError("Persistent migration backup checksum mismatch")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "backup.sqlite3"
        path.write_bytes(payload)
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
                restored = raw.execute(sql.SQL("SELECT {} FROM {}").format(sql.SQL(",").join(map(sql.Identifier,columns)), ident)).fetchall()
                if Counter(tuple(r) for r in restored) != Counter(rows):
                    raise RuntimeError("Row content mismatch: " + name)
            for name, ddl in source.execute("SELECT name,sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"):
                raw.execute(ddl)
            raw.execute("INSERT INTO migration_state VALUES(1,%s,%s)", (snapshot,hashlib.sha256(payload).hexdigest()))
        finally:
            source.close()

