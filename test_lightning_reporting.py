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

    def test_captain_success_only_requested_fixture_and_stats(self):
        with patch.object(captains,'ea',return_value=[self.raw(),self.raw('3','4',mid='other')]) as ea:
            response=self.client.post(self.url+'/buscar',data={'csrf':self.csrf},follow_redirects=True)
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
            response=self.client.post(self.url+'/buscar',data={'csrf':self.csrf},follow_redirects=True)
        self.assertIn('Jugador A',response.text);self.assertIn('9.1',response.text)
        self.assertEqual(self.read()['league'][0][0]['ea_players'][0][0],{'name':'Jugador A','Goles':2,'Nota':9.1})

    def test_no_match_manual_fallback_and_captain_confirmation(self):
        with patch.object(captains,'ea',return_value=[]):
            response=self.client.post(self.url+'/buscar',data={'csrf':self.csrf},follow_redirects=True)
        self.assertIn('El sincronizado no está disponible. No se ha encontrado ningún partido. Puedes hacerlo manual.',response.text)
        self.assertIn('<details class="lt-manual" open>',response.text)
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
        with patch.object(captains,'ea',return_value=[]):
            response=self.admin.post('/admin/relampagos/search-match',data=self.fields,follow_redirects=True)
        self.assertIn('Editar resultado',response.text)
        self.assertIn('Buscar equipo EA · A',response.text)
        self.assertIn('No se ha encontrado ningún partido',response.text)
        self.assertIn('<details class="admin-fold" open>',response.text)
        self.assertEqual(self.read(),self.t)

    def test_admin_verifies_same_manual_result_but_not_different(self):
        fields=dict(self.fields,match=1)
        with patch.object(captains,'ea',return_value=[self.raw('3','4',score=(1,3))]):
            response=self.admin.post('/admin/relampagos/search-match',data=fields,follow_redirects=True)
        self.assertIn('EA devuelve un marcador distinto',response.text)
        self.assertEqual(self.read(),self.t)
        with patch.object(captains,'ea',return_value=[self.raw('3','4',score=(7,0))]):
            response=self.admin.post('/admin/relampagos/search-match',data=fields,follow_redirects=True)
        self.assertIn('Partido sincronizado con EA',response.text)
        self.assertEqual(self.read()['league'][0][1]['score'],[7,0])
        self.assertEqual(self.read()['league'][0][1]['source'],'EA')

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
