"""Exercise the local engine and API using a private disposable database."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from admin_panel import signature
from draft_bridge import router, engine, SESSION_COOKIE

class NativeDraftTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "draft.sqlite"
        self.env = patch.dict(os.environ, {"DRAFT_LOCAL_DB_PATH": str(self.db), "REQUIRE_POSTGRES": "0", "DATABASE_URL": "", "POSTGRES_URI": "", "NF_INTOCABLES_DB_POSTGRES_URI": ""})
        self.env.start()
        engine.close()
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app, base_url="https://club.test")
        self.admin = TestClient(app, base_url="https://club.test")
        stamp = str(int(time.time()+600))
        self.admin.cookies.set("intocables_admin", stamp+"."+signature(stamp), domain="club.test", path="/")

    def tearDown(self):
        engine.close()
        self.env.stop()
        self.tmp.cleanup()

    def post(self, client, path, data):
        return client.post("/draft/api/"+path, json=data, headers={"Origin":"https://club.test"})

    def test_persistent_real_draft(self):
        state = self.client.get("/draft/api/state")
        self.assertEqual(state.status_code, 200, state.text)
        self.assertEqual(state.json()["players"], [])
        self.assertEqual(state.json()["status"], "closed")
        self.assertEqual(self.client.get("/draft/api/session").json()["role"], "guest")
        self.assertEqual(self.admin.get("/draft/api/session").json()["role"], "admin")
        self.assertIn(self.post(self.client, "action", {"type":"open"}).status_code, (400,403))
        opened = self.post(self.admin, "action", {"type":"open"})
        self.assertEqual(opened.status_code, 200, opened.text)
        registration = self.post(self.client, "account/register", {"name":"FixturePlayer","password":"test-password","chatName":"test_chat","ageConfirmed":True})
        self.assertEqual(registration.status_code, 200, registration.text)
        self.assertIn(SESSION_COOKIE, registration.headers["set-cookie"])
        self.assertIn("HttpOnly", registration.headers["set-cookie"])
        self.assertEqual(self.client.get("/draft/api/session").json()["role"], "player")
        joined = self.post(self.client,"action",{"type":"join","positions":["MC","DFC"]})
        self.assertEqual(joined.status_code, 200, joined.text)
        self.assertEqual(self.client.get("/draft/api/state").json()["players"][0]["name"], "FixturePlayer")
        wallet = self.client.get("/draft/api/intos")
        self.assertEqual(wallet.status_code, 200, wallet.text)
        self.assertIsInstance(wallet.json()["balance"], int)
        account_list = self.admin.get("/draft/api/admin/intos")
        self.assertEqual(account_list.status_code, 200, account_list.text)
        self.assertEqual(self.client.get("/draft/api/admin/intos").status_code, 403)
        self.assertTrue(self.db.is_file())
        # Stop and restart the entire local engine; account, cookie, player and wallet survive.
        engine.close()
        self.assertEqual(self.client.get("/draft/api/session").json()["role"], "player")
        self.assertEqual(self.client.get("/draft/api/state").json()["players"][0]["name"], "FixturePlayer")
        self.assertEqual(self.client.get("/draft/api/intos").json()["balance"], wallet.json()["balance"])
        self.assertEqual(self.post(self.client,"account/logout",{}).status_code,200)
        self.assertEqual(self.client.get("/draft/api/session").json()["role"], "guest")

    def test_demo_separation_and_security(self):
        demo=self.client.get("/draft/demo/api/state")
        self.assertEqual(demo.status_code, 200, demo.text)
        self.assertEqual(len(demo.json()["players"]),30)
        self.assertEqual(self.client.get("/draft/api/state").json()["players"],[])
        self.assertEqual(self.client.get("/draft/demo/api/intos").status_code,404)
        self.assertEqual(self.client.get("/draft/api/unlisted").status_code,404)
        self.assertEqual(self.admin.post("/draft/api/action",json={"type":"open"},headers={"Origin":"https://evil.test"}).status_code,403)
        self.assertEqual(self.client.get("/draft/api/session",headers={"Cookie":"li_session="+"a"*64,"Authorization":"Bearer bogus"}).json()["role"],"guest")
        self.assertEqual(self.client.post("/draft/api/twitch/eventsub",json={}).status_code,503)

if __name__ == "__main__":
    unittest.main()
