import os
import unittest
from unittest.mock import AsyncMock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import monid_free as m

PRICE = {"provider":"tinyfish", "endpoint":"/free/search", "tags":["free"],
         "price":{"type":"PER_CALL", "amount":{"value":0,"currency":"USD"}}}

class MonidTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        m._halted=False
        m._cache.clear()
        m._attempts.clear()
        m._state.clear()

    def test_strict_price(self):
        self.assertTrue(m.free_price(PRICE,"tinyfish","/free/search"))
        for bad in [
            {**PRICE,"byok":{"credentialId":"x"}},
            {**PRICE,"tags":[]},
            {**PRICE,"price":{"type":"PER_CALL","amount":{"value":0.001,"currency":"USD"}}},
            {**PRICE,"price":{**PRICE["price"],"flatFee":{"value":1,"currency":"USD"}}},
            {**PRICE,"price":{**PRICE["price"],"variants":[]}},
        ]:
            self.assertFalse(m.free_price(bad,"tinyfish","/free/search"))

    async def test_run_max_cost_and_no_fallback(self):
        finished={"status":"COMPLETED","outcome":"SUCCEEDED","providerResponse":{"httpStatus":200},"cost":{"value":0,"currency":"USD"},"output":{"results":[]}}
        with patch.dict(os.environ,{"MONID_API_KEY":"test-secret"}), patch.object(m,"call",AsyncMock(side_effect=[PRICE,finished])) as call:
            await m.run_free("search",{"queryParams":{"query":"VPG"}})
            self.assertEqual(call.await_args_list[1].args[3]["maxCost"],0)
            self.assertEqual(call.await_args_list[1].args[3]["endpoint"],"/free/search")
            self.assertEqual(call.await_count,2)

    async def test_paid_and_unknown_never_execute(self):
        paid={**PRICE,"price":{"type":"PER_CALL","amount":{"value":1,"currency":"USD"}}}
        with patch.dict(os.environ,{"MONID_API_KEY":"test-secret"}), patch.object(m,"call",AsyncMock(return_value=paid)) as call:
            with self.assertRaises(m.MonidError): await m.run_free("search",{})
            with self.assertRaises(m.MonidError): await m.run_free("paid",{})
            self.assertEqual(call.await_count,1)

    async def test_no_key_no_network(self):
        with patch.dict(os.environ,{"MONID_API_KEY":""}), patch.object(m,"call",AsyncMock()) as call:
            with self.assertRaises(m.MonidError): await m.run_free("search",{})
            call.assert_not_awaited()

    async def test_cache(self):
        with patch.object(m,"run_free",AsyncMock(return_value={"results":[]})) as run:
            await m.cached("search","rival",{})
            await m.cached("search","rival",{})
            run.assert_awaited_once()

    async def test_monitor_failure_keeps_snapshot(self):
        m._state["AFJ"]={"digest":"original","excerpt":"old","updated_at":"original"}
        with patch.object(m,"cached",AsyncMock(side_effect=m.MonidError("blocked"))):
            await m.monitor_refresh()
        self.assertEqual(m._state["AFJ"]["digest"],"original")
        self.assertEqual(m._state["AFJ"]["status"],"error")

    def test_private_routes(self):
        app=FastAPI();app.include_router(m.router)
        client=TestClient(app)
        self.assertEqual(client.get("/api/monid/media").status_code,401)
        self.assertEqual(client.post("/api/monid/media/refresh").status_code,401)
        self.assertEqual(client.get("/admin/monid").status_code,401)
        with patch.object(m,"guard",lambda req:None):
            self.assertEqual(client.post("/api/monid/media/refresh").status_code,403)
            self.assertEqual(client.get("/api/monid/media").status_code,200)

if __name__=="__main__":
    unittest.main()
