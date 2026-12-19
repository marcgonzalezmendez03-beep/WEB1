"""Torneos relámpago: importación de nombres, cuadro y resultados."""
import html
import hashlib
import copy
import asyncio
import logging
import json
import re
import secrets
import unicodedata
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import parse_qs
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from admin_panel import conn, guard, page

router = APIRouter()
PHONE = re.compile(r"(?<!\d)(?:\+34[\s.-]*)?[6789](?:[\s.-]*\d){8}(?!\d)")
def parse_teams(raw):
    names, seen = [], set()
    for line in raw.splitlines():
        line = line.strip()
        if not line or re.search(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\b\d{1,2}:\d{2}\b", line):
            continue
        if line.startswith(("📲","☎","📞")):
            continue
        name = re.sub(r"^\s*(?:\d{1,3}\s*[-–—.):]|[•●*.-])\s*", "", line)
        name = PHONE.sub("", name.split("📲")[0]).strip(" \t|/–—-")
        if not name or not any(c.isalpha() for c in name):
            continue
        key = unicodedata.normalize("NFKC", name).casefold()
        if key not in seen:
            names.append(name[:100]); seen.add(key)
    return names

def match(a,b,when,bye=False):
    return dict(a=a,b=b,score=None,winner=a if bye else None,bye=bye,time=when.isoformat(timespec="minutes"))

def split_groups(teams, size=12):
    if not 4<=size<=128 or size%2:
        raise ValueError("El tamaño debe ser par, entre 4 y 128 equipos.")
    if not teams or len(teams)%size:
        raise ValueError(f"Introduce un múltiplo de {size} equipos únicos. No se descarta ningún equipo.")
    return [teams[i:i+size] for i in range(0,len(teams),size)]

def league_schedule(teams,start,interval):
    if not 4<=len(teams)<=128 or len(teams)%2:
        raise ValueError("Para tres partidos por equipo sin repeticiones se necesitan entre 4 y 128 equipos y un número par.")
    circle=list(teams)
    secrets.SystemRandom().shuffle(circle)
    rounds=[]
    for r in range(3):
        rounds.append([match(circle[i],circle[-1-i],start+timedelta(minutes=r*interval)) for i in range(len(circle)//2)])
        circle=[circle[0],circle[-1],*circle[1:-1]]
    return rounds

def standings(t):
    rows={name:dict(team=name,pj=0,g=0,e=0,p=0,gf=0,gc=0,dg=0,pts=0) for name in t["teams"]}
    for day in t["league"]:
        for m in day:
            if m["score"] is None: continue
            a,b=m["score"]
            for name,gf,gc in [(m["a"],a,b),(m["b"],b,a)]:
                x=rows[name];x["pj"]+=1;x["gf"]+=gf;x["gc"]+=gc;x["dg"]+=gf-gc
                x["g"]+=int(gf>gc);x["e"]+=int(gf==gc);x["p"]+=int(gf<gc)
                x["pts"]+=3 if gf>gc else 1 if gf==gc else 0
    return sorted(rows.values(),key=lambda x:(-x["pts"],-x["dg"],-x["gf"],-x["g"],t["seed"].index(x["team"])))

def make_bracket(teams,start,interval):
    size=1 << (len(teams)-1).bit_length()
    byes=size-len(teams)
    pairs=[[teams[i],None] for i in range(byes)]
    remaining=teams[byes:]
    pairs += [[remaining[i],remaining[-1-i]] for i in range(len(remaining)//2)]
    rounds=[]
    count=size//2
    while count:
        r=len(rounds)
        rounds.append([match(*(pairs[i] if r==0 else (None,None)),start+timedelta(minutes=interval*r),bye=r==0 and pairs[i][1] is None) for i in range(count)])
        count//=2
    advance(rounds)
    return rounds

CUPS=["Champions League","Europa League","Conference League"]
def cup_sizes(n,k):
    if k not in (1,2,3) or n<2*k: raise ValueError("No hay suficientes equipos para el formato elegido.")
    return [n//k+int(i<n%k) for i in range(k)]

def group_tables(t):
    rows = standings(t)
    return [[x for x in rows if x["team"] in group] for group in t["groups"]]

def qualify(t):
    if t["cups"] or any(m["score"] is None for day in t["league"] for m in day): return
    ordered=[x["team"] for x in standings(t)]
    start=datetime.fromisoformat(t["date"]+"T"+t["start"])+timedelta(minutes=3*t["interval"])
    if t.get("groups"):
        a,b = group_tables(t)
        teams = [a[0]["team"], b[1]["team"], b[0]["team"], a[1]["team"]]
        rounds = [[match(teams[0],teams[1],start),match(teams[2],teams[3],start)],
                  [match(None,None,start+timedelta(minutes=t["interval"]))]]
        t["cups"].append(dict(name="GRUPOS · Eliminatorias",teams=teams,rounds=rounds))
        return
    offset=0
    for name,n in zip(CUPS,t["sizes"]):
        teams=ordered[offset:offset+n];offset+=n
        t["cups"].append(dict(name=name,teams=teams,rounds=make_bracket(teams,start,t["interval"])))

def advance(rounds):
    for r in range(1,len(rounds)):
        for i,m in enumerate(rounds[r]):
            m["a"] = rounds[r-1][2*i]["winner"]
            m["b"] = rounds[r-1][2*i+1]["winner"]

def database():
    c=conn()
    c.execute("CREATE TABLE IF NOT EXISTS lightning_tournaments (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    c.commit()
    return c

def get_all():
    c=database()
    try:
        return [json.loads(row[0]) for row in c.execute("SELECT payload FROM lightning_tournaments ORDER BY rowid DESC")]
    finally:
        c.close()

def esc(x):
    return html.escape(str(x),quote=True)

def round_name(n):
    return {1:"Final",2:"Semifinales",4:"Cuartos de final",8:"Octavos de final",16:"Dieciseisavos",32:"Ronda de 64",64:"Ronda de 128"}.get(n,"Ronda")

@router.get("/api/relampagos")
def public_tournaments():
    from fastapi.responses import JSONResponse
    return JSONResponse({"tournaments":[dict(t,standings=standings(t),group_standings=group_tables(t) if t.get("groups") else None) if "league" in t else t for t in get_all()]}, headers={"Cache-Control":"no-store, max-age=0"})

def can_draw_pending(t):
    return datetime.now(ZoneInfo("Europe/Madrid")) >= datetime.fromisoformat(t["date"]+"T23:30").replace(tzinfo=ZoneInfo("Europe/Madrid"))

def team_label(t,name):
    if not name: return esc("Pendiente")
    cid=t.get("_ea_links",{}).get(name)
    if not cid: return esc(name)+' <span style="color:#aaa;font-size:11px">EA pendiente</span>'
    return esc(name)+' <span title="Club vinculado a EA · ID '+esc(cid)+'" style="color:#75d99b;font-size:11px">✓ EA</span>'

def result_version(m):
    # Prevent a stale admin form from silently overwriting a newer correction.
    return hashlib.sha256(json.dumps(m, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def edit_result_form(t,m,r,i,cup):
    score=m["score"]
    if score is None or not m["a"] or not m["b"] or m.get("bye"):
        return ""
    fields={"id":t["id"],"cup":cup,"round":r,"match":i,"version":result_version(m)}
    text='<details style="grid-column:1/-1"><summary style="cursor:pointer;color:#e8c479;font-weight:750">Editar resultado</summary><form method="post" action="/admin/relampagos/result" style="justify-content:flex-start;margin-top:8px" onsubmit="return confirm(&quot;¿Guardar la corrección de este partido?&quot;)">'
    for name,value in fields.items():
        text+='<input type="hidden" name="'+esc(name)+'" value="'+esc(value)+'">'
    for side,team,goals in (("a",m["a"],score[0]),("b",m["b"],score[1])):
        text+='<label>'+esc(team)+' <input name="'+side+'" type="number" min="0" max="99" required value="'+str(goals)+'" style="width:76px"></label>'
    if cup!=-1:
        text+='<label>Ganador si empatan <select name="tie"><option value="">Desempate</option>'
        for side in ("a","b"):
            selected=' selected' if m.get("winner")==m[side] else ''
            text+='<option value="'+side+'"'+selected+'>'+esc(m[side])+'</option>'
        text+='</select></label>'
    return text+'<button>Guardar corrección</button></form></details>'

def fixture(t,m,r,i,cup):
    text='<div class="admin-match"><div><strong>'+team_label(t,m["a"])+' — '+(team_label(t,m["b"]) if m["b"] else esc("Pase directo" if m["bye"] else "Pendiente"))+'</strong><small>'+esc(m["time"].replace("T"," "))+'</small></div>'
    if m["score"] is None and m["a"] and m["b"]:
        text+='<form method="post" action="/admin/relampagos/search-match"><input type="hidden" name="id" value="'+esc(t["id"])+'"><input type="hidden" name="cup" value="'+str(cup)+'"><input type="hidden" name="round" value="'+str(r)+'"><input type="hidden" name="match" value="'+str(i)+'"><button>Buscar resultado en EA</button></form>'
    score=m["score"]
    if score is not None:
        text+='<b>'+str(score[0])+' : '+str(score[1])+'</b><small>'+('Verificado por EA' if m.get('source')=='EA' else 'Manual')+'</small>'
        if m["winner"]:text+='<small>Clasifica: '+esc(m["winner"])+'</small>'
        text+=edit_result_form(t,m,r,i,cup)
    elif m["a"] and m["b"]:
        text+='<form method="post" action="/admin/relampagos/result"><input type="hidden" name="id" value="'+esc(t["id"])+'"><input type="hidden" name="cup" value="'+str(cup)+'"><input type="hidden" name="round" value="'+str(r)+'"><input type="hidden" name="match" value="'+str(i)+'"><input aria-label="Goles local" type="number" name="a" min="0" max="99" required style="width:65px"><input aria-label="Goles visitante" type="number" name="b" min="0" max="99" required style="width:65px">'
        if cup!=-1:text+='<select name="tie"><option value="">Desempate</option><option value="a">'+esc(m["a"])+'</option><option value="b">'+esc(m["b"])+'</option></select>'
        text+='<button>Guardar</button></form>'
    return text+'</div>'

@router.get("/admin/relampagos",response_class=HTMLResponse)
def admin_tournaments(req:Request):
    guard(req)
    parts=['<p><a href="/admin">← Panel de control</a></p><h1>Relámpagos</h1><p>Organización y resultados · Clubes Pro</p><article><h2>Nuevo torneo</h2><p>Pega nombres o una lista de WhatsApp. Se buscarán coincidencias exactas en EA; las ambiguas se podrán vincular desde Capitanes. Se descartan los teléfonos. Se crean relámpagos del tamaño elegido en el orden de la lista: Gold, Bronze y Silver. Cada equipo juega tres jornadas antes de las eliminatorias.</p><form method="post" action="/admin/relampagos/create"><label>Nombre <input name="name" value="Relámpago" maxlength="100" required></label><label>Fecha <input type="date" name="date" required></label><label>Inicio <input type="time" name="start" value="22:20" required></label><label>Cierre <input type="time" name="close" value="19:00" required></label><label>Minutos por jornada <input type="number" name="interval" min="10" max="120" value="20" required style="width:80px"></label><label>Margen <select name="margin"><option value="7">±7 min</option><option value="10">±10 min</option></select></label><label>Equipos por torneo <input type="number" name="group_size" min="4" max="128" step="2" placeholder="Automático"></label><label>Formato <select name="format"><option value="groups" selected>GRUPOS (8 equipos)</option><option value="1">Champions League</option><option value="2">Champions + Europa League</option><option value="3">Champions + Europa + Conference</option></select></label><textarea name="raw" maxlength="50000" style="width:100%;min-height:180px" placeholder="Pega aquí el mensaje con los equipos…" required></textarea><p id="import-info" style="width:100%;color:#e8c479"></p><button>Importar y generar liguilla</button></form></article>']
    from captains import db as links_db
    c=links_db()
    try:
        all_links=list(c.execute("SELECT tournament,team,club_id FROM tournament_links"))
    finally: c.close()
    for t in get_all():
        t["_ea_links"]={row[1]:row[2] for row in all_links if row[0]==t["id"]}
        parts.append('<details class="admin-fold"><summary><div><strong>'+esc(t["name"])+'</strong><small>'+esc(t["date"])+' · '+str(len(t["teams"]))+' equipos</small></div></summary><div class="admin-fold-body">')
        parts.append('<form method="post" action="/admin/relampagos/delete" onsubmit="return confirm(\'¿Eliminar definitivamente este relámpago y sus resultados?\')"><input type="hidden" name="id" value="'+esc(t["id"])+'"><button style="color:#ff7777">Eliminar relámpago</button></form>')
        parts.append('<article style="border:1px solid #9d824a;border-radius:16px;padding:18px;margin:12px 0"><h3>Verificación de equipos EA · '+str(len(t["_ea_links"]))+'/'+str(len(t["teams"]))+'</h3>')
        for team in t["teams"]:
            parts.append('<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;padding:10px;border-bottom:1px solid #333"><strong>'+team_label(t,team)+'</strong><form method="get" action="/admin/relampagos/verify"><input type="hidden" name="id" value="'+esc(t["id"])+'"><input type="hidden" name="team" value="'+esc(team)+'"><button>Buscar en EA</button></form></div>')
        parts.append('</article>')
        if "league" in t:
            parts.append('<h3>Fase de liga · 3 jornadas</h3>')
            if any(m["score"] is None for day in t["league"] for m in day):
                if can_draw_pending(t):
                    parts.append('<form method="post" action="/admin/relampagos/draw-pending" onsubmit="return confirm(\'¿Marcar todos los pendientes como 0-0?\')"><input type="hidden" name="id" value="'+esc(t["id"])+'"><button>Marcar pendientes como empate (0-0)</button></form>')
                else:
                    parts.append('<p>Empates administrativos disponibles a partir de las 23:30.</p>')
            if len(t["teams"])==8 and not t.get("groups") and not t["cups"] and all(m["score"] is None for day in t["league"] for m in day):
                parts.append('<form method="post" action="/admin/relampagos/convert-groups"><input type="hidden" name="id" value="'+esc(t["id"])+'"><button>Convertir a 2 grupos de 4 (regenera cruces sin resultados)</button></form>')
            sections=[(chr(65+gi),set(g)) for gi,g in enumerate(t["groups"])] if t.get("groups") else [(None,set(t["teams"]))]
            parts.append('<div style="display:grid;grid-template-columns:repeat('+str(len(sections))+',minmax(0,1fr));gap:16px;align-items:start;overflow-x:auto">')
            for label,members in sections:
                parts.append('<section style="min-width:0;border:1px solid #554b35;border-radius:14px;padding:12px;background:rgba(15,24,39,.65)">')
                if label: parts.append('<h3 style="padding:16px;background:#18263b;border-left:4px solid #e8c479;border-radius:10px;color:#e8c479">GRUPO '+label+' · 4 equipos</h3>')
                for r,day in enumerate(t["league"]):
                    indexed=[(i,m) for i,m in enumerate(day) if m["a"] in members and m["b"] in members]
                    parts.append('<details class="admin-fold" open><summary><strong>Jornada '+str(r+1)+'</strong><span class="admin-count">'+str(sum(m["score"] is not None for i,m in indexed))+'/'+str(len(indexed))+'</span></summary><div class="admin-fold-body">')
                    parts.extend(fixture(t,m,r,i,-1) for i,m in indexed)
                    parts.append('</div></details>')
                parts.append('</section>')
            parts.append('</div>')
            parts.append('<details class="admin-fold"><summary><strong>Clasificación general</strong></summary><div class="admin-fold-body" style="overflow:auto"><table style="width:100%;text-align:left"><thead><tr><th>POS</th><th>Equipo</th><th>PJ</th><th>DG</th><th>PTS</th><th>Destino</th></tr></thead><tbody>')
            tables=group_tables(t) if t.get("groups") else [standings(t)]
            for gi,table in enumerate(tables):
                if t.get("groups"): parts.append('<tr><th colspan="6">Grupo '+chr(65+gi)+'</th></tr>')
                for i,x in enumerate(table):
                    cup=("Semifinal" if i<2 else "Eliminado") if t.get("groups") else next((CUPS[j] for j in range(len(t["sizes"])) if i<sum(t["sizes"][:j+1])),"")
                    parts.append('<tr><td>'+str(i+1)+'</td><td>'+esc(x["team"])+'</td><td>'+str(x["pj"])+'</td><td>'+str(x["dg"])+'</td><td>'+str(x["pts"])+'</td><td>'+esc(cup)+'</td></tr>')
            parts.append('</tbody></table><p>Desempate: puntos, diferencia de goles, goles a favor, victorias y sorteo inicial.</p></div></details>')
            cups=t["cups"]
            if not cups and t.get("groups"):
                parts.append('<section style="margin-top:20px;padding:18px;border:1px solid #ad8c4d;border-radius:14px"><h3>SEMIFINALES</h3><div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px"><div class="admin-match">1.º Grupo A — 2.º Grupo B</div><div class="admin-match">1.º Grupo B — 2.º Grupo A</div></div><h3>FINAL</h3><div class="admin-match">Ganador semifinal 1 — Ganador semifinal 2</div><p>Clasificación automática al completar las jornadas.</p></section>')
            elif not cups:parts.append('<p>Las eliminatorias se generarán al completar todos los partidos de liga.</p>')
        else: cups=[dict(name="Eliminatoria",rounds=t["rounds"])]
        for c,cup in enumerate(cups):
            champion=cup["rounds"][-1][0]["winner"]
            parts.append('<details class="admin-fold" open><summary><strong>'+esc(cup["name"])+('</strong><small>Campeón: '+esc(champion) if champion else '</strong><small>Eliminatorias')+'</small></summary><div class="admin-fold-body">')
            for r,matches in enumerate(cup["rounds"]):
                parts.append('<details class="admin-fold" open><summary><strong>'+round_name(len(matches))+'</strong></summary><div class="admin-fold-body">')
                parts.extend(fixture(t,m,r,i,c) for i,m in enumerate(matches))
                parts.append('</div></details>')
            parts.append('</div></details>')
        parts.append('</div></details>')
    parts.append(r"""<script>
    (()=>{const f=document.querySelector('form[action="/admin/relampagos/create"]'),raw=f.elements.raw,info=document.getElementById('import-info');function update(){const v=raw.value,date=v.match(/(?:^|[^\d])(\d{1,2})[\/.-](\d{1,2})[\/.-](\d{4})(?!\d)/m);if(date)f.elements.date.value=date[3]+'-'+date[2].padStart(2,'0')+'-'+date[1].padStart(2,'0');for(const line of v.split(/\r?\n/)){const m=line.match(/(?:^|[^\d])([01]?\d|2[0-3]):([0-5]\d)(?!\d)/);if(!m)continue;const time=m[1].padStart(2,'0')+':'+m[2];if(/cierr|cerr|inscripci/i.test(line))f.elements.close.value=time;else if(/inicio|hora|⏰|🕙|🕒/i.test(line))f.elements.start.value=time;}const names=v.split(/\r?\n/).map(l=>l.trim()).filter(l=>!/^([📲☎📞])/u.test(l)&&!/\d{1,2}[\/.-]\d{1,2}[\/.-]\d{2,4}|\b\d{1,2}:\d{2}\b/.test(l)).map(l=>l.replace(/^\s*(?:\d{1,3}\s*[-–—.):]|[•●*.-])\s*/,"").split("📲")[0].replace(/(?:\+34[\s.-]*)?[6789](?:[\s.-]*\d){8}/g,"").trim()).filter(l=>/\p{L}/u.test(l));const n=new Set(names.map(l=>l.normalize("NFKC").toLowerCase())).size;const size=Number(f.elements.group_size.value||n);info.textContent=n+' entradas detectadas · '+(!Number.isInteger(size)||size<4||size>128||size%2?'Tamaño inválido.':n%size?'Faltan '+(size-n%size)+' equipos para completar el último grupo.':(n/size)+' relámpagos de '+size+' equipos.');}raw.addEventListener('input',update);f.elements.group_size.addEventListener('input',update);})();
    </script>""")
    return page("".join(parts))

async def form(req):
    guard(req)
    raw=await req.body()
    if len(raw)>250000:
        raise HTTPException(413,"Mensaje demasiado largo")
    return {k:v[0] for k,v in parse_qs(raw.decode("utf-8")).items()}

def fail(message):
    return HTMLResponse('<p>'+esc(message)+'</p><a href="/admin/relampagos">Volver al panel</a>',status_code=400)

@router.post("/admin/relampagos/create")
async def create_tournament(req:Request):
    f=await form(req)
    try:
        teams=parse_teams(f.get("raw",""))
        name=f["name"].strip()[:100]
        if not name: raise ValueError("Introduce un nombre.")
        start=datetime.fromisoformat(f["date"]+"T"+f["start"])
        close=datetime.fromisoformat(f["date"]+"T"+f["close"])
        if close>start: raise ValueError("El cierre no puede ser posterior al inicio.")
        interval=int(f["interval"])
        if not 10<=interval<=120: raise ValueError("Intervalo inválido.")
        group_mode=f.get("format")=="groups"
        if group_mode and len(teams)!=8: raise ValueError("GRUPOS requiere exactamente 8 equipos.")
        groups=split_groups(teams,8 if group_mode else int(f.get("group_size") or len(teams)))
        batch=secrets.token_hex(8)
        tournaments=[]
        for i,group in enumerate(groups):
            tier=["Gold","Bronze","Silver"][i%3]
            seed=list(group);secrets.SystemRandom().shuffle(seed)
            tournaments.append(dict(id=secrets.token_hex(8),batch=batch,group_number=i+1,tier=tier,name=f"{name} {i+1} — {tier}",date=f["date"],start=f["start"],close=f["close"],teams=group,league=league_schedule(group,start,interval),cups=[],sizes=[4] if group_mode else cup_sizes(len(group),int(f.get("format","3"))),seed=seed,interval=interval,margin=10 if f.get("margin")=="10" else 7))
            if group_mode:
                t=tournaments[-1]
                t["groups"]=[seed[:4],seed[4:]]
                t["format"]="groups"
                t["name"]=name+" — GRUPOS"
                a,b=[league_schedule(g,start,interval) for g in t["groups"]]
                t["league"]=[x+y for x,y in zip(a,b)]
    except (ValueError,KeyError) as e:
        return fail(str(e))
    from captains import db as links_db, search
    def resolve():
        found = {}
        for team in teams:
            try:
                norm = lambda x: unicodedata.normalize("NFKC", x).casefold().strip()
                exact = {cid for cid, official in search(team) if norm(official) == norm(team)}
                if len(exact) == 1:
                    found[team] = exact.pop()
            except Exception:
                logging.getLogger(__name__).exception("EA lookup failed for %s", team)
        return found
    found = await asyncio.to_thread(resolve)
    c=links_db()
    try:
        with c:
            c.executemany("INSERT INTO lightning_tournaments VALUES(?,?)",[(t["id"],json.dumps(t,ensure_ascii=False)) for t in reversed(tournaments)])
            for t in tournaments:
                for team in t["teams"]:
                    cid = found.get(team)
                    if cid and sum(found.get(other) == cid for other in t["teams"]) == 1:
                        c.execute("INSERT INTO tournament_links(tournament,team,club_id) VALUES(?,?,?)",(t["id"],team,cid))
    finally: c.close()
    return RedirectResponse("/admin/relampagos",303)

def correct_result(t,rounds,m,cup,r,i,a,b,tie,c):
    """Correct an existing result without resetting or replacing any played match."""
    new_winner=None
    if cup!=-1:
        new_winner=m["a"] if a>b or (a==b and tie=="a") else m["b"]
    if m["score"]==[a,b] and (cup==-1 or m["winner"]==new_winner):
        return False

    if cup==-1 and t.get("cups"):
        # Check qualification in a private copy only. Never regenerate live cups.
        preview=copy.deepcopy(t)
        preview["league"][r][i]["score"]=[a,b]
        preview["cups"]=[]
        qualify(preview)
        if [(x["name"],x["teams"]) for x in preview["cups"]] != [(x["name"],x["teams"]) for x in t["cups"]]:
            raise ValueError("La corrección cambiaría los cruces ya publicados. No se ha modificado ningún resultado.")

    if cup!=-1 and new_winner!=m["winner"] and r+1<len(rounds):
        next_match=rounds[r+1][i//2]
        # Never change an opponent in a match that could already be in progress.
        now=datetime.now(ZoneInfo("Europe/Madrid"))
        start=datetime.fromisoformat(next_match["time"])
        if start.tzinfo is None:
            start=start.replace(tzinfo=ZoneInfo("Europe/Madrid"))
        reported=False
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='captain_reports'").fetchone():
            reported=bool(c.execute("SELECT 1 FROM captain_reports WHERE tid=? AND cup=? AND r=? AND i=? LIMIT 1",(t["id"],cup,r+1,i//2)).fetchone())
        if next_match["score"] is not None or next_match["winner"] or reported or now>=start:
            raise ValueError("El siguiente partido ya ha comenzado o tiene reportes. No se ha modificado ningún resultado.")

        # Update only the dependent slot in a future, unplayed match.
        next_match["a" if i%2==0 else "b"]=new_winner

    m["score"]=[a,b]
    m["source"]="Manual"
    # Preserve the EA match id and ea_used entry to avoid reimporting it elsewhere.
    if cup!=-1:
        m["winner"]=new_winner
    return True

@router.post("/admin/relampagos/result")
async def record_result(req:Request):
    f=await form(req)
    c=database()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(f.get("id",""),)).fetchone()
        if not row: return fail("Torneo no encontrado.")
        t=json.loads(row[0])
        r,i=int(f["round"]),int(f["match"])
        if r<0 or i<0: raise ValueError("Partido inválido.")
        cup=int(f.get("cup","0"))
        if cup < -1: raise ValueError("Competición inválida.")
        rounds=t["league"] if cup==-1 else (t["cups"][cup]["rounds"] if "league" in t else t["rounds"])
        m=rounds[r][i]
        if not m["a"] or not m["b"] or m.get("bye"): return fail("Partido no disponible.")
        editing=m["score"] is not None
        if editing:
            if f.get("version")!=result_version(m):
                return fail("El resultado ha cambiado o ya estaba cerrado. Actualiza el panel y usa Editar resultado.")
        elif m["winner"] or f.get("version"):
            return fail("El partido ha cambiado. Actualiza el panel.")
        a,b=int(f["a"]),int(f["b"])
        if not (0<=a<=99 and 0<=b<=99): raise ValueError("Marcador inválido.")
        tie=f.get("tie")
        if cup!=-1 and a==b and tie not in ("a","b"): raise ValueError("Indica el ganador del desempate.")
        if editing:
            if not correct_result(t,rounds,m,cup,r,i,a,b,tie,c):
                return RedirectResponse("/admin/relampagos",303)
        else:
            m["score"]=[a,b]
            m["source"]="Manual"
            if cup==-1:
                qualify(t)
            else:
                m["winner"]=m["a"] if a>b or (a==b and tie=="a") else m["b"]
                advance(rounds)
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        c.commit()
    except (ValueError,KeyError,IndexError) as e:
        return fail(str(e))
    finally: c.close()
    return RedirectResponse("/admin/relampagos",303)

@router.post("/admin/relampagos/draw-pending")
async def draw_pending(req:Request):
    f=await form(req)
    c=database()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(f.get("id",""),)).fetchone()
        if not row: return fail("Torneo no encontrado.")
        t=json.loads(row[0])
        if not can_draw_pending(t): return fail("Disponible a partir de las 23:30.")
        for day in t.get("league",[]):
            for m in day:
                if m["score"] is None and m["a"] and m["b"]:
                    m["score"]=[0,0]
                    m["source"]="admin_draw"
        if "league" in t:
            qualify(t)
            c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        c.commit()
    finally: c.close()
    return RedirectResponse("/admin/relampagos",303)

@router.post("/admin/relampagos/delete")
async def delete_tournament(req:Request):
    f=await form(req)
    from captains import db as links_db
    c=links_db()
    try:
        c.execute("BEGIN IMMEDIATE")
        tid=f.get("id","")
        if not c.execute("SELECT id FROM lightning_tournaments WHERE id=?",(tid,)).fetchone():
            return fail("Torneo no encontrado.")
        c.execute("DELETE FROM tournament_links WHERE tournament=?",(tid,))
        c.execute("DELETE FROM lightning_tournaments WHERE id=?",(tid,))
        c.commit()
    finally:
        c.close()
    return RedirectResponse("/admin/relampagos",303)

@router.post("/admin/relampagos/search-match")
async def admin_search_match(req:Request):
    f=await form(req)
    from captains import sync_once
    try:
        cup,r,i=int(f["cup"]),int(f["round"]),int(f["match"])
        if cup < -1 or r<0 or i<0: raise ValueError("Partido inválido.")
        t=next(t for t in get_all() if t["id"]==f["id"])
        rounds=t["league"] if cup==-1 else t["cups"][cup]["rounds"]
        m=rounds[r][i]
        if not m["a"] or not m["b"]: return fail("Partido pendiente de equipos.")
    except (ValueError,KeyError,IndexError,StopIteration):
        return fail("Partido no encontrado.")
    await asyncio.to_thread(sync_once, (t["id"],m["a"],m["b"],m["time"]))
    return RedirectResponse("/admin/relampagos",303)

@router.get("/admin/relampagos/verify",response_class=HTMLResponse)
def verify_team(req:Request,id:str,team:str,q:str=""):
    guard(req)
    from captains import search
    t=next((x for x in get_all() if x["id"]==id and team in x["teams"]),None)
    if not t: return fail("Equipo no encontrado.")
    q=(q or team)[:80]
    out='<p><a href="/admin/relampagos">← Relámpagos</a></p><h1>Verificar '+esc(team)+'</h1><form method="get"><input type="hidden" name="id" value="'+esc(id)+'"><input type="hidden" name="team" value="'+esc(team)+'"><input name="q" value="'+esc(q)+'"><button>Buscar</button></form>'
    try:
        results=search(q)
    except Exception:
        return page(out+'<p>EA no disponible. Inténtalo de nuevo.</p>')
    if not results: out+='<p>No se encontraron clubes. Prueba otro nombre.</p>'
    for cid,name in results:
        out+='<article><strong>'+esc(name)+'</strong> · ID '+esc(cid)+'<form method="post" action="/admin/relampagos/verify"><input type="hidden" name="id" value="'+esc(id)+'"><input type="hidden" name="team" value="'+esc(team)+'"><input type="hidden" name="q" value="'+esc(q)+'"><input type="hidden" name="cid" value="'+esc(cid)+'"><button>Vincular este club</button></form></article>'
    return page(out)

@router.post("/admin/relampagos/verify")
async def verify_team_save(req:Request):
    f=await form(req)
    from captains import db as links_db, search
    tid,team,cid=f.get("id"),f.get("team"),f.get("cid")
    if not any(t["id"]==tid and team in t["teams"] for t in get_all()): return fail("Equipo no encontrado.")
    try:
        results=dict(await asyncio.to_thread(search,f.get("q","")[:80]))
    except Exception:
        return fail("EA no disponible.")
    if cid not in results: return fail("Club no encontrado en EA.")
    c=links_db()
    try:
        with c:
            if c.execute("SELECT 1 FROM tournament_links WHERE tournament=? AND club_id=? AND team<>?",(tid,cid,team)).fetchone(): return fail("Club ya vinculado a otro equipo.")
            c.execute("INSERT INTO tournament_links VALUES(?,?,?) ON CONFLICT(tournament,team) DO UPDATE SET club_id=excluded.club_id",(tid,team,cid))
    finally: c.close()
    return RedirectResponse("/admin/relampagos",303)

@router.post("/admin/relampagos/convert-groups")
async def convert_groups(req:Request):
    f=await form(req)
    c=database()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(f.get("id",""),)).fetchone()
        if not row: return fail("Torneo no encontrado.")
        t=json.loads(row[0])
        if len(t["teams"])!=8 or t.get("groups") or t.get("cups") or not t.get("league") or any(m["score"] is not None for day in t["league"] for m in day):
            return fail("Solo se pueden convertir torneos de ocho equipos sin resultados.")
        t["groups"]=[t["seed"][:4],t["seed"][4:]]
        t["format"]="groups"
        t["sizes"]=[4]
        start=datetime.fromisoformat(t["date"]+"T"+t["start"])
        a,b=[league_schedule(g,start,t["interval"]) for g in t["groups"]]
        t["league"]=[x+y for x,y in zip(a,b)]
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        c.commit()
    finally: c.close()
    return RedirectResponse("/admin/relampagos",303)
