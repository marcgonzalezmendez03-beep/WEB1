"""Small public dashboard assembled from verified existing data and Monid cache.

No request from a public visitor can run a Monid endpoint or alter a result.
"""
import threading
import time
from datetime import datetime, timezone
from admin_panel import detailed_matches, archive_results, team_key
from lightning import get_all, progress
from monid_free import public_news, public_monitor, public_media

_LOCK=threading.Lock()
_CACHE=None
_CACHE_AT=0
CLUB_KEYS={"losintocables","losintocablesfc"}

def stamp(value):
    try:
        raw=str(value)
        d=datetime.fromisoformat(raw.replace("Z","+00:00"))
        if d.tzinfo is None:d=d.replace(tzinfo=timezone.utc)
        return d
    except (TypeError,ValueError,OverflowError):
        return None

def score(value):
    return value if type(value) is int and 0<=value<=99 else None

def clean_matches(rows):
    out=[]
    seen=set()
    for r in rows:
        a,b=score(r.get("home_goals")),score(r.get("away_goals"))
        date=stamp(r.get("played_at"))
        mid=str(r.get("id",""))
        rival=r.get("opponent")
        if a is None or b is None or date is None or not mid or mid in seen or not isinstance(rival,str) or not rival.strip():
            continue
        seen.add(mid)
        details=r.get("details") if isinstance(r.get("details"),dict) else {}
        out.append({"id":mid,"opponent":rival[:100],"played_at":str(r["played_at"]),
                    "home_goals":a,"away_goals":b,"league":r.get("league"),
                    "source":"Historial" if details.get("archive") else "Registro del club",
                    "outcome":"W" if a>b else "D" if a==b else "L"})
    return sorted(out,key=lambda r:stamp(r["played_at"]),reverse=True)[:5]

def competition_cards(comps):
    result=[]
    monitor=public_monitor()
    labels={"afj":"AFJ","vpg":"VPG","bronze":"Bronze Zero"}
    for c in comps:
        if c.get("id") not in labels:continue
        row=next((x for x in c.get("standings",[]) if isinstance(x,dict) and team_key(x.get("team")) in CLUB_KEYS),None)
        current=monitor.get(labels[c["id"]],{})
        result.append({"id":c["id"],"name":c["name"],"position":str(row.get("position",""))[:12] if row else None,
                       "points":str(row.get("points",""))[:12] if row else None,"teams":len(c.get("standings",[])),
                       "verified_at":c.get("updated_at"),"snapshot_status":c.get("status"),
                       "monitor":current})
    return result

def tournament_cards():
    out=[]
    for t in get_all():
        try:
            p=progress(t)
            out.append({"id":t["id"],"name":str(t["name"])[:100],"date":t["date"],"start":t["start"],
                        "teams":len(t["teams"]),**p})
        except (KeyError,TypeError,ValueError,IndexError):
            continue
    return sorted(out,key=lambda t:(t["date"],t["start"]),reverse=True)[:3]

def club_hub(comps, force=False):
    global _CACHE,_CACHE_AT
    with _LOCK:
        if not force and _CACHE is not None and time.monotonic()-_CACHE_AT<60:return _CACHE
        try:
            matches=clean_matches(detailed_matches()["matches"])
        except Exception:
            matches=clean_matches(archive_results())
        try:
            tournaments=tournament_cards()
        except Exception:
            tournaments=[]
        _CACHE={"checked_at":datetime.now(timezone.utc).isoformat(),
                "matches":matches,"competitions":competition_cards(comps),
                "tournaments":tournaments,"news":public_news(),"media":public_media(),
                "monid_cost_limit":0}
        _CACHE_AT=time.monotonic()
        return _CACHE
