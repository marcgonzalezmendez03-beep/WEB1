"""Publicaciones del club. Sin credenciales ni llamadas a Buffer en modo preview."""
import asyncio
import json
import logging
import os
import re
from datetime import datetime, timedelta
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

import httpx

LOG = logging.getLogger("uvicorn.error")
MADRID = ZoneInfo("Europe/Madrid")
LEAGUES = {"vpg": (294, "VPG Quinta C"), "bronze": (301, "Bronze Zero A"),
           "afj": (259, "AFJ 4ª A")}
MONTHS = "ENERO FEBRERO MARZO ABRIL MAYO JUNIO JULIO AGOSTO SEPTIEMBRE OCTUBRE NOVIEMBRE DICIEMBRE".split()
CLUB = "Los Intocables"
API = "https://api.buffer.com"


class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.hidden = True

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.hidden = False

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def calendar(html, year):
    parser = Visible()
    parser.feed(html)
    text = " ".join(" ".join(parser.parts).split())
    if not re.search(rf"\b{year}\b", text) or "Activa" not in text:
        return []
    tokens = re.split(r"((?:LUNES|MARTES|MIÉRCOLES|JUEVES|VIERNES|SÁBADO|DOMINGO) \d{1,2} DE [A-Z]+|\d\d:\d\d)", text)
    day = None
    games = []
    for token, body in zip(tokens[1::2], tokens[2::2]):
        if ":" not in token:
            _, d, _, m = token.split()
            day = datetime(year, MONTHS.index(m)+1, int(d), tzinfo=MADRID)
            continue
        if not day or CLUB.lower() not in body.lower():
            continue
        body = re.split(r" (?:Contacto|Penalizaciones|Correo electr)\b", body)[0].strip()
        match = re.fullmatch(r"(.+?) (VS|\d{1,2} *- *\d{1,2}) (.+)", body, re.I)
        if not match:
            continue
        home, score, away = match.groups()
        if sum(n.casefold() == CLUB.casefold() for n in (home, away)) != 1:
            continue
        h, minute = map(int, token.split(":"))
        goals = None if score.upper() == "VS" else tuple(map(int, score.split("-")))
        games.append((day.replace(hour=h, minute=minute), home, away, goals))
    return games


def safe(name):
    return bool(re.fullmatch(r"[\w À-ÿ'’&+\[\]()-]{1,42}", name)) and name.lower() not in ("bye", "rival sin identificar")


def drafts(league, games, now):
    label = LEAGUES[league][1]
    fixtures = {}
    for kick, home, away, score in games:
        if not safe(home) or not safe(away):
            continue
        if kick in fixtures and fixtures[kick] != (home, away, score):
            return
        fixtures[kick] = home, away, score
    for kick, (home, away, score) in sorted(fixtures.items()):
        key = f"{league}:{kick:%Y%m%d%H%M}"
        if score is None and kick.date() == now.date() and timedelta(minutes=15) <= kick-now <= timedelta(hours=5):
            yield key+":previa", f"🟦🟨 Hoy jugamos en {label}\n\n{home} vs. {away}\n🗓 {kick:%d/%m} · {kick:%H:%M} (Madrid)\n\n¡Vamos, Intocables! #FC27"
        elif score is not None and timedelta(minutes=20) <= now-kick <= timedelta(hours=4):
            a, b = score
            us, them = (a,b) if home.casefold() == CLUB.casefold() else (b,a)
            title = "¡Victoria!" if us > them else "Empate" if us == them else "Derrota"
            yield key+":resultado", f"{title} | {label} · {kick:%d/%m}\n\n{home} {a}–{b} {away}\n\n🟦🟨 #LosIntocablesFC #FC27"


def graphql(client, query, variables=None):
    response = client.post(API, headers={"Authorization": "Bearer "+os.environ["BUFFER_API_KEY"]},
                           json={"query":query, "variables":variables or {}})
    response.raise_for_status()
    payload = response.json()
    if payload.get("errors") or not payload.get("data"):
        raise ValueError("Buffer GraphQL")
    return payload["data"]


def channel(client, handle):
    orgs = graphql(client, "{account{organizations{id}}}")["account"]["organizations"]
    found = []
    for org in orgs:
        query = "{channels(input:{organizationId:"+json.dumps(org["id"])+"}){id service name externalLink isDisconnected}}"
        for c in graphql(client, query)["channels"]:
            if c["service"] != "twitter" or c["isDisconnected"]:
                continue
            username = (c.get("externalLink") or c["name"]).rstrip("/").split("/")[-1].lstrip("@")
            if username.casefold() == handle.casefold():
                found.append(c["id"])
    if len(found) != 1:
        raise ValueError("Canal de X no identificado")
    return found[0]


def publish(client, target, text):
    mutation = """mutation Send($input: CreatePostInput!){
      createPost(input:$input){
        ... on PostActionSuccess { post { id status } }
        ... on MutationError { message }
      }
    }"""
    data = graphql(client, mutation, {"input":{"channelId":target,"text":text,
                                              "schedulingType":"automatic","mode":"shareNow"}})
    post = data["createPost"].get("post")
    if not post or not post.get("id"):
        raise ValueError("Buffer no confirmó el envío")
    return post["id"]


def dispatch(db, client, handle, items):
    # Commit the reservation before sending. Ambiguous network failures require review.
    db.execute("""CREATE TABLE IF NOT EXISTS club_x_posts (
        event_key TEXT PRIMARY KEY, created_at TIMESTAMPTZ DEFAULT now(),
        body TEXT NOT NULL, buffer_id TEXT)""")
    target = None
    for event, text in items:
        key = handle.lower()+":"+event
        if db.execute("SELECT 1 FROM club_x_posts WHERE event_key=%s",(key,)).fetchone():
            continue
        if target is None:
            target = channel(client, handle)
        claimed = db.execute("""INSERT INTO club_x_posts(event_key,body) VALUES(%s,%s)
                              ON CONFLICT DO NOTHING RETURNING event_key""",(key,text)).fetchone()
        if claimed:
            post_id = publish(client, target, text)
            db.execute("UPDATE club_x_posts SET buffer_id=%s WHERE event_key=%s",(post_id,key))
            LOG.info("Buffer aceptó %s",key)


def run(mode):
    now = datetime.now(MADRID)
    if mode == "live" and 4 <= now.hour < 16:
        return
    with httpx.Client(timeout=12) as client:
        items = []
        for league, (number, _) in LEAGUES.items():
            try:
                response = client.get(f"https://eafcstats.es/competitions/{number}/view/calendar",follow_redirects=True)
                response.raise_for_status()
                if response.url.host not in ("eafcstats.es","www.eafcstats.es") or response.url.path.rstrip("/") != f"/competitions/{number}/view/calendar":
                    raise ValueError("Calendario incorrecto")
                games = calendar(response.text,now.year)
                if not games:
                    raise ValueError("Sin calendario legible")
                items.extend(drafts(league,games,now))
            except Exception as exc:
                LOG.warning("Calendario %s omitido (%s)",league,type(exc).__name__)
        if mode == "preview":
            for event,text in items:
                LOG.info("Borrador %s %s",event,text)
        elif mode == "live" and items:
            import psycopg
            handle = os.environ["CLUB_X_HANDLE"].strip().lstrip("@")
            if not re.fullmatch(r"[a-zA-Z0-9_]{1,15}",handle):
                raise ValueError("Cuenta inválida")
            with psycopg.connect(os.environ["DATABASE_URL"],autocommit=True,connect_timeout=8) as db:
                dispatch(db,client,handle,items)


async def periodic():
    mode = os.getenv("CLUB_X_MODE","off")
    while mode in ("preview","live"):
        try:
            await asyncio.to_thread(run,mode)
        except Exception as exc:
            LOG.error("Publicación X interrumpida (%s). Revisar Buffer y club_x_posts.",type(exc).__name__)
        await asyncio.sleep(600)
