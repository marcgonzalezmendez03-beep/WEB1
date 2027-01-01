"""Read-only EA Clubs JSON adapter shared by import and tournament checks.

EA's public website endpoints are undocumented; failures stay distinguishable
from a successful empty match window. No credentials or paid API required.
"""
import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

import httpx

TYPES = ("leagueMatch", "friendlyMatch", "playoffMatch")
BASE = "https://proclubs.ea.com/api/fc/"
_LOCK = threading.Lock()
_CACHE = {}
_INFLIGHT = set()
TTL = 30
BACKOFF = 45


class EAUnavailable(RuntimeError):
    pass


def club_id(value):
    value = str(value)
    if not re.fullmatch(r"[1-9][0-9]{0,18}", value):
        raise ValueError("ID del club EA no válido.")
    return value


def platform():
    value = os.getenv("EA_PLATFORM", "common-gen5").strip()
    if value not in {"common-gen5", "common-gen4", "nx"}:
        raise ValueError("EA_PLATFORM no válida.")
    return value


def matches_url(cid, match_type="friendlyMatch"):
    if match_type not in TYPES:
        raise ValueError("Tipo de partido no válido.")
    return BASE + "clubs/matches?" + urlencode({
        "platform": platform(), "clubIds": club_id(cid),
        "matchType": match_type, "maxResultCount": 10,
    })


def _get(url):
    now = time.monotonic()
    with _LOCK:
        prior = _CACHE.get(url)
        if prior and now < prior[0]:
            if prior[1] is None:
                raise EAUnavailable("EA no disponible; espera antes de reintentar.")
            return prior[1]
        if url in _INFLIGHT:
            raise EAUnavailable("Consulta EA en curso; vuelve a intentarlo.")
        # Bound cache even when different clubs are queried.
        if len(_CACHE) >= 512:
            for k, v in list(_CACHE.items()):
                if now >= v[0]:
                    _CACHE.pop(k, None)
            if len(_CACHE) >= 512:
                raise EAUnavailable("Límite local de consultas EA alcanzado.")
        _INFLIGHT.add(url)
    try:
        with httpx.Client(timeout=12, follow_redirects=False,
                          headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0",
                                   "Referer": "https://proclubs.ea.com/"}) as client:
            response = client.get(url)
            response.raise_for_status()
            raw = response.json()
        if not isinstance(raw, (list, dict)) or (isinstance(raw, dict) and ("error" in raw or "message" in raw)):
            raise ValueError("EA response")
    except (httpx.HTTPError, ValueError, ImportError):
        with _LOCK:
            _CACHE[url] = (time.monotonic() + BACKOFF, None)
        raise EAUnavailable("EA Clubs no responde con datos válidos.") from None
    else:
        with _LOCK:
            _CACHE[url] = (time.monotonic() + TTL, raw)
        return raw
    finally:
        with _LOCK:
            _INFLIGHT.discard(url)


def match_rows(raw):
    if not isinstance(raw, list) or any(not isinstance(r, dict) or not isinstance(r.get("clubs"), dict)
                                        or not r.get("matchId") for r in raw):
        raise EAUnavailable("Respuesta de partidos EA no reconocida.")
    return raw


def recent_matches(cid, match_type="friendlyMatch"):
    return match_rows(_get(matches_url(cid, match_type)))


def search_clubs(query):
    q = str(query).strip()
    if not 2 <= len(q) <= 80:
        raise ValueError("Introduce entre 2 y 80 caracteres.")
    raw = _get(BASE + "allTimeLeaderboard/search?" + urlencode({"platform": platform(), "clubName": q}))
    if not isinstance(raw, dict):
        raise EAUnavailable("Respuesta de búsqueda EA no reconocida.")
    return [(str(k), str(v.get("name") or v.get("clubName"))[:100]) for k, v in raw.items()
            if re.fullmatch(r"[1-9][0-9]{0,18}", str(k)) and isinstance(v, dict)
            and (v.get("name") or v.get("clubName"))][:30]


def ea_time(value):
    """Only parse unambiguous UTC / offset-aware values (EA epoch or ISO)."""
    try:
        if isinstance(value, bool) or value is None:
            return None
        if isinstance(value, (int, float)) or re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", str(value)):
            stamp = float(value)
            dt = datetime.fromtimestamp(stamp / 1000 if stamp >= 1e11 else stamp, timezone.utc)
        else:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None and 2000 <= dt.year <= 2100 else None
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def strict_goals(value):
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{1,2}", str(value)):
        return None
    return int(value)


def club_scores(row, a, b):
    """Accept an exact two-club match, oriented by IDs, never name similarity."""
    clubs = row.get("clubs")
    if not isinstance(clubs, dict) or set(map(str, clubs)) != {str(a), str(b)} or str(a) == str(b):
        return None
    clubs = {str(k): v for k, v in clubs.items()}
    sides = [clubs[str(x)] for x in (a, b)]
    if not all(isinstance(v, dict) for v in sides):
        return None
    scores = [strict_goals(v.get("goals")) for v in sides]
    if None in scores:
        return None
    for side, other in zip(sides, reversed(scores)):
        if side.get("goalsAgainst") is not None and strict_goals(side["goalsAgainst"]) != other:
            return None
    return scores


def json_from_monid(output, url):
    """TinyFish is an extraction service, not an EA API. Accept exact raw
    JSON only, from the requested URL with no redirect or extraction failure."""
    if not isinstance(output, dict):
        raise EAUnavailable("Monid no devolvió JSON de EA.")
    pages = output.get("results", output.get("pages", output.get("data")))
    if not isinstance(pages, list) or output.get("errors"):
        raise EAUnavailable("Monid no pudo leer la fuente EA.")
    for page in pages:
        if not isinstance(page, dict) or page.get("url") != url or page.get("final_url", url) != url:
            continue
        if re.search(r"robot or human|access denied|captcha|just a moment", str(page.get("title", "")), re.I):
            continue
        data = page.get("text")
        if isinstance(data, str):
            data = data.strip()
            fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", data, re.S)
            if fenced:
                data = fenced.group(1)
            try:
                data = json.loads(data)
            except ValueError:
                continue
        return match_rows(data)
    raise EAUnavailable("Monid no devolvió JSON verificable de EA; usa la búsqueda directa o el acta manual.")
