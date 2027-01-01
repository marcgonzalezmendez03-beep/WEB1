"""Portable tournament photographs and deliberate, validated recovery."""
import hashlib
import hmac
import io
import json
import re
import secrets
import unicodedata
from datetime import datetime
from fastapi import Request, HTTPException
from fastapi.responses import Response, RedirectResponse, HTMLResponse
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin
from lightning import winner_pair, router, esc, form, fail, match, qualify, cup_sizes, standings, group_tables, all_matches, round_name, admin_tournament_url, creation_date_field
from admin_panel import guard, page, signature

LIMIT = 900_000
FILE_LIMIT = 12_000_000
BACKUP_FIELD = "intocables_relampago_v1"
GOLD = "#e7c780"
WHITE = "#f5f5f6"
MUTED = "#a9b5c8"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def keyname(s):
    return unicodedata.normalize("NFKC", s).strip().casefold()


def recovery_db():
    from captains import db
    c = db()
    # Independent of the tournament rows, so deleting one does not erase its backup key.
    c.execute("CREATE TABLE IF NOT EXISTS lightning_backup_key (id INTEGER PRIMARY KEY, secret TEXT NOT NULL)")
    c.execute("INSERT OR IGNORE INTO lightning_backup_key VALUES(?,?)", (1, secrets.token_hex(32)))
    c.commit()
    return c


def seal(c, t, links, mode="restore"):
    payload = {"version":1, "mode":mode, "tournament":t, "links":links}
    raw = canonical(payload).encode()
    secret = c.execute("SELECT secret FROM lightning_backup_key WHERE id=1").fetchone()[0]
    return canonical({"payload":payload, "mac":hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()})


def open_backup(c, raw, mode="restore"):
    if len(raw.encode()) > LIMIT:
        raise ValueError("La copia es demasiado grande.")
    envelope = json.loads(raw)
    payload = envelope["payload"]
    secret = c.execute("SELECT secret FROM lightning_backup_key WHERE id=1").fetchone()[0]
    mac = hmac.new(secret.encode(), canonical(payload).encode(), hashlib.sha256).hexdigest()
    if not isinstance(envelope["mac"], str) or not hmac.compare_digest(mac,envelope["mac"]) or payload["version"] != 1 or payload.get("mode")!=mode:
        raise ValueError("Esta copia no es original de esta web o ha sido modificada. Usa la creación manual.")
    t, links = payload["tournament"], payload["links"]
    validate(t,links)
    return t,links


def validate(t, links):
    """Validate restored data before touching any existing tournament."""
    def need(ok, message):
        if not ok: raise ValueError(message)
    teams=t["teams"]
    need(isinstance(t["id"],str) and 1<=len(t["id"])<=100,"Identificador no válido.")
    need(isinstance(t["name"],str) and 0<len(t["name"])<=150,"Nombre no válido.")
    need(isinstance(teams,list) and 2<=len(teams)<=128 and all(isinstance(s,str) and 0<len(s)<=100 for s in teams),"Equipos no válidos.")
    need(len({keyname(s) for s in teams})==len(teams),"Hay nombres de equipos duplicados.")
    need(isinstance(links,dict) and set(links)<=set(teams) and all(isinstance(x,str) and re.fullmatch(r"[0-9]{1,20}",x) for x in links.values()) and len(set(links.values()))==len(links),"Vinculaciones EA no válidas.")
    start=datetime.fromisoformat(t["date"]+"T"+t["start"])
    close=datetime.fromisoformat(t["date"]+"T"+t.get("close","19:00"))
    need(not start.tzinfo and not close.tzinfo and close<=start,"Horarios no válidos.")
    need(type(t["interval"]) is int and 10<=t["interval"]<=120,"Intervalo no válido.")
    need(t.get("margin",7) in (7,10),"Margen no válido.")
    if "league" in t:
        need(len(t["league"])==3 and sorted(t["seed"])==sorted(teams),"La liguilla debe tener tres jornadas y todos los equipos.")
        groups=t.get("groups")
        double=t.get("format")=="groups_double"
        if groups:
            if double:
                need(len(groups)==(4 if len(teams)>=16 else 2) and all(2<=len(g)<=128 for g in groups) and sorted(sum(groups,[]))==sorted(teams),"Grupos Doble no válido.")
            else:
                need(len(groups)==2 and all(4<=len(g)<=128 and len(g)%2==0 for g in groups) and sorted(sum(groups,[]))==sorted(teams),"Los grupos deben ser A y B, ambos con un número par de al menos cuatro equipos.")
        else:
            need(t["sizes"]==cup_sizes(len(teams),len(t["sizes"])),"Formato de clasificación no válido.")
        pairs=set(); played_counts={team:0 for team in teams}
        for day in t["league"]:
            played=[]
            for m in day:
                a,b=m["a"],m["b"]
                need(a in teams and b in teams and a!=b and not m.get("bye"),"Cruce de liga no válido.")
                need(not groups or any(a in g and b in g for g in groups),"Hay un partido entre grupos distintos.")
                pair=frozenset((a,b))
                need(pair not in pairs,"Hay un cruce repetido en las jornadas.")
                pairs.add(pair);played.extend((a,b))
            for team in played:played_counts[team]+=1
            if double:
                need(len(played)==len(set(played)),"Un equipo no puede jugar dos veces en una jornada.")
            else:need(sorted(played)==sorted(teams),"Cada equipo debe jugar exactamente una vez por jornada.")
        if double:
            for g in groups:
                expected=1 if len(g)==2 else 2 if len(g)%2 else 3
                need(all(played_counts[team]==expected for team in g),"Calendario de Grupos Doble incompleto.")
        cups=t["cups"]
    else:
        cups=[{"rounds":t["rounds"],"teams":teams}]
    need(len(cups)<=3,"Demasiadas eliminatorias.")
    for cup in cups:
        rounds=cup["rounds"]
        need(1<=len(rounds)<=7 and [len(r) for r in rounds]==[2**i for i in range(len(rounds)-1,-1,-1)],"Cuadro de eliminatorias no válido.")
        need(set(cup["teams"])<=set(teams),"Equipo de copa no inscrito.")
        for r,day in enumerate(rounds):
            for i,m in enumerate(day):
                need(m["a"] is None or m["a"] in teams,"Equipo local no válido.")
                need(m["b"] is None or m["b"] in teams,"Equipo visitante no válido.")
                if m.get("manual_teams"):
                    auto=m.get("automatic_slot")
                    need(len(day)<=2 and m["a"] in teams and m["b"] in teams and m["a"]!=m["b"] and not m.get("bye") and isinstance(auto,dict) and set(auto)=={"a","b","bye"} and auto["a"] in [None,*teams] and auto["b"] in [None,*teams] and type(auto["bye"]) is bool,"Selección manual no válida.")
                if r and not m.get("manual_teams"):
                    need((m["a"],m["b"])==winner_pair(rounds,r,i),"El cuadro no coincide con los ganadores.")
                if m["score"] is not None:
                    need(m["a"] and m["b"] and m["winner"] in (m["a"],m["b"]),"Falta el ganador de una eliminatoria.")
                    a,b=m["score"]
                    need(a==b or m["winner"]==(m["a"] if a>b else m["b"]),"El ganador no coincide con el marcador.")
                elif m.get("bye"):
                    need(m["a"] and m["b"] is None and m["winner"]==m["a"],"Pase directo no válido.")
                else:
                    need(m["winner"] is None,"Hay un ganador sin resultado.")
    mids=set()
    for m in all_matches(t):
        score=m["score"]
        need(score is None or (isinstance(score,list) and len(score)==2 and all(type(x) is int and 0<=x<=99 for x in score)),"Marcador no válido.")
        when=datetime.fromisoformat(m["time"])
        need(when.tzinfo is None,"La hora debe ser local (Madrid).")
        if m["a"] and m["b"]:
            need(m["a"]!=m["b"],"Un equipo no puede jugar contra sí mismo.")
        mid=m.get("ea_match_id")
        if mid:
            need(isinstance(mid,str) and len(mid)<=100 and mid not in mids,"Partido EA repetido o no válido.")
            mids.add(mid)


def manual_tournament(f):
    name=f.get("name","").strip()
    if not name or len(name)>100:raise ValueError("Introduce el nombre del torneo (máximo 100 caracteres).")
    date=f["date"]
    start=datetime.fromisoformat(date+"T"+f["start"])
    close=datetime.fromisoformat(date+"T"+f.get("close","19:00"))
    interval=int(f.get("interval","20"))
    if start.tzinfo or close.tzinfo or close>start or not 10<=interval<=120:raise ValueError("Fecha, cierre o intervalo no válido.")
    group_members={"A":[],"B":[],"LIGA":[]}
    seen={}
    rounds=[[],[],[]]
    for lineno,line in enumerate(f.get("fixtures","").splitlines(),1):
        if not line.strip():continue
        cells=[s.strip() for s in line.split("|")]
        if len(cells) not in (5,6):raise ValueError(f"Línea {lineno}: usa Grupo | Jornada | Hora | Local | Visitante | Marcador (opcional).")
        group,day,hour,a,b=cells[:5]
        group=group.upper()
        if group not in group_members or day not in ("1","2","3"):raise ValueError(f"Línea {lineno}: grupo A, B o LIGA; jornada 1, 2 o 3.")
        if not all(0<len(x)<=100 for x in (a,b)):raise ValueError(f"Línea {lineno}: nombre de equipo no válido.")
        for s in (a,b):
            k=keyname(s)
            if k in seen and seen[k]!=(s,group):raise ValueError(f"Línea {lineno}: nombre escrito de forma distinta o equipo en dos grupos: {s}.")
            seen[k]=(s,group)
            if s not in group_members[group]:group_members[group].append(s)
        when=datetime.fromisoformat(date+"T"+hour if "T" not in hour else hour)
        if when.tzinfo:raise ValueError(f"Línea {lineno}: usa la hora de Madrid.")
        # Late-night fixtures may explicitly specify the following date.
        if when.date()<start.date() or (when.date()-start.date()).days>1:raise ValueError(f"Línea {lineno}: fecha fuera del relámpago.")
        m=match(a,b,when)
        marker=cells[5] if len(cells)==6 else ""
        if marker not in ("","-","—","VS","vs"):
            score=re.fullmatch(r"([0-9]{1,2})\s*[:-]\s*([0-9]{1,2})",marker)
            if not score:raise ValueError(f"Línea {lineno}: usa un marcador como 3:2 o déjalo vacío.")
            m.update(score=[int(score[1]),int(score[2])],source="Manual")
        rounds[int(day)-1].append(m)
    groups=bool(group_members["A"] or group_members["B"])
    if groups and group_members["LIGA"]:raise ValueError("No mezcles LIGA con los grupos A/B.")
    teams=group_members["A"]+group_members["B"] if groups else group_members["LIGA"]
    tier=f.get("tier","Gold")
    if tier not in ("Gold","Silver","Bronze"):raise ValueError("Categoría inválida.")
    t=dict(id=secrets.token_hex(8),name=name,tier=tier,teams=teams,seed=list(teams),date=start.date().isoformat(),start=start.strftime("%H:%M"),close=close.strftime("%H:%M"),interval=interval,margin=10 if f.get("margin")=="10" else 7,league=rounds,cups=[],sizes=[4] if groups else cup_sizes(len(teams),int(f.get("format","1"))))
    if groups:t.update(groups=[group_members["A"],group_members["B"]],format="groups")
    validate(t,{})
    qualify(t)
    return t


def sections(t):
    if "league" in t:
        groups=t.get("groups") or [t["teams"]]
        for j,g in enumerate(groups):
            yield ("GRUPO "+chr(65+j) if t.get("groups") else "FASE DE LIGA", [("JORNADA "+str(i+1),[m for m in day if m["a"] in g and m["b"] in g]) for i,day in enumerate(t["league"])])
        cups=t.get("cups",[])
    else:
        cups=[{"name":"ELIMINATORIAS","rounds":t["rounds"]}]
    for cup in cups:
        yield (cup["name"].upper(),[(round_name(len(day)).upper(),day) for day in cup["rounds"]])


def font(size,bold=False):
    for name in (("DejaVuSans-Bold.ttf","LiberationSans-Bold.ttf") if bold else ("DejaVuSans.ttf","LiberationSans-Regular.ttf")):
        try:return ImageFont.truetype(name,size)
        except OSError:pass
    return ImageFont.load_default(size=size)


def photo(t,backup):
    """Render a crisp, shareable PNG. Its metadata carries the original signed data."""
    W=1600
    pad=52
    gap=24
    sections_list=list(sections(t))
    grouped=bool(t.get("groups"))
    blocks=[]
    if grouped:blocks.append(sections_list[:2]);sections_list=sections_list[2:]
    blocks.extend([[s] for s in sections_list])
    def height(s):return 64+sum(43+104*len(ms)+8 for _,ms in s[1])+18
    H=252+sum(max(height(s) for s in row)+gap for row in blocks)+80
    if H>26000:raise ValueError("El torneo es demasiado grande para una sola imagen; descarga la copia JSON.")
    im=Image.new("RGB",(W,H),"#0d1421")
    d=ImageDraw.Draw(im)
    d.rectangle((0,0,W,8),fill=GOLD)
    def fitted(value,limit,size,bold=False):
        while size>14:
            f=font(size,bold)
            if d.textlength(value,font=f)<=limit:return f
            size-=1
        return font(size,bold)
    def txt(x,y,value,size=26,color=WHITE,bold=False,anchor="la",limit=None):
        d.text((x,y),value,font=fitted(value,limit,size,bold) if limit else font(size,bold),fill=color,anchor=anchor)
    def team(x,y,value,limit,anchor):
        f=fitted(value,limit,28,True)
        if d.textlength(value,font=f)<=limit:
            d.text((x,y+31),value,font=f,fill=WHITE,anchor=anchor)
            return
        f=font(16,True)
        lines=[];line=""
        for char in value:
            if line and d.textlength(line+char,font=f)>limit:
                lines.append(line);line=""
            line+=char
        if line:lines.append(line)
        if len(lines)>4:
            f=font(12,True);lines=[];line=""
            for char in value:
                if line and d.textlength(line+char,font=f)>limit:
                    lines.append(line);line=""
                line+=char
            if line:lines.append(line)
        for i,line in enumerate(lines):
            d.text((x,y+10+i*18),line,font=f,fill=WHITE,anchor=anchor)
    txt(pad,36,"LOS INTOCABLES FC  /  RELÁMPAGOS",24,GOLD,True)
    txt(pad,83,t["name"],60,WHITE,True,limit=W-2*pad)
    txt(pad,161,f"{t['date']}   •   {t['start']} h   •   {len(t['teams'])} equipos",30,MUTED)
    d.line((pad,225,W-pad,225),fill="#41506a",width=2)
    y=252
    for row in blocks:
        width=(W-2*pad-gap*(len(row)-1))//len(row)
        rowh=max(height(s) for s in row)
        for j,(label,days) in enumerate(row):
            x=pad+j*(width+gap)
            d.rounded_rectangle((x,y,x+width,y+rowh),radius=18,fill="#162337",outline="#536078",width=2)
            txt(x+22,y+17,label,30,GOLD,True,limit=width-44)
            yy=y+64
            for title,ms in days:
                txt(x+22,yy,title,23,MUTED,True)
                yy+=43
                for m in ms:
                    d.rounded_rectangle((x+14,yy,x+width-14,yy+93),radius=9,fill="#0b1528")
                    cx=x+width//2
                    score=" : ".join(map(str,m["score"])) if m["score"] is not None else "VS"
                    if m.get("bye"):score="PASE"
                    namespace=width//2-92
                    team(cx-78,yy,m["a"] or "Por determinar",namespace,"ra")
                    team(cx+78,yy,m["b"] or ("—" if m.get("bye") else "Por determinar"),namespace,"la")
                    txt(cx,yy+18,score,27,GOLD,True,"ma",128)
                    txt(cx,yy+52,m["time"][11:16],17,MUTED,False,"ma")
                    if m["time"][:10]!=t["date"]:txt(cx,yy+73,m["time"][8:10]+"/"+m["time"][5:7],14,MUTED,False,"ma")
                    yy+=104
                yy+=8
        y+=rowh+gap
    txt(pad,H-53,"Conserva este PNG original para recuperar el torneo desde el panel.",22,MUTED,limit=W-2*pad)
    info=PngImagePlugin.PngInfo()
    info.add_itxt(BACKUP_FIELD,backup,zip=True)
    stream=io.BytesIO()
    im.save(stream,format="PNG",pnginfo=info,optimize=True)
    return stream.getvalue()


@router.get("/admin/relampagos/{tid}/copia.{ext}")
def download_backup(req:Request,tid:str,ext:str):
    guard(req)
    c=recovery_db()
    try:
        row=c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(tid,)).fetchone()
        if not row:raise HTTPException(404,"Relámpago no encontrado.")
        t=json.loads(row[0])
        links={r[0]:r[1] for r in c.execute("SELECT team,club_id FROM tournament_links WHERE tournament=?",(tid,))}
        raw=seal(c,t,links)
    finally:c.close()
    if len(raw.encode())>LIMIT:raise HTTPException(413,"Copia demasiado grande.")
    filename="relampago-"+re.sub(r"[^a-zA-Z0-9_-]","",tid)
    headers={"Cache-Control":"no-store","Content-Disposition":f'attachment; filename="{filename}.{ext}"'}
    if ext=="json":return Response(raw,media_type="application/json",headers=headers)
    if ext=="png":return Response(photo(t,raw),media_type="image/png",headers=headers)
    raise HTTPException(404)


def csrf():
    return signature("lightning-recovery")
def check_csrf(v):
    if not hmac.compare_digest(v or "",csrf()):raise HTTPException(403,"Actualiza el panel y vuelve a intentarlo.")


@router.get("/admin/relampagos/modificado",response_class=HTMLResponse)
def modified(req:Request):
    guard(req)
    return page(editor(), section="tournaments")


def editor():
    hidden='<input type="hidden" name="csrf" value="'+csrf()+'">'
    return '''<p><a href="/admin/relampagos">← Relámpagos</a></p><h1>Crear relámpago modificado</h1>
    <p>Recupera una copia o fija las jornadas sin sortear cruces. Nada se publica hasta revisar y confirmar.</p>
    <article><h2>Recuperar desde una foto</h2><p>Sube el PNG original descargado de «Generar foto» o su copia JSON. Recupera los horarios, grupos, resultados, eliminatorias y vínculos EA. Las capturas o imágenes reenviadas pueden perder los datos; en ese caso usa el formulario inferior.</p>
    <form method="post" action="/admin/relampagos/importar-copia" enctype="multipart/form-data">'''+hidden+'''<input type="file" name="file" accept=".png,.json" required><button>Revisar copia</button></form></article>
    <article><h2>Introducir jornadas a medida</h2><p>Una línea por partido. Escribe A o B para dos grupos (mínimo cuatro equipos y número par en cada uno); LIGA para una liguilla única. Puedes dejar el marcador vacío.</p>
    <form method="post" action="/admin/relampagos/previsualizar">'''+hidden+'''<label>Categoría <select name="tier" onchange="this.form.elements.name.value='RELÁMPAGO '+this.value.toUpperCase()"><option>Gold</option><option>Silver</option><option>Bronze</option></select></label><label>Nombre <input name="name" value="RELÁMPAGO GOLD" maxlength="100" required></label>
    '''+creation_date_field()+'''<label>Inicio <input type="time" name="start" value="22:20" required></label><label>Cierre <input type="time" name="close" value="19:00" required></label>
    <label>Minutos por jornada <input type="number" name="interval" min="10" max="120" value="20" required></label>
    <label>Margen EA <select name="margin"><option value="7">±7 min</option><option value="10">±10 min</option></select></label>
    <label>Copas (solo LIGA) <select name="format"><option value="1">Champions</option><option value="2">Champions + Europa</option><option value="3">Champions + Europa + Conference</option></select></label>
    <label style="width:100%">Grupo | Jornada | Hora | Local | Visitante | Marcador<textarea name="fixtures" required maxlength="60000" rows="12" style="width:100%;margin-top:8px;font-family:monospace" placeholder="A | 1 | 22:20 | Equipo 1 | Equipo 2 | 3:2&#10;A | 1 | 22:20 | Equipo 3 | Equipo 4 |&#10;B | 1 | 22:20 | Equipo 5 | Equipo 6 |"></textarea></label>
    <p style="width:100%">Incluye las tres jornadas completas. Para partidos después de medianoche puedes escribir la fecha y hora completa: 2026-12-21T00:10. Se respetarán los cruces y se calcularán las clasificaciones y semifinales cuando corresponda.</p>
    <button>Revisar jornadas</button></form></article>'''


def preview(t,links,raw,mode):
    html='<p><a href="/admin/relampagos/modificado">← Volver a crear</a></p><h1>Revisar '+esc(t["name"])+'</h1><p>'+esc(t["date"])+' · '+str(len(t["teams"]))+' equipos · '+str(len(links))+' vinculados a EA · '+str(sum(m["score"] is not None for m in all_matches(t)))+' resultados guardados</p>'
    for title,days in sections(t):
        html+='<article><h2>'+esc(title)+'</h2>'
        for label,ms in days:
            html+='<h3>'+esc(label)+'</h3>'
            for m in ms:
                score=" : ".join(map(str,m["score"])) if m["score"] is not None else "VS"
                html+='<div class="admin-match"><strong>'+esc(m["a"] or "Pendiente")+' — '+esc(m["b"] or "Pendiente")+'</strong><span class="score">'+esc(score)+'</span><small>'+esc(m["time"].replace("T"," · "))+'</small></div>'
        html+='</article>'
    html+='<article><p>Se creará un torneo independiente en la base de datos. No se modificará ni eliminará ningún otro relámpago. Los reportes pendientes de los capitanes no se importan.</p><form method="post" action="/admin/relampagos/confirmar-copia"><input type="hidden" name="csrf" value="'+csrf()+'"><input type="hidden" name="mode" value="'+esc(mode)+'"><textarea name="backup" hidden>'+esc(raw)+'</textarea><button>Confirmar y publicar relámpago</button></form></article>'
    return page(html, section="tournaments")


@router.post("/admin/relampagos/previsualizar")
async def manual_preview(req:Request):
    f=await form(req)
    check_csrf(f.get("csrf"))
    try:
        t=manual_tournament(f)
        c=recovery_db()
        try:
            # Reuse only unambiguous exact-name verified links, not fuzzy matches.
            candidates={}
            for team,cid in c.execute("SELECT team,club_id FROM tournament_links"):
                candidates.setdefault(keyname(team),set()).add(cid)
            links={s:next(iter(candidates[keyname(s)])) for s in t["teams"] if len(candidates.get(keyname(s),set()))==1}
            links={s:cid for s,cid in links.items() if list(links.values()).count(cid)==1}
            raw=seal(c,t,links,"manual")
        finally:c.close()
        return preview(t,links,raw,"manual")
    except (ValueError,TypeError,KeyError,IndexError) as e:
        return fail(str(e))


@router.post("/admin/relampagos/importar-copia")
async def import_backup(req:Request):
    guard(req)
    try:
        async with req.form(max_files=1,max_fields=3,max_part_size=FILE_LIMIT) as f:
            check_csrf(f.get("csrf"))
            file=f.get("file")
            if not hasattr(file,"read"):raise ValueError("Selecciona una copia PNG o JSON.")
            data=await file.read(FILE_LIMIT+1)
        if len(data)>FILE_LIMIT:raise ValueError("Archivo demasiado grande.")
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            try:
                with Image.open(io.BytesIO(data),formats=["PNG"]) as im:
                    raw=im.info.get(BACKUP_FIELD)
                    if not raw:raise ValueError("La imagen no contiene una copia recuperable. Usa el archivo original o pega las jornadas manualmente.")
                    im.verify()
            except (OSError,Image.DecompressionBombError) as e:raise ValueError("PNG no válido.") from e
        else:
            raw=data.decode("utf-8")
        c=recovery_db()
        try:t,links=open_backup(c,raw)
        finally:c.close()
        return preview(t,links,raw,"restore")
    except (ValueError,TypeError,KeyError,IndexError,UnicodeError) as e:return fail("No se pudo leer la copia: "+str(e))


@router.post("/admin/relampagos/confirmar-copia")
async def confirm_backup(req:Request):
    guard(req)
    # This route accepts the signed preview, which may contain match statistics.
    body=await req.body()
    if len(body)>LIMIT*6:raise HTTPException(413,"Copia demasiado grande.")
    from urllib.parse import parse_qs
    f={k:v[0] for k,v in parse_qs(body.decode(),max_num_fields=4).items()}
    check_csrf(f.get("csrf"))
    c=recovery_db()
    try:
        c.execute("BEGIN IMMEDIATE")
        t,links=open_backup(c,f["backup"],f.get("mode"))
        others=[json.loads(r[0]) for r in c.execute("SELECT payload FROM lightning_tournaments")]
        original=t["id"]
        if any(x["id"]==original or x.get("restored_from")==original for x in others):
            return fail("Este relámpago ya existe. No se ha sobrescrito ningún dato.")
        # Reject reusing a verified EA match in two different active tournaments.
        mids={m["ea_match_id"] for m in all_matches(t) if m.get("ea_match_id")}
        if any(m.get("ea_match_id") in mids for x in others for m in all_matches(x)):
            return fail("La copia contiene partidos EA que ya están en otro relámpago. No se ha modificado nada.")
        if f.get("mode")=="restore":
            t["id"]=secrets.token_hex(8)
            t["restored_from"]=original
        elif f.get("mode")!="manual":raise ValueError("Modo no válido.")
        c.execute("INSERT INTO lightning_tournaments(id,payload) VALUES(?,?)",(t["id"],json.dumps(t,ensure_ascii=False)))
        for team,cid in links.items():c.execute("INSERT INTO tournament_links(tournament,team,club_id) VALUES(?,?,?)",(t["id"],team,cid))
        for mid in mids:c.execute("INSERT OR IGNORE INTO ea_used VALUES(?)",(mid,))
        c.commit()
        return RedirectResponse(admin_tournament_url(t["id"]),303)
    except (ValueError,TypeError,KeyError,IndexError) as e:return fail("No se pudo publicar: "+str(e))
    finally:c.close()


