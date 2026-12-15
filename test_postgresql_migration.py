import os, sqlite3, tempfile
from pathlib import Path
import psycopg
import database

with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "old.sqlite3"
    with sqlite3.connect(p) as c:
        c.execute("CREATE TABLE users (username TEXT PRIMARY KEY, salt TEXT NOT NULL, password_hash TEXT NOT NULL)")
        c.execute("INSERT INTO users VALUES ('test','salt','hash')")
        c.execute("CREATE TABLE lightning_tournaments (id TEXT PRIMARY KEY,payload TEXT NOT NULL)")
        c.execute("INSERT INTO lightning_tournaments VALUES ('one','{}')")
        c.execute("CREATE TABLE roster_portraits (id TEXT PRIMARY KEY,image BLOB NOT NULL)")
        c.execute("INSERT INTO roster_portraits VALUES (?,?)", ('photo', b'abc'))
    with psycopg.connect(os.environ["DATABASE_URL"]) as c:
        c.execute("CREATE TABLE migration_backup (id INTEGER PRIMARY KEY,data BYTEA NOT NULL)")
        c.execute("INSERT INTO migration_backup VALUES (1,%s)", (p.read_bytes(),))
    with database.connect(str(p)) as c:
        assert c.execute("SELECT username FROM users").fetchone()[0] == "test"
        assert bytes(c.execute("SELECT image FROM roster_portraits").fetchone()[0]) == b'abc'
        c.execute("INSERT INTO lightning_tournaments VALUES (?,?)", ('two','{}'))
    with database.connect(str(p)) as c:
        assert c.execute("SELECT id FROM lightning_tournaments ORDER BY rowid DESC").fetchone()[0] == 'two'
        assert c.execute("SELECT count(*) FROM users").fetchone()[0] == 1
print("PostgreSQL migration smoke test passed")

# Production must fail closed, without creating a local SQLite database.
from unittest.mock import patch
with tempfile.TemporaryDirectory() as d:
    local = Path(d) / "must-not-exist.sqlite3"
    with patch.dict(os.environ, {"REQUIRE_POSTGRES": "1", "DATABASE_URL": ""}):
        try:
            database.connect(str(local))
        except RuntimeError as exc:
            assert "DATABASE_URL" in str(exc)
        else:
            raise AssertionError("Production accepted missing DATABASE_URL")
    assert not local.exists()
    with patch.dict(os.environ, {"REQUIRE_POSTGRES": "1", "DATABASE_URL": "invalid-postgres-dsn"}):
        try:
            database.connect(str(local))
        except psycopg.Error:
            pass
        else:
            raise AssertionError("Invalid PostgreSQL DSN accepted")
    assert not local.exists()
print("Production fail-closed regression checks passed")
