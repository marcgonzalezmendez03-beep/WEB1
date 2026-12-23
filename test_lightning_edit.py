import copy
import json
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import admin_panel
from lightning import router, database, match, qualify, standings, result_version, fixture


class AdminResultEditTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db_patch=patch.object(admin_panel,"DB",str(Path(self.temp.name)/"test.sqlite"))
        self.db_patch.start()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.db_patch.stop)
        app=FastAPI()
        app.include_router(router)
        self.client=TestClient(app)
        stamp=str(int(time.time())+600)
        self.client.cookies.set("intocables_admin",stamp+"."+admin_panel.signature(stamp))
        self.start=datetime.now()+timedelta(days=2)
        teams=list("ABCDEFGH")
        rounds=[]
        for r,pairs in enumerate([("AB","CD","EF","GH"),("AC","BD","EG","FH"),("AD","BC","EH","FG")]):
            day=[match(p[0],p[1],self.start+timedelta(minutes=20*r)) for p in pairs]
            rounds.append(day)
        self.t=dict(id="current",name="Relámpago",teams=teams,seed=teams,groups=[teams[:4],teams[4:]],league=rounds,cups=[],sizes=[8],date=self.start.date().isoformat(),start=self.start.strftime("%H:%M"),interval=20)
        self.t["league"][0][0].update(score=[1,0],source="EA",ea_match_id="ea-1")
        other=copy.deepcopy(self.t);other["id"]="other"
        with database() as c:
            c.executemany("INSERT INTO lightning_tournaments VALUES(?,?)",[(x["id"],json.dumps(x)) for x in (self.t,other)])
            c.execute("CREATE TABLE ea_used (match_id TEXT PRIMARY KEY)")
            c.execute("INSERT INTO ea_used VALUES('ea-1')")
        self.other=self.read("other")

    def read(self,tid="current"):
        with database() as c:
            return json.loads(c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(tid,)).fetchone()[0])

    def save(self,t):
        with database() as c:
            c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t),t["id"]))

    def submit(self,t=None,cup=-1,r=0,i=0,a=2,b=2,**extra):
        t=t or self.read()
        m=(t["league"] if cup==-1 else t["cups"][cup]["rounds"])[r][i]
        form=dict(id=t["id"],cup=cup,round=r,match=i,a=a,b=b)
        if m["score"] is not None: form["version"]=result_version(m)
        form.update(extra)
        return self.client.post("/admin/relampagos/result",data=form,follow_redirects=False)

    def test_existing_ea_score_edit_and_standings(self):
        before=self.read()
        m=before["league"][0][0]
        self.assertIn("Editar resultado",fixture(before,m,0,0,-1))
        self.assertIn('value="1"',fixture(before,m,0,0,-1))
        self.assertEqual(self.submit(a=0,b=3).status_code,303)
        after=self.read()
        expected=copy.deepcopy(before)
        expected["league"][0][0].update(score=[0,3],source="Manual")
        expected["league"][0][0].pop("ea_match_id")
        self.assertEqual(after,expected)
        self.assertEqual(self.read("other"),self.other)
        self.assertEqual(standings(after)[0]["team"],"B")
        self.assertEqual(self.client.get("/api/relampagos").json()["tournaments"][1]["id"],"current")
        with database() as c:
            self.assertEqual(c.execute("SELECT match_id FROM ea_used").fetchone()[0],"ea-1")

    def test_stale_invalid_and_unauthorized(self):
        before=self.read()
        self.assertEqual(self.submit(version="stale").status_code,400)
        self.assertEqual(self.submit(a=-1).status_code,400)
        self.assertEqual(self.submit(a=100).status_code,400)
        self.assertEqual(self.submit(version="").status_code,400)
        self.client.cookies.clear()
        self.assertEqual(self.submit().status_code,401)
        self.assertEqual(self.read(),before)

    def completed_groups(self):
        t=self.read()
        for day in t["league"]:
            for m in day:m["score"]=[1,0]
        qualify(t)
        self.save(t)
        return t

    def test_group_edit_keeps_generated_bracket(self):
        t=self.completed_groups()
        self.assertEqual(self.submit(t,a=2,b=0).status_code,303)
        self.assertEqual(self.read()["cups"],t["cups"])

    def test_group_edit_that_changes_qualifiers_recalculates(self):
        t=self.completed_groups()
        self.assertEqual(self.submit(t,a=0,b=99).status_code,303)
        after=self.read()
        self.assertEqual(after["league"][0][0]["score"],[0,99])
        self.assertNotEqual(after["cups"],t["cups"])
        # Fresh qualification must agree with the corrected brackets.
        expected=copy.deepcopy(after);expected["cups"]=[];qualify(expected)
        self.assertEqual(after["cups"],expected["cups"])

    def semi(self):
        t=self.completed_groups()
        rounds=t["cups"][0]["rounds"]
        rounds[0][0].update(score=[1,0],winner=rounds[0][0]["a"])
        rounds[1][0]["a"]=rounds[0][0]["winner"]
        self.save(t)
        return t

    def test_semi_winner_change_future_final(self):
        t=self.semi()
        self.assertEqual(self.submit(t,cup=0,a=0,b=1).status_code,303)
        updated=self.read()
        rounds=t["cups"][0]["rounds"]
        rounds[0][0].update(score=[0,1],winner=rounds[0][0]["b"],source="Manual")
        rounds[1][0]["a"]=rounds[0][0]["winner"]
        self.assertEqual(updated,t)

    def test_semi_winner_change_invalidates_final_report(self):
        t=self.semi()
        with database() as c:
            c.execute("CREATE TABLE captain_reports(tid TEXT,cup INTEGER,r INTEGER,i INTEGER)")
            c.execute("INSERT INTO captain_reports VALUES('current',0,1,0)")
        self.assertEqual(self.submit(t,cup=0,a=0,b=1).status_code,303)
        self.assertEqual(self.read()["cups"][0]["rounds"][1][0]["a"],t["cups"][0]["rounds"][0][0]["b"])
        with database() as c:self.assertIsNone(c.execute("SELECT 1 FROM captain_reports").fetchone())

    def test_semi_winner_change_after_final_clears_only_changed_match(self):
        t=self.semi()
        final=t["cups"][0]["rounds"][1][0]
        final.update(score=[1,0],winner=final["a"],b=t["cups"][0]["rounds"][0][1]["a"])
        self.save(t)
        self.assertEqual(self.submit(t,cup=0,a=0,b=1).status_code,303)
        updated=self.read()
        self.assertIsNone(updated["cups"][0]["rounds"][1][0]["score"])
        self.assertIsNone(updated["cups"][0]["rounds"][1][0]["winner"])
        self.assertEqual(updated["cups"][0]["rounds"][0][1],t["cups"][0]["rounds"][0][1])
        self.assertEqual(self.read("other"),self.other)

    def test_record_pending_unchanged(self):
        before=self.read()
        self.assertEqual(self.submit(before,r=0,i=1,a=0,b=0).status_code,303)
        before["league"][0][1].update(score=[0,0],source="Manual")
        self.assertEqual(self.read(),before)


if __name__=="__main__":
    unittest.main()
