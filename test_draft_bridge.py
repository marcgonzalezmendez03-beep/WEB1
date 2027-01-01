"""Regression tests for the existing Draft database bridge, without real writes."""
import unittest
from unittest.mock import patch
import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from draft_bridge import router, DEFAULT_ORIGIN

class DraftBridgeTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app, base_url="https://club.test")
        self.sent = []
        self.original_async_client = httpx.AsyncClient

    def upstream(self, req):
        self.sent.append(req)
        return httpx.Response(200, json={"role":"player"}, headers=[
            ("content-type","application/json"),
            ("set-cookie","li_session=abc.123; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=86400"),
            ("set-cookie","intocables_admin=bad; Path=/; Max-Age=86400"),
        ])

    def client_factory(self, **kw):
        return self.original_async_client(transport=httpx.MockTransport(self.upstream), **kw)

    def test_isolated_credentials_and_query(self):
        with patch("draft_bridge.httpx.AsyncClient", side_effect=self.client_factory):
            r=self.client.get("/draft/api/admin/accounts?q=example", headers={
                "Cookie":"intocables_user=private; li_session=allowed; intocables_admin=private"})
        self.assertEqual(r.status_code,200)
        self.assertEqual(str(self.sent[0].url),DEFAULT_ORIGIN+"/api/admin/accounts?q=example")
        self.assertEqual(self.sent[0].headers.get("cookie"),"li_session=allowed")
        self.assertIn("Path=/draft",r.headers["set-cookie"])
        self.assertNotIn("intocables_admin",r.headers["set-cookie"])
        self.assertIn("HttpOnly",r.headers["set-cookie"])

    def test_post_rejects_cross_origin_and_preserves_original_route(self):
        with patch("draft_bridge.httpx.AsyncClient", side_effect=self.client_factory):
            r=self.client.post("/draft/api/action",json={"type":"join"},headers={"Origin":"https://evil.test"})
            self.assertEqual(r.status_code,403)
            self.assertFalse(self.sent)
            r=self.client.post("/draft/api/action",json={"type":"join"},headers={"Origin":"https://club.test"})
        self.assertEqual(r.status_code,200)
        self.assertEqual(self.sent[0].headers["origin"],DEFAULT_ORIGIN)
        self.assertEqual(self.sent[0].content,b'{"type":"join"}')

    def test_deny_arbitrary_routes_and_separate_demo(self):
        with patch("draft_bridge.httpx.AsyncClient", side_effect=self.client_factory):
            self.assertEqual(self.client.get("/draft/api/unlisted").status_code,404)
            self.assertEqual(self.client.get("/draft/demo/api/intos").status_code,404)
            self.assertFalse(self.sent)
            self.assertEqual(self.client.get("/draft/demo/api/state").status_code,200)
            self.assertEqual(str(self.sent[0].url),DEFAULT_ORIGIN+"/demo/api/state")

if __name__=="__main__":
    unittest.main()
