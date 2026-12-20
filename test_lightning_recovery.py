import copy
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
import admin_panel
from lightning import router, qualify, advance, get_all
from lightning_recovery import manual_tournament, BACKUP_FIELD, csrf, photo, seal, recovery_db

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        p=patch.object(admin_panel,"DB",str(Path(self.temp.name)/"test.sqlite"))
        p.start();self.addCleanup(p.stop)
        app=FastAPI();app.include_router(router)
        self.client=TestClient(app)
        stamp=str(int(time.time())+600)
        self.client.cookies.set("intocables_admin",stamp+"."+admin_panel.signature(stamp))
        self.f=dict(name="Relámpago de prueba",date="2026-12-19",start="22:00",close="19:00",interval="20",csrf=csrf())
        self.f["fixtures"]="\n".join(f"{group} | {r+1} | 22:{r*20:02d} | {a} | {b} | 3:1" for r,pairs in enumerate([("AB","CD","EF","GH"),("AC","BD","EG","FH"),("AD","BC","EH","FG")]) for j,(a,b) in enumerate(pairs) for group in ["A" if j<2 else "B"])
        self.t=manual_tournament(self.f)
        self.t["id"]="old"
        self.t["league"][0][0].update(source="EA",ea_match_id="123456",ea_stats={"Tiros":[4,2]})
        semis,final=self.t["cups"][0]["rounds"]
        for m in semis:m.update(score=[2,1],winner=m["a"],source="Manual")
        advance(self.t["cups"][0]["rounds"])
        final[0].update(score=[1,1],winner=final[0]["a"],source="Manual")
        self.other=manual_tournament(self.f|{"name":"Otro", "fixtures":self.f["fixtures"].replace("3:1","")})
        c=recovery_db()
        try:
            for t in (self.t,self.other):c.execute("INSERT INTO lightning_tournaments(id,payload) VALUES(?,?)",(t["id"],json.dumps(t)))
            c.execute("INSERT INTO tournament_links VALUES(?,?,?)",("old","A","100"))
            c.execute("INSERT INTO ea_used VALUES(?)",("123456",))
            c.commit()
        finally:c.close()

    def post(self,url,data=None,**kw):
        return self.client.post("/admin/relampagos/"+url,data=data,follow_redirects=False,**kw)

    def test_roundtrip_png_after_deletion(self):
        response=self.client.get("/admin/relampagos/old/copia.png")
        self.assertEqual(response.status_code,200)
        with Image.open(io.BytesIO(response.content)) as im:
            self.assertEqual(im.format,"PNG")
            self.assertGreater(im.width,1000)
            raw=im.info[BACKUP_FIELD]
            self.assertEqual(json.loads(raw)["payload"]["tournament"],self.t)
        preview=self.post("importar-copia",{"csrf":csrf()},files={"file":("jornadas.png",response.content,"image/png")})
        self.assertEqual(preview.status_code,200)
        self.assertIn("Confirmar y publicar",preview.text)
        self.assertEqual(self.post("confirmar-copia",{"csrf":csrf(),"backup":raw,"mode":"restore"}).status_code,400)
        self.assertEqual(len(get_all()),2)
        self.assertEqual(self.post("delete",{"id":"old"}).status_code,303)
        result=self.post("confirmar-copia",{"csrf":csrf(),"backup":raw,"mode":"restore"})
        self.assertEqual(result.status_code,303)
        restored=next(t for t in get_all() if t["id"]!=self.other["id"])
        self.assertNotEqual(restored["id"],"old")
        actual=copy.deepcopy(restored);actual["id"]="old";actual.pop("restored_from")
        self.assertEqual(actual,self.t)
        self.assertIn(self.other,get_all())
        c=recovery_db()
        try:
            self.assertEqual(c.execute("SELECT club_id FROM tournament_links WHERE tournament=?",(restored["id"],)).fetchone()[0],"100")
            self.assertEqual(c.execute("SELECT count(*) FROM ea_used").fetchone()[0],1)
        finally:c.close()
        self.assertEqual(self.post("confirmar-copia",{"csrf":csrf(),"backup":raw,"mode":"restore"}).status_code,400)

    def test_manual_preview_does_not_publish(self):
        self.assertIn("Crear relámpago modificado",self.client.get("/admin/relampagos").text)
        self.assertEqual(self.client.get("/admin/relampagos/modificado").status_code,200)
        preview=self.post("previsualizar",self.f)
        self.assertEqual(preview.status_code,200)
        self.assertIn("SEMIFINALES",preview.text)
        self.assertEqual(len(get_all()),2)
        import html,re
        raw=html.unescape(re.search(r'<textarea name="backup" hidden>(.*?)</textarea>',preview.text,re.S)[1])
        self.assertEqual(self.post("confirmar-copia",{"csrf":csrf(),"backup":raw,"mode":"manual"}).status_code,303)
        self.assertEqual(len(get_all()),3)
        self.assertIn(self.other,get_all())

    def test_reject_incomplete_tampered_and_unauthorized(self):
        self.assertEqual(self.post("previsualizar",self.f|{"fixtures":self.f["fixtures"].splitlines()[0]}).status_code,400)
        r=self.client.get("/admin/relampagos/old/copia.json")
        raw=r.json();raw["payload"]["tournament"]["name"]="Changed"
        self.assertEqual(self.post("confirmar-copia",{"csrf":csrf(),"backup":json.dumps(raw),"mode":"restore"}).status_code,400)
        self.assertEqual(len(get_all()),2)
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/admin/relampagos/old/copia.png").status_code,401)
        self.assertEqual(self.post("previsualizar",self.f).status_code,401)

if __name__=="__main__":unittest.main()
