import copy
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from contextlib import closing

import admin_panel
import captains
from lightning import database, match

class EATournamentSyncTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        p=patch.object(admin_panel,"DB",str(Path(self.temp.name)/"test.sqlite"))
        p.start()
        self.addCleanup(p.stop)
        self.when=datetime.now(captains.TZ)-timedelta(minutes=20)
        self.when=self.when.replace(second=0,microsecond=0)
        self.teams=list("ABCD")
        self.t=dict(id="current",name="Test",teams=self.teams,seed=self.teams,league=[
            [match("A","B",self.when),match("C","D",self.when)],
            [match("A","C",self.when+timedelta(minutes=20)),match("B","D",self.when+timedelta(minutes=20))],
            [match("A","D",self.when+timedelta(minutes=40)),match("B","C",self.when+timedelta(minutes=40))]
        ],cups=[],sizes=[4],date=self.when.date().isoformat(),start=self.when.strftime("%H:%M"),interval=20,margin=10)
        self.t["league"][0][1].update(score=[7,0],source="Manual")
        with closing(captains.db()) as c,c:
            c.execute("INSERT INTO lightning_tournaments VALUES(?,?)",(self.t["id"],json.dumps(self.t)))
            c.executemany("INSERT INTO tournament_links VALUES(?,?,?)",[("current",team,str(i)) for i,team in enumerate(self.teams,1)])

    def read(self,tid="current"):
        with closing(database()) as c:
            return json.loads(c.execute("SELECT payload FROM lightning_tournaments WHERE id=?",(tid,)).fetchone()[0])

    def raw(self,delta=15,mid="ea1",a="1",b="2",score=(3,1),**extra):
        return dict(matchId=mid,timestamp=int((self.when+timedelta(minutes=delta)).timestamp()),clubs={a:{"goals":str(score[0])},b:{"goals":str(score[1])}},**extra)

    def test_completion_timestamp_both_club_histories_and_manual_preservation(self):
        raw=self.raw()
        with patch.object(captains,"ea",side_effect=lambda path,params:[] if params["clubIds"]=="1" else [raw]):
            captains.sync_once()
            captains.sync_once()
        after=self.read()
        self.assertEqual(after["league"][0][0]["score"],[3,1])
        self.assertEqual(after["league"][0][0]["source"],"EA")
        self.assertEqual(after["league"][0][1],self.t["league"][0][1])
        with closing(captains.db()) as c:
            self.assertEqual(c.execute("SELECT match_id FROM ea_used").fetchall()[0][0],"ea1")

    def test_matching_constraints(self):
        c=captains.candidates
        self.assertEqual(c([self.raw(),self.raw()],"1","2",self.when,10,20),[("ea1",[3,1])])
        for row in [self.raw(delta=31),self.raw(delta=-11),self.raw(a="9"),self.raw(startTime=(self.when+timedelta(minutes=15)).isoformat()),self.raw(mid="")]:
            self.assertEqual(c([row],"1","2",self.when,10,20),[])
        ms=self.raw()
        ms["timestamp"]*=1000
        self.assertEqual(c([ms],"1","2",self.when,10,20),[("ea1",[3,1])])
        self.assertEqual(c([self.raw(),self.raw(score=(2,0))],"1","2",self.when,10,20),[])

    def test_ambiguous_ea_games_remain_pending(self):
        with patch.object(captains,"ea",return_value=[self.raw(),self.raw(mid="ea2")]):
            captains.sync_once()
        self.assertEqual(self.read(),self.t)

    def test_verified_link_repair_only_and_once(self):
        t=copy.deepcopy(self.t)
        t.update(id="recup-20261219",date="2026-12-19",teams=list(captains.VERIFIED_DEC19_LINKS))
        with closing(captains.db()) as c,c:
            c.execute("INSERT INTO lightning_tournaments VALUES(?,?)",(t["id"],json.dumps(t)))
            c.execute("INSERT INTO tournament_links VALUES(?,?,?)",(t["id"],"Los Paquetes FC","2213020"))
        captains.repair_verified_tournament_links()
        self.assertEqual(self.read(t["id"]),t)
        self.assertEqual(self.read(),self.t)
        with closing(captains.db()) as c,c:
            links={r["team"]:r["club_id"] for r in c.execute("SELECT * FROM tournament_links WHERE tournament=?",(t["id"],))}
            self.assertEqual(links,captains.VERIFIED_DEC19_LINKS)
            c.execute("DELETE FROM tournament_links WHERE tournament=? AND team=?",(t["id"],"CT Kronos"))
        captains.repair_verified_tournament_links()
        with closing(captains.db()) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM tournament_links WHERE tournament=?",(t["id"],)).fetchone()[0],7)

if __name__=="__main__":
    unittest.main()
