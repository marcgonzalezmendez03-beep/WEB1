from contextlib import closing
import json
from admin_panel import conn
from captains import db
with closing(conn()) as c:
    assert c.execute("SELECT username FROM users WHERE username=?",("test",)).fetchone()[0]=="test"
    assert c.execute("SELECT players FROM roster_state WHERE id=1").fetchone()
    c.execute("INSERT INTO matches(id,opponent) VALUES(?,?)",("integration","Test"))
    c.commit()
with closing(db()) as c,c:
    c.execute("INSERT OR REPLACE INTO captain_links VALUES(?,?,?,0)",("test","123","Test club"))
    c.execute("UPDATE captain_links SET approved=1 WHERE username=?",("test",))
    c.execute("INSERT INTO tournament_links VALUES(?,?,?) ON CONFLICT(tournament,team) DO UPDATE SET club_id=excluded.club_id",("one","Test","123"))
    c.execute("CREATE TABLE IF NOT EXISTS captain_reports (tid TEXT,cup INTEGER,r INTEGER,i INTEGER,side TEXT,ga INTEGER,gb INTEGER,PRIMARY KEY(tid,cup,r,i,side))")
    c.execute("INSERT OR REPLACE INTO captain_reports VALUES(?,?,?,?,?,?,?)",("one",0,0,0,"a",2,1))
    c.execute("INSERT OR REPLACE INTO captain_reports VALUES(?,?,?,?,?,?,?)",("one",0,0,0,"a",3,1))
    assert c.execute("SELECT ga FROM captain_reports").fetchone()[0]==3
    assert c.execute("INSERT OR IGNORE INTO ea_used VALUES(?)",("match1",)).rowcount==1
    assert c.execute("INSERT OR IGNORE INTO ea_used VALUES(?)",("match1",)).rowcount==0
with closing(db()) as c:
    assert dict(c.execute("SELECT * FROM captain_links WHERE username=?",("test",)).fetchone())["approved"]==1
    assert c.execute("SELECT opponent FROM matches WHERE id=?",("integration",)).fetchone()[0]=="Test"
print("Application integration checks passed")

# Exercise actual tournament endpoints against PostgreSQL, not just SQL snippets.
import asyncio
from unittest.mock import patch
import lightning

async def tournament_lifecycle():
    form = {"name":"Integration", "date":"2026-12-10", "start":"22:20",
            "close":"19:00", "interval":"20", "format":"3",
            "raw":"\n".join(f"{i}. Team {i}" for i in range(1,13))}
    with patch.object(lightning, "form", return_value=form):
        response = await lightning.create_tournament(None)
    assert response.status_code == 303
    tournament = next(t for t in lightning.get_all() if t["name"].startswith("Integration"))
    tid = tournament["id"]
    for r in range(3):
        for i in range(6):
            result = {"id":tid,"round":str(r),"match":str(i),"cup":"-1","a":"2","b":"1"}
            with patch.object(lightning, "form", return_value=result):
                response = await lightning.record_result(None)
            assert response.status_code == 303
    tournament = next(t for t in lightning.get_all() if t["id"] == tid)
    assert len(tournament["cups"]) == 3
    assert all(row["pj"] == 3 for row in lightning.standings(tournament))
    for cup in range(3):
        for r, count in [(0,2),(1,1)]:
            for i in range(count):
                result = {"id":tid,"round":str(r),"match":str(i),"cup":str(cup),"a":"2","b":"1"}
                with patch.object(lightning, "form", return_value=result):
                    response = await lightning.record_result(None)
                assert response.status_code == 303
    tournament = next(t for t in lightning.get_all() if t["id"] == tid)
    assert all(cup["rounds"][-1][0]["winner"] for cup in tournament["cups"])
    print("Tournament lifecycle persisted across independent connections")

asyncio.run(tournament_lifecycle())

# Regression: a caught integrity error must not abort the outer transaction.
import sqlite3
with conn() as c:
    c.execute("CREATE TEMP TABLE savepoint_regression (id INTEGER PRIMARY KEY)")
    c.execute("INSERT INTO savepoint_regression VALUES (?)", (1,))
    try:
        c.execute("INSERT INTO savepoint_regression VALUES (?)", (1,))
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError("Expected duplicate key error")
    c.execute("INSERT INTO savepoint_regression VALUES (?)", (2,))
    assert c.execute("SELECT count(*) FROM savepoint_regression").fetchone()[0] == 2
print("Savepoint recovery passed")
