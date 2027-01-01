"""Private, read-only Monid integration. No paid endpoints or automatic fallback."""
import asyncio
import hashlib
import hmac
import html
import json
from pathlib import Path
import os
import re
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from admin_panel import guard, page

router = APIRouter()
BASE = "https://api.monid.ai"
FREE = {
    "search": ("tinyfish", "/free/search"),
    "fetch": ("tinyfish", "/free/fetch"),
    "youtube": ("sft", "/free/youtube/channel-videos"),
    "tiktok": ("sft", "/free/tiktok/videos"),
    "xnews": ("sft", "/free/x/search"),
}
SOURCES = {
    "AFJ": "https://www.eafcstats.es/competitions/259",
    "VPG": "https://virtualprogaming.com/league/quinta-division-c",
    "Bronze Zero": "https://virtualprogaming.com/league/superliga-zero-spain",
}
DOMAINS = "eafcstats.es,virtualprogaming.com,spotxi.app,proclubs.ea.com"
CACHE_SECONDS = 1800
_state = {}
_cache = {}
_attempts = {}
_lock = asyncio.Lock()
_halted = False


def configured():
    return bool(os.getenv("MONID_API_KEY", "").strip()) and not _halted


def now():
    return datetime.now(timezone.utc).isoformat()


def zero_money(value):
    return isinstance(value, dict) and value.get("currency") == "USD" and type(value.get("value")) in (int, float) and value["value"] == 0


def free_price(meta, provider, endpoint):
    price = meta.get("price", {})
    return (
        meta.get("provider") == provider and meta.get("endpoint") == endpoint
        and "free" in meta.get("tags", []) and not meta.get("byok")
        and meta.get("credentialSource") != "workspace"
        and isinstance(price, dict) and price.get("type") in ("PER_CALL", "PER_RESULT")
        and zero_money(price.get("amount"))
        and ("flatFee" not in price or zero_money(price["flatFee"]))
        and not any(k in price for k in ("variants", "tiers", "default", "selectors"))
    )


class MonidError(Exception):
    pass


async def call(client, method, path, body=None, headers=None):
    try:
        response = await client.request(method, BASE + path, json=body, headers=headers)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except (httpx.HTTPError, ValueError):
        # Never surface provider error bodies or request headers.
        raise MonidError("Monid no está disponible o ha bloqueado la consulta.") from None


async def run_free(kind, input_data):
    global _halted
    if kind not in FREE or not configured():
        raise MonidError("Integración desactivada o no configurada.")
    provider, endpoint = FREE[kind]
    async with httpx.AsyncClient(headers={"Authorization": "Bearer " + os.environ["MONID_API_KEY"].strip()},
                                 timeout=25, follow_redirects=False, trust_env=False) as client:
        meta = await call(client, "POST", "/v1/inspect", {"provider": provider, "endpoint": endpoint})
        if not free_price(meta, provider, endpoint):
            raise MonidError("Consulta bloqueada: el precio gratuito no está confirmado.")
        run = await call(client, "POST", "/v1/run",
                         {"provider": provider, "endpoint": endpoint, "input": input_data,
                          "maxCost": 0, "tag": "web1-free"},
                         {"Idempotency-Key": str(uuid.uuid4()), "Prefer": "wait=10"})
        deadline = time.monotonic() + 55
        while run.get("status") in ("READY", "RUNNING", "STOPPING") and time.monotonic() < deadline:
            run_id = run.get("runId", "")
            if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", run_id):
                raise MonidError("Respuesta de Monid no válida.")
            await asyncio.sleep(2)
            run = await call(client, "GET", "/v1/runs/" + run_id, headers={"Prefer": "wait=5"})
        if run.get("byok") or run.get("credentialSource") == "workspace" or ("cost" in run and not zero_money(run["cost"])):
            _halted = True
            raise MonidError("Integración detenida: coste cero no confirmado.")
        response = run.get("providerResponse") or {}
        if (run.get("status") != "COMPLETED" or run.get("outcome") == "FAILED"
                or response.get("error") or not 200 <= response.get("httpStatus", 200) < 300
                or not zero_money(run.get("cost")) or "output" not in run):
            raise MonidError("No se pudo confirmar una respuesta gratuita y válida.")
        return run["output"]


def items(output, *keys):
    if isinstance(output, list):
        return [v for v in output if isinstance(v, dict)]
    if isinstance(output, dict):
        for key in (*keys, "data", "results", "items"):
            if key in output:
                result = items(output[key], *keys)
                if result is not None:
                    return result
    return None


def safe_url(value, hosts=None):
    if not isinstance(value, str) or len(value) > 2000:
        return ""
    try:
        u = urlsplit(value)
        if u.scheme != "https" or not u.hostname or u.username or u.password:
            return ""
        if hosts and not any(u.hostname == h or u.hostname.endswith("." + h) for h in hosts):
            return ""
        return value
    except ValueError:
        return ""


def short(value, limit=500):
    return str(value or "")[:limit]


async def cached(kind, identity, payload, ttl=CACHE_SECONDS):
    key = (kind, identity)
    async with _lock:
        prior = _cache.get(key)
        if prior and time.monotonic() - prior[0] < ttl:
            return prior[1]
        if time.monotonic() - _attempts.get(key, -10000) < 60:
            raise MonidError("Espera un minuto antes de repetir la consulta.")
        if len(_attempts) >= 300:
            cutoff = time.monotonic() - CACHE_SECONDS
            for k in list(_attempts):
                if _attempts[k] < cutoff:
                    _attempts.pop(k, None)
                    _cache.pop(k, None)
        if len(_attempts) >= 300:
            raise MonidError("Límite local de consultas alcanzado.")
        _attempts[key] = time.monotonic()
        result = await run_free(kind, payload)
        _cache[key] = (time.monotonic(), result, now())
        return result


async def media_refresh():
    for kind, var, param in (("youtube", "MONID_YOUTUBE_CHANNEL", "channel"),
                             ("tiktok", "MONID_TIKTOK_HANDLE", "handle")):
        account = os.getenv(var, "").strip()
        previous = _state.get(kind, {})
        if not account:
            _state[kind] = {"status": "not_configured", "items": []}
            continue
        try:
            raw = await cached(kind, account, {"body": {param: account, "limit": 10}})
            entries = []
            videos = items(raw, "videos")
            if videos is None:
                raise MonidError("Formato de publicaciones no reconocido.")
            for item in videos[:10]:
                url = safe_url(item.get("url"), ["youtube.com", "youtu.be"] if kind == "youtube" else ["tiktok.com"])
                if not url:
                    continue
                entries.append({"url": url, "title": short(item.get("title") or item.get("text"), 250) or "Vídeo",
                                "thumbnail": safe_url(item.get("thumbnailUrl"), ["ytimg.com", "googleusercontent.com"] if kind == "youtube" else ["tiktokcdn.com", "tiktokcdn-us.com", "tiktokcdn-eu.com", "tiktok.com", "byteoversea.com"]),
                                "views": item.get("views") if type(item.get("views")) is int else None,
                                "likes": item.get("likes") if type(item.get("likes")) is int else None,
                                "posted_at": short(item.get("postedAt"), 50)})
            _state[kind] = {"status": "ok", "items": entries, "updated_at": _cache.get((kind, account), (None, None, now()))[2]}
        except MonidError as exc:
            _state[kind] = {**previous, "status": "error", "message": str(exc)}


async def monitor_refresh():
    for name, url in SOURCES.items():
        previous = _state.get(name, {})
        try:
            raw = await cached("fetch", url, {"body": {"urls": [url], "format": "markdown", "ttl": 0,
                                                       "per_url_timeout_ms": 15000}})
            candidates = items(raw, "pages") or []
            match = next((x for x in candidates if x.get("url") == url or x.get("final_url") == url), None)
            if not match:
                raise MonidError("No se pudo verificar el contenido de la fuente.")
            final = match.get("final_url") or match.get("url")
            content = match.get("text")
            if (not isinstance(content, str) or len(content.strip()) < 50
                or str(final).rstrip("/") != url.rstrip("/")
                or re.search(r"robot or human|access denied|captcha|just a moment", short(match.get("title")), re.I)):
                raise MonidError("Fuente no legible o redirigida; cambio no confirmado.")
            digest = hashlib.sha256(" ".join(content.split()).encode()).hexdigest()
            changed = previous.get("digest") not in (None, digest)
            _state[name] = {"status": "ok", "updated_at": _cache.get(("fetch", url), (None, None, now()))[2], "digest": digest,
                            "last_change": now() if changed else previous.get("last_change"),
                            "excerpt": content[:850]}
        except MonidError as exc:
            _state[name] = {**previous, "status": "error", "message": str(exc)}


# Fixed public accounts already linked on the club website. The free endpoint
# uses Google X indexes, not a complete or chronologically ordered timeline.
NEWS_ACCOUNTS = {
    "LosIntocablesFC": "site:x.com/LosIntocablesFC/status Los Intocables FC",
    "AFJSpain": "site:x.com/AFJSpain/status AFJ Spain Clubes Pro",
}
NEWS_TTL = 3600

def news_items(raw, handle):
    posts=items(raw,"posts","tweets")
    if posts is None:
        raise MonidError("Formato de publicaciones X no reconocido.")
    result=[]
    seen=set()
    for post in posts:
        url=safe_url(post.get("url"),["x.com","twitter.com"])
        author=post.get("author")
        actual=author.get("handle") if isinstance(author,dict) else author
        if not isinstance(actual,str) or actual.lstrip("@").casefold()!=handle.casefold():
            continue
        if not url:continue
        parsed=urlsplit(url)
        path=re.fullmatch(r"/([A-Za-z0-9_]{1,15})/status/([0-9]{5,30})/?",parsed.path)
        if not path or path[1].casefold()!=handle.casefold() or path[2] in seen:
            continue
        raw_date=post.get("postedAt")
        try:
            dt=datetime.fromisoformat(str(raw_date).replace("Z","+00:00"))
            if dt.tzinfo is None:continue
        except (ValueError,TypeError):
            continue
        text=post.get("text")
        if not isinstance(text,str):continue
        clean=" ".join(re.sub(r"https?://\S+","",text).split())
        if not clean:continue
        # Show short excerpts with direct source, never an entire long post.
        words=clean.split()
        preview=" ".join(words[:18])[:145]
        if len(preview)<len(clean):preview=preview.rstrip()+"…"
        seen.add(path[2])
        result.append({"id":path[2],"url":"https://x.com/"+handle+"/status/"+path[2],
                       "author":handle,"text":preview,"posted_at":dt.isoformat(),"source":"Monid · X"})
    return sorted(result,key=lambda x:x["posted_at"],reverse=True)[:6]

def initial_news():
    try:
        seed=json.loads((Path(__file__).parent/"data"/"monid_news_seed.json").read_text(encoding="utf-8"))
        return seed if isinstance(seed.get("sources"),dict) else {}
    except (OSError,ValueError,TypeError,AttributeError):
        return {}

def public_news():
    seed=initial_news()
    sources={}
    for handle in NEWS_ACCOUNTS:
        initial=seed.get("sources",{}).get(handle,{})
        state=_state.get("news:"+handle) or initial
        sources[handle]={"status":state.get("status","pending"),
                         "updated_at":state.get("updated_at") or seed.get("checked_at"),
                         "items":state.get("items",[])[:6],
                         "url":"https://x.com/"+handle}
    return {"sources":sources,"configured":configured(),"cost_limit":0,"coverage":"indexed_search"}

async def news_refresh():
    for handle,query in NEWS_ACCOUNTS.items():
        key="news:"+handle
        previous=_state.get(key) or initial_news().get("sources",{}).get(handle,{})
        try:
            raw=await cached("xnews",handle,{"body":{"query":query,"limit":10}},ttl=NEWS_TTL)
            entries=news_items(raw,handle)
            if not entries:
                raise MonidError("No hay publicaciones indexadas confirmadas.")
            _state[key]={"status":"ok","items":entries,"updated_at":_cache.get(("xnews",handle),(None,None,now()))[2]}
        except MonidError:
            _state[key]={**previous,"status":"cached" if previous.get("items") else "unavailable"}
            if not _state[key].get("updated_at") and previous.get("items"):
                _state[key]["updated_at"]=initial_news().get("checked_at")

def public_monitor():
    return {name:{"url":url,"status":_state.get(name,{}).get("status","pending"),
                  "updated_at":_state.get(name,{}).get("updated_at"),
                  "last_change":_state.get(name,{}).get("last_change")}
            for name,url in SOURCES.items()}

def public_media():
    return {k:{"status":_state.get(k,{}).get("status","pending"),
               "updated_at":_state.get(k,{}).get("updated_at"),
               "items":_state.get(k,{}).get("items",[])[:4]} for k in ("youtube","tiktok")}

async def periodic():
    while True:
        if configured():
            try:
                await news_refresh()
                await media_refresh()
                await monitor_refresh()
            except Exception:
                # The club's official import processes remain independent.
                pass
        await asyncio.sleep(CACHE_SECONDS)


def media_status():
    return {"configured": configured(), "cost_limit": 0,
            "sources": {k: _state.get(k, {"status": "pending", "items": []}) for k in ("youtube", "tiktok")}}


def protect(request):
    guard(request)
    if request.method == "POST" and request.headers.get("x-intocables-monid") != "1":
        raise HTTPException(403, "Solicitud no autorizada.")


@router.get("/api/monid/media")
async def get_media(request: Request):
    protect(request)
    return JSONResponse(media_status(), headers={"Cache-Control": "no-store"})


@router.post("/api/monid/media/refresh")
async def refresh_media(request: Request):
    protect(request)
    if not configured():
        raise HTTPException(503, "Configura MONID_API_KEY en el servidor.")
    await media_refresh()
    return JSONResponse(media_status(), headers={"Cache-Control": "no-store"})


def esc(value):
    return html.escape(str(value or ""), quote=True)


def csrf(request):
    return hashlib.sha256(request.cookies.get("intocables_admin", "").encode()).hexdigest()


def dashboard(request, results=None, message="", rival=""):
    token = csrf(request)
    form = '<form method="post"><input type="hidden" name="csrf" value="' + token + '">'
    status = "Activo · solo gratuito" if configured() else "Desactivado · configura MONID_API_KEY en el servidor"
    body = '<h1>Monid · Centro de datos</h1><p>' + esc(status) + ' · límite 0 USD</p><p><a href="/admin">Volver al panel</a> · <a href="/?page=media">Media Hub</a></p>'
    if message:
        body += '<article role="status">' + esc(message) + '</article>'
    body += '<article><h2>Noticias del club</h2><p>Consulta gratuita de publicaciones públicas indexadas en X. No representa una cronología completa.</p>'+form+'<button name="action" value="news">Actualizar noticias</button></form>'
    for account,source in public_news()["sources"].items():
        body+='<p><strong>@'+esc(account)+'</strong> · '+esc(source["status"])+' · '+str(len(source["items"]))+' referencias</p>'
    body+='</article>'
    body += '<article><h2>Scouting de rivales</h2><p>Resultados de búsqueda, no estadísticas oficiales verificadas.</p>' + form + '<input name="rival" maxlength="80" required placeholder="Nombre del club" value="'+esc(rival[:80])+'"><button name="action" value="search">Buscar</button></form>'
    for item in results or []:
        url = safe_url(item.get("url"), ["eafcstats.es", "virtualprogaming.com", "spotxi.app", "proclubs.ea.com"])
        if url:
            body += '<p><a href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">' + esc(short(item.get("title"), 180)) + '</a><br><small>' + esc(short(item.get("snippet"), 500)) + '</small></p>'
    body += '</article><article><h2>Monitor de competiciones</h2><p>Comprobación cada 30 minutos. Una variación de página no confirma un resultado ni un cambio de horario.</p>' + form + '<button name="action" value="monitor">Comprobar fuentes</button></form>'
    for label, url in SOURCES.items():
        item = _state.get(label, {})
        body += '<article><h3>' + esc(label) + '</h3><a href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">Fuente oficial</a><p>' + esc({"ok":"Consultada","error":"No confirmada"}.get(item.get("status"), "Pendiente")) + ' · ' + esc(item.get("updated_at") or "Sin consulta") + '</p><small>Último cambio detectado: ' + esc(item.get("last_change") or "Sin cambios confirmados") + '</small><p>' + esc(item.get("message")) + '</p>'
        if item.get("excerpt"):
            body += '<details><summary>Vista previa de la fuente</summary><p style="white-space:pre-wrap;overflow-wrap:anywhere">' + esc(item["excerpt"]) + '</p></details>'
        body += '</article>'
    body += '</article>'
    response = page(body)
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/admin/monid")
async def admin_monid(request: Request, rival: str = ""):
    guard(request)
    return dashboard(request,rival=rival)


@router.post("/admin/monid")
async def admin_monid_post(request: Request):
    guard(request)
    form = await request.form()
    if not hmac.compare_digest(str(form.get("csrf", "")), csrf(request)):
        raise HTTPException(403, "Solicitud no autorizada.")
    if not configured():
        return dashboard(request, message="Configura la clave de Monid en el servidor.")
    try:
        if form.get("action") == "news":
            await news_refresh()
            return dashboard(request,message="Consulta de noticias finalizada (0 USD).")
        if form.get("action") == "monitor":
            await monitor_refresh()
            return dashboard(request)
        if form.get("action") == "search":
            rival = str(form.get("rival", "")).strip()
            if not 2 <= len(rival) <= 80:
                return dashboard(request, message="Introduce un nombre de club válido.")
            raw = await cached("search", rival.casefold(), {"queryParams": {"query": rival + " clubes pro",
                              "include_domains": DOMAINS, "language": "es", "location": "ES"}}, ttl=300)
            results = items(raw, "results")
            if results is None:
                raise MonidError("Formato de búsqueda no reconocido.")
            results = results[:10]
            return dashboard(request, results, "Sin coincidencias." if not results else "",rival=rival)
        raise HTTPException(400, "Acción desconocida.")
    except MonidError as exc:
        return dashboard(request, message=str(exc))
