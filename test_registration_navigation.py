"""Regression checks for navigation and independent display schedule."""
import os
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import admin_panel
import captains


class RegistrationNavigationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ, {"DATABASE_URL":"","POSTGRES_URI":"","NF_INTOCABLES_DB_POSTGRES_URI":"","REQUIRE_POSTGRES":"0"})
        env.start()
        self.addCleanup(env.stop)
        self.db_path=str(Path(tmp.name)/"test.sqlite")
        db=patch.object(admin_panel,"DB",self.db_path)
        db.start()
        self.addCleanup(db.stop)
        app=FastAPI()
        app.include_router(admin_panel.router)
        app.include_router(captains.router)
        self.client=TestClient(app,base_url="https://club.example")
        self.addCleanup(self.client.close)

    def test_registration_creates_session_and_lands_on_home_without_club(self):
        user={"username":"nuevo-jugador","password":"testing-password","next":"/?page=draft"}
        r=self.client.post("/register",data=user,follow_redirects=False)
        self.assertEqual((r.status_code,r.headers["location"]),(303,"/"))
        self.assertEqual(self.client.get("/api/auth/me").json(),
                         {"logged_in":True,"username":"nuevo-jugador","is_admin":False})
        r=self.client.get("/login",follow_redirects=False)
        self.assertEqual(r.headers["location"],"/")
        profile=self.client.get("/perfil")
        self.assertEqual(profile.status_code,200)
        self.assertIn("Vincular club de EA SPORTS (opcional)",profile.text)
        self.assertIn('href="/?page=draft"',profile.text)
        with sqlite3.connect(self.db_path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM captain_links").fetchone()[0],0)
        self.client.get("/logout",follow_redirects=False)
        r=self.client.post("/login",data=user,follow_redirects=False)
        self.assertEqual(r.headers["location"],"/?page=draft")
        self.client.get("/logout",follow_redirects=False)
        user["next"]="https://evil.example"
        r=self.client.post("/login",data=user,follow_redirects=False)
        self.assertEqual(r.headers["location"],"/")

    def test_links_and_redirect_allowlist(self):
        r=self.client.get("/login",params={"next":"/?page=draft"})
        for path in ("/","/?page=draft","/?page=relampagos","/perfil","/?page=intos","/?page=tienda"):
            self.assertIn(f'href="{path}"',r.text)
        self.assertIn('name="next" value="/?page=draft"',r.text)
        for unsafe in ("//evil.example","/\\evil.example","/admin","/?page=draft&x=1","/login"):
            self.assertEqual(admin_panel.login_destination(unsafe),"/")
        self.assertEqual(admin_panel.login_destination("/perfil"),"/perfil")
        self.assertEqual(admin_panel.login_destination("/relampagos/partido/abc-123/-1/0/1"),"/relampagos/partido/abc-123/-1/0/1")

    def test_countdown_only_updates_its_own_table(self):
        url="/api/draft-countdown"
        data={"edition":4,"localTime":"2099-01-01T22:00"}
        origin={"Origin":"https://club.example"}
        self.assertIsNone(self.client.get(url,params={"edition":4}).json()["startsAt"])
        self.assertEqual(self.client.post(url,json=data,headers=origin).status_code,401)
        stamp=str(int(time.time())+600)
        self.client.cookies.set("intocables_admin",stamp+"."+admin_panel.signature(stamp))
        self.assertEqual(self.client.post(url,json=data,headers={"Origin":"https://evil.example"}).status_code,403)
        with sqlite3.connect(self.db_path) as c:
            c.execute("CREATE TABLE draft_state (data TEXT)")
            c.execute("INSERT INTO draft_state VALUES ('inscritos,picks,capitanes')")
        r=self.client.post(url,json=data,headers=origin)
        self.assertEqual(r.status_code,200)
        expected=int(datetime(2099,1,1,21,tzinfo=timezone.utc).timestamp()*1000)
        self.assertEqual(r.json()["startsAt"],expected)
        self.assertEqual(self.client.get(url,params={"edition":4}).json(),r.json())
        self.assertIsNone(self.client.get(url,params={"edition":5}).json()["startsAt"])
        self.assertEqual(self.client.post(url,json={"edition":4,"localTime":""},headers=origin).status_code,200)
        self.assertIsNone(self.client.get(url,params={"edition":4}).json()["startsAt"])
        self.assertEqual(self.client.post(url,json={"edition":4,"localTime":"2026-03-29T02:30"},headers=origin).status_code,400)
        with sqlite3.connect(self.db_path) as c:
            self.assertEqual(c.execute("SELECT data FROM draft_state").fetchone()[0],"inscritos,picks,capitanes")


if __name__=="__main__":
    unittest.main()
