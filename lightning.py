"""Torneos relámpago: importación de nombres, cuadro y resultados."""
import html
import hmac
from contextlib import closing
import json
import re
import secrets
import unicodedata
from datetime import datetime, timedelta
from urllib.parse import parse_qs
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from admin_panel import conn, guard, page, signature

router = APIRouter()
PHONE = re.compile(r"(?<!\d)(?:\+34[\s.-]*)?[6789](?:[\s.-]*\d){8}(?!\d)")
def parse_teams(raw):
    names, seen = [], set()
    for line in raw.splitlines():
        # A numbered entry must have a separator; phone-only lines are ignored.
        m = re.match(r"^\s*\d{1,3}\s*[-–—.)\:]\s*(.+)$", line)
        if not m:
            continue
        name = PHONE.sub("", m.group(1).split("📲")[0]).strip(" \t|/–—-")
        if not name or not any(c.isalpha() for c in name):
            continue
        key = unicodedata.normalize("NFKC", name).casefold()
        if key not in seen:
            names.append(name[:100]); seen.add(key)
    return names

def match(a,b,when,bye=False):
    return dict(a=a,b=b,score=None,winner=a if bye else None,bye=bye,time=when.isoformat(timespec="minutes"))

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

def group_schedule(teams,start,interval):
    if len(teams) not in (8,16):
        raise ValueError("El formato de grupos requiere exactamente 8 o 16 equipos.")
    shuffled=list(teams);secrets.SystemRandom().shuffle(shuffled)
    half=len(shuffled)//2
    groups=[dict(name="Grupo A",teams=shuffled[:half]),dict(name="Grupo B",teams=shuffled[half:])]
    # Round-robin inside each group. All teams play each other once.
    rounds=[[] for _ in range(half-1)]
    for group in groups:
        circle=list(group["teams"])
        for r,day in enumerate(rounds):
            day.extend(match(circle[i],circle[-1-i],start+timedelta(minutes=r*interval)) for i in range(half//2))
            circle=[circle[0],circle[-1],*circle[1:-1]]
    return groups,rounds

def group_standings(t):
    rows=standings(t)
    return [dict(name=g["name"],teams=g["teams"],standings=[x for x in rows if x["team"] in g["teams"]]) for g in t.get("groups",[])]

def crossed_cup(name,a,b,pos,start,interval):
    i,j=pos
    rounds=[[match(a[i],b[j],start),match(b[i],a[j],start)],
            [match(None,None,start+timedelta(minutes=interval))]]
    return dict(name=name,teams=[a[i],a[j],b[i],b[j]],rounds=rounds)

def qualify(t):
    if t["cups"] or any(m["score"] is None for day in t["league"] for m in day): return
    start=datetime.fromisoformat(t["date"]+"T"+t["start"])+timedelta(minutes=len(t["league"])*t["interval"])
    if t.get("groups"):
        a,b=([x["team"] for x in g["standings"]] for g in group_standings(t))
        t["cups"]=[crossed_cup(CUPS[0],a,b,(0,1),start,t["interval"]),
                   crossed_cup(CUPS[1],a,b,(4,5) if len(a)==8 else (2,3),start,t["interval"])]
        return
    ordered=[x["team"] for x in standings(t)]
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
    c.execute("CREATE TABLE IF NOT EXISTS tournament_links (tournament TEXT, team TEXT, club_id TEXT, PRIMARY KEY(tournament,team), UNIQUE(tournament,club_id))")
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

def all_fixtures(t):
    return [m for day in t.get("league",[]) for m in day]+[m for day in t.get("rounds",[]) for m in day]+[m for cup in t.get("cups",[]) for day in cup["rounds"] for m in day]

def stage(t,cup):
    if cup==-1:return t["league"]
    if cup<0:raise ValueError("Competición inválida.")
    if "league" in t:return t["cups"][cup]["rounds"]
    if cup!=0:raise ValueError("Competición inválida.")
    return t["rounds"]

def locate(t,cup,r,i):
    if min(r,i)<0:raise ValueError("Partido inválido.")
    return stage(t,cup)[r][i]

def apply_result(t,cup,r,i,a,b,*,tie=None,source="manual",ea_match_id=None):
    m=locate(t,cup,r,i)
    if m.get("score") is not None or m.get("winner") or not m["a"] or not m["b"]:raise ValueError("Partido no disponible o ya cerrado.")
    if not (type(a) is int and type(b) is int and 0<=a<=99 and 0<=b<=99):raise ValueError("Marcador inválido.")
    if cup!=-1 and a==b and tie not in ("a","b"):raise ValueError("Indica el ganador del desempate.")
    m.update(score=[a,b],source=source)
    if ea_match_id:m["ea_match_id"]=ea_match_id
    elif source=="manual":m.pop("ea_match_id",None)
    m.pop("sync_hold",None)
    if cup==-1:
        qualify(t)
    else:
        m["winner"]=m["a"] if a>b or (a==b and tie=="a") else m["b"]
        advance(stage(t,cup))

def reset_result(t,cup,r,i):
    m=locate(t,cup,r,i)
    if m.get("score") is None:raise ValueError("El partido no tiene marcador.")
    if cup==-1:
        if any(x.get("score") is not None for c in t.get("cups",[]) for day in c["rounds"] for x in day):
            raise ValueError("Hay eliminatorias disputadas. Corrige esas actas antes de modificar la liga.")
        t["cups"]=[]
    else:
        rounds=stage(t,cup)
        descendant=i
        for day in rounds[r+1:]:
            descendant//=2
            if day[descendant].get("score") is not None:
                raise ValueError("Hay un partido posterior disputado; reinícialo primero.")
    m.update(score=None,winner=None,sync_hold=True)
    m.pop("source",None)
    # Retain EA id for safe explicit re-confirmation. The used-ID ledger stays intact.
    if cup!=-1:advance(stage(t,cup))

def progress(t):
    matches=[m for m in all_fixtures(t) if not m.get("bye") and m.get("a") and m.get("b")]
    played=sum(m.get("score") is not None for m in matches)
    verified=sum(m.get("source") in ("EA","EA_MONID") for m in matches if m.get("score") is not None)
    cups=t.get("cups",[]) if "league" in t else [{"rounds":t.get("rounds",[])}]
    finished=bool(cups) and all(c["rounds"] and c["rounds"][-1][0].get("winner") for c in cups)
    return dict(played=played,total=len(matches),verified=verified,status="finished" if finished else "playing" if played else "scheduled")

@router.get("/api/relampagos")
def public_tournaments():
    c=database()
    try:
        by_t={}
        for row in c.execute("SELECT tournament,team FROM tournament_links"):
            by_t.setdefault(row["tournament"],[]).append(row["team"])
    finally:c.close()
    tournaments=[]
    for t in get_all():
        published=dict(t,progress=progress(t),linked_teams=by_t.get(t["id"],[]))
        if "league" in t:published.update(standings=standings(t),groups=group_standings(t))
        tournaments.append(published)
    from fastapi.responses import JSONResponse
    return JSONResponse({"tournaments":tournaments},headers={"Cache-Control":"no-store"})

def csrf(req):
    return signature("lightning-form:"+req.cookies.get("intocables_admin",""))

def hidden_fields(t,r,i,cup,token):
    return ''.join('<input type="hidden" name="'+key+'" value="'+esc(value)+'">' for key,value in
                   (("id",t["id"]),("cup",cup),("round",r),("match",i),("csrf",token)))

def fixture(t,m,r,i,cup,token,linked):
    text='<div class="admin-match"><div><strong>'+esc(m["a"] or "Pendiente")+' — '+esc(m["b"] or ("Pase directo" if m["bye"] else "Pendiente"))+'</strong><small>'+esc(m["time"].replace("T"," "))+'</small></div>'
    score=m["score"];fields=hidden_fields(t,r,i,cup,token)
    if score is not None:
        text+='<b>'+str(score[0])+' : '+str(score[1])+'</b><small>'+({'EA':'EA directo','EA_MONID':'EA vía Monid · confirmado'}.get(m.get("source"),"Manual"))+'</small>'
        if m["winner"]:text+='<small>Clasifica: '+esc(m["winner"])+'</small>'
        text+='<form method="post" action="/admin/relampagos/reset" onsubmit="return confirm(&quot;¿Reiniciar este marcador?&quot;)">'+fields+'<button>Reiniciar</button></form>'
    elif m["a"] and m["b"]:
        text+='<div><small>'+("Revisión manual" if m.get("sync_hold") else "Pendiente")+'</small>'
        if m["a"] in linked and m["b"] in linked:
            text+='<form method="post" action="/admin/relampagos/check">'+fields+'<button name="provider" value="ea">Buscar partido EA</button><button name="provider" value="monid">Monid gratis</button></form>'
        else:text+='<p><small>Vincula ambos clubes para comprobar el partido en EA.</small></p>'
        text+='</div><form method="post" action="/admin/relampagos/result">'+fields+'<input aria-label="Goles local" type="number" name="a" min="0" max="99" required style="width:65px"><input aria-label="Goles visitante" type="number" name="b" min="0" max="99" required style="width:65px">'
        if cup!=-1:text+='<select name="tie"><option value="">Desempate</option><option value="a">'+esc(m["a"])+'</option><option value="b">'+esc(m["b"])+'</option></select>'
        text+='<button>Guardar manual</button></form>'
    return text+'</div>'

@router.get("/admin/relampagos",response_class=HTMLResponse)
def admin_tournaments(req:Request):
    guard(req)
    token=csrf(req)
    parts=['<p><a href="/admin">← Panel de control</a></p><h1>Relámpagos</h1><p>Organización y resultados · Clubes Pro</p><article><h2>Nuevo torneo</h2><p>Importa la lista numerada. Se descartan los teléfonos. Elige liguilla de tres jornadas o grupos con cruces directos.</p><form method="post" action="/admin/relampagos/create"><input type="hidden" name="csrf" value="'+token+'"><label>Nombre <input name="name" value="Relámpago Los Intocables" maxlength="100" required></label><label>Fecha <input type="date" name="date" required></label><label>Inicio <input type="time" name="start" value="22:20" required></label><label>Cierre <input type="time" name="close" value="19:00" required></label><label>Minutos por jornada <input type="number" name="interval" min="10" max="120" value="20" required style="width:80px"></label><label>Margen <select name="margin"><option value="7">±7 min</option><option value="10">±10 min</option></select></label><label>Formato <select name="format"><option value="1">Champions League</option><option value="2">Champions + Europa League</option><option value="3" selected>Champions + Europa + Conference</option><option value="groups">Grupos A/B · 8 o 16 equipos · semifinales</option></select></label><textarea name="raw" maxlength="50000" style="width:100%;min-height:180px" placeholder="Pega aquí el mensaje con los equipos…" required></textarea><p id="import-info" style="width:100%;color:#e8c479"></p><button>Importar y generar liguilla</button></form></article>']
    for t in get_all():
        with closing(database()) as c:
            linked={row["team"] for row in c.execute("SELECT team FROM tournament_links WHERE tournament=?",(t["id"],))}
        p=progress(t)
        parts.append('<details class="admin-fold"><summary><div><strong>'+esc(t["name"])+'</strong><small>'+esc(t["date"])+' · '+str(len(t["teams"]))+' equipos · '+str(p["played"])+'/'+str(p["total"])+' partidos · '+str(len(linked))+' clubes EA</small></div></summary><div class="admin-fold-body">')
        parts.append('<p><a href="/admin/capitanes">Vincular clubes EA</a> · <a href="/admin/monid">Scouting Monid · 0 USD</a> · <a href="/api/relampagos/sync/status">Estado de sincronización</a></p>')
        if "league" in t:
            parts.append('<h3>'+("Fase de grupos" if t.get("groups") else "Fase de liga")+' · '+str(len(t["league"]))+' jornadas</h3>')
            for r,day in enumerate(t["league"]):
                parts.append('<details class="admin-fold"><summary><strong>Jornada '+str(r+1)+'</strong><span class="admin-count">'+str(sum(m["score"] is not None for m in day))+'/'+str(len(day))+'</span></summary><div class="admin-fold-body">')
                parts.extend(fixture(t,m,r,i,-1,token,linked) for i,m in enumerate(day))
                parts.append('</div></details>')
            parts.append('<details class="admin-fold"><summary><strong>Clasificación general</strong></summary><div class="admin-fold-body" style="overflow:auto"><table style="width:100%;text-align:left"><thead><tr><th>POS</th><th>Equipo</th><th>PJ</th><th>DG</th><th>PTS</th><th>Destino</th></tr></thead><tbody>')
            groups=group_standings(t) or [{"name":"","standings":standings(t)}]
            for group in groups:
                if group["name"]:parts.append('<tr><th colspan="6">'+esc(group["name"])+'</th></tr>')
                for i,x in enumerate(group["standings"]):
                    if t.get("groups"):
                        positions=(4,5) if len(group["standings"])==8 else (2,3)
                        cup=CUPS[0] if i<2 else CUPS[1] if i in positions else "—"
                    else:
                        cup=next((CUPS[j] for j in range(len(t["sizes"])) if i<sum(t["sizes"][:j+1])),"")
                    parts.append('<tr><td>'+str(i+1)+'</td><td>'+esc(x["team"])+'</td><td>'+str(x["pj"])+'</td><td>'+str(x["dg"])+'</td><td>'+str(x["pts"])+'</td><td>'+esc(cup)+'</td></tr>')
            parts.append('</tbody></table><p>Desempate: puntos, diferencia de goles, goles a favor, victorias y sorteo inicial.</p></div></details>')
            cups=t["cups"]
            if not cups:parts.append('<p>Las eliminatorias se generarán al completar la fase inicial.</p>')
        else: cups=[dict(name="Eliminatoria",rounds=t["rounds"])]
        for c,cup in enumerate(cups):
            champion=cup["rounds"][-1][0]["winner"]
            parts.append('<details class="admin-fold"><summary><strong>'+esc(cup["name"])+('</strong><small>Campeón: '+esc(champion) if champion else '</strong><small>Eliminatorias')+'</small></summary><div class="admin-fold-body">')
            for r,matches in enumerate(cup["rounds"]):
                parts.append('<details class="admin-fold"><summary><strong>'+round_name(len(matches))+'</strong></summary><div class="admin-fold-body">')
                parts.extend(fixture(t,m,r,i,c,token,linked) for i,m in enumerate(matches))
                parts.append('</div></details>')
            parts.append('</div></details>')
        parts.append('</div></details>')
    parts.append(r"""<script>
    (()=>{const f=document.querySelector('form[action="/admin/relampagos/create"]'),raw=f.elements.raw,info=document.getElementById('import-info');function update(){const v=raw.value,date=v.match(/(?:^|[^\d])(\d{1,2})[\/.-](\d{1,2})[\/.-](\d{4})(?!\d)/m);if(date)f.elements.date.value=date[3]+'-'+date[2].padStart(2,'0')+'-'+date[1].padStart(2,'0');for(const line of v.split(/\r?\n/)){const m=line.match(/(?:^|[^\d])([01]?\d|2[0-3]):([0-5]\d)(?!\d)/);if(!m)continue;const time=m[1].padStart(2,'0')+':'+m[2];if(/cierr|cerr|inscripci/i.test(line))f.elements.close.value=time;else if(/inicio|hora|⏰|🕙/i.test(line))f.elements.start.value=time;}const n=v.split(/\r?\n/).filter(l=>/^\s*\d{1,3}\s*[-–—.):]\s*.*[\p{L}]/u.test(l)).length;info.textContent=n+' entradas detectadas · '+(n%2?'Número impar: revisa la lista antes de generar.':'Formato según selección.');}raw.addEventListener('input',update);})();
    </script>""")
    return page("".join(parts))

async def form(req):
    guard(req)
    raw=await req.body()
    if len(raw)>250000:
        raise HTTPException(413,"Mensaje demasiado largo")
    f={k:v[0] for k,v in parse_qs(raw.decode("utf-8")).items()}
    if not hmac.compare_digest(f.get("csrf",""),csrf(req)):
        raise HTTPException(403,"Solicitud no autorizada.")
    return f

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
        group_format=f.get("format")=="groups"
        groups,league=group_schedule(teams,start,interval) if group_format else ([],league_schedule(teams,start,interval))
        sizes=[] if group_format else cup_sizes(len(teams),int(f.get("format","3")))
        seed=list(teams);secrets.SystemRandom().shuffle(seed)
        t=dict(id=secrets.token_hex(8),name=name,date=f["date"],start=f["start"],close=f["close"],teams=teams,league=league,groups=groups,cups=[],sizes=sizes,seed=seed,interval=interval,margin=10 if f.get("margin")=="10" else 7)
    except (ValueError,KeyError) as e:
        return fail(str(e))
    c=database()
    try:
        with c: c.execute("INSERT INTO lightning_tournaments VALUES(?,?)",(t["id"],json.dumps(t,ensure_ascii=False)))
    finally: c.close()
    return RedirectResponse("/admin/relampagos",303)

def update_result(f,reset=False):
    c=database()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(f.get("id",""),)).fetchone()
        if not row:return fail("Torneo no encontrado.")
        t=json.loads(row[0]);r,i,cup=int(f["round"]),int(f["match"]),int(f["cup"])
        if reset:reset_result(t,cup,r,i)
        else:apply_result(t,cup,r,i,int(f["a"]),int(f["b"]),tie=f.get("tie"))
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        c.commit()
    except (ValueError,KeyError,IndexError) as e:
        return fail(str(e))
    finally:c.close()
    return RedirectResponse("/admin/relampagos",303)

@router.post("/admin/relampagos/result")
async def record_result(req:Request):
    return update_result(await form(req))

@router.post("/admin/relampagos/reset")
async def reset(req:Request):
    return update_result(await form(req),reset=True)
