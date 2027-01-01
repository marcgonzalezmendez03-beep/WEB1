"""Captain accounts, EA links and tournament synchronization."""
import asyncio, html, json, os, re, secrets, sqlite3, hmac
from contextlib import closing
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlencode, parse_qs
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse
from admin_panel import conn, guard, page, session_user, hash_password, signature
from lightning import (database, get_all, all_fixtures, locate, stage, apply_result,
                       form as tournament_form, csrf as tournament_csrf, hidden_fields, fail)
from ea_clubs import recent_matches, search_clubs, club_scores, ea_time, matches_url, json_from_monid, EAUnavailable
from monid_free import cached, MonidError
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
def search(q):
    return search_clubs(q)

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
            s+='<form method="post" action="/admin/capitanes/assign">'+hidden("admin")+'<input type="hidden" name="tournament" value="'+esc(t["id"])+'"><input type="hidden" name="team" value="'+esc(team)+'"><strong>'+esc(team)+'</strong><select name="club_id"><option value="">Sin asignar</option>'+('<option selected value="'+esc(current)+'">EA '+esc(current)+' · vínculo directo</option>' if current and not any(x["approved"] and x["club_id"]==current for x in rows) else '')+''.join('<option value="'+esc(x["club_id"])+'"'+(' selected' if x["club_id"]==current else '')+'>'+esc(x["club_name"])+'</option>' for x in rows if x["approved"])+'</select><button>Guardar</button></form>'
            s+='<p><a href="/admin/capitanes/ea?'+esc(urlencode({"tournament":t["id"],"team":team,"q":team}))+'">Buscar y vincular en EA</a> · <a href="/admin/monid?'+esc(urlencode({"rival":team}))+'">Investigar en Monid</a></p>' 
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
            c.execute("BEGIN IMMEDIATE")
            t=snapshot(c,tid)
            if cid and cid!=team_links(c,tid).get(team) and not c.execute("SELECT 1 FROM captain_links WHERE club_id=? AND approved=1",(cid,)).fetchone():
                raise HTTPException(400,"Club no aprobado")
            assign_ea(c,t,team,cid)
    except ValueError as exc:raise HTTPException(400,str(exc))
    except sqlite3.IntegrityError:raise HTTPException(409,"Club ya asignado")
    return RedirectResponse("/admin/capitanes",303)
def fixtures(t):
    return all_fixtures(t)

def fixture_positions(t):
    if "league" in t:
        for r,day in enumerate(t["league"]):
            for i,m in enumerate(day):yield -1,r,i,m
        for c,cup in enumerate(t.get("cups",[])):
            for r,day in enumerate(cup["rounds"]):
                for i,m in enumerate(day):yield c,r,i,m
    else:
        for r,day in enumerate(t.get("rounds",[])):
            for i,m in enumerate(day):yield 0,r,i,m

def snapshot(c,tid):
    row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(tid,)).fetchone()
    if not row:raise ValueError("Torneo no encontrado.")
    return json.loads(row[0])

def team_links(c,tid):
    return {r["team"]:r["club_id"] for r in c.execute("SELECT * FROM tournament_links WHERE tournament=?",(tid,))}

def assign_ea(c,t,team,cid):
    if team not in t["teams"]:raise ValueError("Equipo no encontrado.")
    prior=team_links(c,t["id"]).get(team)
    if prior!=cid and any(m.get("ea_match_id") and team in (m.get("a"),m.get("b")) for m in fixtures(t)):
        raise ValueError("Este club ya tiene un acta EA vinculada; no se puede sustituir su ID.")
    if not cid:
        c.execute("DELETE FROM tournament_links WHERE tournament=? AND team=?",(t["id"],team))
    else:
        c.execute("INSERT INTO tournament_links VALUES(?,?,?) ON CONFLICT(tournament,team) DO UPDATE SET club_id=excluded.club_id",(t["id"],team,cid))

@router.get("/admin/capitanes/ea")
def ea_lookup(req:Request,tournament:str="",team:str="",q:str=""):
    guard(req)
    with closing(db()) as c:
        try:t=snapshot(c,tournament)
        except ValueError as exc:return fail(str(exc))
    if team not in t["teams"]:return fail("Equipo no encontrado.")
    s='<p><a href="/admin/capitanes">← Clubes</a></p><h1>Vincular '+esc(team)+'</h1><p>Elige el ID real de EA, no una coincidencia automática por nombre.</p>'
    fields='<input type="hidden" name="tournament" value="'+esc(tournament)+'"><input type="hidden" name="team" value="'+esc(team)+'">'
    s+='<form method="get">'+fields+'<input name="q" maxlength="80" required value="'+esc(q)+'"><button>Buscar EA</button></form>'
    s+='<p><a href="/admin/monid?'+esc(urlencode({"rival":q or team}))+'">Buscar referencias con Monid (gratis)</a></p>'
    if q.strip():
        try:
            rows=search(q)
            for cid,name in rows:
                s+='<article><form method="post" action="/admin/capitanes/ea">'+hidden("admin")+fields+'<input type="hidden" name="q" value="'+esc(q)+'"><input type="hidden" name="club_id" value="'+esc(cid)+'"><strong>'+esc(name)+' · EA '+esc(cid)+'</strong><button>Vincular</button></form></article>'
            if not rows:s+='<p>No se encontraron clubes. Prueba otro nombre.</p>'
        except (EAUnavailable,ValueError):s+='<p>EA no disponible. El torneo y sus marcadores se conservan.</p>'
    return page(s)

@router.post("/admin/capitanes/ea")
async def ea_assign(req:Request):
    guard(req);f=await form(req,"admin")
    cid=f.get("club_id","")
    try:
        if cid not in dict(await asyncio.to_thread(search,f.get("q",""))):return fail("Club no confirmado por EA.")
        with closing(db()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            t=snapshot(c,f.get("tournament",""))
            assign_ea(c,t,f.get("team",""),cid)
    except (ValueError,EAUnavailable) as exc:return fail(str(exc))
    except sqlite3.IntegrityError:return fail("Ese club ya está vinculado a otro equipo del torneo.")
    return RedirectResponse("/admin/relampagos",303)

def candidate_details(rows,a,b,scheduled,margin):
    """Match identity and score must agree. Undocumented timestamp semantics
    require manual review or independent agreement from both clubs."""
    found={};conflicts=set()
    for row in rows if isinstance(rows,list) else []:
        if not isinstance(row,dict):continue
        mid=str(row.get("matchId",""))
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",mid):continue
        scores=club_scores(row,a,b)
        if scores is None:continue
        kickoff=ea_time(row.get("startTime") or row.get("kickoff"))
        stamp=kickoff or ea_time(row.get("timestamp"))
        if stamp is None:continue
        delta=(stamp-scheduled).total_seconds()/60
        if not (-margin<=delta<=(margin if kickoff else margin+25)):continue
        item=dict(id=mid,score=scores,time=stamp.astimezone(TZ).isoformat(timespec="seconds"),kickoff=kickoff is not None)
        if mid in found and found[mid]!=item:conflicts.add(mid)
        found[mid]=item
    return [v for k,v in found.items() if k not in conflicts]

def candidates(rows,a,b,scheduled,margin):
    return [(x["id"],x["score"]) for x in candidate_details(rows,a,b,scheduled,margin) if x["kickoff"]]

def scheduled_time(t,m):
    return datetime.fromisoformat(m["time"]).replace(tzinfo=TZ)

def margin_for(t):
    return min(10,max(7,int(t.get("margin",7))))

def get_fixture(f):
    with closing(db()) as c:
        t=snapshot(c,f.get("id",""))
        cup,r,i=(int(f[k]) for k in ("cup","round","match"))
        target=locate(t,cup,r,i)
        links=team_links(c,t["id"])
    if target.get("score") is not None or target.get("winner") or not target["a"] or not target["b"]:
        raise ValueError("El partido no está disponible.")
    a,b=links.get(target["a"]),links.get(target["b"])
    if not a or not b or a==b:raise ValueError("Vincula primero ambos clubes EA.")
    return t,cup,r,i,target,a,b

async def source_rows(cid,provider):
    if provider=="ea":
        return await asyncio.to_thread(recent_matches,cid)
    if provider=="monid":
        url=matches_url(cid)
        raw=await cached("fetch",url,{"body":{"urls":[url],"format":"markdown","ttl":0,"per_url_timeout_ms":15000}},ttl=90)
        return json_from_monid(raw,url)
    raise ValueError("Fuente no reconocida.")

def candidate_token(original,match,provider):
    t,cup,r,i,m,a,b=original
    return signature("ea-result:"+json.dumps([t["id"],cup,r,i,m["a"],m["b"],m["time"],a,b,match,provider],sort_keys=True,ensure_ascii=False))

def confirm_candidate(f,original,match,provider):
    t,cup,r,i,target,a,b=original
    mid=match["id"]
    with closing(db()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        current=snapshot(c,t["id"]);m=locate(current,cup,r,i)
        links=team_links(c,t["id"])
        if any(m.get(k)!=target.get(k) for k in ("a","b","time","score","winner")) or (links.get(m["a"]),links.get(m["b"]))!=(a,b):
            raise ValueError("El partido o sus clubes han cambiado. Comprueba de nuevo.")
        if provider=="auto" and m.get("sync_hold"):
            raise ValueError("El partido requiere revisión manual.")
        if m.get("ea_match_id")!=mid:
            if not c.execute("INSERT OR IGNORE INTO ea_used VALUES(?)",(mid,)).rowcount:
                raise ValueError("Este partido EA ya se utilizó en otra acta.")
        # Explicit reconfirmation of the same previously reset fixture is allowed.
        else:c.execute("INSERT OR IGNORE INTO ea_used VALUES(?)",(mid,))
        apply_result(current,cup,r,i,*match["score"],tie=f.get("tie"),
                     source="EA_MONID" if provider=="monid" else "EA",ea_match_id=mid)
        m["ea_evidence"]="dual_club_timestamp" if provider=="auto" and not match["kickoff"] else "explicit_kickoff" if match["kickoff"] else "admin_timestamp_review"
        m["ea_timestamp"]=match["time"]
        m.pop("sync_hold",None)
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(current,ensure_ascii=False),t["id"]))

@router.post("/admin/relampagos/check")
async def check_fixture(req:Request):
    f=await tournament_form(req)
    provider=f.get("provider","ea")
    try:
        original=get_fixture(f);t,cup,r,i,target,a,b=original
        rows=await source_rows(a,provider)
        choices=candidate_details(rows,a,b,scheduled_time(t,target),margin_for(t))
        with closing(db()) as c:
            used={row[0] for row in c.execute("SELECT match_id FROM ea_used")}
        choices=[x for x in choices if x["id"] not in used or target.get("ea_match_id")==x["id"]]
    except (ValueError,IndexError,KeyError,EAUnavailable,MonidError) as exc:return fail(str(exc))
    if f.get("action")=="confirm":
        choice=next((x for x in choices if x["id"]==f.get("ea_match_id")),None)
        if not choice or not hmac.compare_digest(f.get("candidate_token",""),candidate_token(original,choice,provider)):
            return fail("El partido ya no está disponible o sus datos han cambiado. Comprueba de nuevo.")
        try:confirm_candidate(f,original,choice,provider)
        except (ValueError,IndexError,KeyError,sqlite3.IntegrityError) as exc:return fail(str(exc))
        return RedirectResponse("/admin/relampagos",303)
    label="EA a través de Monid · 0 USD" if provider=="monid" else "EA directo"
    s='<p><a href="/admin/relampagos">← Relámpagos</a></p><h1>'+esc(target["a"])+' — '+esc(target["b"])+'</h1><p>'+esc(label)+' · '+esc(target["time"])+' · IDs '+esc(a)+' / '+esc(b)+'</p><p>Confirma únicamente el partido real. EA puede devolver la hora del registro en lugar del inicio.</p>'
    fields=hidden_fields(t,r,i,cup,tournament_csrf(req))+'<input type="hidden" name="provider" value="'+esc(provider)+'">'
    if not choices:s+='<article>No hay una coincidencia válida sin utilizar en los últimos 10 amistosos. Puedes introducir el acta manualmente.</article>'
    for x in choices:
        score=x["score"]
        s+='<article><h2>'+esc(score[0])+' : '+esc(score[1])+'</h2><p>'+esc(x["time"])+' · '+("Inicio explícito" if x["kickoff"] else "Hora de registro EA · revisión obligatoria")+' · ID '+esc(x["id"])+'</p><form method="post">'+fields+'<input type="hidden" name="ea_match_id" value="'+esc(x["id"])+'"><input type="hidden" name="candidate_token" value="'+candidate_token(original,x,provider)+'">'
        if cup!=-1 and score[0]==score[1]:
            s+='<select name="tie" required><option value="">Ganador del desempate</option><option value="a">'+esc(target["a"])+'</option><option value="b">'+esc(target["b"])+'</option></select>'
        s+='<button name="action" value="confirm">Confirmar acta</button></form></article>'
    return page(s)

SYNC_STATUS={"state":"waiting","last_checked":None,"confirmed":0,"review":0,"errors":0}

def sync_once():
    now=datetime.now(TZ); cache={};confirmed=review=errors=0
    tournaments=get_all()
    with closing(db()) as c:
        all_links={t["id"]:team_links(c,t["id"]) for t in tournaments}
    pending=[]
    for t in tournaments:
        links=all_links[t["id"]]
        for cup,r,i,m in fixture_positions(t):
            if m.get("a") and m.get("b"):
                a,b=links.get(m["a"]),links.get(m["b"])
                if a and b:pending.append((t["id"],cup,r,i,frozenset((a,b)),scheduled_time(t,m),margin_for(t)))
    for t in tournaments:
        links=all_links[t["id"]]
        for cup,r,i,m in fixture_positions(t):
            if m.get("score") is not None or m.get("sync_hold") or not m.get("a") or not m.get("b"):continue
            when=scheduled_time(t,m);margin=margin_for(t)
            if not when-timedelta(minutes=margin)<=now<=when+timedelta(minutes=margin+35):continue
            a,b=links.get(m["a"]),links.get(m["b"])
            if not a or not b:continue
            if a not in cache:
                try:cache[a]=recent_matches(a)
                except (EAUnavailable,ValueError):cache[a]=None;errors+=1
            if cache[a] is None:continue
            choices=candidate_details(cache[a],a,b,when,margin)
            # A single explicit kickoff can be used directly. EA commonly
            # returns only a registration timestamp; require independent
            # agreement in both clubs' recent-match windows in that case.
            if len(choices)!=1 or (cup!=-1 and choices[0]["score"][0]==choices[0]["score"][1]):
                if choices:review+=1
                continue
            stamp=ea_time(choices[0]["time"])
            if any((tid,cc,rr,ii)!=(t["id"],cup,r,i) and pair==frozenset((a,b))
                   and -tol*60<=(stamp-slot).total_seconds()<=(tol if choices[0]["kickoff"] else tol+25)*60
                   for tid,cc,rr,ii,pair,slot,tol in pending):
                review+=1
                continue
            if not choices[0]["kickoff"]:
                # Avoid assigning a registration timestamp to a match that
                # has not yet been scheduled to start. Confirm the same ID,
                # oriented score and timestamp from the opponent's feed.
                if now<when:
                    review+=1;continue
                if b not in cache:
                    try:cache[b]=recent_matches(b)
                    except (EAUnavailable,ValueError):cache[b]=None;errors+=1
                other=candidate_details(cache[b],a,b,when,margin) if cache[b] is not None else []
                if len(other)!=1 or other[0]!=choices[0]:
                    review+=1
                    continue
            try:
                confirm_candidate({},(t,cup,r,i,m,a,b),choices[0],"auto")
                confirmed+=1
            except (ValueError,IndexError,KeyError,sqlite3.IntegrityError):review+=1
    SYNC_STATUS.update(state="partial" if errors else "ok",last_checked=now.isoformat(),confirmed=confirmed,review=review,errors=errors)

@router.get("/api/relampagos/sync/status")
def sync_status(req:Request):
    guard(req)
    return dict(SYNC_STATUS)

async def periodic():
    import logging
    while True:
        try:await asyncio.to_thread(sync_once)
        except Exception:
            SYNC_STATUS.update(state="error")
            logging.exception("Tournament synchronization")
        await asyncio.sleep(60)
