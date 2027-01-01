"""Offline regression tests. No EA, Monid, paid endpoints or production DB."""
import json
import os
import re
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from unittest.mock import patch, AsyncMock
from zoneinfo import ZoneInfo
from fastapi import FastAPI
from fastapi.testclient import TestClient

import admin_panel
import captains as c
import lightning as l
import monid_free as m
from ea_clubs import EAUnavailable, club_scores, ea_time, json_from_monid, matches_url
from fc27_importer import normalize_match, save_rows

TZ=ZoneInfo("Europe/Madrid")
def tournament(n=8):
    teams=[f"Club {i+1}" for i in range(n)]
    groups,league=l.group_schedule(teams,datetime(2027,1,1,22,20),20)
    return dict(id="test",name="Relámpago test",teams=teams,groups=groups,league=league,cups=[],
                sizes=[],seed=teams,date="2027-01-01",start="22:20",close="19:00",interval=20,margin=7)

def ea_row(mid="ea123",stamp="2027-01-01T22:23:00+01:00",kickoff=False):
    return {"matchId":mid,("startTime" if kickoff else "timestamp"):stamp,"clubs":{
        "123":{"goals":"2","goalsAgainst":"1","details":{"name":"A"}},
        "456":{"goals":"1","goalsAgainst":"2","details":{"name":"B"}}}}

class Rules(unittest.TestCase):
    def test_group_formats(self):
        for size in (8,16):
            t=tournament(size)
            self.assertEqual(len(t["league"]),size//2-1)
            for day in t["league"]:
                self.assertEqual(len({x for match in day for x in (match["a"],match["b"])}),size)
            pairs=[frozenset((m["a"],m["b"])) for day in t["league"] for m in day]
            self.assertEqual(len(set(pairs)),len(pairs))
            for r,day in enumerate(t["league"]):
                for i,_ in enumerate(day):l.apply_result(t,-1,r,i,1,0)
            a,b=[g["standings"] for g in l.group_standings(t)]
            expected=(4,5) if size==16 else (2,3)
            for idx,(i,j) in enumerate(((0,1),expected)):
                rounds=t["cups"][idx]["rounds"]
                self.assertEqual(len(rounds),2)
                self.assertEqual([(x["a"],x["b"]) for x in rounds[0]],[(a[i]["team"],b[j]["team"]),(b[i]["team"],a[j]["team"])])
    def test_reset_protects_later_rounds(self):
        t=tournament()
        for r,day in enumerate(t["league"]):
            for i,_ in enumerate(day):l.apply_result(t,-1,r,i,1,0)
        l.apply_result(t,0,0,0,2,0)
        with self.assertRaises(ValueError):l.reset_result(t,-1,0,0)
        l.apply_result(t,0,0,1,3,1)
        l.apply_result(t,0,1,0,1,0)
        with self.assertRaises(ValueError):l.reset_result(t,0,0,0)
        l.reset_result(t,0,1,0)
        l.reset_result(t,0,0,0)
        self.assertIsNone(t["cups"][0]["rounds"][1][0]["a"])
        self.assertTrue(t["cups"][0]["rounds"][0][0]["sync_hold"])
    def test_exact_identity_and_unknown_time(self):
        dt=datetime(2027,1,1,22,20,tzinfo=TZ)
        row=ea_row()
        results=c.candidate_details([row],"123","456",dt,7)
        self.assertEqual(results[0]["score"],[2,1])
        self.assertFalse(results[0]["kickoff"])
        self.assertEqual(c.candidates([row],"123","456",dt,7),[])
        self.assertEqual(c.candidates([ea_row(kickoff=True)],"123","456",dt,7),[("ea123",[2,1])])
        self.assertEqual(c.candidate_details([row],"123","457",dt,7),[])
        self.assertEqual(c.candidate_details([ea_row(stamp="2027-01-01T23:30:00+01:00")],"123","456",dt,7),[])
        self.assertIsNone(ea_time("2027-01-01T22:20:00"))
        row["clubs"]["123"]["goalsAgainst"]="9"
        self.assertIsNone(club_scores(row,"123","456"))
    def test_monid_requires_exact_url_and_raw_json(self):
        url=matches_url("123")
        data={"results":[{"url":url,"final_url":url,"text":json.dumps([ea_row()])}]}
        self.assertEqual(json_from_monid(data,url)[0]["matchId"],"ea123")
        for bad in [{"results":[{"url":url,"final_url":"https://other.example/","text":"[]"}]},
                    {"results":[{"url":url,"text":"some website"}]},
                    {"results":[{"url":url,"text":"[]"}],"errors":[{"code":"bot_blocked"}]}]:
            with self.assertRaises(EAUnavailable):json_from_monid(bad,url)

class RouteTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.dbpatch=patch.object(admin_panel,"DB",self.temp.name+"/test.sqlite")
        self.dbpatch.start()
        self.app=FastAPI();self.app.include_router(l.router);self.app.include_router(c.router)
        self.client=TestClient(self.app)
        self.t=tournament();self.m=self.t["league"][0][0]
        with closing(c.db()) as db,db:
            db.execute("INSERT INTO lightning_tournaments VALUES(?,?)",(self.t["id"],json.dumps(self.t)))
            db.execute("INSERT INTO tournament_links VALUES(?,?,?)",(self.t["id"],self.m["a"],"123"))
            db.execute("INSERT INTO tournament_links VALUES(?,?,?)",(self.t["id"],self.m["b"],"456"))
        self.guardpatch=[patch.object(l,"guard",lambda req:None),patch.object(c,"guard",lambda req:None)]
        for p in self.guardpatch:p.start()
        self.form={"id":"test","cup":"-1","round":"0","match":"0","csrf":admin_panel.signature("lightning-form:"),"provider":"ea"}
    def tearDown(self):
        for p in self.guardpatch:p.stop()
        self.dbpatch.stop();self.temp.cleanup()
    def test_ea_check_confirm_and_reset(self):
        with patch.object(c,"source_rows",AsyncMock(return_value=[ea_row()])):
            self.assertEqual(self.client.post("/admin/relampagos/check",data={**self.form,"csrf":"bad"}).status_code,403)
            res=self.client.post("/admin/relampagos/check",data=self.form)
            self.assertEqual(res.status_code,200)
            token=re.search(r'name="candidate_token" value="([^"]+)"',res.text).group(1)
            self.assertEqual(self.client.post("/admin/relampagos/check",data={**self.form,"action":"confirm","ea_match_id":"ea123","candidate_token":"wrong"}).status_code,400)
            result=self.client.post("/admin/relampagos/check",data={**self.form,"action":"confirm","ea_match_id":"ea123","candidate_token":token},follow_redirects=False)
            self.assertEqual(result.status_code,303)
            t=self.client.get("/api/relampagos").json()["tournaments"][0]
            self.assertEqual(t["league"][0][0]["score"],[2,1])
            self.assertEqual(t["league"][0][0]["source"],"EA")
            self.assertEqual(t["progress"]["verified"],1)
            self.assertEqual(self.client.post("/admin/relampagos/check",data={**self.form,"action":"confirm","ea_match_id":"ea123","candidate_token":token}).status_code,400)
            self.assertEqual(self.client.post("/admin/relampagos/reset",data=self.form,follow_redirects=False).status_code,303)
            self.assertTrue(self.client.get("/api/relampagos").json()["tournaments"][0]["league"][0][0]["sync_hold"])
            # Used ID remains reserved for its original acta; no double counting.
            with closing(c.db()) as db:self.assertEqual(db.execute("SELECT COUNT(*) FROM ea_used").fetchone()[0],1)
    def test_dual_club_timestamp_auto(self):
        class Clock(datetime):
            @classmethod
            def now(cls,tz=None):return datetime(2027,1,1,22,32,tzinfo=TZ)
        with patch.object(c,"datetime",Clock),patch.object(c,"recent_matches",side_effect=[[ea_row()],[]]):
            c.sync_once()
        with closing(c.db()) as db:self.assertIsNone(c.snapshot(db,"test")["league"][0][0]["score"])
        with patch.object(c,"datetime",Clock),patch.object(c,"recent_matches",side_effect=[[ea_row()],[ea_row()]]):
            c.sync_once()
        with closing(c.db()) as db:
            target=c.snapshot(db,"test")["league"][0][0]
            self.assertEqual(target["score"],[2,1])
            self.assertEqual(target["ea_evidence"],"dual_club_timestamp")
    def test_creation_and_admin(self):
        raw="\n".join(f"{i+1}-Other {i+1}" for i in range(8))
        r=self.client.post("/admin/relampagos/create",data={"csrf":self.form["csrf"],"raw":raw,"name":"Otro","date":"2027-01-01","start":"22:20","close":"19:00","format":"groups","interval":"20"},follow_redirects=False)
        self.assertEqual(r.status_code,303)
        self.assertEqual(self.client.get("/admin/relampagos").status_code,200)
        self.assertEqual(len(self.client.get("/api/relampagos").json()["tournaments"]),2)
    def test_import_persists_rich_data(self):
        with patch.dict(os.environ,{"FC27_CLUB_ID":"123"}):
            self.assertEqual(normalize_match(ea_row())[3:5],(2,1))
            save_rows([{"matchId":"ea123","clubId":123,"opponentName":"B","timestamp":"2027-01-01T22:23:00+01:00","goals":2,"goalsAgainst":1,"players":[{"name":"Player"}]}])
            save_rows([ea_row()])
            with closing(admin_panel.conn()) as db:
                row=db.execute("SELECT * FROM matches WHERE id='ea123'").fetchone()
                self.assertEqual(json.loads(row["raw"])["players"],[{"name":"Player"}])

if __name__=="__main__":unittest.main()
