"""Private dashboard and captain-crest regression tests (no production access)."""
import os
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import admin_panel
import captains
import lightning
import editorial_news


class AdminUITests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ, {"DATABASE_URL":"","POSTGRES_URI":"","NF_INTOCABLES_DB_POSTGRES_URI":"","REQUIRE_POSTGRES":"0"})
        env.start()
        self.addCleanup(env.stop)
        db=patch.object(admin_panel,"DB",str(Path(tmp.name)/"test.sqlite"))
        db.start()
        self.addCleanup(db.stop)
        with closing(captains.db()) as c,c:
            c.executemany("INSERT INTO users VALUES(?,?,?)",[("pete","salt","hash"),("alex","salt","hash"),("no-club","salt","hash")])
            c.executemany("INSERT INTO captain_links VALUES(?,?,?,?)",[("pete","123","Solicitado <FC>",0),("alex","456","Aprobado FC",1)])
            c.execute("INSERT INTO matches VALUES(?,?,?,?,?,?,?,?)",("match1","2026-12-01T21:00:00","Rival",2,1,"friendly","{}","manual"))
        app=FastAPI()
        for router in (admin_panel.router,lightning.router,captains.router,editorial_news.router):
            app.include_router(router)
        self.public=TestClient(app)
        self.admin=TestClient(app)
        self.member=TestClient(app)
        for client in (self.public,self.admin,self.member):self.addCleanup(client.close)
        stamp=str(int(time.time())+600)
        self.admin.cookies.set("intocables_admin",stamp+"."+admin_panel.signature(stamp))
        self.member.cookies.set("intocables_user",admin_panel.user_session("pete"))

    def test_dashboard_and_sections_keep_auth(self):
        guest=self.public.get("/admin")
        self.assertIn("Acceso de administrador",guest.text)
        self.assertNotIn("admin-sidebar",guest.text.split("</style>")[1])
        dashboard=self.admin.get("/admin")
        self.assertEqual(dashboard.status_code,200)
        for text in ("admin-sidebar","PARTIDOS IMPORTADOS","Rival","/admin/assign","/admin/refresh","/admin/capitanes#solicitudes"):
            self.assertIn(text,dashboard.text)
        self.assertEqual(dashboard.headers["cache-control"],"no-store")
        for path in ("/admin/roster","/admin/capitanes","/admin/news","/admin/relampagos"):
            with self.subTest(path=path):
                self.assertEqual(self.public.get(path).status_code,401)
                result=self.admin.get(path)
                self.assertEqual(result.status_code,200)
                self.assertIn("admin-sidebar",result.text.split("</style>")[1])

    def test_pending_request_and_member_preview(self):
        # The admin page remains fast even if the EA metadata endpoint is offline.
        with patch.object(captains,"ea",side_effect=AssertionError("GET must not wait for EA")):
            page=self.admin.get("/admin/capitanes")
        self.assertEqual(page.status_code,200)
        self.assertIn('data-captain-crest="123"',page.text)
        self.assertIn("Solicitado &lt;FC&gt;",page.text)
        self.assertIn('EA ID 123',page.text)
        self.assertIn('Aprobar club',page.text)
        self.assertLess(page.text.index("Solicitado &lt;FC&gt;"),page.text.index("Aprobado FC"))
        with patch.object(captains,"search_expanded",return_value=[("789","Otro FC")]):
            profile=self.member.get("/perfil?q=Otro")
        self.assertIn('data-captain-crest="123"',profile.text)
        self.assertIn('data-captain-crest="789"',profile.text)
        self.assertIn("Solicitar vinculación",profile.text)

    def test_crest_endpoint_auth_and_official_metadata(self):
        self.assertEqual(self.public.get("/api/captains/club-crests?ids=123").status_code,401)
        self.assertEqual(self.admin.get("/api/captains/club-crests?ids=invalid").status_code,400)
        def provider(path,params):
            self.assertEqual(path,"clubs/info")
            cid=params["clubIds"]
            if cid=="123":
                return {cid:{"clubId":123,"TEAM":7,"teamId":8,"customKit":{"selectedKitType":"1","crestAssetId":999}}}
            return {cid:{"clubId":555,"teamId":42}}
        with patch.dict(captains._CREST_CACHE,{},clear=True),patch.object(captains,"ea",side_effect=provider):
            result=self.admin.get("/api/captains/club-crests?ids=123,456")
            self.assertEqual(result.status_code,200)
            self.assertEqual(result.json()["crests"],{"123":captains.CREST_CDN+"999.png","456":None})
            self.assertEqual(self.member.get("/api/captains/club-crests?ids=123").json()["crests"]["123"],captains.CREST_CDN+"999.png")
        with closing(captains.db()) as c:
            self.assertEqual(c.execute("SELECT approved FROM captain_links WHERE username='pete'").fetchone()[0],0)


if __name__=="__main__":
    unittest.main()
