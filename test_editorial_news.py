"""News editorial workflow, without production database or external APIs."""
import io
import os
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

import admin_panel
import editorial_news


class EditorialNewsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {"DATABASE_URL": "", "POSTGRES_URI": "", "NF_INTOCABLES_DB_POSTGRES_URI": "", "REQUIRE_POSTGRES": "0"})
        env.start()
        self.addCleanup(env.stop)
        db = patch.object(admin_panel, "DB", folder.name + "/news.sqlite")
        db.start()
        self.addCleanup(db.stop)
        app = FastAPI()
        app.include_router(editorial_news.router)
        self.public = TestClient(app)
        self.admin = TestClient(app)
        stamp = str(int(time.time()) + 600)
        cookie = stamp + "." + admin_panel.signature(stamp)
        self.admin.cookies.set("intocables_admin", cookie)
        self.csrf = admin_panel.signature("editorial:" + cookie)

    def upload(self):
        photo = io.BytesIO()
        Image.new("RGB", (400, 250), "blue").save(photo, "PNG")
        with patch.object(editorial_news, "recognize", return_value="Actualidad del club\nTexto de prueba"):
            result = self.admin.post("/admin/news/create", data={"csrf": self.csrf},
                                     files={"image": ("photo.png", photo.getvalue(), "image/png")},
                                     follow_redirects=False)
        self.assertEqual(result.status_code, 303, result.text)
        return result.headers["location"].split("#")[1]

    def test_review_publish_edit_unpublish_delete_and_persist(self):
        self.assertEqual(self.public.get("/admin/news").status_code, 401)
        ident = self.upload()
        self.assertEqual(self.public.get("/api/news").json(), {"news":[]})
        self.assertEqual(self.public.get(f"/api/news/{ident}/image").status_code, 404)
        self.assertEqual(self.admin.get(f"/api/news/{ident}/image").headers["content-type"], "image/jpeg")
        self.assertIn("Texto de prueba", self.admin.get("/admin/news").text)
        edit = f"/admin/news/{ident}/save"
        fields = {"csrf": self.csrf, "title": "Una noticia <script>", "summary": "Resumen confirmado", "action": "publish"}
        self.assertEqual(self.public.post(edit, data=fields).status_code, 401)
        self.assertEqual(self.admin.post(edit, data={**fields, "csrf": "bad"}).status_code, 403)
        self.assertEqual(self.admin.post(edit, data=fields).status_code, 422)
        self.assertEqual(self.admin.post(edit, data={**fields, "reviewed": "yes"}, follow_redirects=False).status_code, 303)
        news = self.public.get("/api/news").json()["news"]
        self.assertEqual(news[0]["id"], ident)
        self.assertEqual(news[0]["title"], fields["title"])
        self.assertNotIn("ocr", news[0])
        self.assertEqual(self.public.get(news[0]["image_url"]).status_code, 200)
        self.assertIn("&lt;script&gt;", self.admin.get("/admin/news").text)
        self.assertEqual(self.admin.post(edit, data={**fields, "action":"draft"}, follow_redirects=False).status_code, 303)
        self.assertEqual(self.public.get("/api/news").json()["news"], [])
        self.assertEqual(self.public.get(news[0]["image_url"]).status_code, 404)
        self.assertEqual(self.admin.post(f"/admin/news/{ident}/delete", data={"csrf": self.csrf}, follow_redirects=False).status_code, 303)
        self.assertEqual(self.admin.get(news[0]["image_url"]).status_code, 404)

    def test_invalid_upload_and_empty_ocr(self):
        self.assertEqual(editorial_news.draft_from_ocr("1 2 3"), ("",""))
        resp=self.admin.post("/admin/news/create", data={"csrf": self.csrf},
                             files={"image":("fake.png", b"<svg></svg>", "image/png")})
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(self.public.get("/api/news").json()["news"], [])

    def test_extract_only(self):
        title,summary=editorial_news.draft_from_ocr("EQUIPO A\n3 - 1\nEQUIPO B")
        self.assertEqual(title,"EQUIPO A")
        # A standalone numeric score is not interpreted as a result.
        self.assertEqual(summary,"EQUIPO A\nEQUIPO B")


if __name__ == "__main__":
    unittest.main()
