"""Importación periódica de partidos reales de EA FC 27 Clubs."""
import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from admin_panel import conn, classify_pending
from ea_clubs import recent_matches, club_scores, ea_time, strict_goals, platform

log=logging.getLogger(__name__)
STATUS={"state":"waiting","last_checked":None,"imported":0,"error":None,"sources":{}}
SYNC_LOCK=asyncio.Lock()
def first(obj,*keys):
    for key in keys:
        if isinstance(obj,dict) and obj.get(key) is not None:return obj[key]
    return None
def normalize_rows(data):
    if hasattr(data,"to_dict"):
        try:data=data.to_dict(orient="records")
        except TypeError:data=data.to_dict()
    if isinstance(data,dict):
        for key in ("matches","data","results"):
            if isinstance(data.get(key),list):data=data[key];break
        else:data=list(data.values()) if all(isinstance(v,dict) for v in data.values()) else []
    return [x for x in data if isinstance(x,dict)] if isinstance(data,list) else []
def normalize_match(row):
    mid=first(row,"matchId","match_id","id")
    # Without a source match ID, do not invent one: duplicates would be unsafe.
    if mid is None:return None
    opponent=first(row,"opponentName","opponent","opponent_name","opponentClubName","opponent_club_name")
    clubs=row.get("clubs")
    if isinstance(row.get("players"),dict):
        row=dict(row,ea_players=row["players"]);row.pop("players",None)
    goals=first(row,"goals","goalsFor","home_goals")
    against=first(row,"goalsAgainst","goals_against","away_goals")
    if isinstance(clubs,dict):
        cid=str(os.getenv("FC27_CLUB_ID","5360"))
        sides={str(k):v for k,v in clubs.items()}
        rivals=[k for k in sides if k!=cid]
        if cid not in sides or len(rivals)!=1:return None
        rival=sides[rivals[0]]
        if not isinstance(rival,dict):return None
        opponent=first(rival,"name","clubName","club_name") or first(rival.get("details"),"name","clubName","club_name")
        scores=club_scores(row,cid,rivals[0])
        if scores is None:return None
        goals,against=scores
    if row.get("clubId") is not None and str(row["clubId"])!=os.getenv("FC27_CLUB_ID","5360"):
        return None
    played=ea_time(first(row,"timestamp","date","played_at","matchDate","startTime","kickoff"))
    a,b=strict_goals(goals),strict_goals(against)
    if not played or not isinstance(opponent,str) or not opponent.strip() or a is None or b is None:
        return None
    return (str(mid),played.isoformat(),opponent.strip()[:100],a,b,json.dumps(row,ensure_ascii=False,default=str))
def save_rows(rows):
    normalized=[m for r in normalize_rows(rows) if (m:=normalize_match(r))]
    from contextlib import closing
    with closing(conn()) as db, db:
        for m in normalized:
            previous=db.execute("SELECT raw FROM matches WHERE id=?",(m[0],)).fetchone()
            if previous:
                try:
                    old=json.loads(previous[0] or "{}")
                    new=json.loads(m[-1])
                    if isinstance(old,dict):
                        old.update({k:v for k,v in new.items() if v is not None and v!=[] and v!={}})
                        m=(*m[:-1],json.dumps(old,ensure_ascii=False,default=str))
                except (ValueError,TypeError):
                    pass
            db.execute("""INSERT INTO matches(id,played_at,opponent,home_goals,away_goals,raw)
            VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
            played_at=excluded.played_at,opponent=excluded.opponent,
            home_goals=excluded.home_goals,away_goals=excluded.away_goals,raw=excluded.raw""",m)
        classify_pending(db)
    return len(normalized)
MATCH_TYPES=("leagueMatch","friendlyMatch","playoffMatch")
def fetch_fc27():
    club_id=int(os.getenv("FC27_CLUB_ID","5360"))
    try:
        from fc_clubs_api import FC27API
        api=FC27API(timezone="Europe/Madrid",platform=platform())
    except Exception:
        api=None
    all_matches=[]
    sources={}
    for match_type in MATCH_TYPES:
        matches=None
        if api is not None:
            try:
                matches=normalize_rows(api.get_club_matches(club_id,match_type=match_type,count=10,output="records"))
                if any(normalize_match(m) is None for m in matches):
                    raise ValueError("Invalid match rows")
                sources[match_type]="fc-clubs-api"
                try:
                    player_rows=normalize_rows(api.get_match_players(club_id,match_type=match_type,count=10,both_teams=True,all_columns=True,include_events=True,output="records"))
                except Exception:
                    player_rows=[]
                by_match={}
                for player in player_rows:
                    mid=first(player,"matchId","match_id","id")
                    if mid is not None:by_match.setdefault(str(mid),[]).append(player)
                matches=[dict(m,match_type=match_type,players=by_match.get(str(first(m,"matchId","match_id","id")),[])) for m in matches]
            except Exception:
                matches=None
        if matches is None:
            try:
                matches=[]
                for raw in recent_matches(club_id,match_type):
                    # Preserve the raw response, but keep the player array format
                    # expected by the website and existing import records.
                    m=dict(raw,match_type=match_type,import_source="EA JSON")
                    if isinstance(m.get("players"),dict):
                        m["ea_players"]=m.pop("players")
                    if normalize_match(m) is not None:
                        matches.append(m)
                sources[match_type]="EA JSON"
            except Exception:
                sources[match_type]="unavailable"
                continue
        all_matches.extend(matches)
    return all_matches,sources

async def sync_matches():
    async with SYNC_LOCK:
        STATUS["last_checked"]=datetime.now(timezone.utc).isoformat()
        try:
            data,sources=await asyncio.to_thread(fetch_fc27)
            STATUS["sources"]=sources
            if all(v=="unavailable" for v in sources.values()):
                raise RuntimeError("Ninguna fuente EA disponible.")
            count=await asyncio.to_thread(save_rows,data)
            partial=any(v=="unavailable" for v in sources.values())
            STATUS.update(state="partial" if partial else "ok",imported=count,error=None)
        except Exception:
            log.exception("No se pudo consultar FC27")
            STATUS.update(state="error",error="EA no disponible; historial conservado.")
        return dict(STATUS)
async def periodic_matches():
    while True:
        await sync_matches()
        await asyncio.sleep(max(300,int(os.getenv("FC27_REFRESH_SECONDS","600"))))
