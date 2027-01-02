"""Panel privado para clasificar partidos importados al HUB."""
import os, sqlite3, secrets, hmac, hashlib, time, json, html
from pathlib import Path
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from pydantic import BaseModel, Field

router = APIRouter()
DB = os.getenv("MATCHES_DB_PATH", "/tmp/intocables_matches.sqlite3")
# Northflank: mount a persistent volume at /persist and set MATCHES_DB_PATH=/persist/intocables.sqlite3.
# Never silently fall back to temporary storage when the configured database fails.
_SESSION_KEY = os.getenv("ADMIN_SESSION_SECRET") or secrets.token_hex(32)
_ADMIN_SALT = "b31d66d2f0a4c12a8e0d239c8f74a652"
_ADMIN_HASH = "8f88641dc2be00cfed5f298d997d865871b379a099e291c7ef7045e65e8f1696"
def valid_admin_password(password):
    configured=os.getenv("ADMIN_PASSWORD")
    if configured is not None:
        return bool(configured) and hmac.compare_digest(password,configured)
    derived=hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(_ADMIN_SALT),260000).hex()
    return hmac.compare_digest(derived,_ADMIN_HASH)
DEFAULT_ROSTER = [['ADRIAN','POR','1','/players/adrian-gk-20261229.webp'],['GERARD','POR','20'],['ADRIAN','DFC','14'],['ISMAEL','DFC','4'],['PARRITA','DFC','5'],['LITO','DFC','24'],['JONATHAN','DFC','23'],['ARIDAY','DFC','15','/players/ariday-20261229.webp'],['LUIS','DFC','79','/players/luis-20261229.webp'],['JACK','LI','99'],['PENSUKU','LD','19','/players/pensuku-20261229.webp'],['MANUEL','LD','18','/players/manuel-20261229.webp'],['LOREN','MC','29'],['MARC','MC','21'],['ELLIOT','MCO','11','/players/elliot-20261229.webp'],['BRIAN','EI','10'],['ERIC','DC','12'],['TXOM1N','MC','16','/players/txom1n-20261229.webp'],['EXPO','DC','7','none']]
LEAGUES = {"vpg":"VPG 5ª División", "afj":"AFJ 4ª División", "bronze":"Bronze Zero", "friendly":"Amistosos"}

# Automatic league assignment: verified team names and Madrid local match time.
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import unicodedata
import re
from contextlib import closing

LEAGUE_SLOTS = {"bronze": (22*60+20,), "afj": (22*60+40,), "vpg": (23*60,23*60+20)}
COMPETITION_DATA = Path(__file__).resolve().parent / "data"

def team_key(value):
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(value or "").casefold())
                   if ch.isalnum())

def league_team_index():
    index = {}
    for league in LEAGUE_SLOTS:
        try:
            snapshot = json.loads((COMPETITION_DATA / (league+".json")).read_text(encoding="utf-8"))
            if not snapshot.get("verified_at"):
                continue
            names = [row.get("team") for row in snapshot.get("standings", []) if isinstance(row, dict)]
            for row in snapshot.get("matches", []):
                if isinstance(row, dict):
                    names.extend((row.get("home"),row.get("away")))
            for name in names:
                key = team_key(name)
                if key and "intocables" not in key and not key.startswith("bye"):
                    index.setdefault(key,set()).add(league)
        except (OSError,ValueError,TypeError,AttributeError):
            continue
    return index

def madrid_minutes(value):
    try:
        if not value:
            return None
        raw = str(value).strip()
        if raw.replace(".","",1).isdigit():
            stamp = float(raw)
            dt = datetime.fromtimestamp(stamp/1000 if stamp>1e11 else stamp, ZoneInfo("Europe/Madrid"))
        else:
            try:
                dt = datetime.fromisoformat(raw.replace("Z","+00:00"))
            except ValueError:
                dt = None
                for fmt in ("%d/%m/%Y %H:%M:%S","%d/%m/%Y %H:%M","%d/%m/%Y, %H:%M:%S","%d/%m/%Y, %H:%M"):
                    try:
                        dt = datetime.strptime(raw,fmt)
                        break
                    except ValueError:
                        pass
                if dt is None:
                    return None
            if len(raw)==10:
                return None
            dt = dt.replace(tzinfo=ZoneInfo("Europe/Madrid")) if dt.tzinfo is None else dt.astimezone(ZoneInfo("Europe/Madrid"))
        return dt.hour*60+dt.minute
    except (ValueError,TypeError,OverflowError,OSError):
        return None


# Historical results independently recovered from public match records.
# Keep the EA match ID and statistics when an archive entry matches a live row.
TEAM_ALIASES = {
    "lafamiliacf":"lafamilia", "m0d0diabl0fc":"mododiablo",
    "mododiablofc":"mododiablo", "ebdjmsfsesports":"msfsesports",
    "genesisesports":"genesises",
    "zeuselevenfc":"zeuseleven", "losinkapacesfc":"losinkapaces",
    "goldenlionsfc":"goldenlions", "birmingham":"birminghamcb",
    "audacescf":"audaces", "audacesfc":"audaces", "goldenlions":"goldenlions",
    "rextaurusfc":"rextaurus", "nordikaesports":"nordikaesports",
}

def history_team_key(value):
    key = team_key(value)
    return TEAM_ALIASES.get(key,key)

def match_day(value):
    raw = str(value or "").strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z","+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(ZoneInfo("Europe/Madrid"))
        return dt.date().isoformat()
    except (ValueError,TypeError):
        return ""

def history_key(row):
    return (match_day(row.get("played_at")),history_team_key(row.get("opponent")),
            row.get("home_goals"),row.get("away_goals"))

def archive_results():
    try:
        rows=json.loads((COMPETITION_DATA/"match_history.json").read_text(encoding="utf-8"))
        results=[r for r in rows if isinstance(r,dict) and r.get("id") and match_day(r.get("played_at"))] if isinstance(rows,list) else []
    except (OSError,ValueError,TypeError):
        results=[]
    seen={history_key(r) for r in results}
    # Recover additional completed fixtures whenever a verified league snapshot
    # supplies opponent, actual score and a usable calendar date.
    for league in LEAGUE_SLOTS:
        try:
            snapshot=json.loads((COMPETITION_DATA/(league+".json")).read_text(encoding="utf-8"))
            if not snapshot.get("verified_at"):
                continue
            for row in snapshot.get("matches",[]):
                if not isinstance(row,dict):
                    continue
                home,away=row.get("home"),row.get("away")
                home_own="intocables" in team_key(home)
                away_own="intocables" in team_key(away)
                if home_own==away_own:
                    continue
                rival=away if home_own else home
                date=str(row.get("date") or "").strip()
                if not rival or not match_day(date):
                    continue
                hs,aws=row.get("home_score"),row.get("away_score")
                try: hs,aws=int(hs),int(aws)
                except (ValueError,TypeError): continue
                if not (0<=hs<=99 and 0<=aws<=99):
                    continue
                status=str(row.get("status","")).casefold()
                if status in ("programado","scheduled","pending","aplazado","cancelado"):
                    continue
                gf,ga=(hs,aws) if home_own else (aws,hs)
                entry={"played_at":date,"opponent":rival,"home_goals":gf,"away_goals":ga,"league":league,"league_origin":"reference",
                       "details":{"archive":True,"source_url":snapshot.get("source_url"),"league_evidence":"Resultado de competición sincronizado"}}
                key=history_key(entry)
                if key in seen: continue
                entry["id"]="archive-fixture-"+hashlib.sha256(repr(key).encode()).hexdigest()[:20]
                seen.add(key)
                results.append(entry)
        except (OSError,ValueError,TypeError,AttributeError):
            continue
    return results

def merge_match_history(matches):
    # Only deduplicate an archive match against a unique EA match with the
    # same date, normalized opponent and score; do not merge two EA IDs.
    archived=archive_results()
    for entry in archived:
        key=history_key(entry)
        equivalent=[m for m in matches if history_key(m)==key]
        if len(equivalent)==1:
            live=equivalent[0]
            if entry.get("league") and live.get("league_origin")!="manual" and (not live.get("league") or (entry.get("league_origin")=="reference" and live.get("league_origin") is not None)):
                live["league"]=entry["league"]
                live["league_origin"]=entry["league_origin"]
            if isinstance(live.get("details"),dict):
                live["details"]["history_source"]=entry["details"].get("source_url")
        elif not equivalent:
            matches.append(entry)
    return sorted(matches,key=lambda m:(match_day(m.get("played_at")),str(m.get("played_at") or "")),reverse=True)

def infer_league(opponent, played_at, index, raw=None, archived_rows=None):
    raw = raw if isinstance(raw,dict) else {}
    key = team_key(opponent)
    candidates = set(index.get(key,set()))
    alias=history_team_key(opponent)
    for team, leagues in index.items():
        if history_team_key(team)==alias:
            candidates.update(leagues)
    for archived in (archive_results() if archived_rows is None else archived_rows):
        if archived.get("league_origin")=="reference" and archived.get("league") and history_team_key(archived.get("opponent"))==alias:
            candidates.add(archived["league"])
    # Allow harmless punctuation and common FC suffix differences only if unambiguous.
    if not candidates and key and key not in ("rivalsinidentificar","rivaldesconocido"):
        variants = {key, key.removesuffix("fc"), key+"fc"}
        candidates = set().union(*(index.get(v,set()) for v in variants if len(v)>=4))
    minute = madrid_minutes(played_at)
    if minute is None:
        for field in ("timestamp","played_at","matchDate","date","startTime","kickoff"):
            minute = madrid_minutes(raw.get(field))
            if minute is not None:
                break
    # Match timestamps may be start or finish. Assign the slot from 4 minutes
    # before kickoff to 15 minutes after. Intervals do not overlap.
    if str(raw.get("match_type","")) in ("leagueMatch","playoffMatch"):
        return None,None
    slot_league = next((league for league,slots in LEAGUE_SLOTS.items()
                        if minute is not None and any(-4<=minute-slot<=15 for slot in slots)),None)
    if slot_league:
        if slot_league in candidates:
            return slot_league,"name_time"
        # Schedule is the primary fallback requested by the club.
        # Contradictory/unknown names are explicitly provisional.
        return slot_league,"time_only"
    if len(candidates)==1:
        return next(iter(candidates)),"name"
    return None,None

def classify_pending(c):
    index = league_team_index()
    archived_rows=archive_results()
    evidence={history_key(m):m for m in archived_rows if m.get("league_origin")=="reference"}
    rows = c.execute("SELECT id,opponent,played_at,home_goals,away_goals,league,league_origin,raw FROM matches WHERE ((league IS NULL OR league='') AND COALESCE(league_origin,'')!='manual') OR league_origin IN ('time_only','name','name_time')").fetchall()
    count = 0
    for row in rows:
        try: raw=json.loads(row["raw"] or "{}")
        except (ValueError,TypeError): raw={}
        known=evidence.get(history_key(dict(row)))
        league,origin = (known["league"],"reference") if known else infer_league(row["opponent"],row["played_at"],index,raw,archived_rows)
        if league and (league!=row["league"] or origin!=row["league_origin"]):
            count += c.execute("UPDATE matches SET league=?,league_origin=? WHERE id=? AND COALESCE(league_origin,'')!='manual'",(league,origin,row["id"])).rowcount
    return count

# Apply this specific roster refresh only once, without replacing the roster or
# changing any existing player's role, dorsal, or unrelated settings.
def apply_roster_refresh_20261229(c):
    marker = c.execute("INSERT OR IGNORE INTO roster_migrations(name) VALUES('roster_refresh_20261229')")
    if not marker.rowcount:
        return
    players = json.loads(c.execute("SELECT players FROM roster_state WHERE id=1").fetchone()[0])
    portraits = {
        ("ADRIAN", "1"): "adrian-gk",
        ("PENSUKU", "19"): "pensuku",
        ("PENSU", "19"): "pensuku",
        ("MANUEL", "18"): "manuel",
        ("CHOMIN", "16"): "txom1n",
        ("TXOMIN", "16"): "txom1n",
        ("TXOM1N", "16"): "txom1n",
        ("ARIDAY", "15"): "ariday",
        ("LUIS", "79"): "luis",
    }
    for p in players:
        name, number = str(p[0]).strip().upper(), str(p[2])
        filename = portraits.get((name, number))
        if not filename:
            continue
        if filename == "txom1n":
            p[0] = "TXOM1N"
        p[3:4] = [f"/players/{filename}-20261229.webp"]
    for name, number, filename in (("ARIDAY", "15", "ariday"), ("LUIS", "79", "luis")):
        if not any(str(p[0]).strip().upper() == name or str(p[2]) == number for p in players):
            players.append([name, "DFC", number, f"/players/{filename}-20261229.webp"])
    c.execute("UPDATE roster_state SET players=? WHERE id=1", (json.dumps(players),))

def apply_elliot_portrait_20261229(c):
    marker = c.execute("INSERT OR IGNORE INTO roster_migrations(name) VALUES('elliot_portrait_20261229')")
    if not marker.rowcount:
        return
    players = json.loads(c.execute("SELECT players FROM roster_state WHERE id=1").fetchone()[0])
    for p in players:
        if str(p[0]).strip().upper() == "ELLIOT" and str(p[2]) == "11":
            p[3:4] = ["/players/elliot-20261229.webp"]
            c.execute("UPDATE roster_state SET players=? WHERE id=1", (json.dumps(players),))
            break

def conn():
    Path(DB).parent.mkdir(parents=True,exist_ok=True)
    from database import connect
    c=connect(DB)
    c.execute("PRAGMA busy_timeout=30000")
    c.execute("PRAGMA synchronous=FULL")
    c.row_factory=sqlite3.Row
    c.execute("CREATE TABLE IF NOT EXISTS matches (id TEXT PRIMARY KEY, played_at TEXT, opponent TEXT, home_goals INTEGER, away_goals INTEGER, league TEXT, raw TEXT)")
    if "league_origin" not in {row[1] for row in c.execute("PRAGMA table_info(matches)")}:
        try: c.execute("ALTER TABLE matches ADD COLUMN league_origin TEXT")
        except sqlite3.OperationalError:
            if "league_origin" not in {row[1] for row in c.execute("PRAGMA table_info(matches)")}: raise
    c.execute("CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, salt TEXT NOT NULL, password_hash TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS roster_state (id INTEGER PRIMARY KEY CHECK(id=1), players TEXT NOT NULL)")
    c.execute("INSERT OR IGNORE INTO roster_state(id,players) VALUES(1,?)",(json.dumps(DEFAULT_ROSTER),))
    c.execute("CREATE TABLE IF NOT EXISTS roster_portraits (id TEXT PRIMARY KEY, image BLOB NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS roster_migrations (name TEXT PRIMARY KEY)")
    marker=c.execute("INSERT OR IGNORE INTO roster_migrations(name) VALUES('remove_saul_20261207')")
    if marker.rowcount:
        roster=json.loads(c.execute("SELECT players FROM roster_state WHERE id=1").fetchone()[0])
        roster=[p for p in roster if not (len(p)>=3 and str(p[0]).strip().upper() in {"SAUL","SAÚL"} and str(p[2])=="33")]
        c.execute("UPDATE roster_state SET players=? WHERE id=1",(json.dumps(roster),))
    apply_roster_refresh_20261229(c)
    apply_elliot_portrait_20261229(c)
    c.commit()
    return c
def signature(value):
    secret=_SESSION_KEY
    return hmac.new(secret.encode(),value.encode(),hashlib.sha256).hexdigest()
def authorized(req):
    token=req.cookies.get("intocables_admin","")
    try:
        stamp,mac=token.split(".",1)
        return int(stamp)>time.time() and hmac.compare_digest(signature(stamp),mac)
    except (ValueError,TypeError):return False
def guard(req):
    if not authorized(req):raise HTTPException(401,"Acceso de administrador requerido")
def page(content, section=None):
    if section is not None:
        from admin_ui import shell
        return HTMLResponse(shell(content, section), headers={"Cache-Control": "no-store"})
    return HTMLResponse("""<!doctype html><html lang="es"><head><meta name="viewport" content="width=device-width,initial-scale=1"><meta charset="utf-8"><title>Los Intocables · Control Center</title><style>
    *{box-sizing:border-box}body{background:#0b0c10;color:#f5f5f6;font:14px system-ui,sans-serif;margin:0}a{color:#e8c479;text-decoration:none}a:hover{text-decoration:underline}button,input,select,textarea{font:inherit}button,a,input,select,summary{outline-offset:4px}main{max-width:1180px;margin:auto;padding:28px 20px 60px}.admin-top{border-bottom:1px solid #ffffff15;background:#101116}.admin-top-inner{max-width:1180px;margin:auto;padding:16px 20px;display:flex;align-items:center;gap:12px}.admin-mark{display:grid;place-items:center;width:40px;height:40px;border:1px solid #d5b36c;border-radius:10px;color:#e8c479;font-weight:900}.admin-brand{font-weight:900;letter-spacing:1px}.admin-brand small{display:block;color:#a6a6af;font-size:10px;letter-spacing:2px;margin-top:3px}.admin-top a{margin-left:auto;font-size:12px}h1{font-size:clamp(25px,4vw,36px);margin:0 0 8px;letter-spacing:-1px}h2,h3{margin-top:0}p{line-height:1.55}small{color:#aaaab5}article{background:#15171e;border:1px solid #ffffff15;border-radius:12px;padding:18px;margin:12px 0}input,select,button,textarea{padding:10px 12px;border-radius:8px;border:1px solid #ffffff26;background:#20232b;color:#fff;max-width:100%}button{background:#dfbd78;color:#17130a;border:0;cursor:pointer;font-weight:750}button:hover{background:#f2d69b}form{display:flex;gap:9px;flex-wrap:wrap;align-items:center}.admin-intro{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:24px}.admin-intro p{color:#a6a6af;margin:0}.admin-out{font-size:12px;color:#aaa}.admin-actions{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:20px 0 28px}.admin-tile{min-width:0;background:linear-gradient(145deg,#1d2027,#14161b);border:1px solid #ffffff19;border-radius:13px;padding:20px;color:white;display:flex;flex-direction:column;gap:10px;min-height:145px;text-decoration:none}.admin-tile:hover{border-color:#e8c479;text-decoration:none}.admin-tile .tag{color:#e8c479;letter-spacing:1.5px;font-size:10px;font-weight:800}.admin-tile strong{font-size:20px}.admin-tile p{margin:0;color:#a7a7b3;font-size:12px}.admin-tile span:last-child{margin-top:auto;color:#e8c479;font-size:12px;font-weight:800}.admin-fold{border:1px solid #ffffff20;background:#14161b;border-radius:12px;margin-top:14px;overflow:hidden}.admin-fold summary{display:flex;gap:14px;align-items:center;cursor:pointer;padding:18px 20px;list-style:none}.admin-fold summary::-webkit-details-marker{display:none}.admin-fold summary::after{content:"+";font-size:24px;color:#e8c479;margin-left:auto}.admin-fold[open] summary::after{content:"−"}.admin-fold summary strong{font-size:16px}.admin-fold summary small{display:block;margin-top:4px}.admin-count{background:#272931;color:#ddd;padding:5px 9px;border-radius:6px;font-size:11px;white-space:nowrap}.admin-fold-body{padding:16px;border-top:1px solid #ffffff14}.admin-toolbar{display:flex;gap:8px;flex-wrap:wrap;margin:15px 0}.admin-toolbar input{flex:1;min-width:160px}.admin-match{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,280px);align-items:center;gap:12px;border:1px solid #ffffff12;background:#1a1c23;border-radius:9px;padding:12px;margin:7px 0}.admin-match[hidden]{display:none}.admin-match strong{overflow-wrap:anywhere;display:block;margin-bottom:4px}.admin-match .score{font-size:20px;font-weight:900;white-space:nowrap}.admin-match form{justify-content:flex-end}.admin-match form select{flex:1;min-width:100px;font-size:12px}.admin-match form button{font-size:12px}.admin-note{color:#a8a8b1;font-size:12px;margin-top:0}.admin-tools{display:flex;gap:12px;flex-wrap:wrap;align-items:center}.admin-empty{color:#aaa;padding:12px}@media(max-width:640px){main{padding:20px 12px 40px}.admin-top-inner{padding:12px}.admin-actions{grid-template-columns:1fr 1fr;gap:8px}.admin-tile{padding:12px;min-height:125px}.admin-tile strong{font-size:16px}.admin-fold summary{padding:15px 12px}.admin-fold-body{padding:10px}.admin-match{grid-template-columns:minmax(0,1fr) auto}.admin-match form{grid-column:1/-1}.admin-match form select{width:auto}.admin-intro h1{font-size:28px}}
    body{background:radial-gradient(ellipse at 85% 0%,#39302266,transparent 40%),#0b0d12;color:#f6f2e9}.admin-top{background:#0b0d12e8;backdrop-filter:blur(15px)}main{padding-top:44px}h1{font-size:clamp(32px,5vw,52px);font-weight:850;letter-spacing:-.045em}h2{letter-spacing:-.025em}article,.admin-tile,.admin-fold{border-radius:22px;background:linear-gradient(145deg,#20242e,#14171e);border-color:#e7c78025;box-shadow:0 12px 30px #0002}article{padding:clamp(18px,3vw,30px)}.admin-tile{min-height:180px;padding:24px;transition:transform .2s,border-color .2s}.admin-tile:hover{transform:translateY(-3px)}.admin-tile strong{font-size:24px;letter-spacing:-.035em}.admin-mark{border-radius:50%;background:#e7c78016}button{border-radius:30px;padding:12px 20px;background:#e7c780}input,select,textarea{border-radius:12px;background:#0d1017;padding:12px}.admin-match{border-radius:15px}.admin-fold summary{padding:22px}.admin-intro{margin-bottom:32px}@media(max-width:640px){.admin-tile{min-height:145px;padding:14px}.admin-tile strong{font-size:18px}main{padding-top:24px}.admin-fold summary{padding:15px}}@media(prefers-reduced-motion:reduce){.admin-tile{transition:none}}
    .admin-top-inner{flex-wrap:wrap}.admin-top-inner .admin-home{display:flex;align-items:center;gap:12px;margin:0;color:#f6f2e9}.admin-top-inner .club-return-nav{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-left:auto}.admin-top-inner .club-return-nav a{margin:0;padding:9px 11px;border:1px solid #e7c78028;border-radius:8px;color:#ebd5a5;font-size:13px;font-weight:650;white-space:nowrap}.admin-top-inner .club-return-nav a:hover,.admin-top-inner .club-return-nav a:focus-visible{background:#e7c7801a;text-decoration:none;border-color:#e7c780}.admin-top-inner .club-return-nav .draft-return{background:#e7c780;color:#17130a;border-color:#e7c780}.admin-top-inner .club-return-nav .draft-return:hover{background:#f6d894;color:#17130a}@media(max-width:720px){.admin-top-inner .club-return-nav{margin-left:0;width:100%;gap:5px}.admin-top-inner .club-return-nav a{padding:9px 10px}}
    </style></head><body><header class="admin-top"><div class="admin-top-inner"><a class="admin-home" href="/" aria-label="Volver al inicio"><div class="admin-mark">LI</div><div class="admin-brand">LOS INTOCABLES FC<small>CLUBES PRO</small></div></a><nav class="club-return-nav" aria-label="Navegación principal"><a href="/">Inicio</a><a class="draft-return" href="/?page=draft">Draft</a><a href="/?page=relampagos">Relámpagos</a><a href="/perfil">Mi perfil</a><a href="/?page=intos">INTOS</a><a href="/?page=tienda">Tienda</a></nav></div></header><main>"""+content+"</main></body></html>")
@router.get("/admin",response_class=HTMLResponse)
def panel(req:Request):
    if not authorized(req):
        return page('<article><h1>Acceso de administrador</h1><p>Acceso privado al panel de control.</p><form method="post" action="/admin/login"><label>Usuario<input name="username" required autocomplete="username"></label><label>Contraseña<input name="password" type="password" required autocomplete="current-password"></label><button>Entrar</button></form></article>', section='login')
    with conn() as c:
        classify_pending(c)
        rows=c.execute("SELECT * FROM matches ORDER BY played_at DESC").fetchall()
    pending=sum(not r["league"] for r in rows)
    from admin_ui import dashboard
    parts=[dashboard(len(rows), pending),
        '<details class="admin-fold" id="partidos"><summary><div><strong>Partidos importados</strong><small>Consulta y corrige la competición de cada encuentro.</small></div><span class="admin-count">'+str(len(rows))+' partidos</span></summary><div class="admin-fold-body"><p class="admin-note">Clasificación automática por rival y horario de Madrid. Los cambios manuales se respetan.</p><div class="admin-tools"><form method="post" action="/admin/refresh"><button>Actualizar partidos FC 27</button></form><a href="/api/matches/import/status">Estado de importación ↗</a></div><div class="admin-toolbar"><input id="match-search" type="search" placeholder="Buscar rival…" aria-label="Buscar rival"><select id="match-league" aria-label="Filtrar por liga"><option value="all">Todas las ligas</option><option value="classified">Clasificados</option><option value="">Sin clasificar</option>'+''.join('<option value="'+k+'">'+v+'</option>' for k,v in LEAGUES.items())+'</select></div><small id="match-count"></small>']
    for r in rows:
        origin={"name":"Automática: rival","name_time":"Automática: rival y hora","time_only":"Provisional: solo horario","manual":"Manual","reference":"Referencia de competición"}.get(r["league_origin"],"Guardada" if r["league"] else "Pendiente")
        opts='<option value="">Sin clasificar</option>'+''.join('<option value="'+k+'"'+(' selected' if r["league"]==k else '')+'>'+v+'</option>' for k,v in LEAGUES.items())
        parts.append('<div class="admin-match" data-team="'+html.escape(r["opponent"] or "Rival desconocido",quote=True)+'" data-league="'+html.escape(r["league"] or "",quote=True)+'"><div><strong>'+html.escape(r["opponent"] or "Rival desconocido")+'</strong><small>'+html.escape(origin)+' · '+html.escape(r["played_at"] or "")+'</small></div><div class="score">'+html.escape(str(r["home_goals"] if r["home_goals"] is not None else "—"))+' : '+html.escape(str(r["away_goals"] if r["away_goals"] is not None else "—"))+'</div><form method="post" action="/admin/assign"><input type="hidden" name="match_id" value="'+html.escape(r["id"],quote=True)+'"><select name="league" aria-label="Competición">'+opts+'</select><button>Guardar</button></form></div>')
    if not rows:parts.append('<div class="admin-empty">No hay partidos importados todavía.</div>')
    parts.append("""</div></details><script>
    (()=>{const fold=document.getElementById('partidos'),q=document.getElementById('match-search'),league=document.getElementById('match-league'),count=document.getElementById('match-count'),rows=Array.from(document.querySelectorAll('.admin-match'));function filter(){let n=0;for(const row of rows){const yes=row.dataset.team.toLocaleLowerCase().includes(q.value.trim().toLocaleLowerCase())&&(league.value==='all'||(league.value==='classified'?Boolean(row.dataset.league):row.dataset.league===league.value));row.hidden=!yes;if(yes)n++;}count.textContent=n+' de '+rows.length+' partidos';}q.addEventListener('input',filter);league.addEventListener('change',filter);document.querySelectorAll('a[href="#partidos"],a[href="/admin#partidos"]').forEach(link=>link.addEventListener('click',()=>{fold.open=true;q.value='';league.value=link.dataset.matchFilter==='pending'?'':link.dataset.matchFilter==='classified'?'classified':'all';filter();}));if(location.hash==='#partidos')fold.open=true;filter();})();
    </script>""")
    return page(''.join(parts), section='dashboard')
@router.post("/admin/login")
async def login(req:Request):
    from urllib.parse import parse_qs
    data=parse_qs((await req.body()).decode())
    user=data.get("username",[""])[0];password=data.get("password",[""])[0]
    if not (hmac.compare_digest(user.strip().lower(),"admin") and valid_admin_password(password)):
        return HTMLResponse("Credenciales incorrectas o administrador sin configurar. <a href='/admin'>Volver</a>",status_code=401)
    expiry=str(int(time.time()+8*3600))
    resp=RedirectResponse("/admin",status_code=303)
    resp.set_cookie("intocables_admin",expiry+"."+signature(expiry),httponly=True,secure=True,samesite="lax",max_age=28800)
    return resp
@router.get("/admin/logout")
def logout():
    resp=RedirectResponse("/admin",status_code=303);resp.delete_cookie("intocables_admin");return resp
@router.post("/admin/assign")
async def assign(req:Request):
    from urllib.parse import parse_qs
    guard(req);d=parse_qs((await req.body()).decode())
    mid=d.get("match_id",[""])[0];league=d.get("league",[""])[0]
    if league and league not in LEAGUES:raise HTTPException(400,"Liga no válida")
    with conn() as c:
        cur=c.execute("UPDATE matches SET league=?,league_origin=\'manual\' WHERE id=?",(league or None,mid))
        if not cur.rowcount:raise HTTPException(404,"Partido desconocido")
    return RedirectResponse("/admin",status_code=303)
class MatchIn(BaseModel):
    id:str
    played_at:str|None=None
    opponent:str|None=None
    home_goals:int|None=None
    away_goals:int|None=None
    raw:dict|None=None
@router.post("/api/matches/import")
def import_matches(matches:list[MatchIn],req:Request):
    key=os.getenv("SYNC_ADMIN_TOKEN","")
    if not key or not hmac.compare_digest(req.headers.get("authorization",""),"Bearer "+key):raise HTTPException(403,"Sin autorización")
    if len(matches)>100:raise HTTPException(400,"Máximo 100 partidos por lote")
    with conn() as c:
        for m in matches:
            if not m.id or len(m.id)>200:raise HTTPException(400,"ID inválido")
            c.execute("""INSERT INTO matches(id,played_at,opponent,home_goals,away_goals,raw) VALUES(?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET played_at=excluded.played_at,opponent=excluded.opponent,home_goals=excluded.home_goals,away_goals=excluded.away_goals,raw=excluded.raw""",(m.id,m.played_at,m.opponent,m.home_goals,m.away_goals,json.dumps(m.raw or {})))
        assigned=classify_pending(c)
    return {"imported":len(matches),"auto_classified":assigned}
@router.get("/api/matches")
def public_matches():
    with conn() as c:
        classify_pending(c)
        rows=c.execute("SELECT id,played_at,opponent,home_goals,away_goals,league,league_origin FROM matches ORDER BY played_at DESC").fetchall()
    merged=merge_match_history([dict(r) for r in rows])
    return {"leagues":LEAGUES,"matches":[{k:v for k,v in m.items() if k!="details"} for m in merged if m.get("league")]}

@router.post("/admin/refresh")
async def admin_refresh(req:Request):
    guard(req)
    from fc27_importer import sync_matches
    await sync_matches()
    return RedirectResponse("/admin",status_code=303)

def hash_password(password,salt):
    return hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),260000).hex()
def user_session(username):
    expiry=str(int(time.time()+8*3600))
    value=expiry+":"+username
    return value+"."+signature(value)
def session_user(req):
    token=req.cookies.get("intocables_user","")
    try:
        value,mac=token.rsplit(".",1)
        expiry,username=value.split(":",1)
        if int(expiry)>time.time() and hmac.compare_digest(signature(value),mac):
            return username
    except (ValueError,TypeError):pass
    return None
_RETURN_PAGES = frozenset({"noticias","logros","rendimiento","historial","competiciones","clasificaciones","partidos","relampagos","draft","intos","tienda","plantilla","alineacion"})
def login_destination(value=""):
    if value in ("/", "/perfil"):
        return value
    if isinstance(value,str):
        if value.startswith("/?page=") and value[7:] in _RETURN_PAGES:
            return value
        if re.fullmatch(r"/relampagos/partido/[A-Za-z0-9_-]{1,128}/-?\d{1,4}/\d{1,4}/\d{1,4}",value):
            return value
    return "/"

def auth_page(message="", mode="login", return_to=""):
    alert='<p role="alert" class="auth-error">'+html.escape(message)+'</p>' if message else ''
    next_field='<input type="hidden" name="next" value="'+html.escape(login_destination(return_to),quote=True)+'">'
    return page("""<style>.auth-shell{max-width:440px;margin:clamp(20px,7vh,80px) auto}.auth-shell article{padding:32px}.auth-shell h1{font-size:36px}.auth-shell form{display:grid;gap:14px}.auth-shell label{display:grid;gap:6px;color:#ddd}.auth-shell input{width:100%}.auth-tabs{display:flex;gap:8px;margin:24px 0}.auth-tabs button{flex:1;background:#242833;color:#eee}.auth-tabs button[aria-selected=true]{background:#e7c780;color:#15110c}.auth-error{color:#ffb1a6}.auth-shell [hidden]{display:none!important}.auth-shell small{line-height:1.5}</style><div class="auth-shell"><a href="/">← Volver a la web</a><article><small>LOS INTOCABLES FC · CLUBES PRO</small><h1>Tu cuenta.</h1><p>Una cuenta para acceder al Draft, Relámpagos, INTOS y tu perfil. Vincular un club es opcional, solo si quieres gestionar sus partidos como capitán.</p><div class="auth-tabs"><button type="button" id="login-tab" onclick="switchAuth('login')">Iniciar sesión</button><button type="button" id="register-tab" onclick="switchAuth('register')">Crear usuario</button></div>"""+alert+"""<form id="login-form" method="post" action="/login">"""+next_field+"""<label>Usuario<input name="username" required maxlength="32" autocomplete="username"></label><label>Contraseña<input name="password" type="password" required autocomplete="current-password"></label><button>Iniciar sesión →</button></form><form id="register-form" method="post" action="/register" hidden><label>Usuario<input name="username" required minlength="3" maxlength="32" autocomplete="username"></label><label>Contraseña<input name="password" type="password" minlength="8" maxlength="256" required autocomplete="new-password"></label><small>Con 8 caracteres es suficiente. Puedes usar más si quieres.</small><button>Crear mi cuenta →</button></form></article></div><script>function switchAuth(mode){for(const k of ['login','register']){document.getElementById(k+'-form').hidden=k!==mode;document.getElementById(k+'-tab').setAttribute('aria-selected',String(k===mode))}}switchAuth('"""+("register" if mode=="register" else "login")+"""');</script>""")
@router.get("/login")
def login_page(req:Request, next:str=""):
    user=session_user(req)
    if user:return RedirectResponse("/admin" if user=="admin" else login_destination(next),status_code=303)
    return auth_page(return_to=next)
@router.post("/login")
async def user_login(req:Request):
    from urllib.parse import parse_qs
    d=parse_qs((await req.body()).decode())
    username=d.get("username",[""])[0].strip().lower()
    password=d.get("password",[""])[0]
    destination=login_destination(d.get("next",[""])[0])
    if username=="admin":
        if not valid_admin_password(password):
            return auth_page("Usuario o contraseña incorrectos",return_to=destination)
        expiry=str(int(time.time()+8*3600))
        resp=RedirectResponse("/admin",status_code=303)
        resp.set_cookie("intocables_admin",expiry+"."+signature(expiry),httponly=True,secure=True,samesite="lax",max_age=28800)
    else:
        with conn() as c:
            user=c.execute("SELECT salt,password_hash FROM users WHERE username=?",(username,)).fetchone()
        if not user or not hmac.compare_digest(hash_password(password,user["salt"]),user["password_hash"]):
            return auth_page("Usuario o contraseña incorrectos",return_to=destination)
        resp=RedirectResponse(destination,status_code=303)
    resp.set_cookie("intocables_user",user_session(username),httponly=True,secure=True,samesite="lax",max_age=28800)
    return resp
@router.post("/register")
async def register(req:Request):
    import re
    from urllib.parse import parse_qs
    d=parse_qs((await req.body()).decode())
    username=d.get("username",[""])[0].strip().lower()
    password=d.get("password",[""])[0]
    if not re.fullmatch(r"[a-z0-9_-]{3,32}",username) or username=="admin" or len(password)<8 or len(password)>256:
        return auth_page("Usa un usuario de 3 a 32 caracteres y una contraseña de al menos 8 caracteres", "register")
    salt=secrets.token_hex(16)
    try:
        with conn() as c:c.execute("INSERT INTO users(username,salt,password_hash) VALUES(?,?,?)",(username,salt,hash_password(password,salt)))
    except sqlite3.IntegrityError:return auth_page("Ese usuario ya existe", "register")
    resp=RedirectResponse("/",status_code=303)
    resp.set_cookie("intocables_user",user_session(username),httponly=True,secure=True,samesite="lax",max_age=28800)
    return resp

# Independent display-only schedule. Never call the draft engine or its actions:
# this table lives in the club DB and is keyed by the displayed draft edition.
class DraftCountdownInput(BaseModel):
    edition: int = Field(ge=1,le=1_000_000)
    localTime: str = Field(max_length=16)

def countdown_epoch(local_time):
    if not local_time:
        return None
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}",local_time):
        raise HTTPException(400,"Introduce una fecha y hora válidas de Madrid.")
    try:
        dt=datetime.fromisoformat(local_time)
        if not 2000<=dt.year<=2100:raise ValueError()
        tz=ZoneInfo("Europe/Madrid")
        first=dt.replace(tzinfo=tz,fold=0)
        second=dt.replace(tzinfo=tz,fold=1)
        if first.utcoffset()!=second.utcoffset() or first.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None)!=dt:
            raise ValueError()
        return int(first.timestamp()*1000)
    except ValueError:
        raise HTTPException(400,"Fecha u hora no válida o ambigua en Madrid. Elige otra hora.")

def countdown_db():
    from database import connect
    Path(DB).parent.mkdir(parents=True,exist_ok=True)
    c=connect(DB)
    try:
        c.execute("CREATE TABLE IF NOT EXISTS draft_display_schedule (edition INTEGER PRIMARY KEY, local_time TEXT NOT NULL, starts_at BIGINT)")
        return c
    except Exception:
        c.close()
        raise

@router.get("/api/draft-countdown")
def public_draft_countdown(edition:int):
    if not 1<=edition<=1_000_000:raise HTTPException(400,"Edición inválida.")
    with closing(countdown_db()) as c,c:
        row=c.execute("SELECT local_time,starts_at FROM draft_display_schedule WHERE edition=?",(edition,)).fetchone()
    return JSONResponse({"edition":edition,"localTime":row[0] if row else "", "startsAt":row[1] if row else None},headers={"Cache-Control":"no-store"})

@router.post("/api/draft-countdown")
def save_draft_countdown(data:DraftCountdownInput, req:Request):
    guard(req)
    if req.headers.get("origin")!="https://"+req.headers.get("host",""):
        raise HTTPException(403,"Origen no autorizado.")
    starts_at=countdown_epoch(data.localTime)
    if starts_at is not None and starts_at<=int(time.time()*1000):
        raise HTTPException(400,"La hora prevista debe estar en el futuro.")
    with closing(countdown_db()) as c,c:
        c.execute("INSERT INTO draft_display_schedule(edition,local_time,starts_at) VALUES(?,?,?) ON CONFLICT(edition) DO UPDATE SET local_time=excluded.local_time,starts_at=excluded.starts_at",(data.edition,data.localTime,starts_at))
    return JSONResponse({"edition":data.edition,"localTime":data.localTime,"startsAt":starts_at},headers={"Cache-Control":"no-store"})

@router.get("/api/auth/me")
def current_user(req:Request):
    username=session_user(req)
    is_admin=authorized(req)
    return {"logged_in":bool(username) or is_admin,"username":username or ("admin" if is_admin else None),"is_admin":is_admin}
@router.get("/logout")
def user_logout():
    resp=RedirectResponse("/",status_code=303)
    resp.delete_cookie("intocables_user")
    resp.delete_cookie("intocables_admin")
    return resp

@router.get("/api/matches/detailed")
def detailed_matches():
    with conn() as c:
        classify_pending(c)
        rows=c.execute("SELECT id,played_at,opponent,home_goals,away_goals,league,league_origin,raw FROM matches ORDER BY played_at DESC").fetchall()
    matches=[]
    for r in rows:
        item=dict(r)
        try:item["details"]=json.loads(item.pop("raw") or "{}")
        except (ValueError,TypeError):item["details"]={}
        matches.append(item)
    merged=merge_match_history(matches)
    return {"leagues":LEAGUES,"matches":merged,"history_count":len(merged),"archive_count":sum(bool(m.get("details",{}).get("archive")) for m in merged)}

POSITIONS = ("POR","DFC","LI","LD","LAT","CAI","CAD","CAR","MCD","MC","MCO","MI","MD","EI","ED","SD","DC")
def roster_read(c):
    players = json.loads(c.execute("SELECT players FROM roster_state WHERE id=1").fetchone()[0])
    fixes = {("JONATHAN","23","CAD"):"DFC", ("JACK","99","CAD"):"LI", ("JACK","99","LD"):"LI", ("PENSUKU","19","CAI"):"LD", ("PENSUKU","19","LI"):"LD", ("MANUEL","18","CAR"):"LD", ("MANUEL","18","LAT"):"LD"}
    changed = False
    for p in players:
        new_pos = fixes.get((str(p[0]).upper(),str(p[2]),p[1]))
        if new_pos:
            p[1] = new_pos
            changed = True
    for p in players:
        if str(p[0]).strip().upper() in {"CHOMIN", "TXOMIN"} and str(p[2])=="16":
            p[0]="TXOM1N"
            changed=True
    for new_player in (["TXOM1N","MC","16","/players/txom1n-20261229.webp"], ["EXPO","DC","7","none"]):
        if not any(str(p[0]).upper()==new_player[0] or str(p[2])==new_player[2] for p in players):
            players.append(new_player)
            changed = True
    if changed:
        c.execute("UPDATE roster_state SET players=? WHERE id=1",(json.dumps(players),))
    return players

def roster_photo(p):
    if len(p)>3:
        return p[3] if p[3]!="none" else ""
    keys={"1":"adrian-gk","20":"gerard","14":"adrian","4":"ismael","5":"parrita","24":"lito","23":"jonathan","99":"jack","18":"manuel","29":"loren","21":"marc","11":"elliot","10":"brian","12":"eric","19":"pensuku"}
    key=keys.get(p[2])
    if not key or p[0].lower() not in {key, "adrian" if key=="adrian-gk" else key, "pensu" if key=="pensuku" else key}: return ""
    return "/players/"+key+(".jpg" if key=="pensuku" else ".png")

@router.get("/api/roster")
def public_roster():
    with conn() as c: return {"players":roster_read(c),"roster_schema":2}

@router.get("/api/roster/portrait/{key}")
def public_portrait(key:str):
    from fastapi.responses import Response
    if len(key)!=32 or any(ch not in "0123456789abcdef" for ch in key): raise HTTPException(404)
    with conn() as c:
        row=c.execute("SELECT image FROM roster_portraits WHERE id=?",(key,)).fetchone()
        if not row: raise HTTPException(404)
        return Response(row[0],media_type="image/jpeg",headers={"Cache-Control":"public,max-age=86400","X-Content-Type-Options":"nosniff"})

def roster_guard(req):
    guard(req)
    origin=req.headers.get("origin")
    if origin and origin not in {"https://losintocablesfc.pages.dev","https://los-intocables.onrender.com","https://p01--los-intocables-fc--rms4yk6fyczc.code.run"}:
        raise HTTPException(403,"Origen no autorizado")

def roster_options(selected=""):
    return "".join('<option value="'+p+'"'+(" selected" if p==selected else "")+'>'+p+'</option>' for p in POSITIONS)

def roster_fields(name="",pos="",num=""):
    esc=lambda v:html.escape(str(v),quote=True)
    return '<label>Nombre<br><input name="name" required maxlength="40" value="'+esc(name)+'" placeholder="Nombre"></label><label>Posición<br><select name="position">'+roster_options(pos)+'</select></label><label>Dorsal<br><input name="number" type="number" min="0" max="99" required value="'+esc(num)+'" placeholder="Dorsal" style="width:80px"></label><label>Foto (JPG, PNG o WebP)<br><input name="photo" type="file" accept="image/jpeg,image/png,image/webp" style="max-width:250px"></label>'

@router.get("/admin/roster",response_class=HTMLResponse)
def roster_panel(req:Request):
    guard(req)
    with conn() as c: players=roster_read(c)
    parts=['<p><a href="/admin">← Panel de control</a> · <a href="/">Web</a></p><h2>Plantilla oficial · '+str(len(players))+' jugadores</h2><p>Añade, modifica o elimina jugadores. Puedes subir una foto desde el móvil o el ordenador. Los cambios se reflejan en la web y los estudios que usan la plantilla.</p><article><h3>Nuevo jugador</h3><form method="post" enctype="multipart/form-data" action="/admin/roster/add">'+roster_fields()+'<button>Añadir jugador</button></form></article>']
    for p in players:
        name,pos,num=p[:3]
        photo=roster_photo(p)
        esc=lambda v:html.escape(str(v),quote=True)
        preview='<img src="'+esc(photo)+'" alt="" style="width:76px;height:95px;object-fit:contain;float:right;border-radius:6px">' if photo else ''
        parts.append('<article>'+preview+'<h3>#'+esc(num)+' · '+esc(name)+'</h3><form method="post" enctype="multipart/form-data" action="/admin/roster/edit"><input type="hidden" name="old_number" value="'+esc(num)+'">'+roster_fields(name,pos,num)+'<label><input type="checkbox" name="clear_photo" value="1"> Quitar foto actual</label><button>Guardar cambios</button></form><hr style="border:0;border-top:1px solid #444;margin:15px 0"><form method="post" action="/admin/roster/remove"><input type="hidden" name="number" value="'+esc(num)+'"><label><input type="checkbox" name="confirm" value="1" required> Confirmar baja</label><button>Eliminar jugador</button></form></article>')
    return page("".join(parts), section="roster")

async def roster_parse(req):
    roster_guard(req)
    try:
        if int(req.headers.get("content-length","0"))>6_000_000: raise HTTPException(413,"Foto demasiado grande")
    except ValueError: raise HTTPException(400,"Petición inválida")
    return await req.form(max_files=1,max_fields=12)

async def roster_image(form):
    import io
    from PIL import Image, ImageOps
    photo=form.get("photo")
    if not getattr(photo,"filename",None): return None
    raw=await photo.read(5_000_001)
    if len(raw)>5_000_000: raise HTTPException(413,"Foto demasiado grande (máximo 5 MB)")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in {"JPEG","PNG","WEBP"} or im.width*im.height>16_000_000: raise ValueError()
            im=ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((720,900))
            out=io.BytesIO()
            im.save(out,format="JPEG",quality=86,optimize=True)
            return out.getvalue()
    except Exception: raise HTTPException(400,"La foto debe ser JPG, PNG o WebP válida")

async def roster_change(req,edit=False):
    form=await roster_parse(req)
    name=str(form.get("name","")).strip().upper()
    pos=str(form.get("position",""))
    try: number=str(int(str(form.get("number",""))))
    except ValueError: raise HTTPException(400,"Dorsal inválido")
    if not name or len(name)>40 or pos not in POSITIONS or not 0<=int(number)<=99: raise HTTPException(400,"Datos inválidos")
    old=str(form.get("old_number",""))
    image=await roster_image(form)
    with conn() as c:
        c.commit()
        c.execute("BEGIN IMMEDIATE")
        players=roster_read(c)
        idx=next((i for i,p in enumerate(players) if p[2]==old),-1) if edit else -1
        if edit and idx<0: raise HTTPException(404,"Jugador no encontrado")
        if any(p[2]==number and i!=idx for i,p in enumerate(players)): raise HTTPException(409,"Dorsal ocupado")
        item=[name,pos,number]
        if image:
            key=secrets.token_hex(16)
            c.execute("INSERT INTO roster_portraits(id,image) VALUES(?,?)",(key,image))
            item.append("/api/roster/portrait/"+key)
        elif form.get("clear_photo")=="1": item.append("none")
        elif edit:
            previous=roster_photo(players[idx])
            item.append(previous or "none")
        if edit: players[idx]=item
        else: players.append(item)
        c.execute("UPDATE roster_state SET players=? WHERE id=1",(json.dumps(players),))
    return RedirectResponse("/admin/roster",status_code=303)

@router.post("/admin/roster/add")
async def roster_add(req:Request):
    return await roster_change(req)

@router.post("/admin/roster/edit")
async def roster_edit(req:Request):
    return await roster_change(req,True)

@router.post("/admin/roster/remove")
async def roster_remove(req:Request):
    form=await roster_parse(req)
    number=str(form.get("number",""))
    if form.get("confirm")!="1": raise HTTPException(400,"Confirma la baja")
    with conn() as c:
        c.commit()
        c.execute("BEGIN IMMEDIATE")
        players=roster_read(c)
        if not any(p[2]==number for p in players): raise HTTPException(404,"Jugador no encontrado")
        c.execute("UPDATE roster_state SET players=? WHERE id=1",(json.dumps([p for p in players if p[2]!=number]),))
    return RedirectResponse("/admin/roster",status_code=303)

