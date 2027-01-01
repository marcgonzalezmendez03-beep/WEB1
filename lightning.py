"""Torneos relámpago: importación de nombres, cuadro y resultados."""
import html
import hashlib
import hmac
import copy
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
import json
import re
import secrets
import unicodedata
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import parse_qs, urlencode
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from admin_panel import conn, guard, page, signature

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

def grouped_sizes(size):
    """Two even, near-equal groups so every team plays all three matchdays."""
    if not 8<=size<=128 or size%2:
        raise ValueError("GRUPOS requiere entre 8 y 128 equipos por relámpago, en número par.")
    a=(size//4)*2
    return a,size-a


def league_schedule(teams,start,interval):
    if not 4<=len(teams)<=128 or len(teams)%2:
        raise ValueError("Para tres partidos por equipo sin repeticiones se necesitan entre 4 y 128 equipos y un número par.")
    # Adjacent ELO seeds meet on the first day; subsequent rounds rotate.
    circle=list(teams[::2])+list(reversed(teams[1::2]))
    rounds=[]
    for r in range(3):
        rounds.append([match(circle[i],circle[-1-i],start+timedelta(minutes=r*interval)) for i in range(len(circle)//2)])
        circle=[circle[0],circle[-1],*circle[1:-1]]
    return rounds

def double_groups(seed):
    """Two independent finals; at 16+ teams, each half has two pools."""
    n=len(seed)
    if not 4<=n<=128:raise ValueError("Grupos Doble admite de 4 a 128 equipos.")
    count=4 if n>=16 else 2
    # Prefer even pools where possible; at most one odd pool.
    sizes=[2*(n//(2*count)) for _ in range(count)]
    remainder=n-sum(sizes)
    for i in range(remainder//2):sizes[i]+=2
    if remainder%2:sizes[-1]+=1
    result=[];offset=0
    for size in sizes:
        result.append(seed[offset:offset+size]);offset+=size
    return result

def double_schedule(group,start,interval):
    n=len(group)
    if n==2:return [[match(*group,start)],[],[]]
    if n%2==0:return league_schedule(group,start,interval)
    # An odd-sized pool cannot give every team exactly three matches.
    # An odd cycle across three matchdays gives each team two fair matches.
    circle=list(group)
    days=[[],[],[]]
    for i in range(n):
        r=2 if i==n-1 else i%2
        days[r].append(match(circle[i],circle[(i+1)%n],start+timedelta(minutes=r*interval)))
    return days

def balanced_pools(seed, a, b):
    """Distribute adjacent ranked seeds in alternating pairs, respecting pool sizes."""
    pools=[[],[]]
    for i,team in enumerate(seed):
        side=(i//2+i%2)%2
        if len(pools[side]) >= (a,b)[side]:side=1-side
        pools[side].append(team)
    return pools


def setup_group_format(t,mode,start):
    seed=t["seed"];interval=t["interval"]
    if mode=="groups":
        a,b=grouped_sizes(len(seed));groups=balanced_pools(seed,a,b) if t.get("elo") else [seed[:a],seed[a:]]
        schedules=[league_schedule(g,start,interval) for g in groups]
    elif mode=="groups_double":
        groups=double_groups(seed)
        if t.get("elo") and len(groups)==4:
            groups=balanced_pools(groups[0]+groups[1],len(groups[0]),len(groups[1]))+balanced_pools(groups[2]+groups[3],len(groups[2]),len(groups[3]))
        schedules=[double_schedule(g,start,interval) for g in groups]
    else:raise ValueError("Modalidad de grupos no válida.")
    t.update(groups=groups,format=mode,group_cups=True,sizes=[4],cups=[])
    t["league"]=[sum((days[r] for days in schedules),[]) for r in range(3)]

def group_plan(t):
    """One source of truth for qualification, admin previews and public UI."""
    groups=t.get("groups",[])
    if not groups:return []
    def cross(name,a,b,i=0):
        return dict(name=name,pairs=[[[a,i],[b,i+1]],[[b,i],[a,i+1]]])
    # Explicit exception for the existing 22 December Gold tournament:
    # retain both groups and the original league; use two crossover trophies.
    # Never reinterpret brackets that have already been created.
    if t.get("id")=="ee5829cbefe533db" and t.get("format")=="groups_double" and len(groups)==2 and min(map(len,groups))>=4:
        names=[cup["name"] for cup in t.get("cups",[])]
        if names==["Relámpago Gold"]:
            return [cross("Relámpago Gold",0,1)]
        if not names or names==["Relámpago 1 · 1.º y 2.º","Relámpago 2 · 3.º y 4.º"]:
            return [cross("Relámpago 1 · 1.º y 2.º",0,1),cross("Relámpago 2 · 3.º y 4.º",0,1,2)]
    if t.get("format")=="groups_double":
        if len(groups)==4:
            return [cross("Relámpago 1",0,1),cross("Relámpago 2",2,3)]
        result=[]
        for gi,g in enumerate(groups):
            if len(g)>=4:pairs=[[[gi,0],[gi,3]],[[gi,1],[gi,2]]]
            elif len(g)==3:pairs=[[[gi,0],None],[[gi,1],[gi,2]]]
            else:pairs=[[[gi,0],[gi,1]]]
            result.append(dict(name=f"Relámpago {gi+1}",pairs=pairs))
        return result
    if not t.get("group_cups"):
        return [cross("GRUPOS · Eliminatorias",0,1)]
    offset=4 if min(map(len,groups))>=8 else 2
    return [cross("Champions League",0,1),cross("Europa League",0,1,offset)]

def slot_label(slot):
    return f"{slot[1]+1}.º Grupo {chr(65+slot[0])}" if slot is not None else "Pase directo"

def group_destination(t,gi,rank):
    for cup in group_plan(t):
        if [gi,rank] in [slot for pair in cup["pairs"] for slot in pair]:
            return cup["name"]
    return "Eliminado"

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

def qualify(t, plan=None, preview=False):
    if t["cups"] or (not preview and any(m["score"] is None for day in t["league"] for m in day)): return
    ordered=[x["team"] for x in standings(t)]
    start=datetime.fromisoformat(t["date"]+"T"+t["start"])+timedelta(minutes=3*t["interval"])
    if t.get("groups"):
        tables=group_tables(t)
        for plan in (group_plan(t) if plan is None else plan):
            pairs=[[tables[slot[0]][slot[1]]["team"] if slot is not None else None for slot in pair] for pair in plan["pairs"]]
            rounds=[[match(a,b,start,bye=b is None) for a,b in pairs]]
            if len(pairs)==2:
                rounds.append([match(None,None,start+timedelta(minutes=t["interval"]))])
            advance(rounds)
            t["cups"].append(dict(name=plan["name"],teams=[team for pair in pairs for team in pair if team],rounds=rounds))
        return
    offset=0
    for name,n in zip(CUPS,t["sizes"]):
        teams=ordered[offset:offset+n];offset+=n
        t["cups"].append(dict(name=name,teams=teams,rounds=make_bracket(teams,start,t["interval"])))

def winner_pair(rounds,r,i):
    a,b=rounds[r-1][2*i].get("winner"),rounds[r-1][2*i+1].get("winner")
    return a,None if a is not None and a==b else b


def advance(rounds):
    for r in range(1,len(rounds)):
        for i,m in enumerate(rounds[r]):
            a,b=winner_pair(rounds,r,i)
            if m.get("manual_teams"):
                m["automatic_slot"]=dict(a=a,b=b,bye=False)
            else:
                m.update(a=a,b=b)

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

def creation_date_field(today=None):
    """Choose a Madrid-local calendar day without typing it; retain an ISO date for the API."""
    today=today or datetime.now(ZoneInfo("Europe/Madrid")).date()
    weekdays=("lunes","martes","miércoles","jueves","viernes","sábado","domingo")
    months=("enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre")
    options=[]
    for offset in range(31):
        day=today+timedelta(days=offset)
        prefix="Hoy · " if offset==0 else "Mañana · " if offset==1 else ""
        label=f"{prefix}{weekdays[day.weekday()]} {day.day} de {months[day.month-1]}"
        if day.year!=today.year:label+=f" de {day.year}"
        options.append(f'<option value="{day.isoformat()}">{esc(label)}</option>')
    return ('<div class="lt-create-date" style="max-width:100%;display:flex;flex-wrap:wrap;gap:8px;align-items:center">'
            '<label data-date-quick hidden>Fecha del torneo <select aria-label="Elige el día del torneo" style="max-width:100%;min-width:0">'
            +''.join(options)+'<option value="other">Otra fecha…</option></select></label>'
            '<label data-date-custom>Fecha <input type="date" name="date" required value="'+today.isoformat()+'"></label></div>'
            """<script>(()=>{const box=document.currentScript.previousElementSibling,quick=box.querySelector('[data-date-quick]'),custom=box.querySelector('[data-date-custom]'),select=quick.querySelector('select'),date=custom.querySelector('input');
            function sync(){const listed=Array.from(select.options).some(option=>option.value===date.value);select.value=listed?date.value:'other';custom.hidden=listed;}
            quick.hidden=false;sync();
            select.addEventListener('change',()=>{if(select.value==='other'){custom.hidden=false;date.focus();return;}date.value=select.value;sync();});
            date.addEventListener('change',sync);})();</script>""")


def round_name(n):
    return {1:"Final",2:"Semifinales",4:"Cuartos de final",8:"Octavos de final",16:"Dieciseisavos",32:"Ronda de 64",64:"Ronda de 128"}.get(n,"Ronda")

def editable_round(rounds,r):
    return 0<=r<len(rounds) and len(rounds[r]) in (1,2)


def preview_cups(t):
    """Build empty scheduled fixtures for pre-qualification manual selection."""
    if t.get("cups"):return t["cups"]
    preview=copy.deepcopy(t)
    preview["cups"]=[]
    qualify(preview,preview=True)
    if not any(m["score"] is None for day in t["league"] for m in day):return preview["cups"]
    for cup in preview["cups"]:
        cup["teams"]=[]
        for day in cup["rounds"]:
            for m in day:m.update(a=None,b=None,winner=None,bye=False)
    return preview["cups"]


def fixture_available(t,cup,m):
    return cup==-1 or not t.get("qualification_pending") or bool(m.get("manual_teams"))


def public_cups(t):
    cups=t.get("cups",[])
    if not t.get("qualification_pending"):return cups
    if not any(m.get("manual_teams") for cup in cups for day in cup["rounds"] for m in day):return []
    # Expose only explicitly selected matches while automatic qualification is suspended.
    return [{**cup,"teams":list(dict.fromkeys(team for day in cup["rounds"] for m in day if m.get("manual_teams") for team in (m["a"],m["b"]) if team)),
             "rounds":[[m if m.get("manual_teams") else match(None,None,datetime.fromisoformat(m["time"])) for m in day] for day in cup["rounds"]]} for cup in cups]


@router.get("/api/relampagos")
def public_tournaments():
    from fastapi.responses import JSONResponse
    return JSONResponse({"tournaments":[dict(t,cups=public_cups(t),standings=standings(t),group_standings=group_tables(t) if t.get("groups") else None,group_plan=group_plan(t)) if "league" in t else t for t in get_all() if not t.get("draft")]}, headers={"Cache-Control":"no-store, max-age=0"})

def can_draw_pending(t):
    return datetime.now(ZoneInfo("Europe/Madrid")) >= datetime.fromisoformat(t["date"]+"T23:30").replace(tzinfo=ZoneInfo("Europe/Madrid"))

def crest_placeholder(tid,team):
    if not team:return ""
    initials="".join(x[0] for x in str(team).split()[:2]).upper() or "–"
    return '<span class="lt-server-crest" aria-hidden="true" data-lt-tid="'+esc(tid)+'" data-lt-team="'+esc(team)+'"><span>'+esc(initials)+'</span></span>'


def team_label(t,name):
    if not name: return esc("Pendiente")
    cid=t.get("_ea_links",{}).get(name)
    if not cid: return esc(name)+' <span style="color:#81510b;font-size:11px">EA pendiente · ELO sin verificar</span>'
    rating=t.get("elo",{}).get(name)
    return crest_placeholder(t["id"],name)+esc(name)+' <span title="Club vinculado a EA · ID '+esc(cid)+'" style="color:#17633b;font-size:11px">✓ EA · ID '+esc(cid)+'</span>'+(' <span style="color:#81510b;font-size:11px" title="Valoración EA al generar el torneo">ELO '+esc(rating)+'</span>' if rating is not None else ' <span style="color:#81510b;font-size:11px">ELO sin verificar al crear</span>')

def result_version(m):
    # Prevent a stale admin form from silently overwriting a newer correction.
    return hashlib.sha256(json.dumps(m, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def fixture_id(tid,cup,r,i):
    return f"fixture-{tid}-{cup}-{r}-{i}"


def admin_fixture_url(tid,cup,r,i,status=""):
    focus=fixture_id(tid,cup,r,i)
    params={"focus":focus}
    if status:params["sync"]=status
    return "/admin/relampagos?"+urlencode(params)+"#"+focus


def fields_html(fields):
    return ''.join('<input type="hidden" name="'+esc(name)+'" value="'+esc(value)+'">' for name,value in fields.items())


def report_styles():
    return """<style>
    .lt-server-crest{display:inline-flex;width:24px;height:24px;align-items:center;justify-content:center;vertical-align:middle;margin-right:6px;border-radius:50%;border:1px solid #ffffff20;background:#ffffff08;color:#aab8ca;font-size:9px;font-weight:800;flex-shrink:0}.lt-server-crest img{width:100%;height:100%;object-fit:contain;display:block}.lt-server-crest:has(img){border:0;background:transparent}.lt-hero-teams .lt-server-crest{display:flex;width:62px;height:62px;margin:0 auto 8px;font-size:18px}.lt-admin-groups{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}.lt-admin-groups.single{grid-template-columns:minmax(0,1fr)}
    .admin-match.lt-report{display:block;min-width:0;scroll-margin-top:16px}.lt-report-head{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center}.lt-report-head .score{text-align:right}.lt-report-head small{display:block}
    .lt-report-actions{display:flex;flex-wrap:wrap;gap:7px;align-items:center;margin-top:12px}.lt-report-actions form{justify-content:flex-start}.lt-report-actions button,.lt-report-actions a,.lt-manual summary{font-size:13px;font-weight:750;padding:9px 12px;border-radius:8px;line-height:1.35}.lt-report-actions a,.lt-manual summary{background:#242933;color:#e8c479;border:1px solid #e8c47955;cursor:pointer;display:inline-block}.lt-manual{margin-top:9px}.lt-report .lt-manual summary{padding:9px 12px;list-style:none}.lt-report .lt-manual summary::after{content:none}.lt-manual form{margin-top:10px;justify-content:flex-start!important}.lt-manual label{display:flex;flex-direction:column;gap:4px;min-width:0;overflow-wrap:anywhere;flex:1 1 115px}.lt-manual input[type=number]{width:100%;max-width:100px}.lt-manual form button{white-space:normal}.lt-lookup{font-size:12px!important}.lt-sync-notice{margin:12px 0;padding:12px;background:#302819;border:1px solid #d5b36c66;border-radius:9px;color:#ffe1a0}.lt-sync-notice.ok{background:#153126;color:#9be5ae;border-color:#469f62}.lt-match-score{font-variant-numeric:tabular-nums;white-space:nowrap}.lt-report [disabled]{opacity:.6;cursor:wait}.lt-team-links{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}.lt-team-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 0;border-bottom:1px solid #ffffff15}.lt-team-row strong{flex:1 1 140px;overflow-wrap:anywhere}.lt-team-row form{flex:1 1 240px}.lt-team-row input{min-width:0;flex:1}.lt-hero-teams{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:10px;align-items:center}.lt-hero-teams h2{overflow-wrap:anywhere;margin:0;font-size:clamp(16px,3vw,26px)}
    @media(max-width:850px){.lt-admin-groups{grid-template-columns:minmax(0,1fr)}}
    @media(max-width:480px){.lt-report-actions>*{max-width:100%}.lt-report-actions a,.lt-report-actions button{white-space:normal}.lt-report-head{gap:7px}.lt-report .score{font-size:17px}.lt-hero-teams{gap:6px}}
    </style><script>document.addEventListener('submit',e=>{const f=e.target;if(!f.matches('form[data-sync]'))return;const b=f.querySelector('button');if(b){b.disabled=true;b.textContent='Buscando partido en EA…';b.setAttribute('aria-busy','true')}});document.addEventListener('DOMContentLoaded',()=>{const cache=new Map();const load=tid=>{if(!cache.has(tid))cache.set(tid,fetch('/api/relampagos/'+encodeURIComponent(tid)+'/escudos').then(r=>r.ok?r.json():{}).catch(()=>({})));return cache.get(tid)};const show=async node=>{const data=await load(node.dataset.ltTid),team=data.teams?.[node.dataset.ltTeam];if(!team||!Array.isArray(team.urls)||!team.urls.length)return;const fallback=node.firstElementChild,im=document.createElement('img');let i=0;im.alt='';im.onload=()=>{fallback.hidden=true};im.onerror=()=>{i++;if(i<team.urls.length)im.src=team.urls[i];else{im.remove();fallback.hidden=false}};node.append(im);im.src=team.urls[0]};const nodes=document.querySelectorAll('.lt-server-crest[data-lt-tid]');if('IntersectionObserver' in window){const obs=new IntersectionObserver(entries=>{for(const entry of entries)if(entry.isIntersecting){obs.unobserve(entry.target);show(entry.target)}});nodes.forEach(n=>obs.observe(n))}else nodes.forEach(show)});</script>"""


def edit_result_form(t,m,r,i,cup,opened=False):
    score=m["score"]
    if not m["a"] or not m["b"] or m.get("bye"):return ""
    fields={"id":t["id"],"cup":cup,"round":r,"match":i,"version":result_version(m)}
    title="Editar resultado" if score is not None else "Reporte manual"
    warning=" Si cambian los clasificados, se borrarán únicamente los resultados de los cruces afectados."
    confirm_attr=' onsubmit="return confirm(\'¿Guardar la corrección?'+warning+'\')"' if score is not None or m.get("reset_review") else ''
    text='<details class="lt-manual"'+(' open' if opened else '')+'><summary>'+title+'</summary><form method="post" action="/admin/relampagos/result"'+confirm_attr+'>'+fields_html(fields)
    for side,team,goals in (("a",m["a"],score[0] if score is not None else ""),("b",m["b"],score[1] if score is not None else "")):
        text+='<label>'+esc(team)+' <input name="'+side+'" type="number" min="0" max="99" required value="'+str(goals)+'"></label>'
    if cup!=-1:
        text+='<label>Ganador si empatan <select name="tie"><option value="">Desempate</option>'
        for side in ("a","b"):
            selected=' selected' if m.get("winner")==m[side] else ''
            text+='<option value="'+side+'"'+selected+'>'+esc(m[side])+'</option>'
        text+='</select></label>'
    return text+'<button>'+('Guardar corrección' if score is not None else 'Guardar resultado')+'</button></form></details>'


def edit_teams_form(t,m,r,i,cup,opened=False):
    fields={"id":t["id"],"cup":cup,"round":r,"match":i,"version":result_version(m),
            "csrf":signature("edit-lightning-teams:"+t["id"])}
    manual=m.get("manual_teams")
    out='<details class="lt-manual lt-edit-teams"'+(' open' if opened else '')+'><summary>Editar equipos'+(' · Manual' if manual else '')+'</summary>'
    out+='<p class="admin-note">Selecciona cualquier equipo inscrito. El cruce manual prevalece sobre la clasificación automática. Si cambian los equipos de un partido con resultado, se guardará el anterior en el historial. Comprueba que no repites equipos en partidos simultáneos.</p>'
    out+='<form method="post" action="/admin/relampagos/teams" onsubmit="return confirm(\'¿Confirmar equipos? Se recalcularán solo los cruces automáticos afectados.\')">'+fields_html(fields)
    for side,label in (("a","Equipo local"),("b","Equipo visitante")):
        out+='<label>'+label+' <select name="'+side+'" required><option value="">Selecciona un equipo</option>'
        for team in t["teams"]:
            out+='<option value="'+esc(team)+'"'+(' selected' if m.get(side)==team else '')+'>'+esc(team)+'</option>'
        out+='</select></label>'
    out+='<button name="mode" value="manual">Guardar equipos</button></form>'
    if manual:
        out+='<form method="post" action="/admin/relampagos/teams" onsubmit="return confirm(\'¿Restaurar el cruce automático?\')">'+fields_html(fields)+'<button name="mode" value="auto" style="background:#303644;color:#e8c479">Restaurar automático</button></form>'
    return out+'</details>'


def fixture(t,m,r,i,cup,focus="",sync="",editable=False,pending=False):
    from captains import SYNC_MESSAGES, reset_form, hidden
    fid=fixture_id(t["id"],cup,r,i)
    score=m["score"]
    text='<div class="admin-match lt-report" id="'+esc(fid)+'"><div class="lt-report-head"><div><strong>'+team_label(t,m["a"])+' — '+(team_label(t,m["b"]) if m["b"] else esc("Pase directo" if m["bye"] else "Pendiente"))+'</strong><small>'+esc(m["time"].replace("T"," "))+'</small></div><div class="score">'+(str(score[0])+' : '+str(score[1]) if score is not None else 'VS')+'<small>'+('En revisión' if m.get('reset_review') else 'EA verificado' if m.get('source')=='EA' else 'Manual' if score is not None else 'Pendiente')+'</small></div></div>'
    if m["winner"]:text+='<small>Clasifica: '+esc(m["winner"])+'</small>'
    if editable:
        text+=edit_teams_form(t,m,r,i,cup,focus==fid)
    if m["a"] and m["b"] and not m.get("bye") and not pending:
        fields={"id":t["id"],"cup":cup,"round":r,"match":i}
        url=f"/relampagos/partido/{t['id']}/{cup}/{r}/{i}"
        text+='<div class="lt-report-actions"><form method="post" action="'+esc(url)+'/buscar" data-sync>'+hidden("admin")+fields_html({"mode":"list","panel":"1"})+'<button>Buscar partidos EA</button></form>'+reset_form(t,m,r,i,cup,True)+'<a href="/admin/relampagos/historial?'+esc(urlencode(fields))+'">Historial</a><a href="/relampagos/partido/'+esc(t["id"])+'/'+str(cup)+'/'+str(r)+'/'+str(i)+'">Ver partido y estadísticas</a></div>'
        if focus==fid and sync in SYNC_MESSAGES:
            text+='<p role="status" class="lt-sync-notice'+(' ok' if sync in ('synced','already') else '')+'">'+esc(SYNC_MESSAGES[sync])+'</p>'
        text+=edit_result_form(t,m,r,i,cup,focus==fid and bool(sync) and sync not in ('synced','already'))
        text+='<div class="lt-report-actions lt-team-links">'+''.join('<a class="lt-lookup" href="/admin/relampagos/verify?'+esc(urlencode({"id":t["id"],"team":team,"focus":fid}))+'">Buscar equipo EA · '+esc(team)+'</a>' for team in (m["a"],m["b"]))+'</div>'
        dt=datetime.fromisoformat(m["time"]).strftime('%Y-%m-%dT%H:%M')
        text+='<details class="lt-manual"><summary>Editar horario</summary><form method="post" action="/admin/relampagos/schedule">'+fields_html(dict(fields,version=result_version(m)))+'<label>Fecha y hora (Madrid)<input type="datetime-local" name="time" required value="'+esc(dt)+'"></label><button>Guardar horario</button></form></details>'
    return text+'</div>'

def admin_tournament_url(tid,focus=""):
    if re.fullmatch(r"fixture-"+re.escape(tid)+r"--?\d+-\d+-\d+",focus or ""):
        return "/admin/relampagos?"+urlencode({"focus":focus})+"#"+focus
    return "/admin/relampagos?"+urlencode({"torneo":tid})


def tournament_settings(t):
    fields=fields_html({"id":t["id"]})
    out='<details class="admin-fold"><summary><strong>Editar datos del relámpago</strong></summary><div class="admin-fold-body"><form method="post" action="/admin/relampagos/settings">'+fields
    out+='<label>Nombre <input name="name" required maxlength="100" value="'+esc(t["name"])+'"></label>'
    out+='<label>Fecha <input type="date" name="date" required value="'+esc(t["date"])+'"></label><label>Inicio <input type="time" name="start" required value="'+esc(t["start"])+'"></label><label>Cierre <input type="time" name="close" required value="'+esc(t.get("close","19:00"))+'"></label>'
    out+='<label>Margen EA <select name="margin">'+''.join('<option value="'+str(v)+'"'+(' selected' if int(t.get("margin",7))==v else '')+'>±'+str(v)+' min</option>' for v in (7,10))+'</select></label><p style="width:100%">Cambiar fecha o inicio desplaza los horarios solo si el torneo no tiene resultados ni reportes. Para corregir una hora concreta, usa Editar horario en ese partido.</p><button>Guardar datos</button></form></div></details>'
    return out


def all_matches(t):
    return [m for day in t.get("league",t.get("rounds",[])) for m in day]+[m for cup in t.get("cups",[]) for day in cup["rounds"] for m in day]


def has_reports(c,tid,cup=None,r=None,i=None):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='captain_reports'").fetchone():return False
    if cup is None:return bool(c.execute("SELECT 1 FROM captain_reports WHERE tid=? LIMIT 1",(tid,)).fetchone())
    return bool(c.execute("SELECT 1 FROM captain_reports WHERE tid=? AND cup=? AND r=? AND i=? LIMIT 1",(tid,cup,r,i)).fetchone())


@router.post("/admin/relampagos/settings")
async def update_tournament_settings(req:Request):
    f=await form(req)
    c=database()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(f.get("id",""),)).fetchone()
        if not row:return fail("Torneo no encontrado.")
        t=json.loads(row[0]); name=f["name"].strip(); margin=int(f["margin"])
        start=datetime.fromisoformat(f["date"]+"T"+f["start"])
        close=datetime.fromisoformat(f["date"]+"T"+f["close"])
        if not name or len(name)>100 or margin not in (7,10) or start.tzinfo or close.tzinfo or close>start:raise ValueError("Datos del torneo no válidos.")
        old=datetime.fromisoformat(t["date"]+"T"+t["start"])
        delta=start-old
        if delta:
            if any(m["score"] is not None for m in all_matches(t)) or has_reports(c,t["id"]):return fail("Hay resultados o reportes guardados. No se desplazará todo el torneo; edita el horario individual si lo necesitas.")
            for m in all_matches(t):
                m["time"]=(datetime.fromisoformat(m["time"])+delta).isoformat(timespec="minutes")
        t.update(name=name,date=start.date().isoformat(),start=start.strftime("%H:%M"),close=close.strftime("%H:%M"),margin=margin)
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        c.commit()
    except (ValueError,TypeError,KeyError) as e:return fail(str(e))
    finally:c.close()
    return RedirectResponse(admin_tournament_url(t["id"]),303)


@router.post("/admin/relampagos/rename-team")
async def rename_tournament_team(req:Request):
    f=await form(req)
    from captains import db as links_db
    c=links_db()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(f.get("id",""),)).fetchone()
        if not row:return fail("Torneo no encontrado.")
        t=json.loads(row[0]); old=f["team"]; new=f["name"].strip()
        if old not in t["teams"] or not new or len(new)>100:return fail("Nombre de equipo no válido.")
        key=lambda x:unicodedata.normalize("NFKC",x).casefold()
        if any(other!=old and key(other)==key(new) for other in t["teams"]):return fail("Ya existe un equipo con ese nombre.")
        replace=lambda items:[new if x==old else x for x in items]
        for k in ("teams","seed"):
            if k in t:t[k]=replace(t[k])
        if t.get("elo") and old in t["elo"]:t["elo"][new]=t["elo"].pop(old)
        if t.get("groups"):t["groups"]=[replace(group) for group in t["groups"]]
        for cup in t.get("cups",[]):
            if "teams" in cup:cup["teams"]=replace(cup["teams"])
        for m in all_matches(t):
            for k in ("a","b","winner"):
                if m.get(k)==old:m[k]=new
            for k in ("a","b"):
                if m.get("automatic_slot",{}).get(k)==old:m["automatic_slot"][k]=new
        c.execute("UPDATE tournament_links SET team=? WHERE tournament=? AND team=?",(new,t["id"],old))
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        c.commit()
    except (KeyError,ValueError) as e:return fail(str(e))
    finally:c.close()
    return RedirectResponse(admin_tournament_url(t["id"]),303)


@router.post("/admin/relampagos/schedule")
async def update_match_schedule(req:Request):
    f=await form(req)
    c=database()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(f.get("id",""),)).fetchone()
        if not row:return fail("Torneo no encontrado.")
        t=json.loads(row[0]); cup,r,i=int(f["cup"]),int(f["round"]),int(f["match"])
        if t.get("draft"):return fail("Confirma el relámpago antes de editar partidos.")
        if min(r,i)<0 or cup < -1:raise ValueError("Partido no válido.")
        rounds=t["league"] if cup==-1 else (t["cups"][cup]["rounds"] if "league" in t else t["rounds"] if cup==0 else [])
        m=rounds[r][i]
        if f.get("version")!=result_version(m):return fail("El partido ha cambiado. Actualiza el panel antes de editar el horario.")
        when=datetime.fromisoformat(f["time"])
        if when.tzinfo or not m["a"] or not m["b"] or m.get("bye"):raise ValueError("Horario o partido no válido.")
        value=when.isoformat(timespec="minutes")
        if any(x is not m and x["time"][:16]==value and {x["a"],x["b"]}&{m["a"],m["b"]} for x in all_matches(t)):raise ValueError("Uno de los equipos ya tiene otro partido a esa hora.")
        m["time"]=value
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        c.commit()
    except (ValueError,IndexError,KeyError,TypeError) as e:return fail(str(e))
    finally:c.close()
    return RedirectResponse(admin_fixture_url(t["id"],cup,r,i),303)


@router.get("/admin/relampagos",response_class=HTMLResponse)
def admin_tournaments(req:Request,focus:str="",sync:str="",torneo:str="",notice:str=""):
    guard(req)
    parts=[report_styles()+'<p><a href="/admin">← Panel de control</a></p><h1>Relámpagos</h1><p>Organización y resultados · Clubes Pro</p><article><h2>Nuevo torneo</h2><p>Pega nombres o una lista de WhatsApp. Primero se guarda la lista de equipos. Después puedes buscar sus IDs y verificar el ELO sin perder el borrador. Si hay dudas, escribe Nombre | EA ID: 123. Los equipos sin ELO verificado se colocan al final en el orden de la lista, sin inventar una valoración. Si EA no encuentra un club o su ID está duplicado, se crea igualmente y queda pendiente de vincular desde Verificación de equipos EA. Los relámpagos se guardan como borradores privados. Al confirmar, se vuelve a consultar el ELO EA de todos los equipos y se crea la distribución definitiva de todo el lote. Se descartan los teléfonos. Elige la categoría y escribe el nombre que quieras. Si creas varios torneos a la vez se numerarán. Cada equipo juega tres jornadas antes de las eliminatorias. En Grupos puedes crear un único relámpago de 8 a 128 equipos (número par), o dividir la lista en varios indicando los equipos por torneo. Grupos: semifinales y final de Champions y Europa League. Grupos Multi: pega toda la lista, se crean relámpagos independientes de 8 equipos por nivel de ELO. Grupos Doble: dos bloques independientes y dos campeones (4 a 128 equipos). Para 4 o 6 equipos elige Grupos Doble o Champions.</p><form method="post" action="/admin/relampagos/create"><label>Categoría <select name="tier" onchange="this.form.elements.name.value=\'RELÁMPAGO \'+this.value.toUpperCase()"><option>Gold</option><option>Silver</option><option>Bronze</option></select></label><label>Nombre <input name="name" value="RELÁMPAGO GOLD" maxlength="100" required></label>'+creation_date_field()+'<label>Inicio <input type="time" name="start" value="22:20" required></label><label>Cierre <input type="time" name="close" value="19:00" required></label><label>Minutos por jornada <input type="number" name="interval" min="10" max="120" value="20" required style="width:80px"></label><label>Margen <select name="margin"><option value="7">±7 min</option><option value="10">±10 min</option></select></label><label>Formato <select name="format"><option value="groups" selected>Relámpago de Grupos</option><option value="groups_double">Relámpago de Grupos Doble</option><option value="groups_multi">Relámpagos de Grupos Multi</option><option value="1">Champions League</option><option value="2">Champions + Europa League</option><option value="3">Champions + Europa + Conference</option></select></label><label>Equipos por torneo <input type="number" name="group_size" min="4" max="128" step="2" placeholder="Toda la lista" style="width:145px"></label><p style="width:100%;margin:0">Déjalo vacío para crear un solo torneo. Escribe 4, 8, 12, 16… según modalidad para dividir la lista por ELO.</p><textarea name="raw" maxlength="50000" style="width:100%;min-height:180px" placeholder="Pega aquí el mensaje con los equipos…" required></textarea><p id="import-info" aria-live="polite" style="width:100%;color:#1949bc"></p><input type="hidden" name="save_first" value="1"><button>Generar borrador</button></form></article>']
    if notice:parts.append('<p role="alert" class="lt-sync-notice">'+esc(notice)+'</p>')
    parts.append('<article><h2>Crear relámpago modificado</h2><p>Importa una foto de copia o pega las jornadas exactas sin sorteo.</p><a href="/admin/relampagos/modificado" class="admin-button">Crear relámpago modificado</a></article>')
    from captains import db as links_db
    c=links_db()
    try:
        all_links=list(c.execute("SELECT tournament,team,club_id FROM tournament_links"))
    finally: c.close()
    for t in get_all():
        t["_ea_links"]={row[1]:row[2] for row in all_links if row[0]==t["id"]}
        parts.append('<details class="admin-fold"'+(' open' if torneo==t['id'] or focus.startswith('fixture-'+t['id']+'-') else '')+'><summary><div><strong>'+esc(t["name"])+'</strong><small>'+esc(t["date"])+' · '+str(len(t["teams"]))+' equipos · '+('BORRADOR · ' if t.get("draft") else '')+str(len(t["teams"])-len(t["_ea_links"]))+' EA pendientes</small></div></summary><div class="admin-fold-body">')
        parts.append('<form method="post" action="/admin/relampagos/delete" onsubmit="return confirm(\'¿Eliminar definitivamente este relámpago y sus resultados?\')"><input type="hidden" name="id" value="'+esc(t["id"])+'"><button style="color:#ff7777">Eliminar relámpago</button></form>')
        parts.append('<div class="admin-tools" style="margin:15px 0"><a class="admin-button" href="/admin/relampagos/'+esc(t["id"])+'/copia.png">Generar foto</a><a href="/admin/relampagos/'+esc(t["id"])+'/copia.json">Descargar copia JSON</a></div><p class="admin-note">Guarda el PNG original para recuperar este torneo si se elimina.</p>')
        parts.append(tournament_settings(t))
        if t.get("draft"):
            parts.append('<form method="post" action="/admin/relampagos/lookup-draft" class="lt-draft-lookup"'+(' data-auto="1"' if t.get("lookup_pending") and torneo==t["id"] else '')+'>'+fields_html({"id":t["id"],"csrf":signature("lookup-draft:"+t["id"])})+'<button>Buscar IDs y ELO automáticamente</button><small>La lista ya está guardada. Puedes corregir los clubes manualmente aunque EA no responda.</small></form>')
            parts.append('<p style="color:#1949bc">Borrador privado · distribución provisional. El botón confirma todos los relámpagos de este lote por ELO, una vez vinculados todos los equipos.</p><form method="post" action="/admin/relampagos/confirm" onsubmit="return confirm(\'¿Verificar el ELO y publicar todos los relámpagos de este lote?\')">'+fields_html({"id":t["id"],"csrf":signature("confirm-draft:"+t["id"])})+'<button>Verificar ELO y confirmar relámpago</button></form>')
        if "draft" not in t and t.get("batch") and "elo" in t and "league" in t and not t.get("cups") and not any(m["score"] is not None for m in all_matches(t)):
            parts.append('<form method="post" action="/admin/relampagos/prepare" onsubmit="return confirm(\'¿Volver a preparar este lote? Se ocultará hasta que lo confirmes.\')">'+fields_html({"id":t["id"],"csrf":signature("prepare-draft:"+t["id"])})+'<button>Preparar y verificar ELO antes de publicar</button></form>')
        if not t.get("draft") and "league" in t and not t.get("cups") and not any(m["score"] is not None for m in all_matches(t)):
            parts.append('<form method="post" action="/admin/relampagos/regenerate-groups" onsubmit="return confirm(\'¿Regenerar los grupos y horarios? Se conservarán los equipos, las vinculaciones EA y el mismo torneo.\')">'+fields_html({"id":t["id"],"version":result_version({k:v for k,v in t.items() if k!="_ea_links"})})+'<label>Modalidad <select name="format"><option value="groups_double">Relámpago de Grupos Doble</option><option value="groups">Relámpago de Grupos</option></select></label><button>Regenerar relámpago</button></form>')
        parts.append('<article style="border:1px solid #9d824a;border-radius:16px;padding:18px;margin:12px 0"><h3>Verificación de equipos EA · '+str(len(t["_ea_links"]))+'/'+str(len(t["teams"]))+'</h3><p>Vincula los equipos pendientes por nombre o ID. En borrador, los cruces son provisionales; después de confirmar, no se reorganizan.</p>')
        for team in t["teams"]:
            parts.append('<div class="lt-team-row"><strong>'+team_label(t,team)+'</strong><form method="get" action="/admin/relampagos/verify">'+fields_html({"id":t["id"],"team":team})+'<button>Buscar nombre o ID EA</button></form><form method="post" action="/admin/relampagos/rename-team">'+fields_html({"id":t["id"],"team":team})+'<input aria-label="Nombre visible de '+esc(team)+'" name="name" required maxlength="100" value="'+esc(team)+'"><button>Corregir nombre</button></form></div>')
        parts.append('</article>')
        if t.get('draft'):
            parts.append('<h3>Vista previa provisional</h3>')
            for gi,group in enumerate(t.get("groups") or [t["teams"]]):
                parts.append('<article><strong>Grupo '+chr(65+gi)+'</strong><ul>'+''.join('<li>'+team_label(t,team)+'</li>' for team in group)+'</ul></article>')
            parts.append('<p>Los partidos estarán disponibles después de confirmar.</p></div></details>')
            continue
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
            parts.append('<div class="lt-admin-groups'+(' single' if len(sections)==1 else '')+'">')
            for label,members in sections:
                parts.append('<section style="min-width:0;border:1px solid #554b35;border-radius:14px;padding:12px;background:rgba(15,24,39,.65)">')
                if label: parts.append('<h3 style="padding:16px;background:#e5edff;border-left:4px solid #214dd1;border-radius:4px;color:#102b71">GRUPO '+label+' · '+str(len(members))+' equipos</h3>')
                for r,day in enumerate(t["league"]):
                    indexed=[(i,m) for i,m in enumerate(day) if m["a"] in members and m["b"] in members]
                    parts.append('<details class="admin-fold" open><summary><strong>Jornada '+str(r+1)+'</strong><span class="admin-count">'+str(sum(m["score"] is not None for i,m in indexed))+'/'+str(len(indexed))+'</span></summary><div class="admin-fold-body">')
                    parts.extend(fixture(t,m,r,i,-1,focus,sync) for i,m in indexed)
                    parts.append('</div></details>')
                parts.append('</section>')
            parts.append('</div>')
            parts.append('<details class="admin-fold"><summary><strong>Clasificación general</strong></summary><div class="admin-fold-body" style="overflow:auto"><table style="width:100%;text-align:left"><thead><tr><th>POS</th><th>Equipo</th><th>PJ</th><th>DG</th><th>PTS</th><th>Destino</th></tr></thead><tbody>')
            tables=group_tables(t) if t.get("groups") else [standings(t)]
            for gi,table in enumerate(tables):
                if t.get("groups"): parts.append('<tr><th colspan="6">Grupo '+chr(65+gi)+'</th></tr>')
                for i,x in enumerate(table):
                    cup=group_destination(t,gi,i) if t.get("groups") else next((CUPS[j] for j in range(len(t["sizes"])) if i<sum(t["sizes"][:j+1])),"")
                    parts.append('<tr><td>'+str(i+1)+'</td><td>'+esc(x["team"])+'</td><td>'+str(x["pj"])+'</td><td>'+str(x["dg"])+'</td><td>'+str(x["pts"])+'</td><td>'+esc(cup)+'</td></tr>')
            parts.append('</tbody></table><p>Desempate: puntos, diferencia de goles, goles a favor, victorias y sorteo inicial.</p></div></details>')
            cups=t["cups"] or preview_cups(t)
            if not t["cups"] or t.get("qualification_pending"):
                parts.append('<p class="lt-sync-notice">Clasificación automática pendiente. Puedes asignar manualmente las semifinales y finales desde ahora.</p>')
                if t.get("groups"):
                    parts.append('<details class="admin-fold"><summary>Ver cruces automáticos previstos</summary><div class="admin-fold-body">'+''.join('<p><strong>'+esc(plan["name"])+'</strong><br>'+ '<br>'.join(esc(slot_label(a))+' — '+esc(slot_label(b)) for a,b in plan["pairs"])+'</p>' for plan in group_plan(t))+'</div></details>')
        else: cups=[dict(name="Eliminatoria",rounds=t["rounds"])]
        for c,cup in enumerate(cups):
            champion=cup["rounds"][-1][0]["winner"]
            parts.append('<details class="admin-fold" open><summary><strong>'+esc(cup["name"])+('</strong><small>Campeón: '+esc(champion) if champion else '</strong><small>Eliminatorias')+'</small></summary><div class="admin-fold-body">')
            for r,matches in enumerate(cup["rounds"]):
                parts.append('<details class="admin-fold" open><summary><strong>'+round_name(len(matches))+'</strong></summary><div class="admin-fold-body">')
                parts.extend(fixture(t,m,r,i,c,focus,sync,editable=editable_round(cup["rounds"],r),pending=("league" in t and (not t["cups"] or not fixture_available(t,c,m)))) for i,m in enumerate(matches))
                parts.append('</div></details>')
            parts.append('</div></details>')
        parts.append('</div></details>')
    parts.append(r"""<script>
    (()=>{const f=document.querySelector('form[action="/admin/relampagos/create"]'),raw=f.elements.raw,info=document.getElementById('import-info');let lastImportedDate='';function update(){const v=raw.value,date=v.match(/(?:^|[^\d])(\d{1,2})[\/.-](\d{1,2})[\/.-](\d{4})(?!\d)/m);if(date){const iso=date[3]+'-'+date[2].padStart(2,'0')+'-'+date[1].padStart(2,'0');if(iso!==lastImportedDate){const field=f.elements.date,old=field.value;field.value=iso;if(!field.value)field.value=old;else field.dispatchEvent(new Event('change',{bubbles:true}));lastImportedDate=iso;}}else lastImportedDate='';for(const line of v.split(/\r?\n/)){const m=line.match(/(?:^|[^\d])([01]?\d|2[0-3]):([0-5]\d)(?!\d)/);if(!m)continue;const time=m[1].padStart(2,'0')+':'+m[2];if(/cierr|cerr|inscripci/i.test(line))f.elements.close.value=time;else if(/inicio|hora|⏰|🕙|🕒/i.test(line))f.elements.start.value=time;}const names=v.split(/\r?\n/).map(l=>l.trim()).filter(l=>!/^([📲☎📞])/u.test(l)&&!/\d{1,2}[\/.-]\d{1,2}[\/.-]\d{2,4}|\b\d{1,2}:\d{2}\b/.test(l)).map(l=>l.replace(/^\s*(?:\d{1,3}\s*[-–—.):]|[•●*.-])\s*/,"").split("📲")[0].replace(/(?:\+34[\s.-]*)?[6789](?:[\s.-]*\d){8}/g,"").trim()).filter(l=>/\p{L}/u.test(l));const n=new Set(names.map(l=>l.normalize("NFKC").toLowerCase())).size;const multi=f.elements.format.value==='groups_multi',grouped=f.elements.format.value==='groups'||multi,double=f.elements.format.value==='groups_double',sizeField=f.elements.group_size;sizeField.disabled=multi;sizeField.closest('label').hidden=multi;sizeField.min=grouped?'8':'4';sizeField.step=double?'1':'2';const size=multi?8:Number(sizeField.value||n),a=Math.floor(size/4)*2;info.textContent=!n?'Pega la lista de equipos.':n+' equipos únicos · '+(!Number.isInteger(size)||size<(grouped?8:4)||size>128||(!double&&size%2)?'Introduce '+(double?'un número':'un número par')+' entre '+(grouped?8:4)+' y 128.':n%size?'Faltan '+(size-n%size)+' equipos para completar el último relámpago. No se descartará ninguno.':(n/size)+' '+(n===size?'relámpago':'relámpagos')+' de '+size+' equipos'+(double?' · dos bloques y dos finales.':grouped?' · grupos de '+a+' y '+(size-a)+' equipos; Champions y Europa League.':'.'));}raw.addEventListener('input',update);f.elements.group_size.addEventListener('input',update);f.elements.format.addEventListener('change',update);update();})();
    </script>""")
    parts.append(r"""<script>
    (()=>{const f=document.querySelector('form.lt-draft-lookup[data-auto="1"]');if(!f)return;
      const key='relampago-lookup-'+f.elements.id.value;
      try{if(sessionStorage.getItem(key))return;sessionStorage.setItem(key,'1')}catch{}
      const button=f.querySelector('button'),status=document.createElement('p');status.setAttribute('role','status');
      status.textContent='Borrador guardado. Buscando IDs y ELO en EA… Puedes corregir los equipos manualmente.';
      f.after(status);button.disabled=true;let edited=false;
      document.addEventListener('input',()=>{edited=true},{once:true});
      fetch(f.action,{method:'POST',credentials:'same-origin',body:new URLSearchParams(new FormData(f))})
        .then(r=>{if(!r.ok)throw Error();if(!edited&&r.redirected){location.replace(r.url);return;}status.textContent='Búsqueda terminada. Actualiza la página para ver los nuevos grupos y vinculaciones.';})
        .catch(()=>{status.textContent='No se pudo completar la búsqueda EA. Tu borrador sigue guardado; reintenta o busca cada club.';})
        .finally(()=>{button.disabled=false});
    })();
    </script>""")
    return page("".join(parts), section="tournaments")

async def form(req):
    guard(req)
    raw=await req.body()
    if len(raw)>250000:
        raise HTTPException(413,"Mensaje demasiado largo")
    return {k:v[0] for k,v in parse_qs(raw.decode("utf-8")).items()}

def fail(message,tid="",team="",focus=""):
    back=admin_tournament_url(tid,focus) if tid else "/admin/relampagos"
    if team:
        back="/admin/relampagos/verify?"+urlencode({"id":tid,"team":team,"focus":focus})
    response=page('<article><h1>Revisa los datos</h1><p role="alert">'+esc(message)+'</p><p>No se han descartado los borradores guardados.</p><a href="'+esc(back)+'">Volver y corregir</a><p><button type="button" onclick="history.back()">Volver al formulario anterior</button></p></article>', section='tournaments')
    response.status_code=400
    return response

def parse_seed_input(raw):
    """Allow explicit EA ID for spelling variants without altering the display name."""
    aliases={}
    cleaned=[]
    for line in raw.splitlines():
        m=re.fullmatch(r"(.*?)\s*\|\s*EA\s+ID\s*[:=]\s*([0-9]{1,15})\s*",line,re.I)
        if m:
            names=parse_teams(m[1])
            if len(names)!=1 or not int(m[2]):raise ValueError("Nombre o ID EA inválido.")
            key=unicodedata.normalize("NFKC",names[0]).casefold()
            cid=str(int(m[2]))
            if key in aliases and aliases[key]!=cid:raise ValueError("IDs EA distintos para "+names[0])
            aliases[key]=cid
            cleaned.append(m[1])
        else:cleaned.append(line)
    return parse_teams("\n".join(cleaned)),aliases


def rank_teams(teams, aliases):
    from captains import search, search_expanded, club_key, club_by_id, club_skill_rating
    def resolve(team):
        try:
            explicit=aliases.get(unicodedata.normalize("NFKC",team).casefold())
            if explicit:
                if not club_by_id(explicit):return team,None,None
                cid=explicit
            else:
                key=club_key(team)
                exact={cid for cid,official in search(team) if club_key(official)==key}
                if not exact:
                    exact={cid for cid,official in search_expanded(team) if club_key(official)==key}
                if len(exact)!=1:return team,None,None
                cid=exact.pop()
        except Exception:
            logging.getLogger(__name__).exception("EA ELO lookup failed for %s",team)
            return team,None,None
        try:
            return team,cid,club_skill_rating(cid)
        except Exception:
            logging.getLogger(__name__).exception("EA rating lookup failed for %s",team)
            return team,cid,None
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(resolve,teams))
    # Never guess which of two submitted names owns a duplicated EA ID.
    ids=[cid for _,cid,_ in results if cid is not None]
    duplicates={cid for cid in ids if ids.count(cid)>1}
    found={team:cid for team,cid,_ in results if cid is not None and cid not in duplicates}
    ratings={team:rating for team,_,rating in results if team in found and rating is not None}
    # Python's stable sort preserves the submitted order for unknown ratings.
    ordered=sorted(teams,key=lambda team:(0,-ratings[team],int(found[team])) if team in ratings else (1,0,0))
    return ordered,found,ratings


@router.post("/admin/relampagos/create")
async def create_tournament(req:Request):
    f=await form(req)
    try:
        teams,aliases=parse_seed_input(f.get("raw",""))
        name=f["name"].strip()[:100]
        if not name: raise ValueError("Introduce un nombre.")
        start=datetime.fromisoformat(f["date"]+"T"+f["start"])
        close=datetime.fromisoformat(f["date"]+"T"+f["close"])
        if close>start: raise ValueError("El cierre no puede ser posterior al inicio.")
        interval=int(f["interval"])
        if not 10<=interval<=120: raise ValueError("Intervalo inválido.")
        mode=f.get("format","3")
        multi=mode=="groups_multi"
        # Multi is a creation mode: each saved tournament is a regular, independent group tournament.
        if multi:mode="groups"
        group_mode=mode in ("groups","groups_double")
        size=8 if multi else int(f.get("group_size") or len(teams))
        tier=f.get("tier","Gold")
        if tier not in ("Gold","Silver","Bronze"): raise ValueError("Categoría inválida.")
        if group_mode:
            if mode=="groups":grouped_sizes(size)
            elif not 4<=size<=128:raise ValueError("Grupos Doble admite de 4 a 128 equipos.")
            if not teams:raise ValueError("Introduce equipos.")
            if len(teams)%size:
                missing=size-len(teams)%size
                hint=" Añade los equipos que faltan para completar Grupos Multi." if multi else " Cambia el tamaño o déjalo vacío."
                raise ValueError(f"Hay {len(teams)} equipos únicos; faltan {missing} para completar el último relámpago de {size}."+hint+" No se ha descartado ningún equipo.")
        else:
            split_groups(teams,size)
            cup_sizes(size,int(mode))
        if f.get("save_first")=="1":
            found,ratings={},{}
        else:
            teams,found,ratings=await asyncio.to_thread(rank_teams,teams,aliases)
        groups=[teams[i:i+size] for i in range(0,len(teams),size)]
        batch=secrets.token_hex(8)
        tournaments=[]
        for i,group in enumerate(groups):
            seed=list(group)
            tournaments.append(dict(id=secrets.token_hex(8),batch=batch,draft=True,group_number=i+1,tier=tier,name=name if len(groups)==1 else f"{name} {i+1}",date=f["date"],start=f["start"],close=f["close"],teams=group,league=[] if group_mode else league_schedule(group,start,interval),cups=[],sizes=[4] if group_mode else cup_sizes(len(group),int(mode)),seed=seed,elo={team:ratings[team] for team in group if team in ratings},interval=interval,margin=10 if f.get("margin")=="10" else 7))
            if group_mode:
                setup_group_format(tournaments[-1],mode,start)
            if multi:tournaments[-1]["creation_mode"]="groups_multi"
            if f.get("save_first")=="1":
                tournaments[-1]["lookup_pending"]=True
                tournaments[-1]["ea_aliases"]={team:aliases[unicodedata.normalize("NFKC",team).casefold()] for team in group if unicodedata.normalize("NFKC",team).casefold() in aliases}
    except (ValueError,KeyError) as e:
        return fail(str(e))
    from captains import db as links_db
    c=links_db()
    try:
        with c:
            c.executemany("INSERT INTO lightning_tournaments VALUES(?,?)",[(t["id"],json.dumps(t,ensure_ascii=False)) for t in reversed(tournaments)])
            for t in tournaments:
                for team in t["teams"]:
                    if team in found:
                        c.execute("INSERT INTO tournament_links(tournament,team,club_id) VALUES(?,?,?)",(t["id"],team,found[team]))
    finally: c.close()
    return RedirectResponse(admin_tournament_url(tournaments[0]["id"]),303)



@router.post("/admin/relampagos/prepare")
async def prepare_existing_tournament(req:Request):
    f=await form(req)
    tid=f.get("id","")
    if not hmac.compare_digest(f.get("csrf",""),signature("prepare-draft:"+tid)):raise HTTPException(403)
    c=database()
    try:
        with c:
            c.execute("BEGIN IMMEDIATE")
            rows=[json.loads(row[0]) for row in c.execute("SELECT payload FROM lightning_tournaments")]
            selected=next((t for t in rows if t["id"]==tid),None)
            if not selected or not selected.get("batch"):raise ValueError("No es un lote de creación por ELO.")
            group=[t for t in rows if t.get("batch")==selected["batch"]]
            now=datetime.now(ZoneInfo("Europe/Madrid")).replace(tzinfo=None)
            for t in group:
                if ("draft" in t or "elo" not in t or "league" not in t or t.get("cups") or
                    any(m.get("score") is not None or m.get("ea_match_id") or m.get("reset_review") or datetime.fromisoformat(m["time"])<=now for m in all_matches(t)) or has_reports(c,t["id"])):
                    raise ValueError("El lote ya se confirmó, inició o tiene resultados. No se modificará.")
            for t in group:
                t["draft"]=True
                c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
    except (ValueError,TypeError,KeyError) as e:return fail(str(e))
    finally:c.close()
    return RedirectResponse(admin_tournament_url(tid),303)


def draft_batch(c,tid,require_links=True):
    """Read the entire batch and its links under the caller's transaction."""
    rows=[json.loads(row[0]) for row in c.execute("SELECT payload FROM lightning_tournaments")]
    selected=next((t for t in rows if t["id"]==tid),None)
    if not selected or not selected.get("draft"):raise ValueError("El relámpago no está en borrador.")
    batch=selected.get("batch")
    group=sorted((t for t in rows if t.get("batch")==batch) if batch else [selected],key=lambda t:t.get("group_number",1))
    links={}
    keys=set()
    for t in group:
        if not t.get("draft") or t.get("cups") or any(m.get("score") is not None or m.get("ea_match_id") or m.get("reset_review") for m in all_matches(t)) or has_reports(c,t["id"]):
            raise ValueError("El lote contiene un torneo publicado o con resultados. No se modificará.")
        current=dict((row[0],row[1]) for row in c.execute("SELECT team,club_id FROM tournament_links WHERE tournament=?",(t["id"],)))
        for team in t["teams"]:
            key=unicodedata.normalize("NFKC",team).casefold()
            if key in keys:raise ValueError("Hay nombres duplicados en el lote: "+team)
            keys.add(key)
            links[team]=current.get(team)
    missing=[team for team,cid in links.items() if not cid]
    if missing and require_links:raise ValueError("Vincula primero estos equipos: "+", ".join(missing))
    ids=list(links.values())
    duplicates=[team for team,cid in links.items() if cid and ids.count(cid)>1]
    if duplicates and require_links:raise ValueError("Corrige los IDs EA duplicados del lote: "+", ".join(duplicates))
    return group,links


def update_draft_preview(c,group,links,ratings):
    """Only modify drafts, retaining their IDs, names, configuration and all teams."""
    ids=[cid for cid in links.values() if cid]
    if len(set(ids))!=len(ids):raise ValueError("Corrige los IDs duplicados antes de actualizar la distribución.")
    ordered=sorted(links,key=lambda team:(0,-ratings[team],int(links[team])) if links[team] and team in ratings else (1,0,0))
    offset=0
    aliases={team:cid for t in group for team,cid in t.get("ea_aliases",{}).items()}
    # Clear all batch links before moving a team between separate tournaments.
    for t in group:c.execute("DELETE FROM tournament_links WHERE tournament=?",(t["id"],))
    for t in group:
        size=len(t["teams"]);seed=ordered[offset:offset+size];offset+=size
        t.update(teams=seed,seed=seed,elo={team:ratings[team] for team in seed if team in ratings})
        t["ea_aliases"]={team:aliases[team] for team in seed if team in aliases}
        t.pop("lookup_pending",None)
        start=datetime.fromisoformat(t["date"]+"T"+t["start"])
        if t.get("format") in ("groups","groups_double"):setup_group_format(t,t["format"],start)
        else:t["league"]=league_schedule(seed,start,t["interval"])
        c.executemany("INSERT INTO tournament_links(tournament,team,club_id) VALUES(?,?,?)",[(t["id"],team,links[team]) for team in seed if links[team]])
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))

@router.post("/admin/relampagos/lookup-draft")
async def lookup_draft(req:Request):
    f=await form(req);tid=f.get("id","")
    if not hmac.compare_digest(f.get("csrf",""),signature("lookup-draft:"+tid)):raise HTTPException(403)
    from captains import db as links_db, club_skill_rating
    c=links_db()
    try:
        try:group,links=draft_batch(c,tid,False)
        finally:c.close()
        original_links=dict(links)
        aliases={unicodedata.normalize("NFKC",team).casefold():cid for t in group for team,cid in t.get("ea_aliases",{}).items()}
        pending=[team for team,cid in links.items() if not cid]
        _,found,ratings=await asyncio.to_thread(rank_teams,pending,aliases)
        used={cid for cid in links.values() if cid}
        for team,cid in found.items():
            if cid not in used:links[team]=cid;used.add(cid)
            else:ratings.pop(team,None)
        existing={team:cid for team,cid in links.items() if cid and team not in ratings}
        def fetch_ratings():
            def one(cid):
                try:return club_skill_rating(cid)
                except Exception:return None
            with ThreadPoolExecutor(max_workers=4) as pool:return dict(zip(existing,pool.map(one,existing.values())))
        ratings.update({team:rating for team,rating in (await asyncio.to_thread(fetch_ratings)).items() if rating is not None})
        c=links_db()
        try:
            with c:
                c.execute("BEGIN IMMEDIATE")
                current,current_links=draft_batch(c,tid,False)
                # Compare with original links, not newly discovered suggestions.
                if current!=group or current_links!=original_links:
                    raise ValueError("El lote cambió durante la búsqueda. Vuelve a buscar.")
                update_draft_preview(c,current,links,ratings)
        finally:c.close()
    except ValueError as e:return fail(str(e),tid)
    pending_count=sum(not cid or team not in ratings for team,cid in links.items())
    notice=f"Búsqueda terminada. {pending_count} equipos pendientes de ID o ELO. Puedes corregirlos desde el buscador."
    return RedirectResponse("/admin/relampagos?"+urlencode({"torneo":tid,"notice":notice}),303)

def draft_ratings(links):
    from captains import club_skill_rating
    def resolve(cid):
        try:return club_skill_rating(cid)
        except Exception:return None
    with ThreadPoolExecutor(max_workers=4) as pool:
        ratings=dict(zip(links,pool.map(resolve,links.values())))
    missing=[team for team,rating in ratings.items() if rating is None]
    if missing:raise ValueError("EA no devuelve el ELO de: "+", ".join(missing)+". Los borradores siguen guardados; vuelve a intentar.")
    return ratings


@router.post("/admin/relampagos/confirm")
async def confirm_tournament(req:Request):
    f=await form(req)
    from captains import db as links_db
    tid=f.get("id","")
    if not hmac.compare_digest(f.get("csrf",""),signature("confirm-draft:"+tid)):raise HTTPException(403)
    c=links_db()
    try:
        try:
            # Release the DB connection before network lookups.
            group,links=draft_batch(c,tid)
        finally:c.close()
        ratings=await asyncio.to_thread(draft_ratings,links)
        c=links_db()
        try:
            with c:
                c.execute("BEGIN IMMEDIATE")
                current,current_links=draft_batch(c,tid)
                if current!=group or current_links!=links:raise ValueError("El lote cambió durante la consulta EA. Confirma de nuevo.")
                ordered=sorted(links,key=lambda team:(-ratings[team],int(links[team])))
                offset=0
                for t in current:
                    size=len(t["teams"])
                    seed=ordered[offset:offset+size];offset+=size
                    t.update(teams=seed,seed=seed,elo={team:ratings[team] for team in seed},draft=False)
                    t.pop("ea_aliases",None);t.pop("lookup_pending",None)
                    start=datetime.fromisoformat(t["date"]+"T"+t["start"])
                    if t.get("format") in ("groups","groups_double"):
                        setup_group_format(t,t["format"],start)
                    else:
                        t["league"]=league_schedule(seed,start,t["interval"])
                    c.execute("DELETE FROM tournament_links WHERE tournament=?",(t["id"],))
                    c.executemany("INSERT INTO tournament_links(tournament,team,club_id) VALUES(?,?,?)",[(t["id"],team,links[team]) for team in seed])
                    c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        finally:c.close()
    except ValueError as e:return fail(str(e),tid)
    return RedirectResponse(admin_tournament_url(tid),303)


def archive_result(c,t,cup,r,i,m,reason):
    """Keep an immutable record before correcting a result or changing its participants."""
    c.execute("CREATE TABLE IF NOT EXISTS lightning_result_audit (id TEXT PRIMARY KEY, tid TEXT NOT NULL, cup INTEGER, r INTEGER, i INTEGER, changed_at TEXT, reason TEXT, previous TEXT)")
    c.execute("INSERT INTO lightning_result_audit VALUES(?,?,?,?,?,?,?,?)",(secrets.token_hex(16),t["id"],cup,r,i,datetime.now(ZoneInfo("Europe/Madrid")).isoformat(),reason,json.dumps(m,ensure_ascii=False)))
    if m.get("ea_match_id"):
        c.execute("CREATE TABLE IF NOT EXISTS ea_used (match_id TEXT PRIMARY KEY)")
        c.execute("INSERT OR IGNORE INTO ea_used VALUES(?)",(str(m["ea_match_id"]),))

def clear_reports(c,t,cup,r,i):
    if has_reports(c,t["id"],cup,r,i):
        c.execute("DELETE FROM captain_reports WHERE tid=? AND cup=? AND r=? AND i=?",(t["id"],cup,r,i))

def clear_result(c,t,cup,r,i,m,reason):
    archive_result(c,t,cup,r,i,m,reason)
    for key in ("source","ea_match_id","ea_stats","ea_players","reset_previous_score"):
        m.pop(key,None)
    m.update(score=None,winner=None,reset_review=True)
    clear_reports(c,t,cup,r,i)

def reconcile_slot(c,t,cup,r,i,m,a,b,bye=False,force=False):
    if m.get("manual_teams") and not force:
        m["automatic_slot"]=dict(a=a,b=b,bye=bye)
        return
    if (m.get("a"),m.get("b"),bool(m.get("bye")))==(a,b,bye):return
    if m.get("score") is not None or m.get("ea_match_id") or has_reports(c,t["id"],cup,r,i):
        clear_result(c,t,cup,r,i,m,"Cambio de participantes")
    else:
        for key in ("source","ea_stats","ea_players","reset_previous_score"):
            m.pop(key,None)
        m.update(score=None,winner=None)
    m.update(a=a,b=b,bye=bye,winner=a if bye else None)

def reconcile_rounds(c,t,cup,rounds):
    for r in range(1,len(rounds)):
        for i,m in enumerate(rounds[r]):
            reconcile_slot(c,t,cup,r,i,m,*winner_pair(rounds,r,i))

def reconcile_qualification(c,t):
    """Suspend published brackets while a group result is missing; re-use unchanged matches."""
    old=t.get("cups",[])
    if any(m["score"] is None for day in t["league"] for m in day):
        if old:t["qualification_pending"]=True
        return
    if not old:
        t.pop("qualification_pending",None)
        qualify(t)
        return
    preview=copy.deepcopy(t);plan=group_plan(t) if t.get("groups") else None
    preview["cups"]=[]
    qualify(preview,plan)
    new=preview["cups"]
    # Don't invent a different format for an imported/custom bracket.
    if len(new)!=len(old) or any(x["name"]!=y["name"] or list(map(len,x["rounds"]))!=list(map(len,y["rounds"])) for x,y in zip(new,old)):
        raise ValueError("El formato histórico de las eliminatorias no coincide. No se modificará sin revisar su configuración.")
    for ci,(desired,current) in enumerate(zip(new,old)):
        current["teams"]=desired["teams"]
        for i,m in enumerate(desired["rounds"][0]):
            reconcile_slot(c,t,ci,0,i,current["rounds"][0][i],m["a"],m["b"],m.get("bye",False))
        reconcile_rounds(c,t,ci,current["rounds"])
    t.pop("qualification_pending",None)
    t.pop("manual_prequalification",None)

def correct_result(t,rounds,m,cup,r,i,a,b,tie,c):
    new_winner=None if cup==-1 else m["a"] if a>b or (a==b and tie=="a") else m["b"]
    if m.get("score")==[a,b] and m.get("winner")==new_winner and not m.get("reset_review"):
        return False
    if m.get("score") is not None or m.get("ea_match_id"):
        archive_result(c,t,cup,r,i,m,"Corrección manual")
    for key in ("ea_match_id","ea_stats","ea_players","reset_previous_score","reset_review"):
        m.pop(key,None)
    m.update(score=[a,b],winner=new_winner,source="Manual")
    clear_reports(c,t,cup,r,i)
    if cup==-1:reconcile_qualification(c,t)
    else:reconcile_rounds(c,t,cup,rounds)
    return True

@router.post("/admin/relampagos/teams")
async def update_knockout_teams(req:Request):
    f=await form(req)
    tid=f.get("id","")
    if not hmac.compare_digest(f.get("csrf",""),signature("edit-lightning-teams:"+tid)):
        raise HTTPException(403)
    c=database()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(tid,)).fetchone()
        if not row:return fail("Torneo no encontrado.")
        t=json.loads(row[0]); cup,r,i=int(f["cup"]),int(f["round"]),int(f["match"])
        if t.get("draft") or min(cup,r,i)<0:raise ValueError("Eliminatoria no válida.")
        if "league" in t:
            if not t.get("cups"):
                t["cups"]=preview_cups(t)
                if any(m["score"] is None for day in t["league"] for m in day):
                    t["qualification_pending"]=True
                    t["manual_prequalification"]=True
            rounds=t["cups"][cup]["rounds"]
        else:
            if cup!=0:raise ValueError("Competición no válida.")
            rounds=t["rounds"]
        if not editable_round(rounds,r):raise ValueError("Solo se pueden editar semifinales y finales.")
        m=rounds[r][i]
        if f.get("version")!=result_version(m):raise ValueError("El cruce ha cambiado. Actualiza el panel.")
        if f.get("mode")=="manual":
            a,b=f.get("a"),f.get("b")
            if a not in t["teams"] or b not in t["teams"] or a==b:
                raise ValueError("Selecciona dos equipos inscritos y distintos.")
            if not m.get("manual_teams"):
                m["automatic_slot"]={k:m.get(k) for k in ("a","b","bye")}
                m["manual_teams"]=True
            reconcile_slot(c,t,cup,r,i,m,a,b,False,force=True)
        elif f.get("mode")=="auto" and m.get("manual_teams"):
            auto=m.pop("automatic_slot")
            m.pop("manual_teams")
            reconcile_slot(c,t,cup,r,i,m,auto["a"],auto["b"],bool(auto["bye"]))
        else:raise ValueError("Acción no válida.")
        reconcile_rounds(c,t,cup,rounds)
        if t.get("manual_prequalification") and not any(m.get("manual_teams") for comp in t["cups"] for day in comp["rounds"] for m in day):
            t["cups"]=[]
            t.pop("qualification_pending",None)
            t.pop("manual_prequalification",None)
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),tid))
        c.commit()
    except (ValueError,KeyError,IndexError,TypeError) as e:
        return fail(str(e),tid)
    finally:c.close()
    return RedirectResponse(admin_fixture_url(tid,cup,r,i),303)


@router.get("/admin/relampagos/historial")
def result_history(req:Request,id:str,cup:int,round:int,match:int):
    guard(req)
    c=database()
    try:
        # A lazy, additive table: existing tournaments are not migrated or rewritten.
        c.execute("CREATE TABLE IF NOT EXISTS lightning_result_audit (id TEXT PRIMARY KEY, tid TEXT NOT NULL, cup INTEGER, r INTEGER, i INTEGER, changed_at TEXT, reason TEXT, previous TEXT)")
        rows=c.execute("SELECT changed_at,reason,previous FROM lightning_result_audit WHERE tid=? AND cup=? AND r=? AND i=? ORDER BY changed_at DESC LIMIT 100",(id,cup,round,match)).fetchall()
        c.commit()
    finally:c.close()
    out='<p><a href="'+esc(admin_fixture_url(id,cup,round,match))+'">← Volver al partido</a></p><h1>Historial de resultados</h1>'
    for timestamp,reason,raw in rows:
        prior=json.loads(raw);score=prior.get("score")
        out+='<article><small>'+esc(timestamp)+' · '+esc(reason)+'</small><h3>'+esc(prior.get("a") or "Pendiente")+' · '+esc(" : ".join(map(str,score)) if score is not None else "VS")+' · '+esc(prior.get("b") or "Pendiente")+'</h3><p>Origen: '+esc(prior.get("source") or "Sin confirmar")+' · EA: '+esc(prior.get("ea_match_id") or "—")+'</p></article>'
    if not rows:out+='<p>No hay modificaciones registradas para este partido.</p>'
    return page(out, section="tournaments")

@router.post("/admin/relampagos/result")
async def record_result(req:Request):
    f=await form(req)
    c=database()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(f.get("id",""),)).fetchone()
        if not row: return fail("Torneo no encontrado.")
        t=json.loads(row[0])
        if t.get("draft"):return fail("Confirma el relámpago antes de reportar resultados.")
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
        elif f.get("version") and f["version"]!=result_version(m):
            return fail("El partido ha cambiado. Actualiza el panel.")
        a,b=int(f["a"]),int(f["b"])
        if not (0<=a<=99 and 0<=b<=99): raise ValueError("Marcador inválido.")
        tie=f.get("tie")
        if cup!=-1 and a==b and tie not in ("a","b"): raise ValueError("Indica el ganador del desempate.")
        if not fixture_available(t,cup,m):
            return fail("Completa primero los resultados de grupos para recalcular los cruces.",t["id"])
        correct_result(t,rounds,m,cup,r,i,a,b,tie,c)
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        c.commit()
    except (ValueError,KeyError,IndexError) as e:
        return fail(str(e))
    finally: c.close()
    return RedirectResponse(admin_fixture_url(t["id"],cup,r,i),303)

@router.post("/admin/relampagos/draw-pending")
async def draw_pending(req:Request):
    f=await form(req)
    c=database()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(f.get("id",""),)).fetchone()
        if not row: return fail("Torneo no encontrado.")
        t=json.loads(row[0])
        if t.get("draft"):return fail("Confirma el relámpago antes de reportar resultados.")
        if not can_draw_pending(t): return fail("Disponible a partir de las 23:30.")
        for day in t.get("league",[]):
            for m in day:
                if m["score"] is None and m["a"] and m["b"] and not m.get("reset_review"):
                    m["score"]=[0,0]
                    m["source"]="admin_draw"
        if "league" in t:
            reconcile_qualification(c,t)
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
    try:
        cup,r,i=int(f["cup"]),int(f["round"]),int(f["match"])
        if cup < -1 or r<0 or i<0: raise ValueError("Partido inválido.")
        t=next(t for t in get_all() if t["id"]==f["id"] and not t.get("draft"))
        rounds=t["league"] if cup==-1 else (t["cups"][cup]["rounds"] if "league" in t else t["rounds"] if cup==0 else [])
        m=rounds[r][i]
        if not m["a"] or not m["b"]: return fail("Partido pendiente de equipos.")
    except (ValueError,KeyError,IndexError,StopIteration):
        return fail("Partido no encontrado.")
    return RedirectResponse(f"/relampagos/partido/{t['id']}/{cup}/{r}/{i}?choose=1#reportes",303)

@router.get("/admin/relampagos/verify",response_class=HTMLResponse)
def verify_team(req:Request,id:str,team:str,q:str="",focus:str=""):
    guard(req)
    from captains import search_expanded
    t=next((x for x in get_all() if x["id"]==id and team in x["teams"]),None)
    if not t: return fail("Equipo no encontrado.")
    q=(q or t.get("ea_aliases",{}).get(team) or team)[:250]
    back=admin_tournament_url(id,focus)
    out='<p><a href="'+esc(back)+'">← Relámpagos</a></p><h1>Verificar '+esc(team)+'</h1><form method="get"><input type="hidden" name="id" value="'+esc(id)+'"><input type="hidden" name="team" value="'+esc(team)+'"><input type="hidden" name="focus" value="'+esc(focus)+'"><input name="q" aria-label="Nombre, ID o enlace EA" maxlength="250" placeholder="Nombre, ID EA o enlace oficial" value="'+esc(q)+'"><button>Buscar club</button></form><p>Busca por nombre (también variantes sin espacios) o por ID numérico de EA. <a target="_blank" rel="noopener noreferrer" href="https://www.eafcstats.es/">Consultar EAFCStats</a> para encontrar el nombre de juego; su ID interno no equivale al ID de EA.</p>'
    try:
        results=search_expanded(q)
    except Exception:
        return page(out+'<p>EA no disponible. Inténtalo de nuevo.</p>', section='tournaments')
    if not results: out+='<p>No se encontraron clubes en EA. Prueba el nombre de juego con otra escritura o pega el ID de EA exacto.</p>'
    if results:
        out+='<article><form method="post" action="/admin/relampagos/verify">'+fields_html({"id":id,"team":team,"q":q,"focus":focus})+'<label style="flex:1;min-width:0">Club EA encontrado <select name="cid" required style="width:100%"><option value="">Selecciona el club correcto</option>'
        for cid,name in results:
            out+='<option value="'+esc(cid)+'">'+esc(name)+' · ID '+esc(cid)+'</option>'
        out+='</select></label><button>Vincular club seleccionado</button></form></article>'
    out+='<p>Si conoces el ID exacto, búscalo en el campo anterior para verificarlo directamente con EA.</p>'
    return page(out, section="tournaments")

@router.post("/admin/relampagos/verify")
async def verify_team_save(req:Request):
    f=await form(req)
    from captains import db as links_db, search_expanded, club_skill_rating
    tid,team,cid=f.get("id"),f.get("team"),f.get("cid")
    if not any(t["id"]==tid and team in t["teams"] for t in get_all()): return fail("Equipo no encontrado.")
    try:
        results=dict(await asyncio.to_thread(search_expanded,f.get("q","")[:250]))
    except Exception:
        return fail("EA no disponible. El borrador sigue guardado.",tid,team,f.get("focus",""))
    if cid not in results: return fail("Club no encontrado en EA.",tid,team,f.get("focus",""))
    rating=None
    snapshot=next((x for x in get_all() if x["id"]==tid),{})
    if snapshot.get("draft") and "ea_aliases" in snapshot:
        try:rating=await asyncio.to_thread(club_skill_rating,cid)
        except Exception:pass
    c=links_db()
    try:
        with c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(tid,)).fetchone()
            if not row or team not in json.loads(row[0])["teams"]:return fail("El equipo ha cambiado. Vuelve a abrir el panel.",tid)
            current=json.loads(row[0])
            if c.execute("SELECT 1 FROM tournament_links WHERE tournament=? AND club_id=? AND team<>?",(tid,cid,team)).fetchone(): return fail("Club ya vinculado a otro equipo.",tid,team,f.get("focus",""))
            if current.get("draft") and current.get("batch"):
                for entry in c.execute("SELECT payload FROM lightning_tournaments"):
                    other=json.loads(entry[0])
                    if other.get("batch")==current["batch"] and other["id"]!=tid and c.execute("SELECT 1 FROM tournament_links WHERE tournament=? AND club_id=?",(other["id"],cid)).fetchone():
                        return fail("Este ID EA ya está vinculado a otro equipo de este lote.",tid,team,f.get("focus",""))
            c.execute("INSERT INTO tournament_links VALUES(?,?,?) ON CONFLICT(tournament,team) DO UPDATE SET club_id=excluded.club_id",(tid,team,cid))
            if current.get("draft") and "ea_aliases" in current:
                group,links=draft_batch(c,tid,False)
                ratings={name:value for t in group for name,value in t.get("elo",{}).items() if name!=team}
                if rating is not None:ratings[team]=rating
                update_draft_preview(c,group,links,ratings)
                # Keep the corrected team's draft open even if re-seeding moved it.
                tid=next(t["id"] for t in group if team in t["teams"])
    finally: c.close()
    return RedirectResponse(admin_tournament_url(tid,f.get("focus","")),303)

@router.post("/admin/relampagos/regenerate-groups")
async def regenerate_groups(req:Request):
    f=await form(req)
    c=database()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(f.get("id",""),)).fetchone()
        if not row:return fail("Torneo no encontrado.")
        t=json.loads(row[0])
        if f.get("version")!=result_version(t):return fail("El torneo ha cambiado. Recarga el panel.")
        if "league" not in t or t.get("cups") or any(m["score"] is not None or m.get("ea_match_id") or m.get("reset_review") for m in all_matches(t)) or has_reports(c,t["id"]):
            return fail("Hay resultados, revisiones o reportes guardados. No se ha modificado el torneo.")
        start=datetime.fromisoformat(t["date"]+"T"+t["start"])
        setup_group_format(t,f.get("format"),start)
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        c.commit()
    except (ValueError,KeyError,TypeError) as e:return fail(str(e))
    finally:c.close()
    return RedirectResponse(admin_tournament_url(t["id"]),303)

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
        t["groups"]=balanced_pools(t["seed"],4,4) if t.get("elo") else [t["seed"][:4],t["seed"][4:]]
        t["format"]="groups"
        t["group_cups"]=True
        t["sizes"]=[4]
        start=datetime.fromisoformat(t["date"]+"T"+t["start"])
        a,b=[league_schedule(g,start,t["interval"]) for g in t["groups"]]
        t["league"]=[x+y for x,y in zip(a,b)]
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        c.commit()
    finally: c.close()
    return RedirectResponse("/admin/relampagos",303)

# Register the backup and custom schedule routes on the existing router.
import lightning_recovery  # noqa: E402,F401



