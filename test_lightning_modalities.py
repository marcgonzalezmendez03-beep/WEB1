"""Regression tests for the two grouped formats and EA club lookup."""
import copy
import json
import tempfile
import time
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import admin_panel
import captains
import lightning
from lightning_recovery import validate


def tournament(count, mode="groups"):
    teams=[f"Club {i:03d}" for i in range(count)]
    t=dict(id="new",name="Relámpago GOLD",tier="Gold",teams=teams,seed=teams[:],
           date="2026-12-25",start="22:20",close="19:00",interval=20,margin=7)
    lightning.setup_group_format(t,mode,datetime.fromisoformat(t["date"]+"T"+t["start"]))
    return t


class Formats(unittest.TestCase):
    def play_groups(self,t):
        for day in t["league"]:
            for m in day:m["score"]=[2,1]
        lightning.qualify(t)

    def test_regular_confirmed_crosses_no_quarters(self):
        for count,offset in [(8,2),(16,4),(24,4),(128,4)]:
            with self.subTest(count=count):
                t=tournament(count)
                self.play_groups(t)
                a,b=lightning.group_tables(t)
                self.assertEqual([x["name"] for x in t["cups"]],["Champions League","Europa League"])
                for cup,rank in zip(t["cups"],[0,offset]):
                    self.assertEqual([len(x) for x in cup["rounds"]],[2,1])
                    self.assertEqual([(m["a"],m["b"]) for m in cup["rounds"][0]],
                                     [(a[rank]["team"],b[rank+1]["team"]),(b[rank]["team"],a[rank+1]["team"])])
                validate(t,{})

    def test_double_all_sizes_and_two_independent_cups(self):
        for n in range(4,129):
            with self.subTest(n=n):
                t=tournament(n,"groups_double")
                self.assertEqual(set(sum(t["groups"],[])),set(t["teams"]))
                validate(t,{})
                self.play_groups(t)
                self.assertEqual(len(t["cups"]),2)
                self.assertFalse(set(t["cups"][0]["teams"]) & set(t["cups"][1]["teams"]))
                for cup in t["cups"]:
                    self.assertEqual(len(cup["rounds"][-1]),1)
                    self.assertLessEqual(len(cup["rounds"]),2)
                if n==16:
                    self.assertEqual([len(g) for g in t["groups"]],[4,4,4,4])
                    self.assertEqual([len(cup["rounds"][0]) for cup in t["cups"]],[2,2])
                validate(t,{})
                for cup in t["cups"]:
                    for day in cup["rounds"]:
                        for m in day:
                            if not m.get("bye"):
                                m.update(score=[1,0],winner=m["a"])
                        lightning.advance(cup["rounds"])
                self.assertTrue(all(c["rounds"][-1][0]["winner"] for c in t["cups"]))
                validate(t,{})

    def test_legacy_group_payload_keeps_old_single_cup(self):
        t=tournament(16);t.pop("group_cups")
        self.play_groups(t)
        self.assertEqual(len(t["cups"]),1)


class VerifyAndRegenerate(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        db=patch.object(admin_panel,"DB",str(Path(self.temp.name)/"test.sqlite"));db.start();self.addCleanup(db.stop)
        self.t=tournament(16)
        with closing(captains.db()) as c,c:
            c.execute("INSERT INTO lightning_tournaments VALUES(?,?)",(self.t["id"],json.dumps(self.t)))
            c.execute("INSERT INTO tournament_links VALUES(?,?,?)",(self.t["id"],self.t["teams"][0],"999"))
        app=FastAPI();app.include_router(lightning.router);app.include_router(captains.router)
        self.client=TestClient(app);self.addCleanup(self.client.close)
        stamp=str(int(time.time())+600);self.client.cookies.set("intocables_admin",stamp+"."+admin_panel.signature(stamp))

    def test_regenerate_same_tournament_and_protect_results(self):
        data=dict(id="new",format="groups_double",version=lightning.result_version(self.t))
        response=self.client.post("/admin/relampagos/regenerate-groups",data=data,follow_redirects=False)
        self.assertEqual(response.status_code,303,response.text)
        new=lightning.get_all()[0]
        self.assertEqual(new["id"],self.t["id"]);self.assertEqual(new["teams"],self.t["teams"])
        self.assertEqual([len(g) for g in new["groups"]],[4,4,4,4])
        with closing(captains.db()) as c,c:
            self.assertEqual(c.execute("SELECT club_id FROM tournament_links").fetchone()[0],"999")
            new["league"][0][0]["score"]=[1,0]
            c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(new),"new"))
        data["version"]=lightning.result_version(new)
        self.assertEqual(self.client.post("/admin/relampagos/regenerate-groups",data=data).status_code,400)
        self.assertEqual(lightning.get_all()[0],new)

    def test_manual_id_validated_against_ea_and_no_duplicate(self):
        team=self.t["teams"][1]
        with patch.object(captains,"ea",return_value={"18422":{"name":"LosInkapaces","clubId":"18422"}}) as api:
            response=self.client.get("/admin/relampagos/verify",params=dict(id="new",team=team,q="18422"))
            self.assertIn("LosInkapaces",response.text)
            api.assert_called_with("clubs/info",{"clubIds":"18422"})
            payload=dict(id="new",team=team,q="18422",cid="18422")
            self.assertEqual(self.client.post("/admin/relampagos/verify",data=payload,follow_redirects=False).status_code,303)
            payload["team"]=self.t["teams"][2]
            self.assertEqual(self.client.post("/admin/relampagos/verify",data=payload).status_code,400)
            payload["cid"]="777"
            self.assertEqual(self.client.post("/admin/relampagos/verify",data=payload).status_code,400)
        self.assertEqual(lightning.get_all()[0],self.t)

    def test_manual_name_variants_and_official_link(self):
        def lookup(name):
            return [("18422","LosInkapaces")] if name.casefold()=="losinkapaces" else []
        with patch.object(captains,"search",side_effect=lookup):
            self.assertEqual(captains.search_expanded("Los Incapaces"),[("18422","LosInkapaces")])
        self.assertEqual(captains.club_id_query("https://www.ea.com/es/games/ea-sports-fc/clubs/match-history?clubId=18422&platform=common-gen5"),"18422")
        self.assertIsNone(captains.club_id_query("https://www.eafcstats.es/team/18422"))
        with patch.object(captains,"ea",return_value={"18422":{"name":"Different","clubId":"777"}}):
            self.assertEqual(captains.search("18422"),[])


if __name__=="__main__":unittest.main()
