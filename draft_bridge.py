"""Independent Northflank Draft API. No upstream Draft website or remote proxy.

The local engine retains the existing game's SQLite transaction semantics. Each
completed request commits its database snapshot into the club's PostgreSQL
schema before returning. A separate advisory lock serializes service replicas
and rolling deploys, without locking the club's match database.
"""
import asyncio
import json
import logging
import os
import re
import secrets
import select
import subprocess
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from database import database_url
from admin_panel import authorized, session_user, guard, page, conn

router = APIRouter()
log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent
GET_PATHS = {"state", "session", "admin/accounts", "twitch/status", "twitch/callback"}
CLUB_GET = {"session": "session", "intos": "intos", "admin/intos": "admin/intos"}
CLUB_POST = {"intos": "intos", "admin/intos": "admin/intos", "profile": "account/profile", "twitch-link": "account/twitch-link", "ea-link": "account/link"}
POST_PATHS = {"action", "admin/link", "twitch/setup", "twitch/eventsub"}
PUBLIC_ORIGIN = "https://p01--los-intocables-fc--rms4yk6fyczc.code.run"
MAX_DB_BYTES = 64 * 1024 * 1024


def twitch_credentials():
    """Use a complete dedicated pair, or reuse the club's existing Twitch app."""
    draft_id = os.getenv("DRAFT_TWITCH_CLIENT_ID", "").strip()
    draft_secret = os.getenv("DRAFT_TWITCH_CLIENT_SECRET", "").strip()
    if draft_id or draft_secret:
        return (draft_id, draft_secret) if draft_id and draft_secret else ("", "")
    return (os.getenv("TWITCH_CLIENT_ID", "").strip(), os.getenv("TWITCH_CLIENT_SECRET", "").strip())


def fail(message, status=503):
    return JSONResponse({"error": message}, status_code=status, headers={"Cache-Control": "no-store"})


class LocalDraft:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.temp = None
        self.path = None
        self.local_path = None

    def _stop(self):
        if self.process:
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait(timeout=5)
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None

    def close(self):
        with self.lock:
            self._stop()
            if self.temp:
                self.temp.cleanup()
                self.temp = None
            self.path = None

    def _launch(self):
        if self.process is not None and self.process.poll() is None:
            return
        self._stop()
        env = {"PATH": os.getenv("PATH", "/usr/local/bin:/usr/bin:/bin"),
               "DRAFT_INTERNAL_KEY": secrets.token_hex(32),
               "DRAFT_PUBLIC_ORIGIN": os.getenv("DRAFT_PUBLIC_ORIGIN", PUBLIC_ORIGIN)}
        client_id, client_secret = twitch_credentials()
        if client_id and client_secret:
            env.update(DRAFT_TWITCH_CLIENT_ID=client_id, DRAFT_TWITCH_CLIENT_SECRET=client_secret)
        if os.getenv("DRAFT_TWITCH_EVENT_SECRET"):
            env["DRAFT_TWITCH_EVENT_SECRET"] = os.environ["DRAFT_TWITCH_EVENT_SECRET"]
        self.process = subprocess.Popen(["node", "--max-old-space-size=96", str(ROOT / "draft_server" / "service.mjs"), str(self.path)],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, bufsize=0)

    def _engine(self, msg):
        self._launch()
        try:
            self.process.stdin.write((json.dumps(msg, ensure_ascii=False) + "\n").encode())
            if not select.select([self.process.stdout], [], [], 55)[0]:
                raise TimeoutError("Draft engine timeout")
            result = json.loads(self.process.stdout.readline(10_000_000))
            if result.get("failed") or not isinstance(result.get("status"), int):
                raise RuntimeError("Invalid Draft engine response")
            return result
        except Exception:
            self._stop()
            raise

    def _snapshot(self, raw, msg):
        # Never use an in-memory/temporary fallback in production. Reset the
        # runtime DB from the newest committed PG snapshot for every operation.
        if len(raw) > MAX_DB_BYTES:
            raise RuntimeError("Draft storage capacity exceeded")
        if not self.path.exists() or self.path.read_bytes() != raw:
            self.path.write_bytes(raw)
        journal = Path(str(self.path) + "-journal")
        if journal.exists():
            journal.unlink()
        result = self._engine(msg)
        updated = self.path.read_bytes()
        if len(updated) > MAX_DB_BYTES:
            raise RuntimeError("Draft storage capacity exceeded")
        return result, updated

    def call(self, msg):
        with self.lock:
            url = database_url()
            if not url and os.getenv("REQUIRE_POSTGRES") == "1":
                raise RuntimeError("Persistent PostgreSQL required for Draft")
            if not self.temp:
                self.temp = tempfile.TemporaryDirectory(prefix="intocables-draft-")
                self.path = Path(self.temp.name) / "draft.sqlite"
            if not url:
                # Local development/test persistence only.
                self.local_path = Path(os.getenv("DRAFT_LOCAL_DB_PATH", "/tmp/intocables-draft-native.sqlite3"))
                self.local_path.parent.mkdir(parents=True, exist_ok=True)
                raw = self.local_path.read_bytes() if self.local_path.exists() else b""
                try:
                    result, updated = self._snapshot(raw, msg)
                    tmp = self.local_path.with_suffix(".tmp")
                    tmp.write_bytes(updated)
                    tmp.chmod(0o600)
                    tmp.replace(self.local_path)
                    return result
                except Exception:
                    self._stop()
                    raise
            import psycopg
            from psycopg import sql
            schema = os.getenv("INTOCABLES_PG_SCHEMA", "intocables_app")
            if not re.fullmatch(r"intocables_[a-z0-9_]{1,48}", schema):
                raise RuntimeError("Invalid database schema")
            try:
                with psycopg.connect(url, connect_timeout=8) as pg:
                    pg.execute("SET LOCAL lock_timeout='12s'")
                    pg.execute("SELECT pg_advisory_xact_lock(726273)")
                    pg.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(schema)))
                    pg.execute("CREATE TABLE IF NOT EXISTS draft_native_store (id INTEGER PRIMARY KEY CHECK(id=1), snapshot BYTEA NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())")
                    row = pg.execute("SELECT snapshot FROM draft_native_store WHERE id=1").fetchone()
                    raw = bytes(row[0]) if row else b""
                    result, updated = self._snapshot(raw, msg)
                    if not row or updated != raw:
                        pg.execute("INSERT INTO draft_native_store(id,snapshot) VALUES (1,%s) ON CONFLICT(id) DO UPDATE SET snapshot=EXCLUDED.snapshot,updated_at=NOW()", (updated,))
                # Return only after PostgreSQL commits successfully.
                return result
            except Exception:
                self._stop()
                raise


engine = LocalDraft()


@router.get("/draft/app")
@router.get("/draft/demo")
@router.get("/draft/obs")
@router.get("/draft/demo/obs")
def draft_frontend():
    target = ROOT / "dist" / "draft.html"
    if not target.is_file():
        return fail("El cliente del Draft no se ha compilado.")
    return FileResponse(target, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "frame-ancestors 'self'; base-uri 'self'; object-src 'none'", "Referrer-Policy": "same-origin"})


def same_origin(request):
    return request.headers.get("origin") == "https://" + request.headers.get("host", "")


@router.get("/admin/draft")
def admin_draft(request: Request):
    guard(request)
    return page('<div id="club-admin-draft"></div><script type="module" src="/assets/draft-admin.js"></script>', section="draft")


@router.get("/admin/intos")
def admin_intos(request: Request):
    guard(request)
    return page('<div id="club-admin-intos"></div><script type="module" src="/assets/draft-admin.js"></script>', section="intos")


@router.api_route("/api/club-economy/{path:path}", methods=["GET", "POST"])
@router.api_route("/draft/api/{path:path}", methods=["GET", "POST"])
@router.api_route("/draft/demo/api/{path:path}", methods=["GET", "POST"])
async def draft_api(path: str, request: Request):
    demo = request.url.path.startswith("/draft/demo/")
    method = request.method
    club = request.url.path.startswith("/api/club-economy/")
    if club:
        path = (CLUB_GET if method == "GET" else CLUB_POST).get(path)
        if not path:
            return fail("Ruta de club no disponible.", 404)
    elif path not in (GET_PATHS if method == "GET" else POST_PATHS) or (demo and path not in {"state", "session", "action"}):
        return fail("Ruta de Draft no disponible.", 404)
    event = path == "twitch/eventsub"
    if method == "POST" and not event and not same_origin(request):
        return fail("Origen no autorizado.", 403)
    body = b""
    if method == "POST":
        limit = 64000 if event else 10000
        try:
            if int(request.headers.get("content-length", "0")) > limit:
                return fail("Petición demasiado grande.", 413)
        except ValueError:
            return fail("Longitud incorrecta.", 400)
        async for chunk in request.stream():
            body += chunk
            if len(body) > limit:
                return fail("Petición demasiado grande.", 413)
        if not request.headers.get("content-type", "").lower().startswith("application/json"):
            return fail("Se requiere JSON.", 415)
    host = request.headers.get("host", "")
    if not re.fullmatch(r"[A-Za-z0-9.-]+(?::\d+)?", host):
        return fail("Host inválido.", 400)
    origin = "https://" + host
    headers = {"Accept": "application/json", "X-Draft-Client-IP": request.client.host if request.client else "unknown"}
    if method == "POST":
        headers["Content-Type"] = "application/json"
        if not event:
            headers["Origin"] = origin
    if event:
        for name in ("Twitch-Eventsub-Message-Id", "Twitch-Eventsub-Message-Timestamp", "Twitch-Eventsub-Message-Type", "Twitch-Eventsub-Message-Signature"):
            headers[name] = request.headers.get(name, "")
    query = request.url.query
    if len(query) > 4000:
        return fail("Consulta demasiado grande.", 400)
    try:
        # Only the signed club session may establish a player identity. Never
        # forward legacy draft cookies, client-supplied usernames or bearer keys.
        admin = bool(authorized(request)) and not event
        user = session_user(request) if not admin and not event else None
        if user == "admin":
            user = None
        if demo and not admin and method == "POST":
            return fail("Solo administración puede gestionar la prueba.", 403)
        if path.startswith("admin/") and not admin:
            return fail("Acceso de administración requerido.", 403)
        users = []
        if club and path == "admin/intos" and method == "GET" and admin:
            def list_users():
                with conn() as c:
                    return [row["username"] for row in c.execute("SELECT username FROM users ORDER BY username").fetchall()]
            users = await asyncio.to_thread(list_users)
        msg = {"method": method, "url": origin + ("/demo" if demo else "") + "/api/" + path + ("?" + query if query else ""),
               "headers": headers, "body": body.decode("utf-8"), "admin": admin, "user": user, "users": users}
        result = await asyncio.to_thread(engine.call, msg)
    except UnicodeError:
        return fail("JSON inválido.", 400)
    except Exception as exc:
        log.error("Draft persistence/engine failed (%s)", type(exc).__name__)
        return fail("No se ha podido guardar o consultar el Draft de Northflank. Vuelve a intentarlo.")
    response_headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    raw_headers = dict(result.get("headers", []))
    if "location" in raw_headers:
        destination = urlsplit(raw_headers["location"])
        if destination.scheme == "https" and destination.netloc == host:
            response_headers["Location"] = raw_headers["location"]
    response = Response(result["body"], status_code=result["status"], media_type=raw_headers.get("content-type", "application/json"), headers=response_headers)
    return response


async def periodic():
    # Auto-repair an authorized Twitch webhook directly from Northflank. No
    # paid APIs or old Draft server. Without credentials no outbound calls.
    if not all(twitch_credentials()):
        return
    while True:
        try:
            await asyncio.to_thread(engine.call, {"operation": "maintain"})
        except Exception as exc:
            log.error("Draft Twitch maintenance failed (%s)", type(exc).__name__)
        await asyncio.sleep(60)

