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
