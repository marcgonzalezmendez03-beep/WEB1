"""API for verified competition data. Never fabricates matches or tables.

Optional ingestion: publish JSON snapshots in server/data/<id>.json after verifying
source accuracy. A separate official feed adapter can replace this mechanism.
"""
from datetime import datetime, timezone
from pathlib import Path
import secrets
import json
from fastapi import FastAPI, Header, HTTPException, Request
from sync import sync_one, SOURCES, SYNC_STATUS
from admin_panel import router as admin_router, guard
from monid_free import router as monid_router, periodic as monid_periodic
from lightning import router as lightning_router
from captains import router as captain_router, periodic as captain_periodic
from fc27_importer import periodic_matches, sync_matches, STATUS as MATCH_IMPORT_STATUS
import asyncio
import os
from contextlib import asynccontextmanager
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

async def periodic_sync():
    while True:
        await asyncio.gather(*(sync_one(key) for key in SOURCES))
        await asyncio.sleep(max(300, int(os.getenv('SYNC_SECONDS', '900'))))

@asynccontextmanager
async def lifespan(app):
    # Do not expose an empty or partially migrated website if persistence is configured.
    from database import database_url
    if database_url() or os.getenv("REQUIRE_POSTGRES")=="1":
        from admin_panel import conn
        def verify_database():
            c=conn()
            c.close()
        await asyncio.to_thread(verify_database)
    task = asyncio.create_task(periodic_sync())
    match_task = asyncio.create_task(periodic_matches())
    career_task = asyncio.create_task(periodic_career())
    captain_task = asyncio.create_task(captain_periodic())
    monid_task = asyncio.create_task(monid_periodic())
    from draft_bridge import periodic as draft_periodic, engine as draft_engine
    draft_task = asyncio.create_task(draft_periodic())
    try:
        yield
    finally:
        task.cancel()
        match_task.cancel()
        career_task.cancel()
        captain_task.cancel()
        monid_task.cancel()
        draft_task.cancel()
        await asyncio.gather(task, match_task, career_task, captain_task, monid_task, draft_task, return_exceptions=True)
        await asyncio.to_thread(draft_engine.close)

app = FastAPI(title="Los Intocables FC 27", lifespan=lifespan)
from twitch_import import router as twitch_router
app.include_router(twitch_router)
app.include_router(admin_router)
from editorial_news import router as editorial_router
app.include_router(editorial_router)
app.include_router(lightning_router)
app.include_router(captain_router)
app.include_router(monid_router)
from draft_bridge import router as draft_router
app.include_router(draft_router)
ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
COMPETITIONS = [
    ('afj', 'AFJ · 4ª División', '259'),
    ('vpg', 'VPG · 5ª División C', '294'),
    ('bronze', 'VPG · Bronze Zero', '301'),
]

def load_competition(key, name, source):
    result = {'id': key, 'name': name, 'source': source, 'matches': [],
              'standings': [], 'updated_at': None, 'status': 'unavailable',
              'message': 'Esperando integración con una fuente verificable de esta competición.'}
    path = DATA / f'{key}.json'
    if not path.is_file():
        return result
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(payload, dict):
            raise ValueError('Invalid snapshot')
        if not isinstance(payload.get('matches'), list) or not isinstance(payload.get('standings'), list):
            raise ValueError('Missing lists')
        if not payload.get('verified_at'):
            raise ValueError('Snapshot requires verified_at')
        result.update(matches=payload['matches'], standings=payload['standings'],
                      updated_at=payload['verified_at'], status='ok', message='')
    except (ValueError, OSError, TypeError, json.JSONDecodeError):
        result['message'] = 'El archivo de datos no supera la validación; se ha descartado.'
    return result

@app.post('/api/sync')
async def sync_now(authorization: str | None = Header(default=None)):
    token = os.getenv('SYNC_ADMIN_TOKEN', '').strip()
    if not token or not authorization or not secrets.compare_digest(authorization, 'Bearer ' + token):
        raise HTTPException(status_code=403, detail='Sin autorización')
    return {'results': dict(zip(SOURCES, await asyncio.gather(*(sync_one(k) for k in SOURCES))))}

@app.get('/api/sync/status')
def sync_status():
    return {'sources': SYNC_STATUS}

@app.get('/api/matches/import/status')
def match_import_status():
    return MATCH_IMPORT_STATUS

@app.post('/api/matches/import/refresh')
async def refresh_matches(request: __import__('fastapi').Request):
    guard(request)
    return await sync_matches()

@app.get('/api/radio/config')
def radio_config():
    # Only configure audio that the club has permission to use on this website.
    # Direct station stream; no proxy or automatic playback. Environment can override or disable it.
    from urllib.parse import urlsplit
    url = os.getenv('CLUB_RADIO_AUDIO_URL', 'https://mdstrm.com/audio/65afe4a0357cec56667ac739/icecast.audio').strip()
    name = os.getenv('CLUB_RADIO_NAME', 'Flaix FM').strip()[:80] or 'Radio del club'
    try:
        parsed = urlsplit(url)
        valid = (parsed.scheme == 'https' and bool(parsed.hostname) and not parsed.username and not parsed.password) or (url.startswith('/') and not url.startswith('//') and not parsed.netloc and not parsed.scheme and '\\' not in url)
    except ValueError:
        valid = False
    return {'name': name, 'url': url if valid else ''}


@app.get('/api/health')
def health():
    return {'status': 'ok', 'time': datetime.now(timezone.utc).isoformat()}

@app.get('/api/competitions')
def competitions():
    return {'competitions': [load_competition(*c) for c in COMPETITIONS]}

@app.get('/api/competitions/{competition_id}')
def competition(competition_id: str):
    from fastapi import HTTPException
    for c in COMPETITIONS:
        if c[0] == competition_id:
            return load_competition(*c)
    raise HTTPException(status_code=404, detail='Competición desconocida')


@app.get('/api/twitch/videos')
def twitch_videos():
    import urllib.request
    import urllib.parse
    client = os.getenv('TWITCH_CLIENT_ID', '').strip()
    secret = os.getenv('TWITCH_CLIENT_SECRET', '').strip()
    channel = os.getenv('TWITCH_CHANNEL', 'losintocablesfc').strip()
    if not client or not secret:
        raise HTTPException(503, 'Configura las credenciales de Twitch en Render.')
    try:
        body = urllib.parse.urlencode({'client_id': client, 'client_secret': secret, 'grant_type': 'client_credentials'}).encode()
        with urllib.request.urlopen(urllib.request.Request('https://id.twitch.tv/oauth2/token', data=body), timeout=10) as res:
            token = json.load(res)['access_token']
        def helix(path, params):
            url = 'https://api.twitch.tv/helix/' + path + '?' + urllib.parse.urlencode(params)
            req = urllib.request.Request(url, headers={'Client-Id': client, 'Authorization': 'Bearer ' + token})
            with urllib.request.urlopen(req, timeout=10) as res:
                return json.load(res)['data']
        users = helix('users', {'login': channel})
        if not users:
            raise HTTPException(404, 'Canal de Twitch no encontrado.')
        videos = helix('videos', {'user_id': users[0]['id'], 'type': 'archive', 'first': 12})
        return {'channel': channel, 'videos': videos}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, 'No se pudo consultar Twitch. Comprueba las credenciales y vuelve a intentarlo.')


@app.get('/api/stats-archive')
def stats_archive():
    from admin_panel import detailed_matches
    result = detailed_matches()
    rows = result['matches']
    return {**result, 'with_players': sum(bool(m.get('details', {}).get('players')) for m in rows), 'source': 'local database and verified competition archive'}

@app.get('/api/club/history')
def club_history():
    from collections import Counter
    result = stats_archive()
    rows = result['matches']
    scored = [m for m in rows if isinstance(m.get('home_goals'), int) and isinstance(m.get('away_goals'), int)]
    return {'club_id': 5360, 'coverage': {'matches': len(rows), 'with_players': result['with_players'], 'scored': len(scored)}, 'wins': sum(m['home_goals'] > m['away_goals'] for m in scored), 'draws': sum(m['home_goals'] == m['away_goals'] for m in scored), 'losses': sum(m['home_goals'] < m['away_goals'] for m in scored), 'goals_for': sum(m['home_goals'] for m in scored), 'goals_against': sum(m['away_goals'] for m in scored), 'competitions': dict(Counter(m.get('league') or 'unassigned' for m in rows)), 'matches': rows}


def refresh_career():
    import httpx
    from admin_panel import conn
    club_id=int(os.getenv("FC27_CLUB_ID","5360"))
    endpoints={'club':('clubs/info','clubIds'),'overall':('clubs/overallStats','clubIds'),'members':('members/stats','clubId'),'career':('members/career/stats','clubId'),'playoffs':('club/playoffAchievements','clubId')}
    result={}
    with httpx.Client(timeout=12,headers={'Accept':'application/json','User-Agent':'LosIntocablesFC/1.0'}) as client:
        for key,(endpoint,param) in endpoints.items():
            try:
                response=client.get('https://proclubs.ea.com/api/fc/'+endpoint,params={'platform':'common-gen5',param:club_id})
                response.raise_for_status()
                data=response.json()
                if key in ('career','members') and (not isinstance(data,dict) or not isinstance(data.get('members'),list) or not data['members']):
                    raise ValueError('Missing member records')
                if not data: raise ValueError('Empty response')
                checked=datetime.now(timezone.utc).isoformat()
                with conn() as db:
                    db.execute('CREATE TABLE IF NOT EXISTS career_snapshots (source TEXT, checked_at TEXT, payload TEXT, PRIMARY KEY(source,checked_at))')
                    db.execute('INSERT INTO career_snapshots VALUES (?,?,?)',(key,checked,json.dumps(data)))
                result[key]={'status':'ok','data':data,'checked_at':checked}
            except Exception as exc:
                result[key]={'status':'unavailable','error':type(exc).__name__}
    return result

async def periodic_career():
    while True:
        try: await asyncio.to_thread(refresh_career)
        except Exception:
            import logging
            logging.exception('Career refresh failed')
        await asyncio.sleep(300)

@app.get('/api/club/career')
def club_career():
    from admin_panel import conn
    result={}
    with conn() as db:
        db.execute('CREATE TABLE IF NOT EXISTS career_snapshots (source TEXT, checked_at TEXT, payload TEXT, PRIMARY KEY(source,checked_at))')
        for key in ('club','overall','members','career','playoffs'):
            row=db.execute('SELECT checked_at,payload FROM career_snapshots WHERE source=? ORDER BY checked_at DESC LIMIT 1',(key,)).fetchone()
            result[key]={'status':'cached','checked_at':row[0],'data':json.loads(row[1])} if row else {'status':'waiting'}
    return {'club_id':int(os.getenv('FC27_CLUB_ID','5360')),'sources':result,'reference':'https://fcclub.gg/es/clubs/5360'}


@app.get('/api/club/external-history')
def external_history():
    return {'sources':[{'name':'SpotXI','edition':'FC27','scope':'Archived club-versus-club friendlies','verified_at':'2026-12-07','url':'https://spotxi.app/en/stats/clubs/src-ea-fc27-5360/los-intocables','matches':155,'wins':68,'draws':11,'losses':76,'goals_for':197,'goals_against':210,'players_seen':50,'players':[{'name':name,'matches':count} for name,count in [('ElliotFCB11',152),('Adrian_Diaz_14',148),('Mgmendez2121',147),('pensuku',136),('Kpi_ericrexYT',129),('itsloren29',115),('El-peke_jaky',88),('Brian_Laura',81),('Txom1n',74),('ismaelo0511',70),('SetsunaRulz',57),('Penpig33',55),('manuKING_xX0',48),('adryancito23',29),('lito_col',28),('JParrita90',22),('digitalfces_4',19),('NK-Xpo',18),('AdriiE30BMW',17),('mysxever',14),('EST_Cnavalon5',14),('davidojeda985',11),('ismael29608',9),('XToXiis_LokoX',9),('Jvsalagaray13',8),('alexinstic23',7),('AurelioGOAT8153',6),('Papitosabron_',5),('Kerko87',5),('chelu2004ct',5),('Seliche',4),('pedri_16_uri_6',4),('alexamaro98',4),('ikeeer101',4),('Legendary_JCT',4),('Esca_10_',3),('Cristrex97',3),('alvarodane',3),('peluqui1998',3),('LuisMeyi35',3),('xXVitinho19Xx',2),('Josss2333',2),('Misso1ium',2),('Arkano44',2),('ECLIPSE-Vll',2),('Vito_wp-',2),('brayan200021',1),('Kingdogbia96',1)]]}]}


# Private live graphics channels: independent read and control capabilities.
from pydantic import BaseModel, Field
from fastapi import Response
from hashlib import sha256
import time

class LiveScene(BaseModel):
    kind: str
    name: str = Field(default='', max_length=160)
    rival: str = Field(default='', max_length=100)
    score: str = Field(default='0 – 0', max_length=30)

def live_db(db):
    db.execute('CREATE TABLE IF NOT EXISTS live_channels (channel TEXT PRIMARY KEY, control_hash TEXT NOT NULL, payload TEXT NOT NULL, updated_at TEXT NOT NULL)')

@app.post('/api/live/pair')
def live_pair(response: Response):
    from admin_panel import conn
    channel, control = secrets.token_urlsafe(24), secrets.token_urlsafe(32)
    with conn() as db:
        live_db(db)
        db.execute('INSERT INTO live_channels VALUES (?,?,?,?)', (channel,sha256(control.encode()).hexdigest(),json.dumps({'kind':'hide','stamp':0}),datetime.now(timezone.utc).isoformat()))
    response.headers['Cache-Control']='no-store'
    return {'channel':channel,'control':control}

@app.get('/api/live/{channel}')
def live_read(channel: str, response: Response):
    from admin_panel import conn
    response.headers['Cache-Control']='no-store'
    with conn() as db:
        live_db(db)
        row=db.execute('SELECT payload FROM live_channels WHERE channel=?',(channel,)).fetchone()
    if not row: raise HTTPException(404,'Canal desconocido')
    return json.loads(row[0])

@app.post('/api/live/{channel}')
def live_write(channel: str, scene: LiveScene, authorization: str | None = Header(default=None)):
    from admin_panel import conn
    if scene.kind not in {'hide','goal','mvp','replay','crest','next','score','break','standings','stats','lineup'}:
        raise HTTPException(422,'Gráfico desconocido')
    with conn() as db:
        live_db(db)
        row=db.execute('SELECT control_hash FROM live_channels WHERE channel=?',(channel,)).fetchone()
        token=(authorization or '').removeprefix('Bearer ')
        if not row or not secrets.compare_digest(row[0],sha256(token.encode()).hexdigest()):
            raise HTTPException(403,'Control no autorizado')
        payload={**scene.model_dump(),'stamp':int(time.time()*1000)}
        db.execute('UPDATE live_channels SET payload=?,updated_at=? WHERE channel=?',(json.dumps(payload),datetime.now(timezone.utc).isoformat(),channel))
    return payload


DIST = ROOT / 'dist'
if DIST.exists():
    @app.get('/assets/{asset:path}')
    def frontend_asset(asset: str):
        folder = (DIST / 'assets').resolve()
        target = (folder / asset).resolve()
        headers = {'Cache-Control': 'no-store, max-age=0'}
        if target.is_relative_to(folder) and target.is_file():
            return FileResponse(target, headers=headers if asset in ('app.js', 'draft-admin.js') else None)
        if '/' not in asset and asset.startswith('index-') and asset.endswith('.js') and (folder / 'app.js').is_file():
            return RedirectResponse('/assets/app.js', status_code=307, headers=headers)
        raise HTTPException(404, 'Asset not found')

    @app.get('/{path:path}')
    def frontend(path: str, request: Request):
        if request.query_params.get('admin_view') or request.query_params.get('studio'):
            guard(request)
        if path.startswith('api/'):
            raise HTTPException(404, 'API endpoint not found')
        target = (DIST / path).resolve()
        if target.is_relative_to(DIST.resolve()) and target.is_file():
            return FileResponse(target, headers={'Cache-Control': 'no-store, no-cache, must-revalidate, max-age=0'} if target.suffix == '.html' else None)
        return FileResponse(DIST / 'index.html', headers={'Cache-Control': 'no-store, no-cache, must-revalidate, max-age=0'})
