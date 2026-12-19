"""Captain accounts, EA links and tournament synchronization."""
import asyncio, html, json, os, re, secrets, sqlite3, hmac
from contextlib import closing
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlencode, parse_qs
from urllib.request import Request as URLRequest, urlopen
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse
from admin_panel import conn, guard, page, session_user, hash_password, signature
from lightning import database, get_all, qualify, advance
router=APIRouter()
TZ=ZoneInfo("Europe/Madrid")
def esc(v): return html.escape(str(v if v is not None else ""),quote=True)
def db():
    c=database()
    c.execute("CREATE TABLE IF NOT EXISTS captain_links (username TEXT PRIMARY KEY, club_id TEXT NOT NULL, club_name TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0)")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS captain_approved_club ON captain_links(club_id) WHERE approved=1")
    c.execute("CREATE TABLE IF NOT EXISTS tournament_links (tournament TEXT, team TEXT, club_id TEXT, PRIMARY KEY(tournament,team), UNIQUE(tournament,club_id))")
    c.execute("CREATE TABLE IF NOT EXISTS ea_used (match_id TEXT PRIMARY KEY)")
    c.commit()
    return c
def ea_client():
    from fc_clubs_api import FC27API
    return FC27API(platform=os.getenv("EA_PLATFORM","common-gen5"),timeout=15,timezone="Europe/Madrid")
def ea(path,params):
    return ea_client().get_json(path,params)
def search(q):
    api=ea_client()
    rows=api.search_club_by_name(q.strip(),output="records",max_result_count=50)
    results={}
    for row in rows:
        cid=str(row.get("clubId") or row.get("id") or "")
        name=row.get("clubName") or row.get("name")
        if cid.isdigit() and name:results[cid]=str(name)
    return list(results.items())[:30]
def user(req):
    u=session_user(req)
    if not u or u=="admin": raise HTTPException(401,"Inicia sesión como capitán")
    with closing(db()) as c:
        if not c.execute("SELECT 1 FROM users WHERE username=?",(u,)).fetchone(): raise HTTPException(401)
    return u
def hidden(u): return '<input type="hidden" name="csrf" value="'+signature("captain-form:"+u)+'">'
async def form(req,u):
    body=await req.body()
    if len(body)>16000: raise HTTPException(413)
    f={k:v[0] for k,v in parse_qs(body.decode()).items()}
    if not hmac.compare_digest(f.get("csrf",""),signature("captain-form:"+u)): raise HTTPException(403)
    return f
@router.get("/perfil")
def profile(req:Request,q:str=""):
    if not session_user(req): return RedirectResponse("/login",303)
    if session_user(req)=="admin": return RedirectResponse("/admin",303)
    u=user(req)
    with closing(db()) as c:
        link=c.execute("SELECT * FROM captain_links WHERE username=?",(u,)).fetchone()
        assigned=c.execute("SELECT * FROM tournament_links WHERE club_id=?",(link["club_id"],)).fetchall() if link and link["approved"] else []
    s='<h1>Mi centro de competición</h1><p>Capitán · '+esc(u)+' · <a href="/logout">Cerrar sesión</a></p><article><h2>Vincular equipo de EA SPORTS</h2>'
    if link:s+='<p>'+esc(link["club_name"])+' · ID '+esc(link["club_id"])+' · '+("Aprobado" if link["approved"] else "Pendiente de aprobación")+'</p>'
    if not link or not link["approved"]:
        s+='<form method="get" action="/perfil"><input name="q" placeholder="Nombre del club de EA" maxlength="80" required value="'+esc(q)+'"><button>Buscar club</button></form>'
        if q.strip():
            try:
                results=search(q[:80])
                for cid,name in results:
                    s+='<form method="post" action="/perfil/vincular">'+hidden(u)+'<input type="hidden" name="id" value="'+esc(cid)+'"><input type="hidden" name="q" value="'+esc(q[:80])+'"><strong>'+esc(name)+' · '+esc(cid)+'</strong><button>Solicitar vinculación</button></form>'
                if not results:s+='<p>No se encontraron clubes.</p>'
            except Exception as exc:
                import logging
                logging.getLogger(__name__).exception("EA club search failed")
                status=getattr(exc,"status_code",None)
                s+='<p>EA no disponible ('+esc("HTTP "+str(status) if status else type(exc).__name__)+'). Vuelve a intentarlo.</p>'
    s+='</article><article><h2>Mis partidos</h2>'
    for t in get_all():
        teams={a["team"] for a in assigned if a["tournament"]==t["id"]}
        for m in fixtures(t):
            if m["a"] in teams or m["b"] in teams:
                s+='<p>'+esc(m["time"])+' · '+esc(m["a"])+' — '+esc(m["b"])+' · '+esc(m["score"] if m["score"] is not None else "Pendiente")+'</p>'
    return page(s+'</article>')
@router.post("/perfil/vincular")
async def link(req:Request):
    u=user(req);f=await form(req,u)
    try: results=dict(await asyncio.to_thread(search,f.get("q","")[:80]))
    except Exception: raise HTTPException(502,"EA no disponible")
    cid=f.get("id","")
    if cid not in results: raise HTTPException(400,"Club no encontrado")
    with closing(db()) as c,c:
        old=c.execute("SELECT approved FROM captain_links WHERE username=?",(u,)).fetchone()
        if old and old[0]:raise HTTPException(409,"Solicita al administrador cambiar tu club")
        c.execute("INSERT OR REPLACE INTO captain_links VALUES(?,?,?,0)",(u,cid,results[cid]))
    return RedirectResponse("/perfil",303)
@router.get("/admin/capitanes")
def admin(req:Request):
    guard(req)
    with closing(db()) as c:
        rows=c.execute("SELECT users.username,club_id,club_name,approved FROM users LEFT JOIN captain_links USING(username) ORDER BY users.username").fetchall()
        links=c.execute("SELECT * FROM tournament_links").fetchall()
    s='<p><a href="/admin">← Control Center</a></p><h1>Usuarios y verificaciones</h1><div class="admin-actions"><article><h2>'+str(len(rows))+'</h2>Usuarios</article><article><h2>'+str(sum(x["approved"]==1 for x in rows))+'</h2>Clubes aprobados</article></div><article><h2>Crear cuenta</h2><form method="post" action="/admin/capitanes/account">'+hidden("admin")+'<input name="username" required placeholder="Usuario"><input name="password" type="password" minlength="12" required placeholder="Contraseña"><button>Crear</button></form></article>'
    for x in rows:
        s+='<details class="admin-fold"><summary><strong>'+esc(x["username"])+'</strong><small>'+esc(x["club_name"] or "Sin club")+' · '+("Aprobado" if x["approved"] else "Pendiente")+'</small></summary><div class="admin-fold-body">'
        if x["club_id"]:
            s+='<form method="post" action="/admin/capitanes/approval">'+hidden("admin")+'<input type="hidden" name="username" value="'+esc(x["username"])+'"><button name="approved" value="'+("0" if x["approved"] else "1")+'">'+("Revocar" if x["approved"] else "Aprobar club")+'</button></form>'
        s+='</div></details>'
    s+='<article><h2>Asignar clubes a torneos</h2>'
    for t in get_all():
        s+='<details class="admin-fold"><summary>'+esc(t["name"])+'</summary><div class="admin-fold-body">'
        for team in t["teams"]:
            current=next((x["club_id"] for x in links if x["tournament"]==t["id"] and x["team"]==team),"")
            s+='<form method="post" action="/admin/capitanes/assign">'+hidden("admin")+'<input type="hidden" name="tournament" value="'+esc(t["id"])+'"><input type="hidden" name="team" value="'+esc(team)+'"><strong>'+esc(team)+'</strong><select name="club_id"><option value="">Sin asignar</option>'+''.join('<option value="'+esc(x["club_id"])+'"'+(' selected' if x["club_id"]==current else '')+'>'+esc(x["club_name"])+'</option>' for x in rows if x["approved"])+'</select><button>Guardar</button></form>'
        s+='</div></details>'
    return page(s+'</article><p><a href="/admin/relampagos">Gestionar resultados e incidencias →</a></p>')
@router.post("/admin/capitanes/account")
async def account(req:Request):
    guard(req);f=await form(req,"admin");u=f.get("username","").lower().strip();p=f.get("password","")
    if not re.fullmatch(r"[a-z0-9_-]{3,32}",u) or u=="admin" or not 12<=len(p)<=256:raise HTTPException(400,"Datos inválidos")
    salt=secrets.token_hex(16)
    try:
        with closing(db()) as c,c:c.execute("INSERT INTO users VALUES(?,?,?)",(u,salt,hash_password(p,salt)))
    except sqlite3.IntegrityError:raise HTTPException(409,"Usuario existente")
    return RedirectResponse("/admin/capitanes",303)
@router.post("/admin/capitanes/approval")
async def approval(req:Request):
    guard(req);f=await form(req,"admin")
    try:
        with closing(db()) as c,c:
            if f.get("approved")!="1":
                c.execute("DELETE FROM tournament_links WHERE club_id IN (SELECT club_id FROM captain_links WHERE username=?)",(f.get("username"),))
            c.execute("UPDATE captain_links SET approved=? WHERE username=?",(int(f.get("approved")=="1"),f.get("username")))
    except sqlite3.IntegrityError:raise HTTPException(409,"Club ya aprobado para otro capitán")
    return RedirectResponse("/admin/capitanes",303)
@router.post("/admin/capitanes/assign")
async def assign(req:Request):
    guard(req);f=await form(req,"admin");tid=f.get("tournament");team=f.get("team");cid=f.get("club_id")
    if not any(t["id"]==tid and team in t["teams"] for t in get_all()):raise HTTPException(400)
    try:
        with closing(db()) as c,c:
            if not cid:c.execute("DELETE FROM tournament_links WHERE tournament=? AND team=?",(tid,team))
            elif c.execute("SELECT 1 FROM captain_links WHERE club_id=? AND approved=1",(cid,)).fetchone():
                c.execute("INSERT INTO tournament_links VALUES(?,?,?) ON CONFLICT(tournament,team) DO UPDATE SET club_id=excluded.club_id",(tid,team,cid))
            else:raise HTTPException(400,"Club no aprobado")
    except sqlite3.IntegrityError:raise HTTPException(409,"Club ya asignado")
    return RedirectResponse("/admin/capitanes",303)
# One-time data repair for the 19 December tournament. The official EA club
# search and both opponents' friendly histories established these IDs.
# The displayed name "Los Paquetes FC" belongs to LOS PAQUETES CF (2664057),
# not the separate club named Los paquetes fC (2213020).
VERIFIED_DEC19_LINKS = {
    "CT Kronos": "649114", "Genesis FCL": "272926",
    "Los Intocables": "5360", "Los Paquetes FC": "2664057",
    "Shousha FC": "108624", "SD Feiraco": "122529",
    "Villazora FC": "17687", "Palmas United": "2413325",
}
def repair_verified_tournament_links():
    """Apply the explicitly verified club links once; never edit match payloads."""
    tid = "recup-20261219"
    with closing(db()) as c,c:
        c.execute("CREATE TABLE IF NOT EXISTS tournament_link_repairs (id TEXT PRIMARY KEY)")
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM tournament_link_repairs WHERE id=?",(tid,)).fetchone():
            return
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(tid,)).fetchone()
        if not row:
            return
        t=json.loads(row[0])
        if t.get("date")!="2026-12-19" or set(t.get("teams",[]))!=set(VERIFIED_DEC19_LINKS):
            return
        for team,cid in VERIFIED_DEC19_LINKS.items():
            current=c.execute("SELECT club_id FROM tournament_links WHERE tournament=? AND team=?",(tid,team)).fetchone()
            if current and not (team=="Los Paquetes FC" and current[0]=="2213020"):
                continue
            if c.execute("SELECT 1 FROM tournament_links WHERE tournament=? AND club_id=? AND team<>?",(tid,cid,team)).fetchone():
                continue
            c.execute("INSERT INTO tournament_links VALUES(?,?,?) ON CONFLICT(tournament,team) DO UPDATE SET club_id=excluded.club_id",(tid,team,cid))
        c.execute("INSERT INTO tournament_link_repairs VALUES(?)",(tid,))

def fixtures(t):
    return [m for day in t.get("league",[]) for m in day]+[m for cup in t.get("cups",[]) for day in cup["rounds"] for m in day]
def match_time(raw):
    if isinstance(raw,bool) or raw is None:
        raise ValueError("Invalid EA timestamp")
    if isinstance(raw,(int,float)) or str(raw).replace(".","",1).isdigit():
        value=float(raw)
        return datetime.fromtimestamp(value/1000 if value>1e11 else value,TZ)
    dt=datetime.fromisoformat(str(raw).replace("Z","+00:00"))
    if dt.tzinfo is None:
        raise ValueError("EA timestamp has no timezone")
    return dt.astimezone(TZ)

def candidates(rows,a,b,scheduled,margin,interval=20):
    out={}
    conflicting=set()
    for row in rows if isinstance(rows,list) else []:
        try:
            clubs={str(cid):club for cid,club in row["clubs"].items()}
            mid=str(row.get("matchId") or "").strip()
            if not mid or set(clubs)!={a,b}:continue
            # Explicit kickoff takes priority. EA friendlies usually only expose
            # timestamp, which can reflect completion rather than kickoff.
            # Accept that time only in the match slot plus the configured margin.
            raw=row.get("startTime") or row.get("kickoff")
            explicit=raw is not None
            dt=match_time(raw if explicit else row.get("timestamp"))
            delta=(dt-scheduled).total_seconds()
            if not -margin*60<=delta<=(margin if explicit else interval+margin)*60:continue
            score=[int(clubs[x]["goals"]) for x in (a,b)]
            if not all(0<=v<=99 for v in score):continue
            if mid in out and out[mid]!=score:conflicting.add(mid)
            out[mid]=score
        except (KeyError,ValueError,TypeError,AttributeError,OverflowError,OSError):continue
    return [(mid,score) for mid,score in out.items() if mid not in conflicting]

def sync_once(only=None):
    now=datetime.now(TZ); cache={}
    for snapshot in get_all():
        if "league" not in snapshot:continue
        with closing(db()) as c:
            links={r["team"]:r["club_id"] for r in c.execute("SELECT * FROM tournament_links WHERE tournament=?",(snapshot["id"],))}
        for m in fixtures(snapshot):
            if only and only!=(snapshot["id"],m["a"],m["b"],m["time"]):continue
            if m["score"] is not None or not m["a"] or not m["b"]:continue
            when=datetime.fromisoformat(m["time"]).replace(tzinfo=TZ)
            margin=min(10,max(7,int(snapshot.get("margin",7))))
            if now<when-timedelta(minutes=margin) or (not only and now>when+timedelta(hours=3)):continue
            a,b=links.get(m["a"]),links.get(m["b"])
            if not a or not b:continue
            for cid in (a,b):
                if cid not in cache:
                    try:
                        rows=ea("clubs/matches",{"clubIds":cid,"matchType":"friendlyMatch","maxResultCount":10})
                        cache[cid]=rows if isinstance(rows,list) else []
                    except Exception:
                        import logging
                        logging.getLogger(__name__).exception("EA tournament match lookup failed for club %s",cid)
                        cache[cid]=[]
            rows=cache[a]+cache[b]
            interval=min(120,max(10,int(snapshot.get("interval",20))))
            matches=candidates(rows,a,b,when,margin,interval)
            if len(matches)!=1:continue
            mid,score=matches[0]
            # If another scheduled fixture with this pairing also fits, the EA
            # match must stay pending so an organizer can distinguish the games.
            ambiguous=False
            for other in fixtures(snapshot):
                if other is m or {other["a"],other["b"]}!={m["a"],m["b"]}:continue
                other_when=datetime.fromisoformat(other["time"]).replace(tzinfo=TZ)
                if any(match_id==mid for match_id,_ in candidates(rows,a,b,other_when,margin,interval)):
                    ambiguous=True;break
            if ambiguous:continue
            with closing(db()) as c,c:
                c.execute("BEGIN IMMEDIATE")
                row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(snapshot["id"],)).fetchone()
                if not row:continue
                t=json.loads(row[0])
                target=next((x for x in fixtures(t) if x["a"]==m["a"] and x["b"]==m["b"] and x["time"]==m["time"]),None)
                if not target or target["score"] is not None:continue
                if any(target is x for cup in t["cups"] for day in cup["rounds"] for x in day) and score[0]==score[1]:continue
                if not c.execute("INSERT OR IGNORE INTO ea_used VALUES(?)",(mid,)).rowcount:continue
                target.update(score=score,source="EA",ea_match_id=mid)
                for cup in t["cups"]:
                    if any(target is x for day in cup["rounds"] for x in day):
                        target["winner"]=target["a"] if score[0]>score[1] else target["b"]
                        advance(cup["rounds"])
                qualify(t)
                c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
async def periodic():
    import logging
    repaired=False
    while True:
        try:
            if not repaired:
                await asyncio.to_thread(repair_verified_tournament_links)
                repaired=True
            await asyncio.to_thread(sync_once)
        except Exception:logging.exception("Tournament synchronization")
        await asyncio.sleep(60)

def match_context(c,req,tid,cup,r,i):
    row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(tid,)).fetchone()
    if not row:raise HTTPException(404)
    t=json.loads(row[0])
    try:
        if min(r,i)<0 or cup < -1:raise IndexError()
        rounds=t["league"] if cup==-1 else t["cups"][cup]["rounds"]
        m=rounds[r][i]
    except (IndexError,KeyError):raise HTTPException(404)
    links={x["team"]:x["club_id"] for x in c.execute("SELECT * FROM tournament_links WHERE tournament=?",(tid,))}
    u=session_user(req)
    admin=False
    try:guard(req);admin=True
    except HTTPException:pass
    if admin:u="admin"
    club=c.execute("SELECT club_id FROM captain_links WHERE username=? AND approved=1",(u,)).fetchone() if u else None
    side=next((x for x in ("a","b") if club and m[x] and links.get(m[x])==club[0]),None)
    return t,m,rounds,u,admin,side,links

def report_table(c):
    c.execute("CREATE TABLE IF NOT EXISTS captain_reports (tid TEXT,cup INTEGER,r INTEGER,i INTEGER,side TEXT,ga INTEGER,gb INTEGER,PRIMARY KEY(tid,cup,r,i,side))")

@router.get("/relampagos/partido/{tid}/{cup}/{r}/{i}")
def match_center(req:Request,tid:str,cup:int,r:int,i:int):
    with closing(db()) as c:
        report_table(c)
        t,m,rounds,u,admin,side,links=match_context(c,req,tid,cup,r,i)
        reports=c.execute("SELECT side,ga,gb FROM captain_reports WHERE tid=? AND cup=? AND r=? AND i=?",(tid,cup,r,i)).fetchall()
    url=f"/relampagos/partido/{tid}/{cup}/{r}/{i}"
    score=" – : – " if m["score"] is None else " : ".join(map(str,m["score"]))
    s='<p><a href="/">← Volver a la web</a></p><article style="border:1px solid #d6ad5c;padding:24px;text-align:center;background:radial-gradient(ellipse at top,#45371e,#111318 70%)"><small style="color:#e4bd70">⚡ '+esc(t["name"])+' · '+esc("Jornada "+str(r+1) if cup==-1 else t["cups"][cup]["name"])+'</small><p>'+esc(m["time"].replace("T"," · "))+'</p><div style="display:grid;grid-template-columns:1fr auto 1fr;gap:12px;align-items:center"><h2>◈<br>'+esc(m["a"] or "Pendiente")+'</h2><strong style="font-size:clamp(24px,6vw,48px)">'+esc(score)+'</strong><h2>◈<br>'+esc(m["b"] or "Pendiente")+'</h2></div><p>'+esc(("Verificado por EA" if m.get("source")=="EA" else "Resultado confirmado") if m["score"] is not None else "Pendiente de resultado")+'</p></article>'
    s+='<article><h2>Verificación automática EA</h2><p>'+("Ambos clubes vinculados. Búsqueda automática durante el margen horario." if all(links.get(m[x]) for x in ("a","b")) else "Falta asignar uno o ambos clubes de EA en el panel de administración.")+'</p>'
    if (admin or side) and m["score"] is None and m["a"] and m["b"]:
        s+='<form method="post" action="'+url+'/buscar">'+hidden(u)+'<button>Buscar resultado en EA</button></form></article><article><h2>Reportar resultado</h2><p>Introduce el marcador en orden local - visitante. Los dos capitanes deben coincidir; si discrepan, revisará el administrador.</p><form method="post" action="'+url+'/reportar">'+hidden(u)+'<label>'+esc(m["a"])+' <input type="number" name="ga" min="0" max="99" required></label><label>'+esc(m["b"])+' <input type="number" name="gb" min="0" max="99" required></label><button>Enviar marcador</button></form>'
    elif not u:s+='<p><a href="/login">Inicia sesión para reportar</a></p>'
    elif not (admin or side):s+='<p>Solo los capitanes aprobados y asignados a este partido pueden reportar.</p>'
    if reports and (admin or side):
        s+='<p>'+esc("En revisión: marcadores distintos" if len(reports)==2 and tuple(reports[0])[1:]!=tuple(reports[1])[1:] else "Reporte recibido")+'</p>'
        for x in reports:s+='<p>'+esc("Local" if x[0]=="a" else "Visitante")+' · '+str(x[1])+' : '+str(x[2])+'</p>'
    return page(s+'</article>')

@router.post("/relampagos/partido/{tid}/{cup}/{r}/{i}/reportar")
async def report_match(req:Request,tid:str,cup:int,r:int,i:int):
    with closing(db()) as c:
        t,m,rounds,u,admin,side,links=match_context(c,req,tid,cup,r,i)
        if not (admin or side):raise HTTPException(403)
    f=await form(req,u)
    try:ga,gb=int(f["ga"]),int(f["gb"])
    except (ValueError,KeyError):raise HTTPException(400)
    if not (0<=ga<=99 and 0<=gb<=99):raise HTTPException(400)
    with closing(db()) as c,c:
        report_table(c)
        c.execute("BEGIN IMMEDIATE")
        t,m,rounds,u,admin,side,links=match_context(c,req,tid,cup,r,i)
        if not (admin or side):raise HTTPException(403)
        if m["score"] is not None or not m["a"] or not m["b"]:raise HTTPException(409)
        if datetime.now(TZ)<datetime.fromisoformat(m["time"]).replace(tzinfo=TZ):raise HTTPException(409,"Partido aún no iniciado")
        if side:c.execute("INSERT OR REPLACE INTO captain_reports VALUES(?,?,?,?,?,?,?)",(tid,cup,r,i,side,ga,gb))
        rows=c.execute("SELECT ga,gb FROM captain_reports WHERE tid=? AND cup=? AND r=? AND i=?",(tid,cup,r,i)).fetchall()
        if (admin or (len(rows)==2 and tuple(rows[0])==tuple(rows[1]))) and (cup==-1 or ga!=gb):
            m.update(score=[ga,gb],source="Manual" if admin else "Capitanes")
            if cup==-1:qualify(t)
            else:
                m["winner"]=m["a"] if ga>gb else m["b"]
                advance(rounds)
            c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),tid))
    return RedirectResponse(f"/relampagos/partido/{tid}/{cup}/{r}/{i}",303)

@router.post("/relampagos/partido/{tid}/{cup}/{r}/{i}/buscar")
async def search_match(req:Request,tid:str,cup:int,r:int,i:int):
    with closing(db()) as c:
        t,m,rounds,u,admin,side,links=match_context(c,req,tid,cup,r,i)
        if not (admin or side):raise HTTPException(403)
    await form(req,u)
    await asyncio.to_thread(sync_once)
    return RedirectResponse(f"/relampagos/partido/{tid}/{cup}/{r}/{i}",303)
