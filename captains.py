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
def ea(path,params):
    url="https://proclubs.ea.com/api/fc/"+path+"?"+urlencode(dict(params,platform=os.getenv("EA_PLATFORM","common-gen5")))
    with urlopen(URLRequest(url,headers={"User-Agent":"Mozilla/5.0","Accept":"application/json"}),timeout=10) as res:
        return json.load(res)
def search(q):
    raw=ea("allTimeLeaderboard/search",{"clubName":q})
    if not isinstance(raw,dict): return []
    return [(str(k),str(v.get("name") or v.get("clubName") or "")) for k,v in raw.items() if str(k).isdigit() and isinstance(v,dict) and (v.get("name") or v.get("clubName"))][:30]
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
    s='<h1>Mi centro de competición</h1><p>Usuario · '+esc(u)+' · <a href="/logout">Cerrar sesión</a></p><article><h2>Vincular equipo de EA SPORTS</h2>'
    if link:s+='<p>'+esc(link["club_name"])+' · ID '+esc(link["club_id"])+' · '+("Aprobado" if link["approved"] else "Pendiente de aprobación")+'</p>'
    if not link or not link["approved"]:
        s+='<form method="get" action="/perfil"><input name="q" placeholder="Nombre del club de EA" maxlength="80" required value="'+esc(q)+'"><button>Buscar club</button></form>'
        if q.strip():
            try:
                results=search(q[:80])
                for cid,name in results:
                    s+='<form method="post" action="/perfil/vincular">'+hidden(u)+'<input type="hidden" name="id" value="'+esc(cid)+'"><input type="hidden" name="q" value="'+esc(q[:80])+'"><strong>'+esc(name)+' · '+esc(cid)+'</strong><button>Solicitar ser capitán</button></form>'
                if not results:s+='<p>No se encontraron clubes.</p>'
            except Exception:s+='<p>EA no responde. Vuelve a intentarlo.</p>'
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
        rows=c.execute("SELECT users.username,club_id,club_name,approved FROM users JOIN captain_links USING(username) ORDER BY users.username").fetchall()
        links=c.execute("SELECT * FROM tournament_links").fetchall()
    s='<p><a href="/admin">← Control Center</a></p><h1>Solicitudes de club</h1><div class="admin-actions"><article><h2>'+str(sum(x["approved"]==0 for x in rows))+'</h2>Solicitudes pendientes</article><article><h2>'+str(sum(x["approved"]==1 for x in rows))+'</h2>Clubes aprobados</article></div><article><h2>Crear cuenta</h2><form method="post" action="/admin/capitanes/account">'+hidden("admin")+'<input name="username" required placeholder="Usuario"><input name="password" type="password" minlength="12" required placeholder="Contraseña"><button>Crear</button></form></article>'
    for approved, title in ((0,"Solicitudes de club"),(1,"Capitanes aprobados")):
        group=[x for x in rows if x["approved"]==approved]
        s+='<details class="admin-fold"><summary><strong>'+title+'</strong><span class="admin-count">'+str(len(group))+'</span></summary><div class="admin-fold-body">'
        if not group:s+='<p>No hay solicitudes.</p>'
        for x in group:
            s+='<article><strong>'+esc(x["username"])+'</strong><p>Club: '+esc(x["club_name"])+'</p><form method="post" action="/admin/capitanes/approval">'+hidden("admin")+'<input type="hidden" name="username" value="'+esc(x["username"])+'">'
            if approved:s+='<button name="approved" value="0">Revocar</button>'
            else:s+='<button name="approved" value="1">Aprobar</button> <button name="approved" value="reject">Rechazar</button>'
            s+='</form></article>'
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
            if f.get("approved") in ("reject","0"):
                c.execute("DELETE FROM captain_links WHERE username=?",(f.get("username"),))
            elif f.get("approved")=="1":
                c.execute("UPDATE captain_links SET approved=1 WHERE username=?",(f.get("username"),))
            else:raise HTTPException(400,"Acción inválida")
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
def fixtures(t):
    return [m for day in t.get("league",[]) for m in day]+[m for cup in t.get("cups",[]) for day in cup["rounds"] for m in day]
def candidates(rows,a,b,scheduled,margin):
    out=[]
    for row in rows if isinstance(rows,list) else []:
        try:
            clubs=row["clubs"];mid=str(row["matchId"])
            if set(map(str,clubs))!={a,b}:continue
            # Explicit kickoff only; unknown timestamp semantics must not silently validate.
            raw=row.get("startTime") or row.get("kickoff")
            if raw is None:continue
            dt=datetime.fromtimestamp(float(raw),TZ) if str(raw).isdigit() else datetime.fromisoformat(str(raw).replace("Z","+00:00"))
            if dt.tzinfo is None:continue
            if abs((dt-scheduled).total_seconds())>margin*60:continue
            score=[int(clubs[x]["goals"]) for x in (a,b)]
            if not all(0<=v<=99 for v in score):continue
            out.append((mid,score))
        except (KeyError,ValueError,TypeError,OverflowError):continue
    return list({mid:score for mid,score in out}.items())
def sync_once():
    now=datetime.now(TZ); cache={}
    for snapshot in get_all():
        if "league" not in snapshot:continue
        with closing(db()) as c:
            links={r["team"]:r["club_id"] for r in c.execute("SELECT * FROM tournament_links WHERE tournament=?",(snapshot["id"],))}
        for m in fixtures(snapshot):
            if m["score"] is not None or not m["a"] or not m["b"]:continue
            when=datetime.fromisoformat(m["time"]).replace(tzinfo=TZ)
            margin=min(10,max(7,int(snapshot.get("margin",7))))
            if not when-timedelta(minutes=margin)<=now<=when+timedelta(minutes=margin+26):continue
            a,b=links.get(m["a"]),links.get(m["b"])
            if not a or not b:continue
            if a not in cache:
                try:cache[a]=ea("clubs/matches",{"clubIds":a,"matchType":"friendlyMatch"})
                except Exception:cache[a]=[]
            matches=candidates(cache[a],a,b,when,margin)
            if len(matches)!=1:continue
            mid,score=matches[0]
            with closing(db()) as c,c:
                c.execute("BEGIN IMMEDIATE")
                t=json.loads(c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(snapshot["id"],)).fetchone()[0])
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
    while True:
        try:await asyncio.to_thread(sync_once)
        except Exception:logging.exception("Tournament synchronization")
        await asyncio.sleep(60)
