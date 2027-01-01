"""Captain accounts, EA links and tournament synchronization."""
import asyncio, html, json, os, re, secrets, sqlite3, hmac, time, threading, unicodedata
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlencode, parse_qs, urlsplit
from urllib.request import Request as URLRequest, urlopen
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse, JSONResponse
from admin_panel import conn, guard, page, session_user, hash_password, signature, authorized
from lightning import database, get_all, qualify, advance, result_version, admin_fixture_url, edit_result_form, report_styles, crest_placeholder, correct_result, clear_result, reconcile_qualification, reconcile_rounds, fixture_available
router=APIRouter()
TZ=ZoneInfo("Europe/Madrid")
MAX_MANAGERS_PER_CLUB = 3
def esc(v): return html.escape(str(v if v is not None else ""),quote=True)
def db():
    c=database()
    c.execute("CREATE TABLE IF NOT EXISTS captain_links (username TEXT PRIMARY KEY, club_id TEXT NOT NULL, club_name TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0)")
    # Existing deployments enforced one captain via a partial unique index.
    # Replace only that index, preserving every account, club and tournament link.
    c.execute("CREATE INDEX IF NOT EXISTS captain_approved_club_lookup ON captain_links(club_id) WHERE approved=1")
    c.execute("DROP INDEX IF EXISTS captain_approved_club")
    c.execute("CREATE TABLE IF NOT EXISTS tournament_links (tournament TEXT, team TEXT, club_id TEXT, PRIMARY KEY(tournament,team), UNIQUE(tournament,club_id))")
    c.execute("CREATE TABLE IF NOT EXISTS ea_used (match_id TEXT PRIMARY KEY)")
    c.commit()
    return c
def manager_count(c, club_id):
    return int(c.execute("SELECT COUNT(*) FROM captain_links WHERE club_id=? AND approved=1",(club_id,)).fetchone()[0])

def ea_client():
    from fc_clubs_api import FC27API
    return FC27API(platform=os.getenv("EA_PLATFORM","common-gen5"),timeout=15,timezone="Europe/Madrid")
def ea(path,params):
    return ea_client().get_json(path,params)
def club_id_query(q):
    """Recognize only explicit EA IDs or links to EA's club match history."""
    q=q.strip()
    m=re.fullmatch(r"(?:#|(?:EA\s+)?(?:club\s*)?id\s*[:#=]?\s*)?([0-9]{1,15})",q,re.I)
    if m:return str(int(m[1])) if int(m[1]) else None
    if not q.lower().startswith("https://"):return None
    try:url=urlsplit(q)
    except ValueError:return None
    if url.scheme=="https" and url.hostname in ("ea.com","www.ea.com") and "/clubs/" in url.path:
        values=parse_qs(url.query).get("clubId",[])
        if len(values)==1 and re.fullmatch(r"[0-9]{1,15}",values[0]) and int(values[0]):
            return str(int(values[0]))
    return None

def club_by_id(cid):
    """Never use a directory's internal team ID as proof of an EA club."""
    raw=ea("clubs/info",{"clubIds":cid})
    if isinstance(raw,dict):
        row=raw.get(cid)
        if not isinstance(row,dict) and str(raw.get("clubId") or raw.get("id") or "")==cid:row=raw
    elif isinstance(raw,list):
        row=next((x for x in raw if isinstance(x,dict) and str(x.get("clubId") or x.get("id") or "")==cid),None)
    else:row=None
    if not isinstance(row,dict) or str(row.get("clubId") or row.get("id") or cid)!=cid:return []
    name=row.get("clubName") or row.get("name")
    return [(cid,str(name))] if name else []

def club_skill_rating(cid):
    """Read the actual EA skillRating; missing/invalid is not a fabricated zero."""
    raw=ea("clubs/overallStats",{"clubIds":cid})
    if isinstance(raw,dict):
        row=raw.get(cid,raw)
        if not isinstance(row,dict):return None
        rows=[row]
    elif isinstance(raw,list):rows=raw
    else:return None
    matches=[row for row in rows if isinstance(row,dict) and str(row.get("clubId",""))==cid]
    if len(matches)!=1:return None
    value=matches[0].get("skillRating")
    if isinstance(value,bool) or not re.fullmatch(r"[0-9]+",str(value)):return None
    return int(value)


def club_key(q):
    return "".join(ch for ch in unicodedata.normalize("NFKD",q.casefold()) if ch.isalnum())

def search(q):
    q=q.strip()
    if not q:return []
    cid=club_id_query(q)
    if cid:return club_by_id(cid)
    if re.match(r"https?://",q,re.I):return []
    rows=ea_client().search_club_by_name(q,output="records",max_result_count=50)
    results={}
    for row in rows or []:
        if not isinstance(row,dict):continue
        cid=str(row.get("clubId") or row.get("id") or "")
        name=row.get("clubName") or row.get("name")
        if re.fullmatch(r"[0-9]{1,15}",cid) and int(cid) and name:results[cid]=str(name)
    return list(results.items())

def search_variants(q):
    plain="".join(ch for ch in unicodedata.normalize("NFKD",q) if not unicodedata.combining(ch))
    words=re.findall(r"[^\W_]+",plain,flags=re.UNICODE)
    core=[w for w in words if w.casefold() not in ("los","las","el","la","fc","cf","esports","club")]
    joined="".join(words)
    phonetic=re.sub(r"c(?=[aou])","k",joined,flags=re.I)
    reverse=re.sub(r"k(?=[aou])","c",joined,flags=re.I)
    return [v for v in dict.fromkeys([q,joined," ".join(core),phonetic,reverse,plain,*sorted(core,key=len,reverse=True)]) if len(v)>=2][:6]

def search_expanded(q):
    q=q.strip()
    if not q:return []
    if club_id_query(q) or re.match(r"https?://",q,re.I):return search(q)
    variants=search_variants(q) or [q]
    results={}; errors=[]
    # Fast path: avoid extra calls when EA found the exact club.
    try:results.update(search(q))
    except Exception as exc:errors.append(exc)
    if not any(club_key(name)==club_key(q) for name in results.values()):
        remaining=[v for v in variants if v!=q]
        def lookup(v):
            try:return search(v),None
            except Exception as exc:return [],exc
        with ThreadPoolExecutor(max_workers=3) as pool:
            for rows,error in pool.map(lookup,remaining):
                results.update(rows)
                if error:errors.append(error)
    if not results and len(errors)==len(variants):raise errors[0]
    key=club_key(q);keys={club_key(v) for v in variants}
    return sorted(results.items(),key=lambda row:(club_key(row[1])!=key,club_key(row[1]) not in keys,not any(v in club_key(row[1]) for v in keys),row[1].casefold(),row[0]))[:50]

# EA public club metadata is fetched by the linked club ID, never by fuzzy name.
# Cache only the official crest candidates per ID; no tournament payload writes.
CREST_CDN="https://eafc24.content.easports.com/fifa/fltOnlineAssets/24B23FDE-7835-41C2-87A2-F453DFDB2E82/2024/fcweb/crests/256x256/l"
_CREST_CACHE={}
_CREST_LOCK=threading.Lock()


def crest_candidates(row):
    if not isinstance(row,dict):return []
    kit=row.get("customKit") if isinstance(row.get("customKit"),dict) else {}
    team=row.get("teamId");custom=kit.get("crestAssetId")
    valid=[]
    for value in ([custom,team,row.get("TEAM")] if str(kit.get("selectedKitType"))=="1" else [team,row.get("TEAM"),custom]):
        value=str(value or "")
        if re.fullmatch(r"[0-9]{1,12}",value) and int(value)>0 and value not in valid:valid.append(value)
    return [CREST_CDN+v+".png" for v in valid]


def cached_crests(ids):
    ids=list(dict.fromkeys(str(cid) for cid in ids if re.fullmatch(r"[0-9]{1,15}",str(cid))))
    if not ids:return {}
    with _CREST_LOCK:
        now=time.monotonic()
        missing=[cid for cid in ids if cid not in _CREST_CACHE or _CREST_CACHE[cid][0]<=now]
        # The real EA clubs/info endpoint rejects comma-separated clubIds
        # (HTTP 400). Query each linked ID once, in bounded parallelism,
        # caching results so the standings poll does not repeatedly call EA.
        def fetch_one(cid):
            try:
                raw=ea("clubs/info",{"clubIds":cid})
                if isinstance(raw,dict):
                    row=raw.get(cid,raw if str(raw.get("clubId") or raw.get("id") or "")==cid else {})
                elif isinstance(raw,list):
                    row=next((x for x in raw if isinstance(x,dict) and str(x.get("clubId") or x.get("id") or "")==cid),{})
                else:row={}
                if isinstance(row,dict) and str(row.get("clubId") or row.get("id") or cid)==cid:
                    return crest_candidates(row)
            except Exception:
                pass
            return []
        if missing:
            with ThreadPoolExecutor(max_workers=min(4,len(missing))) as pool:
                for cid,urls in zip(missing,pool.map(fetch_one,missing)):
                    if urls:_CREST_CACHE[cid]=(now+900,urls)
                    else:_CREST_CACHE[cid]=(now+60,_CREST_CACHE.get(cid,(0,[]))[1])
        return {cid:_CREST_CACHE.get(cid,(0,[]))[1] for cid in ids}


def captain_crest_markup(cid):
    """The preview is loaded on demand, without holding up the approvals page."""
    if not cid or not re.fullmatch(r"[0-9]{1,15}",str(cid)):
        return '<span class="captain-crest"><span>Sin club</span></span>'
    return '<span class="captain-crest" data-captain-crest="'+esc(cid)+'"><span>Escudo EA</span></span>'


def captain_crest_ui():
    return """<style>
    .captain-crest{display:inline-grid;place-items:center;vertical-align:middle;flex:0 0 64px;width:64px;height:64px;border:1px solid #8798b644;background:#fff;border-radius:4px;padding:5px;text-align:center;color:#526480;font-size:10px;font-weight:650;line-height:1.2}
    .captain-crest img{width:100%;height:100%;object-fit:contain;display:block}
    .captain-club-preview{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:10px 0}
    .captain-club-preview strong{display:block;overflow-wrap:anywhere}
    .captain-club-preview button{margin-left:auto}
    .captain-crest[data-state=unavailable]{background:#edf1fa}
    </style><script>
    (function(){
      const slots=Array.from(document.querySelectorAll('[data-captain-crest]'));
      if(!slots.length)return;
      const queue=new Set(), loaded=new Map();
      let running=false,timer=null;
      function unavailable(slot){slot.dataset.state='unavailable';slot.replaceChildren(document.createTextNode('Escudo no disponible'));}
      function show(slot,url){
        if(!url){unavailable(slot);return;}
        const img=document.createElement('img');img.alt='Escudo del club en EA SPORTS FC';img.decoding='async';
        img.addEventListener('error',()=>unavailable(slot),{once:true});
        img.addEventListener('load',()=>{slot.dataset.state='loaded';slot.replaceChildren(img);},{once:true});
        img.src=url;
      }
      async function flush(){
        if(running)return;running=true;
        while(queue.size){
          const ids=Array.from(queue).slice(0,8);ids.forEach(id=>queue.delete(id));
          let data={};
          try{
            const r=await fetch('/api/captains/club-crests?ids='+encodeURIComponent(ids.join(',')),{cache:'no-store',credentials:'same-origin'});
            if(r.ok)data=(await r.json()).crests||{};
          }catch{}
          for(const id of ids){
            // Do not substitute another kit if the active crest is not available.
            const url=typeof data[id]==='string'?data[id]:'';
            loaded.set(id,url);
            slots.filter(slot=>slot.dataset.captainCrest===id).forEach(slot=>show(slot,url));
          }
        }
        running=false;
      }
      function enqueue(slot){
        const id=slot.dataset.captainCrest;
        if(loaded.has(id)){show(slot,loaded.get(id));return;}
        queue.add(id);
        clearTimeout(timer);timer=setTimeout(flush,60);
      }
      if('IntersectionObserver' in window){
        const observer=new IntersectionObserver(entries=>entries.forEach(entry=>{
          if(entry.isIntersecting){observer.unobserve(entry.target);enqueue(entry.target);}
        }),{rootMargin:'150px'});
        slots.forEach(slot=>observer.observe(slot));
      }else slots.forEach(enqueue);
    })();
    </script>"""


@router.get("/api/captains/club-crests")
def captain_club_crests(req:Request, ids:str=""):
    """Read-only EA metadata, restricted to existing authenticated accounts."""
    if not authorized(req):
        user(req)
    requested=list(dict.fromkeys(ids.split(",")))
    if not 1<=len(requested)<=8 or any(not re.fullmatch(r"[0-9]{1,15}",cid) or not int(cid) for cid in requested):
        raise HTTPException(400,"IDs de club EA no válidos")
    crests=cached_crests(requested)
    return JSONResponse({"crests":{cid:urls[0] if urls else None for cid,urls in crests.items()}},
                        headers={"Cache-Control":"no-store"})


def tournament_crests(links):
    crests=cached_crests(links.values())
    return {team:{"club_id":str(cid),"urls":crests.get(str(cid),[])} for team,cid in links.items()}


@router.get("/api/relampagos/{tid}/escudos")
def lightning_crests(req:Request,tid:str):
    with closing(db()) as c:
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(tid,)).fetchone()
        if not row:raise HTTPException(404)
        draft=json.loads(row[0]).get("draft")
        if draft and not authorized(req):raise HTTPException(404)
        links={row["team"]:row["club_id"] for row in c.execute("SELECT team,club_id FROM tournament_links WHERE tournament=?",(tid,))}
    return JSONResponse({"teams":tournament_crests(links)},headers={"Cache-Control":"no-store" if draft else "public, max-age=30"})


def tournament_phases(t):
    return ([(-1,t["league"])] if "league" in t else [(0,t.get("rounds",[]))])+[(ci,cup["rounds"]) for ci,cup in enumerate(t.get("cups",[])) if not t.get("qualification_pending") or any(m.get("manual_teams") for day in cup["rounds"] for m in day)]


@router.get("/api/relampagos/{tid}/report-access")
def report_access(req:Request,tid:str):
    admin=authorized(req);u="admin" if admin else session_user(req)
    with closing(db()) as c:
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(tid,)).fetchone()
        if not row:raise HTTPException(404)
        t=json.loads(row[0]);
        if t.get("draft"):raise HTTPException(404)
        club=c.execute("SELECT club_id FROM captain_links WHERE username=? AND approved=1",(u,)).fetchone() if u and not admin else None
        teams={r[0] for r in c.execute("SELECT team FROM tournament_links WHERE tournament=? AND club_id=?",(tid,club[0]))} if club else set()
    allowed=[f"{ci}/{r}/{i}" for ci,rounds in tournament_phases(t) for r,day in enumerate(rounds) for i,m in enumerate(day) if fixture_available(t,ci,m) and m.get("a") and m.get("b") and not m.get("bye") and (admin or (m.get("score") is None and not m.get("reset_review") and (m["a"] in teams or m["b"] in teams)))]
    versions={f"{ci}/{r}/{i}":result_version(m) for ci,rounds in tournament_phases(t) for r,day in enumerate(rounds) for i,m in enumerate(day) if fixture_available(t,ci,m)} if admin else {}
    return JSONResponse({"authenticated":bool(u),"admin":admin,"allowed":allowed,"versions":versions,"csrf":signature("captain-form:"+u) if allowed and u else None},headers={"Cache-Control":"no-store"})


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
    if not session_user(req): return RedirectResponse("/login?"+urlencode({"next":"/perfil"}),303)
    if session_user(req)=="admin": return RedirectResponse("/admin",303)
    u=user(req)
    with closing(db()) as c:
        link=c.execute("SELECT * FROM captain_links WHERE username=?",(u,)).fetchone()
        assigned=c.execute("SELECT * FROM tournament_links WHERE club_id=?",(link["club_id"],)).fetchall() if link and link["approved"] else []
        occupied=manager_count(c,link["club_id"]) if link else 0
    role="Capitán / mánager" if link and link["approved"] else "Jugador"
    s='<h1>Mi perfil</h1><p>'+esc(role)+' · '+esc(u)+' · <a href="/logout">Cerrar sesión</a></p><article><h2>Vincular club de EA SPORTS (opcional)</h2><p>Solo si quieres solicitar ser capitán o mánager de un club. No necesitas vincularlo para participar en el Draft ni navegar por la web. Hasta tres mánagers por club, con aprobación individual.</p>'
    if link:s+='<div class="captain-club-preview">'+captain_crest_markup(link["club_id"])+'<div><strong>'+esc(link["club_name"])+'</strong><small>EA ID '+esc(link["club_id"])+' · '+("Aprobado" if link["approved"] else "Pendiente de aprobación")+' · '+str(occupied)+'/'+str(MAX_MANAGERS_PER_CLUB)+' mánagers</small></div></div>'
    if link and not link["approved"] and occupied>=MAX_MANAGERS_PER_CLUB:s+='<p>El club tiene todas sus plazas ocupadas. Tu solicitud quedará pendiente hasta que haya una plaza disponible.</p>'
    if not link or not link["approved"]:
        s+='<form method="get" action="/perfil"><input name="q" placeholder="Nombre o ID de club EA" maxlength="250" required value="'+esc(q)+'"><button>Buscar club</button></form>'
        if q.strip():
            try:
                results=search_expanded(q[:250])
                for cid,name in results:
                    s+='<form class="captain-club-preview" method="post" action="/perfil/vincular">'+hidden(u)+'<input type="hidden" name="id" value="'+esc(cid)+'"><input type="hidden" name="q" value="'+esc(q[:250])+'">'+captain_crest_markup(cid)+'<div><strong>'+esc(name)+'</strong><small>EA ID '+esc(cid)+'</small></div><button>Solicitar vinculación</button></form>'
                if not results:s+='<p>No se encontraron clubes.</p>'
            except Exception as exc:
                import logging
                logging.getLogger(__name__).exception("EA club search failed")
                status=getattr(exc,"status_code",None)
                s+='<p>EA no disponible ('+esc("HTTP "+str(status) if status else type(exc).__name__)+'). Vuelve a intentarlo.</p>'
    s+='</article><article><h2>Mis partidos</h2>'
    if not link or not link["approved"]:s+='<p>Los partidos del club aparecerán aquí si se aprueba tu solicitud de capitán.</p>'
    for t in get_all():
        if t.get("draft"):continue
        teams={a["team"] for a in assigned if a["tournament"]==t["id"]}
        phases=([(-1,t["league"])] if "league" in t else [(0,t.get("rounds",[]))])+[(ci,cup["rounds"]) for ci,cup in enumerate(t.get("cups",[])) if not t.get("qualification_pending") or any(m.get("manual_teams") for day in cup["rounds"] for m in day)]
        for ci,rounds in phases:
            for r,day in enumerate(rounds):
                for i,m in enumerate(day):
                    if fixture_available(t,ci,m) and (m["a"] in teams or m["b"] in teams):
                        url=f'/relampagos/partido/{t["id"]}/{ci}/{r}/{i}'
                        s+='<p><a href="'+esc(url)+'">'+esc(m["a"])+" — "+esc(m["b"])+'</a> · '+esc(m["time"])+' · '+esc(m["score"] if m["score"] is not None else "Pendiente")+'</p>'
    return page(s+'</article>'+captain_crest_ui())
@router.post("/perfil/vincular")
async def link(req:Request):
    u=user(req);f=await form(req,u)
    try: results=dict(await asyncio.to_thread(search_expanded,f.get("q","")[:250]))
    except Exception: raise HTTPException(502,"EA no disponible")
    cid=f.get("id","")
    if cid not in results: raise HTTPException(400,"Club no encontrado")
    with closing(db()) as c,c:
        c.execute("BEGIN IMMEDIATE")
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
    pending=[x for x in rows if x["club_id"] and not x["approved"]]
    approved=[x for x in rows if x["approved"]]
    approved_clubs={}
    occupied_by_club={}
    for x in approved:
        approved_clubs.setdefault(x["club_id"],x)
        occupied_by_club[x["club_id"]]=occupied_by_club.get(x["club_id"],0)+1
    unlinked=[x for x in rows if not x["club_id"]]
    s='<div class="admin-intro"><div><h1>Usuarios y clubes</h1><p>Aprueba hasta tres mánagers por club de EA SPORTS FC. Cada usuario tiene sus propios permisos.</p></div></div>'
    s+='<div class="admin-kpis"><div class="admin-kpi"><span>USUARIOS</span><strong>'+str(len(rows))+'</strong></div><div class="admin-kpi"><span>SOLICITUDES PENDIENTES</span><strong>'+str(len(pending))+'</strong></div><div class="admin-kpi"><span>CLUBES APROBADOS</span><strong>'+str(len(approved_clubs))+'</strong><small>'+str(len(approved))+' mánagers aprobados</small></div><div class="admin-kpi"><span>SIN VINCULAR</span><strong>'+str(len(unlinked))+'</strong></div></div>'
    s+='<section id="solicitudes" style="scroll-margin-top:85px"><div class="admin-box-title"><h2>Solicitudes de capitán</h2><span class="admin-count">'+str(len(pending))+' pendientes</span></div>'
    def captain_row(x, state, label):
        occupied=occupied_by_club.get(x["club_id"],0)
        full=bool(x["club_id"] and not x["approved"] and occupied>=MAX_MANAGERS_PER_CLUB)
        manager_label=(' · '+str(occupied)+'/'+str(MAX_MANAGERS_PER_CLUB)+' mánagers') if x["club_id"] else ''
        if full:label="Sin plazas"
        result='<div class="captain-row">'+captain_crest_markup(x["club_id"])+'<div class="captain-identity"><strong>'+esc(x["club_name"] or "Sin club vinculado")+'</strong><small>Usuario: '+esc(x["username"])+(' · EA ID '+esc(x["club_id"]) if x["club_id"] else '')+manager_label+'</small></div><span class="captain-state '+state+'">'+label+'</span>'
        if x["club_id"]:
            result+='<form method="post" action="/admin/capitanes/approval">'+hidden("admin")+'<input type="hidden" name="username" value="'+esc(x["username"])+'"><button name="approved" value="'+("0" if x["approved"] else "1")+'"'+(' disabled title="Máximo de tres mánagers aprobados"' if full else '')+'>'+("Revocar" if x["approved"] else "Aprobar club")+'</button></form>'
        return result+'</div>'
    for x in pending:s+=captain_row(x,"pending","Pendiente")
    if not pending:s+='<div class="admin-box"><p>No hay solicitudes de capitán pendientes.</p></div>'
    s+='</section><details class="admin-fold"><summary><strong>Mánagers aprobados</strong><span class="admin-count">'+str(len(approved))+'</span></summary><div class="admin-fold-body">'
    for x in approved:s+=captain_row(x,"approved","Aprobado")
    if not approved:s+='<p>No hay mánagers aprobados.</p>'
    s+='</div></details><details class="admin-fold"><summary><strong>Usuarios sin club</strong><span class="admin-count">'+str(len(unlinked))+'</span></summary><div class="admin-fold-body">'
    for x in unlinked:s+=captain_row(x,"","Sin vincular")
    if not unlinked:s+='<p>No hay usuarios sin club.</p>'
    s+='</div></details><article><h2>Crear cuenta</h2><form method="post" action="/admin/capitanes/account">'+hidden("admin")+'<input name="username" required placeholder="Usuario" aria-label="Usuario"><input name="password" type="password" minlength="12" required placeholder="Contraseña" aria-label="Contraseña"><button>Crear</button></form></article>'
    s+='<article><h2>Asignar clubes a torneos</h2>'
    for t in get_all():
        s+='<details class="admin-fold"><summary>'+esc(t["name"])+'</summary><div class="admin-fold-body">'
        for team in t["teams"]:
            current=next((x["club_id"] for x in links if x["tournament"]==t["id"] and x["team"]==team),"")
            options='<option value="">Sin asignar</option>'+''.join('<option value="'+esc(x["club_id"])+'"'+(' selected' if x["club_id"]==current else '')+'>'+esc(x["club_name"])+'</option>' for x in approved_clubs.values())
            if current and current not in approved_clubs:
                club_name=next((x["club_name"] for x in rows if x["club_id"]==current),None) or team
                options+='<option value="'+esc(current)+'" selected>'+esc(club_name)+' · EA ID '+esc(current)+' (sin mánager aprobado)</option>'
            s+='<form method="post" action="/admin/capitanes/assign">'+hidden("admin")+'<input type="hidden" name="tournament" value="'+esc(t["id"])+'"><input type="hidden" name="team" value="'+esc(team)+'"><strong>'+esc(team)+'</strong><select name="club_id">'+options+'</select><button>Guardar</button></form>' 
        s+='</div></details>'
    return page(s+'</article><p><a href="/admin/relampagos">Gestionar resultados e incidencias →</a></p>'+captain_crest_ui(), section='captains')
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
    username=f.get("username","")
    decision=f.get("approved")
    if not username or decision not in ("0","1"):
        raise HTTPException(400,"Solicitud de aprobación inválida")
    with closing(db()) as c,c:
        # Serialize the count + update. PostgreSQL maps BEGIN IMMEDIATE to
        # its existing transaction advisory lock; SQLite uses a write lock.
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT club_id,approved FROM captain_links WHERE username=?",(username,)).fetchone()
        if not row:
            raise HTTPException(404,"Solicitud no encontrada")
        approved=int(decision=="1")
        if approved and not row["approved"] and manager_count(c,row["club_id"])>=MAX_MANAGERS_PER_CLUB:
            raise HTTPException(409,"Este club ya tiene 3 mánagers aprobados. Revoca uno para habilitar otra plaza.")
        # An EA link belongs to the actual team, not to an individual account.
        # Revoking one manager must never detach the club from its tournaments.
        c.execute("UPDATE captain_links SET approved=? WHERE username=?",(approved,username))
    return RedirectResponse("/admin/capitanes#solicitudes",303)
@router.post("/admin/capitanes/assign")
async def assign(req:Request):
    guard(req);f=await form(req,"admin");tid=f.get("tournament");team=f.get("team");cid=f.get("club_id")
    if not any(t["id"]==tid and team in t["teams"] for t in get_all()):raise HTTPException(400)
    try:
        with closing(db()) as c,c:
            if not cid:c.execute("DELETE FROM tournament_links WHERE tournament=? AND team=?",(tid,team))
            elif c.execute("SELECT 1 FROM captain_links WHERE club_id=? AND approved=1",(cid,)).fetchone():
                c.execute("INSERT INTO tournament_links VALUES(?,?,?) ON CONFLICT(tournament,team) DO UPDATE SET club_id=excluded.club_id",(tid,team,cid))
            elif not c.execute("SELECT 1 FROM tournament_links WHERE tournament=? AND team=? AND club_id=?",(tid,team,cid)).fetchone():
                raise HTTPException(400,"Club no aprobado")
            # An existing official EA link can be retained without an approved manager.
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
    return [m for day in t.get("league",t.get("rounds",[])) for m in day]+[m for cup in t.get("cups",[]) for day in cup["rounds"] for m in day]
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
            mid=str(row.get("matchId") or row.get("match_id") or row.get("id") or "").strip()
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

SYNC_MESSAGES = {
    "synced": "Partido sincronizado con EA. Marcador guardado y clasificación actualizada.",
    "already": "Este partido ya está sincronizado con EA.",
    "not_found": "El sincronizado no está disponible. No se ha encontrado ningún partido. Puedes hacerlo manual.",
    "unavailable": "El sincronizado no está disponible. EA no ha respondido correctamente. Puedes hacerlo manual.",
    "unlinked": "El sincronizado no está disponible. Falta vincular uno o ambos equipos reales en EA. Puedes hacerlo manual.",
    "too_early": "El sincronizado no está disponible. El partido aún no ha comenzado.",
    "ambiguous": "Hay varias coincidencias posibles. Elige el partido correcto o introduce el marcador manualmente.",
    "used": "El partido de EA ya está asociado a otro encuentro. Puedes hacerlo manual.",
    "different": "EA devuelve un marcador distinto al guardado. No se ha cambiado el resultado. Revisa y modifica el marcador manualmente.",
    "tie": "EA devuelve un empate en una eliminatoria. Indica el ganador del desempate manualmente.",
    "reset": "Resultado reiniciado. Marcador vacío. Elige otro partido EA o introduce el resultado manualmente.",
    "review": "Resultado abierto en revisión. Se conserva el marcador anterior para proteger los cruces existentes. Puedes volver a sincronizar o editar.",
    "protected": "El nuevo marcador cambiaría cruces ya publicados o partidos iniciados. Se conserva el resultado anterior.",
    "changed": "El partido o sus clubes han cambiado durante la búsqueda. Actualiza y vuelve a intentarlo.",
    "choices": "Selecciona un encuentro real de EA. No se ha modificado el marcador.",
}


def scheduled_time(value):
    dt=datetime.fromisoformat(value)
    return dt.replace(tzinfo=TZ) if dt.tzinfo is None else dt.astimezone(TZ)


def ea_history(cid, deep=False):
    # The manual lookup can reach older fixtures; some EA servers reject large
    # counts, so fall back to the supported recent-history request.
    for count in ((50, 20, 10) if deep else (10,)):
        try:
            rows=ea("clubs/matches",{"clubIds":cid,"matchType":"friendlyMatch","maxResultCount":count})
            if isinstance(rows,dict):
                rows=next((rows[k] for k in ("matches","data","results") if isinstance(rows.get(k),list)),None)
            if isinstance(rows,list) and (rows or count==10):
                return rows
        except Exception:
            import logging
            logging.getLogger(__name__).warning("EA match history unavailable for club %s (count %s)",cid,count)
    return None


def matched_stats(rows,mid,a,b,score,when,margin,interval):
    # Only display fields actually present in the uniquely matched EA response.
    # Never infer possession, shots, passes or other unavailable statistics.
    stats={}
    for row in rows:
        if candidates([row],a,b,when,margin,interval)!=[(mid,score)]:
            continue
        for key,label in (("shots","Tiros"),("shotsOnTarget","Tiros a puerta"),("possession","Posesión (%)"),("passesMade","Pases completados"),("passes","Pases"),("tacklesMade","Entradas completadas"),("tackles","Entradas")):
            values=[]
            for cid in (a,b):
                club=next((value for k,value in row["clubs"].items() if str(k)==cid),{})
                raw=club.get(key)
                try:
                    value=float(raw)
                    if isinstance(raw,bool) or not 0<=value<=10000 or (key=="possession" and value>100):raise ValueError()
                    values.append(int(value) if value.is_integer() else value)
                except (TypeError,ValueError,OverflowError):
                    break
            if len(values)==2:
                stats[label]=values
    return stats


def matched_players(rows,mid,a,b,score,when,margin,interval):
    # EA can include public in-game player statistics, nested by club and player.
    output=[[],[]]
    for row in rows:
        if candidates([row],a,b,when,margin,interval)!=[(mid,score)]:continue
        players=row.get("players")
        if not isinstance(players,dict):continue
        for i,cid in enumerate((a,b)):
            roster=next((v for k,v in players.items() if str(k)==cid),{})
            if not isinstance(roster,dict):continue
            result=[]
            for player in roster.values():
                if not isinstance(player,dict):continue
                name=player.get("playername") or player.get("playerName")
                if not isinstance(name,str) or not name.strip():continue
                values={"name":name.strip()[:100]}
                for field,aliases in (("Goles",("goals",)),("Asistencias",("assists",)),("Nota",("rating",)),("Tiros",("shots",)),("Pases completados",("passesmade","passesMade")),("Paradas",("saves",))):
                    raw=next((player[k] for k in aliases if k in player),None)
                    try:
                        value=float(raw)
                        if isinstance(raw,bool) or not 0<=value<=(10 if field=="Nota" else 10000):continue
                        values[field]=int(value) if value.is_integer() else value
                    except (ValueError,TypeError,OverflowError):continue
                if len(values)>1:result.append(values)
            if len(result)>len(output[i]):output[i]=result[:30]
    return output


def used_ea_ids(c, target=None):
    """Also protect legacy payloads that predate the global ea_used index."""
    used={str(row[0]) for row in c.execute("SELECT match_id FROM ea_used")}
    for row in c.execute("SELECT payload FROM lightning_tournaments"):
        for m in fixtures(json.loads(row[0])):
            if m.get("ea_match_id"):used.add(str(m["ea_match_id"]))
    # The current fixture can explicitly verify its own existing evidence.
    if target and target.get("ea_match_id"):
        mid=str(target["ea_match_id"])
        count=sum(str(m.get("ea_match_id",""))==mid for row in c.execute("SELECT payload FROM lightning_tournaments") for m in fixtures(json.loads(row[0])))
        if count==1:used.discard(mid)
    return used

def lookup_options(snapshot,m,links,cache,now,deep=False):
    a,b=links.get(m["a"]),links.get(m["b"])
    if not a or not b or a==b:return "unlinked",[],[]
    when=scheduled_time(m["time"])
    margin=min(10,max(7,int(snapshot.get("margin",7))))
    interval=min(120,max(10,int(snapshot.get("interval",20))))
    if not deep and now<when-timedelta(minutes=margin):return "too_early",[],[]
    missing=[cid for cid in (a,b) if cid not in cache]
    if deep and len(missing)>1:
        with ThreadPoolExecutor(max_workers=2) as pool:
            cache.update(zip(missing,pool.map(lambda cid:ea_history(cid,deep=True),missing)))
    else:
        for cid in missing:cache[cid]=ea_history(cid,deep=deep)
    rows=(cache[a] or [])+(cache[b] or [])
    with closing(db()) as c:
        used=used_ea_ids(c,m)
    compatible=dict(candidates(rows,a,b,when,margin,interval))
    options={};conflicts=set()
    for row in rows:
        try:
            clubs={str(cid):club for cid,club in row["clubs"].items()}
            mid=str(row.get("matchId") or row.get("match_id") or row.get("id") or "").strip()
            if not mid or set(clubs)!={a,b}:continue
            raw=row.get("startTime") or row.get("kickoff")
            dt=match_time(raw if raw is not None else row.get("timestamp"))
            score=[int(clubs[x]["goals"]) for x in (a,b)]
            if not all(0<=v<=99 for v in score):continue
            if dt>now+timedelta(minutes=2):continue
            reason="Compatible con el horario";eligible=True;ambiguous=False
            if mid in used:reason="Ya utilizado o descartado";eligible=False
            elif now<when-timedelta(minutes=margin):reason="Este cruce aún no ha comenzado";eligible=False
            elif mid not in compatible:reason="Fuera del horario de este encuentro";eligible=False
            else:
                for other in fixtures(snapshot):
                    if other is m or {other["a"],other["b"]}!={m["a"],m["b"]}:continue
                    other_when=scheduled_time(other["time"])
                    if raw is None and other_when<when and not other.get("ea_match_id"):
                        ambiguous=True
                        reason="Cruce repetido sin ID anterior; requiere selección manual"
                    if any(x[0]==mid for x in candidates([row],a,b,other_when,margin,interval)):
                        ambiguous=True
                        reason="Coincide con otro cruce: verifica fecha y fase"
                        if other_when<when and dt<when:
                            reason="Puede corresponder al cruce anterior";eligible=False
                if m.get("score") is not None and m["score"]!=score:
                    reason="Marcador distinto al guardado; edítalo manualmente";eligible=False
            item=dict(id=mid,score=score,time=dt.isoformat(timespec="minutes"),eligible=eligible,ambiguous=ambiguous,reason=reason)
            if mid in options and (options[mid]["score"]!=score or options[mid]["time"]!=item["time"]):conflicts.add(mid)
            options[mid]=item
        except (KeyError,ValueError,TypeError,AttributeError,OverflowError,OSError):continue
    for mid in conflicts:options[mid].update(eligible=False,reason="Datos EA contradictorios")
    result=sorted(options.values(),key=lambda x:x["time"],reverse=True)
    return ("choices" if result else "unavailable" if cache[a] is None or cache[b] is None else "not_found"),result,rows

def sync_fixture(snapshot,m,links,cache,now,explicit=False,verify_existing=False,selected=None,locator=None):
    if snapshot.get("draft") or (locator is not None and not fixture_available(snapshot,locator[0],m)) or not m.get("a") or not m.get("b") or m.get("bye"):return "changed"
    existing=m["score"] is not None
    if m.get("reset_review") and not explicit:return "changed"
    if existing and not verify_existing:return "already" if m.get("source")=="EA" else "changed"
    if existing and m.get("source")=="Manual" and not selected:return "changed"
    if existing and m.get("source")=="EA" and m.get("ea_match_id") and not selected:return "already"
    when=scheduled_time(m["time"])
    if not explicit and now>when+timedelta(hours=3):return "not_found"
    status,options,rows=lookup_options(snapshot,m,links,cache,now,deep=explicit)
    if status!="choices":return status
    valid=[x for x in options if x["eligible"]]
    if selected:
        chosen=next((x for x in valid if x["id"]==selected),None)
        if not chosen:return "used" if any(x["id"]==selected and "utilizado" in x["reason"] for x in options) else "changed"
    else:
        if len(valid)!=1 or any(x["ambiguous"] for x in valid):
            return "ambiguous" if valid else "used" if any("utilizado" in x["reason"] for x in options) else "not_found"
        chosen=valid[0]
    mid,score=chosen["id"],chosen["score"]
    a,b=links[m["a"]],links[m["b"]]
    margin=min(10,max(7,int(snapshot.get("margin",7))))
    interval=min(120,max(10,int(snapshot.get("interval",20))))
    stats=matched_stats(rows,mid,a,b,score,when,margin,interval)
    players=matched_players(rows,mid,a,b,score,when,margin,interval)
    with closing(db()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(snapshot["id"],)).fetchone()
        if not row:return "changed"
        t=json.loads(row[0])
        if t.get("draft"):return "changed"
        # Use phase/round/index identity, never just names and scheduled time.
        if locator is None:
            targets=[(ci,r,i) for ci,rr in tournament_phases(snapshot) for r,day in enumerate(rr) for i,x in enumerate(day) if x is m]
            if len(targets)!=1:return "changed"
            locator=targets[0]
        phase,r,i=locator
        try:rounds=dict(tournament_phases(t))[phase];target=rounds[r][i]
        except (KeyError,IndexError):return "changed"
        current_links={x["team"]:x["club_id"] for x in c.execute("SELECT * FROM tournament_links WHERE tournament=?",(snapshot["id"],))}
        if current_links.get(m["a"])!=a or current_links.get(m["b"])!=b:return "changed"
        if not fixture_available(t,phase,target) or result_version(target)!=result_version(m):return "changed"
        if mid in used_ea_ids(c,target):return "used"
        if existing and target["score"]!=score:return "different"
        if phase!=-1 and score[0]==score[1] and not existing:return "tie"
        if target.get("ea_match_id")!=mid and not c.execute("INSERT OR IGNORE INTO ea_used VALUES(?)",(mid,)).rowcount:return "used"
        c.execute("INSERT OR IGNORE INTO ea_used VALUES(?)",(mid,))
        target.pop("reset_review",None);target.pop("reset_previous_score",None);target.pop("ea_players",None)
        target.update(score=score,source="EA",ea_match_id=mid,ea_stats=stats)
        if any(players):target["ea_players"]=players
        if not existing:
            if phase==-1:reconcile_qualification(c,t)
            else:
                target["winner"]=target["a"] if score[0]>score[1] else target["b"]
                reconcile_rounds(c,t,phase,rounds)
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
    return "synced"

def sync_once(only=None,verify_existing=False):
    now=datetime.now(TZ); cache={}
    for snapshot in get_all():
        if snapshot.get("draft"):continue
        if only and snapshot["id"]!=only[0]:continue
        with closing(db()) as c:
            links={r["team"]:r["club_id"] for r in c.execute("SELECT * FROM tournament_links WHERE tournament=?",(snapshot["id"],))}
        for ci,rr in tournament_phases(snapshot):
            for r,day in enumerate(rr):
                for i,m in enumerate(day):
                    if not fixture_available(snapshot,ci,m):continue
                    if only and only!=(snapshot["id"],m["a"],m["b"],m["time"]):continue
                    if not only and (m.get("reset_review") or m["score"] is not None or not m["a"] or not m["b"]):continue
                    status=sync_fixture(snapshot,m,links,cache,now,explicit=bool(only),verify_existing=verify_existing and bool(only),locator=(ci,r,i))
                    if only:return status
    return "changed" if only else None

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
    if t.get("draft"):raise HTTPException(404)
    try:
        if min(r,i)<0 or cup < -1:raise IndexError()
        rounds=t["league"] if cup==-1 else (t["cups"][cup]["rounds"] if "league" in t else t["rounds"] if cup==0 else [])
        m=rounds[r][i]
        if not fixture_available(t,cup,m):raise IndexError()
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
def match_center(req:Request,tid:str,cup:int,r:int,i:int,sync:str="",choose:int=0):
    with closing(db()) as c:
        report_table(c)
        t,m,rounds,u,admin,side,links=match_context(c,req,tid,cup,r,i)
        reports=c.execute("SELECT side,ga,gb FROM captain_reports WHERE tid=? AND cup=? AND r=? AND i=?",(tid,cup,r,i)).fetchall()
    url=f"/relampagos/partido/{tid}/{cup}/{r}/{i}"
    score="VS" if m["score"] is None else " : ".join(map(str,m["score"]))
    phase="Jornada "+str(r+1) if cup==-1 else t["cups"][cup]["name"] if t.get("cups") else "Eliminatorias"
    s=report_styles()+'<p><a href="/?page=relampagos">← Volver a Relámpagos</a>'
    if admin:s+=' · <a href="'+esc(admin_fixture_url(tid,cup,r,i))+'">Volver al panel de este partido</a>'
    elif u:s+=' · <a href="/perfil">Mis partidos</a>'
    s+='</p><article style="border:1px solid #d6ad5c;padding:24px;text-align:center;background:radial-gradient(ellipse at top,#45371e,#111318 70%)"><small style="color:#e4bd70">⚡ '+esc(t["name"])+' · '+esc(phase)+'</small><p>'+esc(m["time"].replace("T"," · "))+' · Hora de Madrid</p><div class="lt-hero-teams"><h2>'+crest_placeholder(tid,m["a"])+esc(m["a"] or "Pendiente")+'</h2><strong class="lt-match-score" style="font-size:clamp(24px,6vw,48px)">'+esc(score)+'</strong><h2>'+crest_placeholder(tid,m["b"])+esc(m["b"] or "Pendiente")+'</h2></div><p>'+esc(("En revisión · pendiente de confirmación" if m.get("reset_review") else "Verificado por EA" if m.get("source")=="EA" else "Resultado manual confirmado") if m["score"] is not None else "Pendiente de resultado")+'</p></article>'
    if m.get("source")=="EA" and not m.get("reset_review"):
        s+='<article><h2>Estadísticas del partido · EA</h2><p>ID del partido: '+esc(m.get("ea_match_id") or "No disponible")+'</p>'
        stats=m.get("ea_stats") or {}
        if stats:
            s+='<table style="width:100%;text-align:center;table-layout:fixed;overflow-wrap:anywhere"><thead><tr><th>'+esc(m["a"])+'</th><th>Estadística</th><th>'+esc(m["b"])+'</th></tr></thead><tbody>'
            for label,values in stats.items():
                s+='<tr><td>'+esc(values[0])+'</td><th scope="row">'+esc(label)+'</th><td>'+esc(values[1])+'</td></tr>'
            s+='</tbody></table>'
        players=m.get("ea_players") or []
        for team,roster in zip((m["a"],m["b"]),players):
            if not roster:continue
            columns=[key for key in ("Goles","Asistencias","Nota","Tiros","Pases completados","Paradas") if any(key in player for player in roster)]
            s+='<h3 style="margin-top:20px">'+esc(team)+'</h3><div style="overflow-x:auto"><table style="width:100%;text-align:right"><thead><tr><th style="text-align:left">Jugador</th>'+''.join('<th>'+esc(key)+'</th>' for key in columns)+'</tr></thead><tbody>'
            for player in roster:s+='<tr><th scope="row" style="text-align:left;overflow-wrap:anywhere">'+esc(player["name"])+'</th>'+''.join('<td>'+esc(player.get(key,"—"))+'</td>' for key in columns)+'</tr>'
            s+='</tbody></table></div>'
        if not stats and not any(players):s+='<p>EA ha confirmado el marcador, pero no ha facilitado estadísticas adicionales en el historial consultado.</p>'
        s+='</article>'
    s+='<article id="reportes"><h2>Reportar partido</h2>'
    allowed=(admin or (side and not m.get("reset_review"))) and m["a"] and m["b"] and not m.get("bye")
    if allowed and (m["score"] is None or admin):
        s+='<h3>1. Sincronizar resultado</h3><p>'+("Busca el partido oficial de los dos equipos en EA usando la fecha y hora de este cruce." if all(links.get(m[x]) for x in ("a","b")) else "Falta vincular uno o ambos equipos reales en EA. Solicita la vinculación al administrador.")+'</p><form method="post" action="'+esc(url)+'/buscar" data-sync>'+hidden(u)+'<input type="hidden" name="mode" value="list"><button>Buscar partidos EA</button></form>'
        if admin and m["score"] is not None:s+=reset_form(t,m,r,i,cup)
        if sync in SYNC_MESSAGES:
            s+='<p role="status" class="lt-sync-notice'+(' ok' if sync in ('synced','already') else '')+'">'+esc(SYNC_MESSAGES[sync])+'</p>'
        s+='<hr style="border:0;border-top:1px solid #ffffff20;margin:24px 0"><h3>2. Reporte manual</h3>'
        open_manual=bool(sync and sync not in ('synced','already'))
        if admin:
            s+=edit_result_form(t,m,r,i,cup,open_manual)
        else:
            s+='<details class="lt-manual"'+(' open' if open_manual else '')+'><summary>Hacer reporte manual</summary><p>Introduce el marcador local - visitante. Los dos capitanes deben coincidir; si discrepan, revisará el administrador.</p><form method="post" action="'+esc(url)+'/reportar">'+hidden(u)+'<label>'+esc(m["a"])+' <input type="number" name="ga" min="0" max="99" required></label><label>'+esc(m["b"])+' <input type="number" name="gb" min="0" max="99" required></label><button>Enviar marcador</button></form></details>'
    elif m["score"] is not None:
        if allowed and sync in SYNC_MESSAGES:s+='<p role="status" class="lt-sync-notice ok">'+esc(SYNC_MESSAGES[sync])+'</p>'
        s+='<p>Este resultado ya está confirmado. Si hay un error, contacta con el administrador.</p>'
    elif not u:s+='<p><a href="/login?'+esc(urlencode({"next":url}))+'">Inicia sesión para reportar</a></p>'
    elif not (admin or side):s+='<p>Solo los capitanes aprobados y asignados a este partido pueden reportar.</p>'
    else:s+='<p>El partido aún no tiene los dos equipos definidos.</p>'
    if reports and (admin or side) and m["score"] is None:
        s+='<p>'+esc("En revisión: marcadores distintos" if len(reports)==2 and tuple(reports[0])[1:]!=tuple(reports[1])[1:] else "Reporte recibido. Pendiente de confirmación.")+'</p>'
        for x in reports:s+='<p>'+esc("Local" if x[0]=="a" else "Visitante")+' · '+str(x[1])+' : '+str(x[2])+'</p>'
    if choose and allowed and (m["score"] is None or admin):
        s+='<script>document.addEventListener("DOMContentLoaded",()=>{const f=document.querySelector("form[data-sync]");if(f)f.requestSubmit()})</script>'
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
        if (not admin and (m["score"] is not None or m.get("reset_review"))) or not m["a"] or not m["b"] or m.get("bye"):raise HTTPException(409)
        if not admin and datetime.now(TZ)<scheduled_time(m["time"]):raise HTTPException(409,"Partido aún no iniciado")
        if admin:
            if cup!=-1 and ga==gb and f.get("tie") not in ("a","b"):raise HTTPException(400,"Indica el ganador del desempate")
            correct_result(t,rounds,m,cup,r,i,ga,gb,f.get("tie"),c)
            c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),tid))
            return RedirectResponse(f"/relampagos/partido/{tid}/{cup}/{r}/{i}",303)
        if side:c.execute("INSERT OR REPLACE INTO captain_reports VALUES(?,?,?,?,?,?,?)",(tid,cup,r,i,side,ga,gb))
        rows=c.execute("SELECT ga,gb FROM captain_reports WHERE tid=? AND cup=? AND r=? AND i=?",(tid,cup,r,i)).fetchall()
        if (admin or (len(rows)==2 and tuple(rows[0])==tuple(rows[1]))) and (cup==-1 or ga!=gb):
            m.pop("reset_review",None);m.pop("reset_previous_score",None)
            m.update(score=[ga,gb],source="Manual" if admin else "Capitanes")
            if cup==-1:reconcile_qualification(c,t)
            else:
                m["winner"]=m["a"] if ga>gb else m["b"]
                reconcile_rounds(c,t,cup,rounds)
            c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),tid))
    return RedirectResponse(f"/relampagos/partido/{tid}/{cup}/{r}/{i}",303)

@router.post("/relampagos/partido/{tid}/{cup}/{r}/{i}/buscar")
async def search_match(req:Request,tid:str,cup:int,r:int,i:int):
    with closing(db()) as c:
        t,m,rounds,u,admin,side,links=match_context(c,req,tid,cup,r,i)
        if not (admin or side):raise HTTPException(403)
    f=await form(req,u)
    url=f"/relampagos/partido/{tid}/{cup}/{r}/{i}"
    json_requested="application/json" in req.headers.get("accept","")
    if not admin and (m["score"] is not None or m.get("reset_review")):
        status="changed";options=[]
    elif f.get("match_id"):
        if f.get("version")!=result_version(m):status="changed"
        else:
            status=await asyncio.to_thread(sync_fixture,t,m,links,{},datetime.now(TZ),True,admin,f["match_id"],(cup,r,i))
        options=[]
    else:
        status,options,_=await asyncio.to_thread(lookup_options,t,m,links,{},datetime.now(TZ),True)
    message=SYNC_MESSAGES.get(status,SYNC_MESSAGES["changed"])
    if json_requested:
        return JSONResponse({"status":status,"message":message,"options":options,"version":result_version(m)},headers={"Cache-Control":"no-store"})
    if not f.get("match_id") and (admin or not m.get("reset_review")) and (admin or m.get("score") is None):
        out=report_styles()+'<p><a href="'+esc(url)+'#reportes">← Volver al partido</a></p><article><h1>Seleccionar partido EA</h1><h2>'+esc(m["a"])+' — '+esc(m["b"])+'</h2><p>Horario previsto: '+esc(m["time"])+' · Madrid</p><p role="status">'+esc(message)+'</p>'
        if options:
            out+='<form method="post" action="'+esc(url)+'/buscar">'+hidden(u)+'<input type="hidden" name="version" value="'+result_version(m)+'"><input type="hidden" name="panel" value="'+esc(f.get("panel",""))+'"><label style="width:100%">Encuentros encontrados<select name="match_id" required style="width:100%;margin-top:8px"><option value="">Selecciona un partido</option>'
            for item in options:
                out+='<option value="'+esc(item["id"])+'"'+(' disabled' if not item["eligible"] else '')+'>'+esc(item["time"].replace("T"," ")[:16])+' · '+esc(" : ".join(map(str,item["score"])))+' · ID '+esc(item["id"])+' · '+esc(item["reason"])+'</option>'
            out+='</select></label><button>Confirmar encuentro</button></form>'
        out+='<p><a href="'+esc(url)+'#reportes">Introducir resultado manual</a></p></article>'
        return page(out)
    if f.get("panel") and admin:return RedirectResponse(admin_fixture_url(tid,cup,r,i,status),303)
    return RedirectResponse(url+'?sync='+status+'#reportes',303)

def reset_form(t,m,r,i,cup,admin_panel=False):
    if m.get("score") is None or m.get("bye"):return ""
    url=f"/relampagos/partido/{t['id']}/{cup}/{r}/{i}/reiniciar"
    return ('<form method="post" action="'+esc(url)+'" onsubmit="return confirm(\'¿Reiniciar este resultado? Se vaciará el marcador y se recalcularán los cruces afectados.\')">'
            +hidden("admin")+'<input type="hidden" name="version" value="'+result_version(m)+'">'
            +('<input type="hidden" name="panel" value="1">' if admin_panel else '')+'<button style="background:#372328;color:#ffb5bb;border:1px solid #ae626c">Reiniciar resultado</button></form>')


@router.post("/relampagos/partido/{tid}/{cup}/{r}/{i}/reiniciar")
async def reset_match(req:Request,tid:str,cup:int,r:int,i:int):
    # Only an administrator may reopen a confirmed result. A version
    # check prevents overwriting a result updated since the panel loaded.
    guard(req)
    f=await form(req,"admin")
    with closing(db()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        t,m,rounds,u,admin,side,links=match_context(c,req,tid,cup,r,i)
        if not admin:raise HTTPException(403)
        if not m.get("a") or not m.get("b") or m.get("bye") or m.get("score") is None or f.get("version")!=result_version(m):
            raise HTTPException(409,"El partido ha cambiado. Actualiza la página.")
        if "score" in f and f["score"]!=json.dumps(m["score"],separators=(",",":")):raise HTTPException(409,"El resultado ha cambiado.")
        clear_result(c,t,cup,r,i,m,"Reinicio administrativo")
        if cup==-1:reconcile_qualification(c,t)
        else:reconcile_rounds(c,t,cup,rounds)
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),tid))
    status="reset"
    if "application/json" in req.headers.get("accept",""):
        return JSONResponse({"status":status,"message":SYNC_MESSAGES[status]},headers={"Cache-Control":"no-store"})
    return RedirectResponse(admin_fixture_url(tid,cup,r,i,status) if f.get("panel") else f"/relampagos/partido/{tid}/{cup}/{r}/{i}?sync={status}#reportes",303)


