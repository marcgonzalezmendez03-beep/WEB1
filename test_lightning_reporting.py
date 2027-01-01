import copy
import json
import tempfile
import time
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import admin_panel
import captains
import lightning


class ReportControls(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        db_patch=patch.object(admin_panel,'DB',str(Path(self.temp.name)/'db.sqlite'))
        db_patch.start();self.addCleanup(db_patch.stop)
        self.when=(datetime.now(captains.TZ)-timedelta(minutes=30)).replace(second=0,microsecond=0,tzinfo=None)
        teams=list('ABCDEFGH')
        pairs=[('AB','CD','EF','GH'),('AC','BD','EG','FH'),('AD','BC','EH','FG')]
        self.t=dict(id='test',name='Relámpago',teams=teams,seed=teams,groups=[teams[:4],teams[4:]],league=[[lightning.match(p[0],p[1],self.when+timedelta(minutes=20*r)) for p in day] for r,day in enumerate(pairs)],cups=[],sizes=[4],date=self.when.date().isoformat(),start=self.when.strftime('%H:%M'),close='00:00',interval=20,margin=10)
        self.t['league'][0][1].update(score=[7,0],source='Manual')
        with closing(captains.db()) as c,c:
            c.execute('INSERT INTO lightning_tournaments VALUES(?,?)',('test',json.dumps(self.t)))
            c.executemany('INSERT INTO tournament_links VALUES(?,?,?)',[('test',team,str(i)) for i,team in enumerate(teams,1)])
            c.executemany('INSERT INTO captain_links VALUES(?,?,?,1)', [('alice','1','A'),('bob','2','B'),('carol','3','C')])
        app=FastAPI();app.include_router(lightning.router);app.include_router(captains.router)
        self.client=TestClient(app); self.addCleanup(self.client.close)
        self.admin=TestClient(app); self.addCleanup(self.admin.close)
        stamp=str(int(time.time())+600)
        self.admin.cookies.set('intocables_admin',stamp+'.'+admin_panel.signature(stamp))
        self.login('alice')
        self.url='/relampagos/partido/test/-1/0/0'
        self.fields={'id':'test','cup':-1,'round':0,'match':0}

    def login(self,name):
        self.client.cookies.set('intocables_user',admin_panel.user_session(name))
        self.csrf=admin_panel.signature('captain-form:'+name)

    def read(self):
        with closing(lightning.database()) as c:
            return json.loads(c.execute('SELECT payload FROM lightning_tournaments WHERE id=\'test\'').fetchone()[0])

    def raw(self,a='1',b='2',score=(3,1),mid='ea-1'):
        return {'matchId':mid,'timestamp':int((self.when.replace(tzinfo=captains.TZ)+timedelta(minutes=13)).timestamp()),'clubs':{a:{'goals':str(score[0]),'shots':'8'},b:{'goals':str(score[1]),'shots':'4'}}}

    def reset(self,url=None):
        url=url or self.url
        key="/".join(url.split("/")[-3:])
        access=self.admin.get("/api/relampagos/test/report-access").json()
        return self.admin.post(url+"/reiniciar",data={"csrf":access["csrf"],"version":access["versions"][key]},headers={"Accept":"application/json"})

    def confirm(self,tid):
        return self.admin.post("/admin/relampagos/confirm",data={"id":tid,"csrf":admin_panel.signature("confirm-draft:"+tid)},follow_redirects=False)

    def choose_ea(self,client,url,csrf,mid=None,follow=True):
        response=client.post(url+"/buscar",data={"csrf":csrf,"mode":"list"},headers={"Accept":"application/json"})
        data=response.json()
        if mid is None:return data
        self.assertEqual(data["status"],"choices",data)
        self.assertIn(mid,[o["id"] for o in data["options"] if o["eligible"]],data)
        return client.post(url+"/buscar",data={"csrf":csrf,"match_id":mid,"version":data["version"]},follow_redirects=follow)

    def test_existing_dec22_gold_uses_two_cross_group_semifinals_without_changing_league(self):
        names=[f"Equipo {i}" for i in range(12)]
        start=datetime(2026,12,22,22,20)
        t=dict(id="ee5829cbefe533db",name="RELÁMPAGO GOLD",teams=names,seed=list(names),date="2026-12-22",start="22:20",close="19:00",interval=20,margin=7,elo={team:2000-i for i,team in enumerate(names)})
        lightning.setup_group_format(t,"groups_double",start)
        old=copy.deepcopy(t)
        plan=lightning.group_plan(t)
        self.assertEqual(plan,[{"name":"Relámpago 1 · 1.º y 2.º","pairs":[[[0,0],[1,1]],[[1,0],[0,1]]]},{"name":"Relámpago 2 · 3.º y 4.º","pairs":[[[0,2],[1,3]],[[1,2],[0,3]]]}])
        self.assertEqual(t,old)
        self.assertNotEqual(lightning.group_plan(dict(t,id="other-tournament")),plan)
        for day in t["league"]:
            for m in day:m.update(score=[1,0],source="Manual")
        original=copy.deepcopy(t)
        a,b=lightning.group_tables(t)
        lightning.qualify(t)
        self.assertEqual(len(t["cups"]),2)
        for cup,offset in zip(t["cups"],(0,2)):
            self.assertEqual([(m["a"],m["b"]) for m in cup["rounds"][0]],[(a[offset]["team"],b[offset+1]["team"]),(b[offset]["team"],a[offset+1]["team"])])
            self.assertEqual(len(cup["rounds"][1]),1)
            for m in cup["rounds"][0]:m.update(score=[2,1],winner=m["a"])
            lightning.advance(cup["rounds"])
            self.assertEqual([cup["rounds"][1][0][side] for side in ("a","b")],[m["a"] for m in cup["rounds"][0]])
        self.assertEqual({k:v for k,v in t.items() if k!="cups"},{k:v for k,v in original.items() if k!="cups"})
        self.assertEqual(lightning.group_plan(t),plan)
        historical=dict(original,cups=[{"name":"Relámpago 1"},{"name":"Relámpago 2"}])
        self.assertEqual(lightning.group_plan(historical),lightning.group_plan(dict(original,id="other-tournament")))
        previous=dict(original,cups=[{"name":"Relámpago Gold"}])
        self.assertEqual(len(lightning.group_plan(previous)),1)

    def test_creation_keeps_exact_custom_name_and_tier(self):
        with patch.object(captains,"search",side_effect=lambda name:[(name.split()[-1],name)]), patch.object(captains,"club_skill_rating",return_value=1500):
            response=self.admin.post("/admin/relampagos/create",data={"raw":"\n".join("Club "+str(i) for i in range(1,9)),"name":"Mi RELÁMPAGO SILVER","tier":"Silver","date":"2026-12-25","start":"22:00","close":"19:00","interval":"20","format":"groups"},follow_redirects=False)
        self.assertEqual(response.status_code,303)
        found=[t for t in lightning.get_all() if t["id"]!="test"]
        self.assertEqual(len(found),1)
        self.assertEqual(found[0]["name"],"Mi RELÁMPAGO SILVER")
        self.assertEqual(found[0]["tier"],"Silver")

    def test_elo_creation_keeps_pending_teams_and_can_link_later(self):
        names=[f"Club Elo {i}" for i in (4,1,7,2,8,3,6,5)]
        before={t["id"]:t for t in lightning.get_all()}
        payload=dict(raw="\n".join(names),name="Relámpago ELO",tier="Gold",date="2026-12-25",start="22:20",close="19:00",interval="20",format="groups_double",group_size="4")
        with patch.object(captains,"search",side_effect=lambda name:[] if name.endswith(" 1") else [(name.split()[-1],name)]),patch.object(captains,"search_expanded",return_value=[]),patch.object(captains,"club_skill_rating",side_effect=lambda cid:None if cid=="2" else 1000+int(cid)):
            result=self.admin.post("/admin/relampagos/create",data=payload,follow_redirects=False)
        self.assertEqual(result.status_code,303,result.text)
        created=[t for t in lightning.get_all() if t["id"] not in before]
        self.assertEqual([t["teams"] for t in created],[[f"Club Elo {i}" for i in (8,7,6,5)],[f"Club Elo {i}" for i in (4,3,1,2)]])
        pending=created[1]
        self.assertEqual(pending["elo"],{"Club Elo 4":1004,"Club Elo 3":1003})
        with closing(captains.db()) as c:
            links=dict(c.execute("SELECT team,club_id FROM tournament_links WHERE tournament=?",(pending["id"],)).fetchall())
        self.assertEqual(links,{"Club Elo 4":"4","Club Elo 3":"3","Club Elo 2":"2"})
        self.assertIn("EA pendiente",self.admin.get("/admin/relampagos").text)
        with patch.object(captains,"search_expanded",return_value=[("1","Club Elo 1")]):
            response=self.admin.post("/admin/relampagos/verify",data={"id":pending["id"],"team":"Club Elo 1","cid":"1","q":"1"},follow_redirects=False)
        self.assertEqual(response.status_code,303,response.text)
        self.assertEqual(next(t for t in lightning.get_all() if t["id"]==pending["id"]),pending)
        with closing(captains.db()) as c:
            self.assertEqual(c.execute("SELECT club_id FROM tournament_links WHERE tournament=? AND team=?",(pending["id"],"Club Elo 1")).fetchone()[0],"1")

    def test_draft_confirmation_reseeds_entire_batch_and_publishes_once(self):
        names=[f"Draft Club {i}" for i in range(1,17)]
        payload=dict(raw="\n".join(names),name="Draft Multi",tier="Gold",date="2026-12-25",start="22:20",close="19:00",interval="20",format="groups_multi")
        with patch.object(captains,"search",side_effect=lambda name:[] if name==names[0] else [(name.split()[-1],name)]),patch.object(captains,"search_expanded",return_value=[]),patch.object(captains,"club_skill_rating",side_effect=lambda cid:1000+int(cid)):
            self.assertEqual(self.admin.post("/admin/relampagos/create",data=payload,follow_redirects=False).status_code,303)
        drafts=[t for t in lightning.get_all() if t.get("draft")]
        self.assertEqual(len(drafts),2)
        self.assertEqual([t["id"] for t in self.client.get("/api/relampagos").json()["tournaments"]],["test"])
        tid=drafts[0]["id"]
        self.assertEqual(self.client.get(f"/api/relampagos/{tid}/report-access").status_code,404)
        self.assertEqual(self.client.get(f"/relampagos/partido/{tid}/-1/0/0").status_code,404)
        self.assertEqual(self.admin.post("/admin/relampagos/result",data=dict(id=tid,cup=-1,round=0,match=0,a=1,b=0),follow_redirects=False).status_code,400)
        self.assertEqual(self.confirm(tid).status_code,400)
        old=next(t for t in drafts if names[0] in t["teams"])
        with patch.object(captains,"search_expanded",return_value=[("1",names[0])]):
            self.assertEqual(self.admin.post("/admin/relampagos/verify",data={"id":old["id"],"team":names[0],"cid":"1","q":"1"},follow_redirects=False).status_code,303)
        with patch.object(captains,"club_skill_rating",return_value=None):
            self.assertEqual(self.confirm(tid).status_code,400)
        self.assertEqual([t for t in lightning.get_all() if t.get("draft")],drafts)
        with patch.object(captains,"club_skill_rating",side_effect=lambda cid:9999 if cid=="1" else 1000+int(cid)):
            response=self.confirm(tid)
        self.assertEqual(response.status_code,303,response.text)
        published=[t for t in lightning.get_all() if t["id"] in {d["id"] for d in drafts}]
        self.assertTrue(all(not t.get("draft") for t in published))
        self.assertEqual([team for t in published for team in t["teams"]],[names[0]]+names[:0:-1])
        self.assertEqual(published[0]["elo"][names[0]],9999)
        self.assertEqual(len(self.client.get("/api/relampagos").json()["tournaments"]),3)
        with closing(captains.db()) as c:
            for t in published:
                self.assertEqual(dict(c.execute("SELECT team,club_id FROM tournament_links WHERE tournament=?",(t["id"],)).fetchall()),{team:team.split()[-1] for team in t["teams"]})
        self.assertEqual(self.confirm(tid).status_code,400)
        self.assertEqual([t for t in lightning.get_all() if t["id"] in {d["id"] for d in drafts}],published)

    def test_existing_unplayed_elo_batch_can_return_to_preparation(self):
        names=[f"Legacy Club {i}" for i in range(1,9)]
        payload=dict(raw="\n".join(names),name="Legacy",tier="Gold",date=(datetime.now(captains.TZ)+timedelta(days=5)).date().isoformat(),start="22:20",close="19:00",interval="20",format="groups")
        with patch.object(captains,"search",side_effect=lambda name:[(name.split()[-1],name)]),patch.object(captains,"club_skill_rating",return_value=1500):
            self.assertEqual(self.admin.post("/admin/relampagos/create",data=payload,follow_redirects=False).status_code,303)
        previous=next(t for t in lightning.get_all() if t.get("draft"))
        previous.pop("draft")
        with closing(captains.db()) as c,c:
            c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(previous),previous["id"]))
        tid=previous["id"]
        self.assertIn(tid,[t["id"] for t in self.client.get("/api/relampagos").json()["tournaments"]])
        response=self.admin.post("/admin/relampagos/prepare",data={"id":tid,"csrf":admin_panel.signature("prepare-draft:"+tid)},follow_redirects=False)
        self.assertEqual(response.status_code,303,response.text)
        self.assertNotIn(tid,[t["id"] for t in self.client.get("/api/relampagos").json()["tournaments"]])
        with patch.object(captains,"club_skill_rating",return_value=1500):
            self.assertEqual(self.confirm(tid).status_code,303)
        self.assertEqual(self.admin.post("/admin/relampagos/prepare",data={"id":tid,"csrf":admin_panel.signature("prepare-draft:"+tid)},follow_redirects=False).status_code,400)

    def test_duplicate_ids_remain_unlinked_and_all_unknown_teams_are_kept(self):
        names=["Club Alpha","Club Beta","Club Gamma","Club Delta"]
        with patch.object(captains,"search",side_effect=lambda name:[("1",name)] if name in names[:2] else []),patch.object(captains,"search_expanded",return_value=[]),patch.object(captains,"club_skill_rating",return_value=1500):
            ordered,found,ratings=lightning.rank_teams(names,{})
        self.assertEqual(ordered,names)
        self.assertEqual(found,{})
        self.assertEqual(ratings,{})

    def test_create_100_teams_even_when_ea_finds_none(self):
        names=[f"Equipo {i}" for i in range(1,101)]
        before={t["id"] for t in lightning.get_all()}
        payload=dict(raw="\n".join(names),name="Relámpago 100",tier="Gold",date="2026-12-25",start="22:20",close="19:00",interval="20",format="groups")
        with patch.object(captains,"search",return_value=[]),patch.object(captains,"search_expanded",return_value=[]):
            result=self.admin.post("/admin/relampagos/create",data=payload,follow_redirects=False)
        self.assertEqual(result.status_code,303,result.text)
        created=[t for t in lightning.get_all() if t["id"] not in before]
        self.assertEqual(len(created),1)
        self.assertEqual(created[0]["teams"],names)
        self.assertEqual(created[0]["elo"],{})
        self.assertEqual(len(created[0]["league"]),3)
        self.assertTrue(all(len(day)==50 for day in created[0]["league"]))
        with closing(captains.db()) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM tournament_links WHERE tournament=?",(created[0]["id"],)).fetchone()[0],0)

    def test_multi_eight_independent_tournaments_by_elo(self):
        names=[f"Multi Club {i}" for i in range(1,25)]
        before={t["id"]:t for t in lightning.get_all()}
        payload=dict(raw="\n".join(names[::2]+names[1::2]),name="Relámpago Multi",tier="Gold",date="2026-12-25",start="22:20",close="19:00",interval="20",format="groups_multi",group_size="16")
        with patch.object(captains,"search",side_effect=lambda name:[(name.split()[-1],name)]),patch.object(captains,"club_skill_rating",side_effect=lambda cid:1000+int(cid)):
            result=self.admin.post("/admin/relampagos/create",data=payload,follow_redirects=False)
        self.assertEqual(result.status_code,303,result.text)
        created=[t for t in lightning.get_all() if t["id"] not in before]
        self.assertEqual(len(created),3)
        self.assertEqual(len({t["id"] for t in created}),3)
        self.assertEqual([team for t in created for team in t["teams"]],names[::-1])
        self.assertEqual([t["name"] for t in created],[f"Relámpago Multi {i}" for i in range(1,4)])
        for t in created:
            self.assertEqual(t["creation_mode"],"groups_multi")
            self.assertEqual(t["format"],"groups")
            self.assertEqual(list(map(len,t["groups"])),[4,4])
            self.assertEqual(len(t["league"]),3)
            self.assertEqual(len(lightning.group_plan(t)),2)
        first=created[0]
        with patch.object(captains,"club_skill_rating",side_effect=lambda cid:1000+int(cid)):
            self.assertEqual(self.confirm(first["id"]).status_code,303)
        self.admin.post("/admin/relampagos/result",data=dict(id=first["id"],cup=-1,round=0,match=0,a=1,b=0),follow_redirects=False)
        for t in lightning.get_all():
            if t["id"] in {created[1]["id"],created[2]["id"]}:
                self.assertTrue(all(m["score"] is None for d in t["league"] for m in d))
        with patch.object(captains,"search") as search:
            result=self.admin.post("/admin/relampagos/create",data=dict(payload,raw="\n".join(names[:10])),follow_redirects=False)
            self.assertEqual(result.status_code,400)
            self.assertIn("faltan 6",result.text)
            search.assert_not_called()

    def test_batch_groups_splits_list_into_eights_and_plays_each_tournament(self):
        for count in (8,16,24):
            with self.subTest(count=count):
                names=[f"Prueba {count} Club {i:02}" for i in range(1,count+1)]
                before={t["id"]:t for t in lightning.get_all()}
                payload=dict(raw="\n".join(names),name=f"RELÁMPAGO GOLD {count}",tier="Gold",date="2026-12-25",start="22:20",close="19:00",interval="20",format="groups",group_size="8")
                clubs={name:str(1000+i) for i,name in enumerate(names)}
                with patch.object(captains,"search",side_effect=lambda name:[(clubs[name],name)]) as search, patch.object(captains,"club_skill_rating",side_effect=lambda cid:3000-int(cid)):
                    response=self.admin.post("/admin/relampagos/create",data=payload,follow_redirects=False)
                self.assertEqual(response.status_code,303,response.text)
                self.assertEqual(search.call_count,count)
                created=[t for t in lightning.get_all() if t["id"] not in before]
                self.assertEqual(len(created),count//8)
                self.assertEqual(len({t["batch"] for t in created}),1)
                self.assertEqual([t["group_number"] for t in created],list(range(1,count//8+1)))
                self.assertEqual([team for t in created for team in t["teams"]],names)
                with patch.object(captains,"club_skill_rating",side_effect=lambda cid:3000-int(cid)):
                    self.assertEqual(self.confirm(created[0]["id"]).status_code,303)
                for n,t in enumerate(created,1):
                    tid=t["id"]
                    expected=payload["name"]+(f" {n}" if count>8 else "")
                    self.assertEqual(t["name"],expected)
                    self.assertEqual([len(g) for g in t["groups"]],[4,4])
                    self.assertEqual(set(sum(t["groups"],[])),set(t["teams"]))
                    self.assertEqual([len(day) for day in t["league"]],[4,4,4])
                    pairs=set()
                    for r,day in enumerate(t["league"]):
                        self.assertEqual(set(x for m in day for x in (m["a"],m["b"])),set(t["teams"]))
                        for i,m in enumerate(day):
                            pair=frozenset((m["a"],m["b"]))
                            self.assertNotIn(pair,pairs);pairs.add(pair)
                            self.assertTrue(any(pair<=set(g) for g in t["groups"]))
                            res=self.admin.post("/admin/relampagos/result",data=dict(id=tid,cup=-1,round=r,match=i,a=2,b=1),follow_redirects=False)
                            self.assertEqual(res.status_code,303,res.text)
                    self.assertEqual(len(pairs),12)
                    def public():
                        return next(x for x in self.client.get("/api/relampagos").json()["tournaments"] if x["id"]==tid)
                    current=public()
                    self.assertEqual([len(g) for g in current["group_standings"]],[4,4])
                    self.assertTrue(all(x["pj"]==3 for x in current["standings"]))
                    self.assertEqual([len(day) for day in current["cups"][0]["rounds"]],[2,1])
                    self.assertEqual([(m["a"],m["b"]) for m in current["cups"][0]["rounds"][0]],[(current["group_standings"][0][0]["team"],current["group_standings"][1][1]["team"]),(current["group_standings"][1][0]["team"],current["group_standings"][0][1]["team"])])
                    winners=[]
                    for i,m in enumerate(current["cups"][0]["rounds"][0]):
                        res=self.admin.post("/admin/relampagos/result",data=dict(id=tid,cup=0,round=0,match=i,a=2,b=0),follow_redirects=False)
                        self.assertEqual(res.status_code,303)
                        winners.append(m["a"])
                    final=public()["cups"][0]["rounds"][1][0]
                    self.assertEqual((final["a"],final["b"]),tuple(winners))
                    res=self.admin.post("/admin/relampagos/result",data=dict(id=tid,cup=0,round=1,match=0,a=1,b=1,tie="b"),follow_redirects=False)
                    self.assertEqual(res.status_code,303)
                    self.assertEqual(public()["cups"][0]["rounds"][1][0]["winner"],winners[1])
                    with closing(captains.db()) as c:
                        self.assertEqual(c.execute("SELECT COUNT(*) FROM tournament_links WHERE tournament=?",(tid,)).fetchone()[0],8)
                self.assertEqual({t["id"]:t for t in lightning.get_all() if t["id"] in before},before)

    def test_batch_groups_rejects_incomplete_unique_list_without_side_effects(self):
        names=[f"Club {i}" for i in range(10)]
        before=lightning.get_all()
        payload=dict(raw="\n".join(names+[names[0]]),name="RELÁMPAGO GOLD",tier="Gold",date="2026-12-25",start="22:20",close="19:00",interval="20",format="groups",group_size="8")
        with patch.object(captains,"search") as search:
            response=self.admin.post("/admin/relampagos/create",data=payload,follow_redirects=False)
        self.assertEqual(response.status_code,400)
        self.assertIn("faltan 6",response.text)
        self.assertEqual(lightning.get_all(),before)
        search.assert_not_called()

    def test_groups_flexible_sizes_and_full_tournament(self):
        from lightning_recovery import validate
        for count in (8,10,12,16,18,24,32,128):
            with self.subTest(count=count):
                names=[f"Flexible {count} Club {i:03}" for i in range(count)]
                before={t["id"]:t for t in lightning.get_all()}
                payload=dict(raw="\n".join(names),name=f"Relámpago {count}",tier="Gold",date="2026-12-25",start="22:20",close="19:00",interval="20",format="groups")
                with patch.object(captains,"search",side_effect=lambda name:[(str(int(name.split()[-1])+1),name)]), patch.object(captains,"club_skill_rating",side_effect=lambda cid:3000-int(cid)):
                    response=self.admin.post("/admin/relampagos/create",data=payload,follow_redirects=False)
                self.assertEqual(response.status_code,303,response.text)
                created=[t for t in lightning.get_all() if t["id"] not in before]
                self.assertEqual(len(created),1)
                t=created[0];tid=t["id"]
                self.assertEqual(t["teams"],names)
                a,b=lightning.grouped_sizes(count)
                self.assertEqual(list(map(len,t["groups"])),[a,b])
                self.assertEqual([len(d) for d in t["league"]],[count//2]*3)
                validate(t,{})
                for day in t["league"]:
                    self.assertCountEqual([team for m in day for team in (m["a"],m["b"])],names)
                if count in (10,12,16):
                    with patch.object(captains,"club_skill_rating",side_effect=lambda cid:3000-int(cid)):
                        self.assertEqual(self.confirm(tid).status_code,303)
                    for r,day in enumerate(t["league"]):
                        for i,m in enumerate(day):
                            res=self.admin.post("/admin/relampagos/result",data=dict(id=tid,cup=-1,round=r,match=i,a=2,b=1),follow_redirects=False)
                            self.assertEqual(res.status_code,303,res.text)
                    current=next(x for x in self.client.get("/api/relampagos").json()["tournaments"] if x["id"]==tid)
                    self.assertTrue(all(x["pj"]==3 for x in current["standings"]))
                    self.assertEqual(list(map(len,current["group_standings"])),[a,b])
                    self.assertEqual(list(map(len,current["cups"][0]["rounds"])),[2,1])
                    for r,count_matches in enumerate((2,1)):
                        for i in range(count_matches):
                            res=self.admin.post("/admin/relampagos/result",data=dict(id=tid,cup=0,round=r,match=i,a=2,b=0),follow_redirects=False)
                            self.assertEqual(res.status_code,303,res.text)
                    final=next(x for x in lightning.get_all() if x["id"]==tid)
                    self.assertIsNotNone(final["cups"][0]["rounds"][-1][0]["winner"])
                    validate(final,{})
                self.assertEqual({t["id"]:t for t in lightning.get_all() if t["id"] in before},before)

    def test_groups_reject_odd_invalid_sizes_and_allow_custom_batches(self):
        before=lightning.get_all()
        payload=dict(raw="\n".join(f"Club {i}" for i in range(24)),name="Relámpago prueba",tier="Gold",date="2026-12-25",start="22:20",close="19:00",interval="20",format="groups")
        with patch.object(captains,"search",side_effect=lambda name:[(str(int(name.split()[-1])+1),name)]) as search, patch.object(captains,"club_skill_rating",return_value=1500):
            for size in ("6","9","130","10"):
                result=self.admin.post("/admin/relampagos/create",data=dict(payload,group_size=size),follow_redirects=False)
                self.assertEqual(result.status_code,400,result.text)
            result=self.admin.post("/admin/relampagos/create",data=dict(payload,raw="\n".join(f"Odd {i}" for i in range(11))),follow_redirects=False)
            self.assertEqual(result.status_code,400)
            search.assert_not_called()
            self.assertEqual(lightning.get_all(),before)
            ok=self.admin.post("/admin/relampagos/create",data=dict(payload,group_size="12"),follow_redirects=False)
            self.assertEqual(ok.status_code,303,ok.text)
        created=[t for t in lightning.get_all() if t["id"] not in {x["id"] for x in before}]
        self.assertEqual([len(t["teams"]) for t in created],[12,12])
        self.assertTrue(all(list(map(len,t["groups"]))==[6,6] for t in created))
        self.assertEqual(len({n for t in created for n in t["teams"]}),24)

    def test_reset_admin_only_versioned_and_resync(self):
        url=self.url[:-1]+"1"
        before=self.read()
        access=self.admin.get("/api/relampagos/test/report-access").json()
        self.assertEqual(self.client.post(url+"/reiniciar",data={"csrf":self.csrf,"version":access["versions"]["-1/0/1"]}).status_code,401)
        self.assertEqual(self.admin.post(url+"/reiniciar",data={"csrf":"invalid","version":access["versions"]["-1/0/1"]}).status_code,403)
        self.assertEqual(self.admin.post(url+"/reiniciar",data={"csrf":access["csrf"],"version":"stale"}).status_code,409)
        self.assertEqual(self.read(),before)
        response=self.reset(url)
        self.assertEqual(response.json()["status"],"reset")
        after=self.read()
        self.assertIsNone(after["league"][0][1]["score"])
        self.assertTrue(after["league"][0][1]["reset_review"])
        after["league"][0][1]=before["league"][0][1]
        self.assertEqual(after,before)
        with patch.object(captains,"ea",return_value=[self.raw("3","4",score=(2,1))]):
            response=self.choose_ea(self.admin,url,access["csrf"],"ea-1",False)
        self.assertIn("sync=synced",response.headers["location"])
        self.assertEqual(self.read()["league"][0][1]["score"],[2,1])
        self.assertNotIn("reset_review",self.read()["league"][0][1])

    def edit_teams(self,cup,r,i,a=None,b=None,mode="manual",client=None,**extra):
        t=self.read()
        rounds=(t["cups"] or lightning.preview_cups(t))[cup]["rounds"] if "league" in t else t["rounds"]
        data={"id":"test","cup":cup,"round":r,"match":i,"mode":mode,
              "version":lightning.result_version(rounds[r][i]),"csrf":admin_panel.signature("edit-lightning-teams:test")}
        if a is not None:data["a"]=a
        if b is not None:data["b"]=b
        data.update(extra)
        return (client or self.admin).post("/admin/relampagos/teams",data=data,follow_redirects=False)

    def test_manual_semifinal_and_final_before_qualification_and_automatic_restore(self):
        t=self.read()
        self.assertIn("Editar equipos",self.admin.get("/admin/relampagos?torneo=test").text)
        self.assertEqual(self.edit_teams(0,0,0,"G","H",client=self.client).status_code,401)
        self.assertEqual(self.edit_teams(0,0,0,"G","G").status_code,400)
        self.assertEqual(self.edit_teams(0,0,0,"G","Z").status_code,400)
        self.assertEqual(self.edit_teams(0,0,0,"G","H",csrf="invalid").status_code,403)
        self.assertEqual(self.read(),t)
        self.assertEqual(self.edit_teams(0,0,0,"G","H").status_code,303)
        self.assertEqual(self.edit_teams(0,1,0,"A","B").status_code,303)
        current=self.read()
        self.assertTrue(current["qualification_pending"])
        published=self.admin.get("/api/relampagos").json()["tournaments"][0]
        self.assertEqual((published["cups"][0]["rounds"][0][0]["a"],published["cups"][0]["rounds"][0][0]["b"]),("G","H"))
        self.assertIsNone(published["cups"][0]["rounds"][0][1]["a"])
        self.assertIn("0/0/0",self.admin.get("/api/relampagos/test/report-access").json()["allowed"])
        m=current["cups"][0]["rounds"][0][0]
        result=dict(id="test",cup=0,round=0,match=0,a=2,b=0,version=lightning.result_version(m))
        self.assertEqual(self.admin.post("/admin/relampagos/result",data=result,follow_redirects=False).status_code,303)
        self.assertEqual(self.read()["cups"][0]["rounds"][1][0]["a"],"A")
        t=self.read()
        with closing(lightning.database()) as c,c:
            for day in t["league"]:
                for match in day:match.update(score=[1,0],source="Manual")
            lightning.reconcile_qualification(c,t)
            c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t),"test"))
        self.assertNotIn("qualification_pending",t)
        self.assertEqual(t["cups"][0]["rounds"][0][0]["score"],[2,0])
        self.assertEqual(t["cups"][0]["rounds"][1][0]["a"],"A")
        self.assertEqual(self.edit_teams(0,1,0,mode="auto").status_code,303)
        self.assertEqual(self.read()["cups"][0]["rounds"][1][0]["a"],"G")
        self.assertEqual(self.edit_teams(0,0,0,"B","C",version="stale").status_code,400)
        self.assertEqual(self.edit_teams(0,0,0,"B","C").status_code,303)
        m=self.read()["cups"][0]["rounds"][0][0]
        self.assertIsNone(m["score"])
        self.assertTrue(m["reset_review"])
        with closing(lightning.database()) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM lightning_result_audit WHERE tid='test' AND cup=0").fetchone()[0],1)

    def test_manual_teams_all_bracket_formats_and_backup(self):
        import lightning_recovery
        original=self.read()
        for fmt in ("groups","groups_double","1","2","3","knockout"):
            with self.subTest(format=fmt):
                t=copy.deepcopy(original)
                t.update(close="00:00",cup_sizes=None)
                if fmt in ("groups","groups_double"):
                    lightning.setup_group_format(t,fmt,self.when)
                elif fmt=="knockout":
                    t.pop("league");t.pop("groups")
                    t["rounds"]=lightning.make_bracket(t["teams"],self.when,20)
                else:
                    t.pop("groups");t["sizes"]=lightning.cup_sizes(len(t["teams"]),int(fmt))
                with closing(lightning.database()) as c,c:
                    c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t),"test"))
                cups=(t.get("cups") or lightning.preview_cups(t)) if "league" in t else [{"rounds":t["rounds"]}]
                for ci,cup in enumerate(cups):
                    for r,day in enumerate(cup["rounds"]):
                        if len(day)<=2:
                            for i in range(len(day)):
                                self.assertEqual(self.edit_teams(ci,r,i,"A","B").status_code,303)
                        else:
                            self.assertEqual(self.edit_teams(ci,r,0,"A","B").status_code,400)
                saved=self.read()
                lightning_recovery.validate(saved,{})
                for cup in (saved["cups"] if "league" in saved else [{"rounds":saved["rounds"]}]):
                    for day in cup["rounds"]:
                        if len(day)<=2:
                            self.assertTrue(all(m["manual_teams"] for m in day))

    def test_reset_suspends_published_cups_until_groups_complete(self):
        t=self.read()
        for day in t["league"]:
            for m in day:m.update(score=[1,0],source="Manual")
        lightning.qualify(t)
        with closing(lightning.database()) as c,c:
            c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t),"test"))
        response=self.reset()
        self.assertEqual(response.json()["status"],"reset")
        after=self.read()
        self.assertEqual(after["cups"],t["cups"])
        self.assertIsNone(after["league"][0][0]["score"])
        self.assertTrue(after["qualification_pending"])
        self.assertEqual(self.admin.get("/api/relampagos").json()["tournaments"][0]["cups"],[])
        fields=dict(self.fields,a=1,b=0,version=lightning.result_version(after["league"][0][0]))
        self.assertEqual(self.admin.post("/admin/relampagos/result",data=fields,follow_redirects=False).status_code,303)
        self.assertEqual(self.read()["cups"],t["cups"])
        self.assertNotIn("qualification_pending",self.read())

    def test_captain_success_only_requested_fixture_and_stats(self):
        with patch.object(captains,'ea',return_value=[self.raw(),self.raw('3','4',mid='other')]) as ea:
            response=self.choose_ea(self.client,self.url,self.csrf,'ea-1')
        self.assertIn('Partido sincronizado con EA',response.text)
        self.assertIn('Tiros',response.text)
        self.assertEqual({call.args[1]['clubIds'] for call in ea.call_args_list},{'1','2'})
        after=self.read();expected=copy.deepcopy(self.t);expected['league'][0][0].update(score=[3,1],source='EA',ea_match_id='ea-1',ea_stats={'Tiros':[8,4]})
        self.assertEqual(after,expected)

    def test_actual_player_fields_and_provider_error(self):
        raw=self.raw();raw["players"]={"1":{"10":{"playername":"Jugador A","goals":"2","rating":"9.1"}},"2":{"20":{"playername":"Jugador B","assists":"1"}}}
        with patch.object(captains,'ea',side_effect=RuntimeError('offline')):
            response=self.client.post(self.url+'/buscar',data={'csrf':self.csrf},follow_redirects=True)
        self.assertIn('EA no ha respondido correctamente',response.text)
        self.assertEqual(self.read(),self.t)
        with patch.object(captains,'ea',return_value=[raw]):
            response=self.choose_ea(self.client,self.url,self.csrf,'ea-1')
        self.assertIn('Jugador A',response.text);self.assertIn('9.1',response.text)
        self.assertEqual(self.read()['league'][0][0]['ea_players'][0][0],{'name':'Jugador A','Goles':2,'Nota':9.1})

    def test_no_match_manual_fallback_and_captain_confirmation(self):
        with patch.object(captains,'ea',return_value=[]):
            response=self.client.post(self.url+'/buscar',data={'csrf':self.csrf},follow_redirects=True)
        self.assertIn('El sincronizado no está disponible. No se ha encontrado ningún partido. Puedes hacerlo manual.',response.text)
        self.assertIn('Introducir resultado manual',response.text)
        self.assertEqual(self.read(),self.t)
        self.client.post(self.url+'/reportar',data={'csrf':self.csrf,'ga':2,'gb':1})
        self.assertEqual(self.read(),self.t)
        self.login('bob');self.client.post(self.url+'/reportar',data={'csrf':self.csrf,'ga':2,'gb':1})
        self.assertEqual(self.read()['league'][0][0]['score'],[2,1])

    def test_nonparticipant_cannot_sync_or_report(self):
        self.login('carol')
        with patch.object(captains,'ea') as ea:
            self.assertEqual(self.client.post(self.url+'/buscar',data={'csrf':self.csrf}).status_code,403)
            self.assertEqual(self.client.post(self.url+'/reportar',data={'csrf':self.csrf,'ga':3,'gb':0}).status_code,403)
            ea.assert_not_called()
        self.assertEqual(self.read(),self.t)

    def test_admin_visible_actions_and_failed_search(self):
        panel=self.admin.get('/admin/relampagos').text
        self.assertIn('Editar resultado',panel)
        self.assertIn('Buscar equipo EA · A',panel)
        self.assertIn('Buscar partidos EA',panel)
        with patch.object(captains,'ea',return_value=[]):
            response=self.admin.post(self.url+'/buscar',data={'csrf':admin_panel.signature('captain-form:admin'),'mode':'list'})
        self.assertIn('No se ha encontrado ningún partido',response.text)
        self.assertEqual(self.read(),self.t)

    def test_admin_verifies_same_manual_result_but_not_different(self):
        url=self.url[:-1]+"1";csrf=admin_panel.signature('captain-form:admin')
        with patch.object(captains,'ea',return_value=[self.raw('3','4',score=(1,3))]):
            data=self.choose_ea(self.admin,url,csrf)
        self.assertFalse(data['options'][0]['eligible'])
        self.assertEqual(self.read(),self.t)
        with patch.object(captains,'ea',return_value=[self.raw('3','4',score=(7,0))]):
            response=self.choose_ea(self.admin,url,csrf,'ea-1')
        self.assertIn('Partido sincronizado con EA',response.text)
        self.assertEqual(self.read()['league'][0][1]['score'],[7,0])
        self.assertEqual(self.read()['league'][0][1]['source'],'EA')

    def test_public_crest_lookup_only_uses_linked_ids_and_cache(self):
        rows={
            '1':{'clubId':1,'teamId':100,'customKit':{'selectedKitType':'1','crestAssetId':99090123}},
            '2':{'clubId':999,'teamId':20},
            '3':{'teamId':333,'customKit':{'selectedKitType':'0','crestAssetId':'https://invalid.test/logo.png'}},
        }
        def provider(path,params):
            self.assertEqual(path,'clubs/info')
            cid=params['clubIds']
            self.assertTrue(cid.isdigit(), 'EA rejects multi-ID queries')
            return {cid:rows[cid]} if cid in rows else {}
        with patch.dict(captains._CREST_CACHE,{},clear=True),patch.object(captains,'ea',side_effect=provider) as ea:
            response=self.client.get('/api/relampagos/test/escudos')
            self.assertEqual(response.status_code,200)
            result=response.json()['teams']
            self.assertEqual(result['A'],{'club_id':'1','urls':[captains.CREST_CDN+'99090123.png',captains.CREST_CDN+'100.png']})
            self.assertEqual(result['B']['urls'],[])
            self.assertEqual(result['C']['urls'],[captains.CREST_CDN+'333.png'])
            self.assertEqual(result['D']['urls'],[])
            self.assertEqual(self.client.get('/api/relampagos/test/escudos').json(),response.json())
            self.assertEqual(ea.call_count,8)
            self.assertEqual({call.args[1]['clubIds'] for call in ea.call_args_list},set(map(str,range(1,9))))
        self.assertEqual(self.read(),self.t)
        detail=self.client.get(self.url)
        self.assertIn('data-lt-team="A"',detail.text)
        self.assertIn('data-lt-team="B"',detail.text)

    def test_shared_managers_keep_club_links_and_cannot_confirm_both_sides(self):
        csrf=admin_panel.signature("captain-form:admin")
        with closing(captains.db()) as c,c:
            c.executemany("INSERT INTO captain_links VALUES(?,?,?,?)",[("alice2","1","A",0),("alice3","1","A",0),("alice4","1","A",0)])
        def approve(name,value="1"):
            return self.admin.post("/admin/capitanes/approval",data={"csrf":csrf,"username":name,"approved":value},follow_redirects=False)
        self.assertEqual(approve("alice2").status_code,303)
        self.assertEqual(approve("alice3").status_code,303)
        self.assertEqual(approve("alice4").status_code,409)
        endpoint="/api/relampagos/test/report-access"
        self.login("alice")
        allowed=set(self.client.get(endpoint).json()["allowed"])
        self.assertEqual(allowed,{"-1/0/0","-1/1/0","-1/2/0"})
        for name in ("alice2","alice3"):
            self.login(name)
            self.assertEqual(set(self.client.get(endpoint).json()["allowed"]),allowed)
        self.login("alice4")
        self.assertEqual(self.client.get(endpoint).json()["allowed"],[])
        self.login("alice")
        self.client.post(self.url+"/reportar",data={"csrf":self.csrf,"ga":2,"gb":1})
        self.login("alice2")
        self.client.post(self.url+"/reportar",data={"csrf":self.csrf,"ga":2,"gb":1})
        self.assertIsNone(self.read()["league"][0][0]["score"])
        self.assertEqual(approve("alice2","0").status_code,303)
        self.assertEqual(self.client.get(endpoint).json()["allowed"],[])
        self.login("alice3")
        self.assertEqual(set(self.client.get(endpoint).json()["allowed"]),allowed)
        self.login("bob")
        self.client.post(self.url+"/reportar",data={"csrf":self.csrf,"ga":2,"gb":1})
        self.assertEqual(self.read()["league"][0][0]["score"],[2,1])
        for name in ("alice","alice3"):
            self.assertEqual(approve(name,"0").status_code,303)
        with closing(captains.db()) as c:
            self.assertEqual(captains.manager_count(c,"1"),0)
            self.assertEqual(c.execute("SELECT club_id FROM tournament_links WHERE tournament=? AND team=?",("test","A")).fetchone()[0],"1")

    def test_inline_access_is_scoped_to_authorized_fixtures(self):
        endpoint='/api/relampagos/test/report-access'
        admin=self.admin.get(endpoint).json()
        self.assertTrue(admin['admin']);self.assertEqual(len(admin['allowed']),12)
        self.assertIn('-1/0/1',admin['allowed'])
        self.assertEqual(admin['csrf'],admin_panel.signature('captain-form:admin'))
        cap=self.client.get(endpoint).json()
        self.assertFalse(cap['admin']);self.assertTrue(cap['authenticated'])
        self.assertEqual(set(cap['allowed']),{'-1/0/0','-1/1/0','-1/2/0'})
        self.assertEqual(cap['csrf'],self.csrf)
        self.client.cookies.clear()
        anonymous=self.client.get(endpoint).json()
        self.assertFalse(anonymous['authenticated']);self.assertEqual(anonymous['allowed'],[])
        self.assertIsNone(anonymous['csrf'])
        self.assertEqual(self.admin.post(self.url+'/buscar',data={'csrf':'invalid'},headers={'Accept':'application/json'}).status_code,403)
        self.assertEqual(self.client.post(self.url+'/buscar',data={'csrf':self.csrf},headers={'Accept':'application/json'}).status_code,403)

    def test_inline_admin_delayed_manual_result_is_not_imported_outside_slot(self):
        url=self.url[:-1]+"1";csrf=admin_panel.signature('captain-form:admin')
        correct=self.raw('3','4',score=(7,0),mid='late-official')
        correct['timestamp']+=35*60
        with patch.object(captains,'ea',return_value=[correct]):
            data=self.choose_ea(self.admin,url,csrf)
        self.assertTrue(all(not o['eligible'] for o in data.get('options',[])))
        self.assertEqual(self.read(),self.t)

    def test_inline_admin_choices_require_selection(self):
        url=self.url[:-1]+"1";csrf=admin_panel.signature('captain-form:admin')
        one=self.raw('3','4',score=(7,0),mid='one')
        two=dict(one,matchId='two',timestamp=one['timestamp']+60)
        with patch.object(captains,'ea',return_value=[one,two]):
            data=self.choose_ea(self.admin,url,csrf)
            self.assertEqual(data['status'],'choices')
            self.assertEqual(len(data['options']),2)
            self.assertEqual(self.read(),self.t)
            chosen=self.choose_ea(self.admin,url,csrf,'two',False)
        self.assertIn('sync=synced',chosen.headers['location'])
        self.assertEqual(self.read()['league'][0][1]['ea_match_id'],'two')

    def test_captain_pending_search_does_not_widen_time_window(self):
        raw=self.raw();raw['timestamp']+=35*60
        with patch.object(captains,'ea',return_value=[raw]):
            data=self.choose_ea(self.client,self.url,self.csrf)
        self.assertTrue(all(not o['eligible'] for o in data.get('options',[])))
        self.assertEqual(self.read(),self.t)

    def test_repeat_group_match_and_semifinal_never_auto_reuse(self):
        t=self.read()
        for day in t["league"]:
            for m in day:m.update(score=[1,0],source="Manual")
        lightning.qualify(t)
        # A custom fixture repeats A v B, earlier game recorded manually.
        earlier=t["league"][0][0]
        later=t["cups"][0]["rounds"][0][0]
        later.update(a="A",b="B",time=(self.when+timedelta(minutes=20)).isoformat(timespec="minutes"))
        old=self.raw(mid="old");new=self.raw(mid="new")
        old["timestamp"]=int((self.when.replace(tzinfo=captains.TZ)+timedelta(minutes=13)).timestamp())
        new["startTime"]=(self.when.replace(tzinfo=captains.TZ)+timedelta(minutes=20)).isoformat()
        new["timestamp"]=int((self.when.replace(tzinfo=captains.TZ)+timedelta(minutes=22)).timestamp())
        with closing(lightning.database()) as c,c:
            c.execute("UPDATE lightning_tournaments SET payload=? WHERE id=?",(json.dumps(t),"test"))
        url="/relampagos/partido/test/0/0/0";csrf=admin_panel.signature("captain-form:admin")
        with patch.object(captains,"ea",return_value=[old,new]):
            data=self.choose_ea(self.admin,url,csrf)
            options={x["id"]:x for x in data["options"]}
            self.assertFalse(options["old"]["eligible"])
            self.assertTrue(options["new"]["eligible"])
            self.assertEqual(self.read(),t)
            selected=self.choose_ea(self.admin,url,csrf,"new",False)
            self.assertIn("sync=synced",selected.headers["location"])
            self.assertEqual(self.read()["cups"][0]["rounds"][0][0]["ea_match_id"],"new")
            self.assertEqual(self.reset(url).json()["status"],"reset")
            data=self.choose_ea(self.admin,url,csrf)
            self.assertFalse(next(x for x in data["options"] if x["id"]=="new")["eligible"])
            self.assertIsNone(self.read()["cups"][0]["rounds"][0][0]["score"])

    def test_save_first_draft_and_dropdown_survive_EA_failure(self):
        names=[f"Club {i}" for i in range(10,18)]
        data=dict(raw="\n".join(names),name="Borrador",tier="Gold",date="2026-12-25",start="22:20",close="19:00",interval="20",format="groups",save_first="1")
        with patch.object(captains,"search",side_effect=RuntimeError("offline")) as search:
            result=self.admin.post("/admin/relampagos/create",data=data,follow_redirects=False)
            search.assert_not_called()
        self.assertEqual(result.status_code,303)
        draft=next(t for t in lightning.get_all() if t.get("draft"));tid=draft["id"]
        self.assertEqual(draft["teams"],names)
        self.assertIn("Buscar nombre o ID EA",self.admin.get(result.headers["location"]).text)
        with patch.object(captains,"search",side_effect=RuntimeError("offline")):
            response=self.admin.post("/admin/relampagos/lookup-draft",data={"id":tid,"csrf":admin_panel.signature("lookup-draft:"+tid)})
        self.assertIn("8 equipos pendientes",response.text)
        with patch.object(captains,"search_expanded",return_value=[("10",names[0])]),patch.object(captains,"club_skill_rating",return_value=2000):
            result=self.admin.get("/admin/relampagos/verify",params={"id":tid,"team":names[0]})
            self.assertIn('<select name="cid"',result.text)
            self.assertEqual(self.admin.post("/admin/relampagos/verify",data={"id":tid,"team":names[0],"cid":"10","q":names[0]},follow_redirects=False).status_code,303)
        draft=next(t for t in lightning.get_all() if t["id"]==tid)
        self.assertEqual(draft["elo"],{names[0]:2000})
        self.assertEqual(set(draft["teams"]),set(names))
        self.assertNotIn(tid,[t["id"] for t in self.client.get("/api/relampagos").json()["tournaments"]])

    def test_settings_rename_and_schedule_only_edit_database(self):
        # A played match is retained exactly except its explicitly corrected display name.
        fields={'id':'test','team':'C','name':'Club C'}
        self.assertEqual(self.client.post('/admin/relampagos/rename-team',data=fields).status_code,401)
        self.assertEqual(self.admin.post('/admin/relampagos/rename-team',data=fields,follow_redirects=False).status_code,303)
        after=self.read();self.assertEqual(after['league'][0][1]['score'],[7,0]);self.assertEqual(after['league'][0][1]['a'],'Club C')
        self.assertIn('Club C',after['groups'][0]);self.assertIn('Club C',after['seed'])
        with closing(captains.db()) as c:
            self.assertEqual(c.execute("SELECT club_id FROM tournament_links WHERE tournament='test' AND team='Club C'").fetchone()[0],'3')
        changed=(self.when+timedelta(minutes=2)).isoformat(timespec='minutes')
        form=dict(self.fields,time=changed,version=lightning.result_version(after['league'][0][0]))
        self.assertEqual(self.admin.post('/admin/relampagos/schedule',data=form,follow_redirects=False).status_code,303)
        self.assertEqual(self.read()['league'][0][0]['time'],changed)
        self.assertEqual(self.read()['league'][0][1],after['league'][0][1])
        cfg=dict(id='test',name='Nuevo nombre',date=self.t['date'],start=self.t['start'],close='00:00',margin=7)
        self.assertEqual(self.admin.post('/admin/relampagos/settings',data=cfg,follow_redirects=False).status_code,303)
        after=self.read();self.assertEqual(after['name'],'Nuevo nombre')
        cfg['date']=(self.when+timedelta(days=1)).date().isoformat()
        self.assertEqual(self.admin.post('/admin/relampagos/settings',data=cfg,follow_redirects=False).status_code,400)
        self.assertEqual(self.read(),after)

    def test_verify_team_button_and_return_to_match(self):
        focus=lightning.fixture_id('test',-1,0,0)
        with patch.object(captains,'search',return_value=[('999','Club real')]):
            response=self.admin.get('/admin/relampagos/verify',params={'id':'test','team':'A','focus':focus})
            self.assertIn('Club real',response.text)
            response=self.admin.post('/admin/relampagos/verify',data={'id':'test','team':'A','focus':focus,'q':'A','cid':'999'},follow_redirects=False)
        self.assertIn('#'+focus,response.headers['location'])
        self.assertEqual(self.read(),self.t)

if __name__=='__main__':unittest.main()



