import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import admin_panel
from admin_panel import signature, user_session
from draft_bridge import router, engine, twitch_credentials

class TwitchCredentialTests(unittest.TestCase):
    def test_existing_pair_and_dedicated_pair(self):
        existing = {"TWITCH_CLIENT_ID": "club-id", "TWITCH_CLIENT_SECRET": "club-secret"}
        with patch.dict(os.environ, existing, clear=True):
            self.assertEqual(twitch_credentials(), ("club-id", "club-secret"))
        with patch.dict(os.environ, {**existing, "DRAFT_TWITCH_CLIENT_ID": "draft-id", "DRAFT_TWITCH_CLIENT_SECRET": "draft-secret"}, clear=True):
            self.assertEqual(twitch_credentials(), ("draft-id", "draft-secret"))
        with patch.dict(os.environ, {**existing, "DRAFT_TWITCH_CLIENT_ID": "draft-id"}, clear=True):
            self.assertEqual(twitch_credentials(), ("", ""))


class NativeDraftTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "draft.sqlite"
        self.env = patch.dict(os.environ, {"DRAFT_LOCAL_DB_PATH": str(self.db), "REQUIRE_POSTGRES": "0", "DATABASE_URL": "", "POSTGRES_URI": "", "NF_INTOCABLES_DB_POSTGRES_URI": ""})
        self.env.start()
        self.club = patch.object(admin_panel, "DB", str(Path(self.tmp.name) / "club.sqlite"))
        self.club.start()
        with admin_panel.conn() as c:
            c.execute("INSERT INTO users VALUES (?,?,?)", ("dani_rojas", "salt", "hash"))
            c.execute("INSERT INTO users VALUES (?,?,?)", ("alex_molina", "salt", "hash"))
        engine.close()
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app, base_url="https://club.test")
        self.member = TestClient(app, base_url="https://club.test")
        self.member.cookies.set("intocables_user", user_session("dani_rojas"), domain="club.test", path="/")
        self.admin = TestClient(app, base_url="https://club.test")
        stamp = str(int(time.time()+600))
        self.admin.cookies.set("intocables_admin", stamp+"."+signature(stamp), domain="club.test", path="/")

    def tearDown(self):
        engine.close()
        self.club.stop()
        self.env.stop()
        self.tmp.cleanup()

    def post(self, client, path, data):
        return client.post(path, json=data, headers={"Origin":"https://club.test"})

    def test_club_identity_wallet_and_persistence(self):
        state = self.client.get("/draft/api/state")
        self.assertEqual(state.status_code, 200, state.text)
        self.assertEqual(state.json()["players"], [])
        self.assertEqual(state.json()["status"], "closed")
        self.assertEqual(self.client.get("/draft/api/session").json()["role"], "guest")
        self.assertEqual(self.admin.get("/draft/api/session").json()["role"], "admin")
        self.assertEqual(self.member.get("/draft/api/session").json()["name"], "dani_rojas")
        self.assertEqual(self.post(self.client,"/draft/api/account/register",{"name":"old"}).status_code,404)
        self.assertIn(self.post(self.member, "/draft/api/action", {"type":"open"}).status_code, (400,403))
        opened = self.post(self.admin, "/draft/api/action", {"type":"open"})
        self.assertEqual(opened.status_code, 200, opened.text)
        joined = self.post(self.member,"/draft/api/action",{"type":"join","positions":["MC","DFC"]})
        self.assertEqual(joined.status_code, 200, joined.text)
        self.assertEqual(self.client.get("/draft/api/state").json()["players"][0]["name"], "dani_rojas")
        self.assertEqual(self.client.get("/draft/api/intos").status_code,404)
        self.assertEqual(self.member.get("/api/club-economy/intos").status_code,403)
        profile=self.post(self.member,"/api/club-economy/profile",{"chatName":"dani_rojas","ageConfirmed":True})
        self.assertEqual(profile.status_code,200,profile.text)
        wallet=self.member.get("/api/club-economy/intos")
        self.assertEqual(wallet.status_code,200,wallet.text)
        self.assertEqual(wallet.json()["balance"],500)
        account_list=self.admin.get("/api/club-economy/admin/intos")
        self.assertEqual(account_list.status_code,200,account_list.text)
        self.assertEqual({a["name"] for a in account_list.json()["accounts"]},{"mgmendez2121","dani_rojas","alex_molina"})
        self.assertEqual(self.member.get("/api/club-economy/admin/intos").status_code,403)
        self.assertEqual(self.client.get("/admin/draft").status_code,401)
        self.assertEqual(self.member.get("/admin/intos").status_code,401)
        self.assertIn("club-admin-draft",self.admin.get("/admin/draft").text)
        self.assertIn("club-admin-intos",self.admin.get("/admin/intos").text)
        self.assertEqual(self.post(self.admin,"/api/club-economy/admin/intos",{"accountId":"nf:dani_rojas","mode":"add","amount":30,"reason":"Prueba","id":"adjustment-test-0001"}).status_code,200)
        self.assertTrue(self.db.is_file())
        engine.close()
        self.assertEqual(self.member.get("/draft/api/session").json()["name"],"dani_rojas")
        self.assertEqual(self.member.get("/api/club-economy/intos").json()["balance"],530)
        self.member.cookies.clear()
        self.assertEqual(self.member.get("/draft/api/session").json()["role"],"guest")
        self.assertEqual(self.member.get("/api/club-economy/intos").status_code,401)

    def test_demo_and_closed_list_security(self):
        demo=self.client.get("/draft/demo/api/state")
        self.assertEqual(demo.status_code,200,demo.text)
        self.assertEqual(len(demo.json()["players"]),30)
        self.assertEqual(self.client.get("/draft/api/state").json()["players"],[])
        self.assertEqual(self.client.get("/draft/demo/api/intos").status_code,404)
        self.assertEqual(self.client.get("/draft/api/unlisted").status_code,404)
        self.assertEqual(self.admin.post("/draft/api/action",json={"type":"open"},headers={"Origin":"https://evil.test"}).status_code,403)
        self.assertEqual(self.client.get("/draft/api/session",headers={"Cookie":"li_nf_session="+"a"*64,"Authorization":"Bearer bogus","X-Northflank-User":"dani_rojas"}).json()["role"],"guest")
        self.assertEqual(self.post(self.client,"/draft/demo/api/action",{"type":"resetDemo"}).status_code,403)
        self.assertIn(self.post(self.member,"/draft/api/action",{"type":"manualAdd","name":"Late","positions":["POR"]}).status_code,(400,403))
        self.assertEqual(self.post(self.member,"/draft/api/action",{"type":"join","positions":["POR"]}).status_code,400)
        added=self.post(self.admin,"/draft/api/action",{"type":"manualAdd","name":"Hugo Martín","positions":["POR","DFC"]})
        self.assertEqual(added.status_code,200,added.text)
        self.assertEqual(added.json()["state"]["status"],"closed")
        self.assertEqual(added.json()["state"]["players"][0]["positions"],["POR","DFC"])
        self.assertEqual(self.post(self.admin,"/draft/api/action",{"type":"manualAdd","name":"hugo martín","positions":["MC"]}).status_code,400)
        self.assertEqual(len(self.client.get("/draft/demo/api/state").json()["players"]),30)

if __name__ == "__main__":
    unittest.main()

