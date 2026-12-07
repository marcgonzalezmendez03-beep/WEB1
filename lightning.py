"""Torneos relámpago: importación de nombres, cuadro y resultados."""
import html
import json
import re
import secrets
import unicodedata
from datetime import datetime, timedelta
from urllib.parse import parse_qs
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from admin_panel import conn, guard, page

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

def make_bracket(teams, start, interval):
    if not 2 <= len(teams) <= 128:
        raise ValueError("Se necesitan entre 2 y 128 equipos distintos.")
    shuffled = list(teams)
    secrets.SystemRandom().shuffle(shuffled)
    size = 1 << (len(teams)-1).bit_length()
    byes = size - len(teams)
    pairs = [[shuffled[i], None] for i in range(byes)]
    pairs += [shuffled[i:i+2] for i in range(byes,len(shuffled),2)]
    secrets.SystemRandom().shuffle(pairs)
    rounds = []
    count = size // 2
    while count:
        r = len(rounds)
        matches = []
        for i in range(count):
            a,b = pairs[i] if r == 0 else (None,None)
            bye = r == 0 and b is None
            matches.append(dict(a=a,b=b,score=None,winner=a if bye else None,
                bye=bye,time=(start+timedelta(minutes=interval*r)).isoformat(timespec="minutes")))
        rounds.append(matches)
        count //= 2
    advance(rounds)
    return rounds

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
    return {"tournaments":get_all()}

@router.get("/admin/relampagos",response_class=HTMLResponse)
def admin_tournaments(req:Request):
    guard(req)
    parts=['<style>textarea{width:100%;min-height:180px;box-sizing:border-box;background:#13151c;color:white;border:1px solid #555;border-radius:9px;padding:12px}label{display:grid;gap:5px;font-size:13px}article h2{color:#e8c479} .round{border-top:1px solid #444;margin-top:18px;padding-top:12px} .fixture{padding:10px 0;border-bottom:1px solid #333}.fixture input{width:55px} .fixture form{align-items:center} .gold{background:#d4ad65;color:#141414;font-weight:800}</style>',
      '<p><a href="/admin">← Panel de control</a> · <a href="/">Web pública</a></p><article><h2>Crear torneo relámpago</h2><p>Pega el mensaje original de WhatsApp o Discord. Solo se guardan los nombres numerados; los teléfonos y el texto original se descartan. Se realiza un sorteo aleatorio y se asignan pases directos si es necesario.</p><form method="post" action="/admin/relampagos/create"><label>Nombre<input name="name" value="Relámpago Los Intocables" maxlength="100" required></label><label>Fecha<input type="date" name="date" required></label><label>Inicio<input type="time" name="start" value="22:20" required></label><label>Cierre de inscripciones<input type="time" name="close" value="19:00" required></label><label>Minutos entre rondas<input type="number" name="interval" min="10" max="120" value="20" required></label><textarea name="raw" maxlength="50000" placeholder="1- Equipo A&#10;📲 600000000&#10;2- Equipo B" required></textarea><button class="gold">Importar y generar torneo</button></form></article>']
    for t in get_all():
        champion=t["rounds"][-1][0]["winner"]
        parts.append('<article><h2>'+esc(t["name"])+'</h2><p>'+esc(t["date"])+' · '+esc(t["start"])+' · '+str(len(t["teams"]))+' equipos · '+("Campeón: "+esc(champion) if champion else "En competición")+'</p>')
        for r, matches in enumerate(t["rounds"]):
            parts.append('<div class="round"><h3>'+round_name(len(matches))+'</h3>')
            for i,m in enumerate(matches):
                parts.append('<div class="fixture"><small>'+esc(m["time"].replace("T"," "))+' · Partido '+str(i+1)+'</small><p><b>'+esc(m["a"] or "Pendiente")+' — '+esc(m["b"] or ("Pase directo" if m["bye"] else "Pendiente"))+'</b></p>')
                if m["winner"]:
                    score=m["score"]
                    parts.append('<p>'+ (esc(str(score[0])+" - "+str(score[1]))+" · " if score else "") +'Clasifica: '+esc(m["winner"])+'</p>')
                elif m["a"] and m["b"]:
                    parts.append('<form method="post" action="/admin/relampagos/result"><input type="hidden" name="id" value="'+esc(t["id"])+'"><input type="hidden" name="round" value="'+str(r)+'"><input type="hidden" name="match" value="'+str(i)+'"><input aria-label="Goles local" type="number" name="a" min="0" max="99" required><input aria-label="Goles visitante" type="number" name="b" min="0" max="99" required><select name="tie"><option value="">Si hay empate: ganador</option><option value="a">'+esc(m["a"])+'</option><option value="b">'+esc(m["b"])+'</option></select><button>Guardar resultado</button></form>')
                parts.append('</div>')
            parts.append('</div>')
        parts.append('</article>')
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
        rounds=make_bracket(teams,start,interval)
        t=dict(id=secrets.token_hex(8),name=name,date=f["date"],start=f["start"],close=f["close"],teams=teams,rounds=rounds)
    except (ValueError,KeyError) as e:
        return fail(str(e))
    c=database()
    try:
        with c: c.execute("INSERT INTO lightning_tournaments VALUES(?,?)",(t["id"],json.dumps(t,ensure_ascii=False)))
    finally: c.close()
    return RedirectResponse("/admin/relampagos",303)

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
        m=t["rounds"][r][i]
        if m["winner"] or not m["a"] or not m["b"]: return fail("Partido no disponible o ya cerrado.")
        a,b=int(f["a"]),int(f["b"])
        if not (0<=a<=99 and 0<=b<=99): raise ValueError("Marcador inválido.")
        tie=f.get("tie")
        if a==b and tie not in ("a","b"): raise ValueError("Indica el ganador del desempate.")
        m["score"]=[a,b]
        m["winner"]=m["a"] if a>b or (a==b and tie=="a") else m["b"]
        advance(t["rounds"])
        c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t,ensure_ascii=False),t["id"]))
        c.commit()
    except (ValueError,KeyError,IndexError) as e:
        return fail(str(e))
    finally: c.close()
    return RedirectResponse("/admin/relampagos",303)
