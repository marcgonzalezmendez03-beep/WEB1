"""Namespaced bridge to the existing Cloudflare Draft. No data migration.
Only the explicitly configured Worker receives Draft-specific credentials.
"""
import os
from pathlib import Path
from urllib.parse import urlsplit
from http.cookies import SimpleCookie
import httpx
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response

router = APIRouter()
DEFAULT_ORIGIN = "https://los-intocables-draft.losintocablesfc.workers.dev"
COOKIE_NAMES = ("li_session", "li_admin_session")
GET_PATHS = {"state", "session", "intos", "admin/accounts", "admin/intos", "twitch/status"}
POST_PATHS = {"action", "intos", "admin/intos", "admin/link", "admin/login", "twitch/setup",
              "account/register", "account/login", "account/logout", "account/profile",
              "account/twitch-link", "account/link"}
# All paths used by the original UI are explicitly allowed.
def worker_origin():
    raw = os.getenv("DRAFT_WORKER_ORIGIN", DEFAULT_ORIGIN).rstrip("/")
    url = urlsplit(raw)
    if url.scheme != "https" or not url.hostname or not url.hostname.endswith(".workers.dev") or url.path or url.query or url.fragment or url.username or url.password or url.port is not None:
        raise ValueError("Invalid Draft worker origin")
    return raw

def fail(message, status=503):
    return JSONResponse({"error":message}, status_code=status, headers={"Cache-Control":"no-store"})

@router.get("/draft/original")
def original():
    try:
        return RedirectResponse(worker_origin()+"/#draft", status_code=302)
    except ValueError:
        return fail("Configura el origen del Draft.")

@router.get("/draft/app")
@router.get("/draft/demo")
@router.get("/draft/obs")
@router.get("/draft/demo/obs")
def draft_frontend():
    root = Path(__file__).resolve().parent
    target = root / "dist" / "draft" / "index.html"
    if not target.is_file():
        return fail("El cliente del Draft no se ha compilado.")
    return FileResponse(target, headers={"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff", "Content-Security-Policy":"frame-ancestors 'self'; base-uri 'self'; object-src 'none'", "Referrer-Policy":"same-origin"})

def is_same_origin(request):
    value = request.headers.get("origin", "")
    try:
        u = urlsplit(value)
        return bool(u.scheme == "https" and u.netloc == request.headers.get("host") and not u.path and not u.query and not u.fragment)
    except ValueError:
        return False

@router.api_route("/draft/api/{path:path}", methods=["GET","POST"])
@router.api_route("/draft/demo/api/{path:path}", methods=["GET","POST"])
async def draft_api(path: str, request: Request):
    demo = request.url.path.startswith("/draft/demo/")
    method = request.method
    if path not in (GET_PATHS if method == "GET" else POST_PATHS) or (demo and path not in {"state", "session", "action"}):
        return fail("Ruta de Draft no disponible.", 404)
    if method == "POST" and not is_same_origin(request):
        return fail("Origen no autorizado.", 403)
    try:
        origin = worker_origin()
    except (ValueError, TypeError):
        return fail("Configura DRAFT_WORKER_ORIGIN.")
    body = b""
    if method == "POST":
        try:
            if int(request.headers.get("content-length", "0")) > 10000:
                return fail("Petición demasiado grande.", 413)
        except ValueError:
            return fail("Longitud incorrecta.", 400)
        async for chunk in request.stream():
            body += chunk
            if len(body) > 10000:
                return fail("Petición demasiado grande.", 413)
        if not request.headers.get("content-type","").startswith("application/json"):
            return fail("Se requiere JSON.", 415)
    headers = {"Accept":"application/json","User-Agent":"LosIntocablesFC-Draft/1.0"}
    cookies = []
    for name in COOKIE_NAMES:
        value = request.cookies.get(name)
        if value and len(value)<=512 and all(c.isalnum() or c in ".-_" for c in value):
            cookies.append(name+"="+value)
    if cookies:
        headers["Cookie"] = "; ".join(cookies)
    authorization = request.headers.get("authorization","")
    if authorization.startswith("Bearer ") and len(authorization) <= 1024:
        headers["Authorization"] = authorization
    if method == "POST":
        headers.update({"Content-Type":"application/json", "Origin":origin})
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=False) as client:
            response = await client.request(method, origin + ("/demo" if demo else "") + "/api/" + path,
                                            params=request.query_params.multi_items(), headers=headers, content=body)
    except httpx.HTTPError:
        return fail("No se pudo contactar con el servidor original del Draft.")
    if not response.headers.get("content-type","").lower().startswith("application/json"):
        return fail("El servidor original del Draft no está disponible.")
    if len(response.content)>8_000_000:
        return fail("Respuesta del Draft demasiado grande.", 502)
    result = Response(response.content, status_code=response.status_code, media_type="application/json",
                      headers={"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff"})
    # Isolate the existing Draft cookies from the club login and scope them to /draft.
    for raw in response.headers.get_list("set-cookie"):
        cookie = SimpleCookie()
        try:
            cookie.load(raw)
        except Exception:
            continue
        for name in COOKIE_NAMES:
            if name in cookie:
                try:
                    max_age = int(cookie[name]["max-age"])
                except (ValueError, TypeError):
                    continue
                value = cookie[name].value
                if len(value) > 512 or not all(c.isalnum() or c in ".-_" for c in value):
                    continue
                result.set_cookie(name, value, max_age=max(0,min(max_age,2592000)),path="/draft", httponly=True, secure=True, samesite="lax")
    return result
