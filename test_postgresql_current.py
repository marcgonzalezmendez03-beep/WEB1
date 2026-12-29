"""Integration test against a disposable PostgreSQL service, not production."""
import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
import uuid
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import admin_panel
import captains
import database
import lightning
import test_lightning_reporting

@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "requires disposable PostgreSQL")
class PostgreSQLCurrent(unittest.TestCase):
    def test_import_restore_and_tournament_reporting(self):
        import psycopg
        from psycopg import sql
        url=os.environ["TEST_DATABASE_URL"]
        schema="intocables_ci_"+uuid.uuid4().hex[:12]
        snapshot="ci-"+uuid.uuid4().hex
        role="intocables_ci_role_"+uuid.uuid4().hex[:8]
        role_password=uuid.uuid4().hex
        from psycopg.conninfo import make_conninfo
        app_url=make_conninfo(url,user=role,password=role_password)
        report=test_lightning_reporting.ReportControls("test_admin_verifies_same_manual_result_but_not_different")
        with patch.dict(os.environ,{"DATABASE_URL":"","POSTGRES_URI":"","NF_INTOCABLES_DB_POSTGRES_URI":"","REQUIRE_POSTGRES":"0"}):
            report.setUp()
            self.addCleanup(report.doCleanups)
            with closing(admin_panel.conn()) as c,c:
                c.execute("INSERT INTO roster_portraits VALUES(?,?)",("test-portrait",b"\x00\x01\xff"))
                captains.report_table(c)
                # Simulate an existing production snapshot with one-manager constraint.
                c.execute("CREATE UNIQUE INDEX captain_approved_club ON captain_links(club_id) WHERE approved=1")
            with closing(sqlite3.connect(admin_panel.DB)) as c, tempfile.TemporaryDirectory() as folder:
                target=Path(folder)/"backup.sqlite3"
                with closing(sqlite3.connect(target)) as dst:
                    c.backup(dst)
                payload=target.read_bytes()
        with psycopg.connect(url) as raw:
            raw.execute("CREATE TABLE IF NOT EXISTS public.intocables_sqlite_snapshots (snapshot_id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, payload BYTEA NOT NULL)")
            raw.execute("INSERT INTO public.intocables_sqlite_snapshots VALUES(%s,%s,%s)",(snapshot,hashlib.sha256(payload).hexdigest(),payload))
            raw.execute("CREATE TABLE IF NOT EXISTS public.intocables_migration_plan (id INTEGER PRIMARY KEY CHECK(id=1), snapshot_id TEXT NOT NULL)")
            raw.execute("INSERT INTO public.intocables_migration_plan VALUES(1,%s)",(snapshot,))
            raw.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role),sql.Literal(role_password)))
            raw.execute(sql.SQL("CREATE SCHEMA {} AUTHORIZATION {}").format(sql.Identifier(schema),sql.Identifier(role)))
            raw.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role)))
            raw.execute(sql.SQL("GRANT SELECT ON public.intocables_sqlite_snapshots, public.intocables_migration_plan TO {}").format(sql.Identifier(role)))
        try:
            with patch.dict(os.environ,{"DATABASE_URL":"","POSTGRES_URI":"","NF_INTOCABLES_DB_POSTGRES_URI":app_url,"REQUIRE_POSTGRES":"1","INTOCABLES_PG_SCHEMA":schema,"SQLITE_MIGRATION_SNAPSHOT_ID":""}):
                with psycopg.connect(app_url) as raw:
                    self.assertFalse(raw.execute("SELECT has_database_privilege(current_user,current_database(),'CREATE')").fetchone()[0])
                self.assertEqual(lightning.get_all(),[report.t])
                self.assertEqual(report.client.get("/api/relampagos").status_code,200)
                with closing(captains.db()) as c:
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM tournament_links").fetchone()[0],8)
                    self.assertEqual(c.execute("SELECT image FROM roster_portraits WHERE id=?",("test-portrait",)).fetchone()[0],b"\x00\x01\xff")
                # Exercise the actual manager approval transaction under the restricted PG role.
                with closing(captains.db()) as c,c:
                    c.executemany("INSERT INTO captain_links VALUES(?,?,?,?)",[("alice2","1","A",0),("alice3","1","A",0),("alice4","1","A",0)])
                manager_csrf=admin_panel.signature("captain-form:admin")
                def approve(name,value="1"):
                    return report.admin.post("/admin/capitanes/approval",data={"csrf":manager_csrf,"username":name,"approved":value},follow_redirects=False)
                self.assertEqual(approve("alice2").status_code,303)
                self.assertEqual(approve("alice3").status_code,303)
                self.assertEqual(approve("alice4").status_code,409)
                self.assertEqual(approve("alice2","0").status_code,303)
                self.assertEqual(approve("alice4").status_code,303)
                with closing(captains.db()) as c:
                    self.assertEqual(captains.manager_count(c,"1"),3)
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM tournament_links").fetchone()[0],8)
                fields=dict(report.fields,match=1)
                with patch.object(captains,"ea",return_value=[report.raw("3","4",score=(7,0))]):
                    resp=report.choose_ea(report.admin,report.url[:-1]+"1",admin_panel.signature("captain-form:admin"),"ea-1")
                self.assertIn("Partido sincronizado con EA",resp.text)
                current=lightning.get_all()[0]
                self.assertEqual(current["league"][0][1]["score"],[7,0])
                self.assertEqual(current["league"][0][1]["source"],"EA")
                self.assertEqual(current["league"][0][0],report.t["league"][0][0])
                # Reconnect without bootstrap environment: no reimport, no rollback of writes.
                with patch.dict(os.environ,{"SQLITE_MIGRATION_SNAPSHOT_ID":""}):
                    self.assertEqual(lightning.get_all(),[current])
                # Export and restore a real PNG-backed tournament on the restricted PostgreSQL role.
                from lightning_recovery import csrf
                import io
                from PIL import Image
                from lightning_recovery import BACKUP_FIELD
                png=report.admin.get("/admin/relampagos/"+current["id"]+"/copia.png")
                self.assertEqual(png.status_code,200)
                with Image.open(io.BytesIO(png.content)) as im:
                    backup=im.info[BACKUP_FIELD]
                self.assertEqual(report.admin.post("/admin/relampagos/delete",data={"id":current["id"]},follow_redirects=False).status_code,303)
                self.assertEqual(report.admin.post("/admin/relampagos/confirmar-copia",data={"backup":backup,"csrf":csrf(),"mode":"restore"},follow_redirects=False).status_code,303)
                restored=lightning.get_all()[0]
                self.assertEqual(restored["league"],current["league"])
                self.assertEqual(restored["restored_from"],current["id"])
                with closing(captains.db()) as c:
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM tournament_links").fetchone()[0],8)
                # Editorial data uses the same restricted PostgreSQL role and schema.
                from editorial_news import news_db, public_news, normalize_image
                photo = io.BytesIO()
                Image.new("RGB", (20, 20), "blue").save(photo, "PNG")
                jpeg = normalize_image(photo.getvalue())
                with news_db() as c:
                    c.execute("INSERT INTO editorial_news (id,title,summary,image,ocr,created_at,updated_at,published_at) VALUES (?,?,?,?,?,?,?,NULL)",
                              ("a"*32, "Borrador", "Resumen", jpeg, "OCR", "2026-12-27", "2026-12-27"))
                self.assertEqual(public_news()["news"], [])
                with news_db() as c:
                    self.assertEqual(bytes(c.execute("SELECT image FROM editorial_news WHERE id=?", ("a"*32,)).fetchone()[0]), jpeg)
                    c.execute("UPDATE editorial_news SET published_at=? WHERE id=?", ("2026-12-27T12:00:00+00:00", "a"*32))
                self.assertEqual(public_news()["news"][0]["title"], "Borrador")
                self.assertEqual(lightning.get_all(), [restored])
                # Confirm that modern manual-edit paths using sqlite_master execute on PG.
                with closing(captains.db()) as c:
                    self.assertIsNotNone(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='captain_reports'").fetchone())
        finally:
            with psycopg.connect(url) as raw:
                raw.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
                raw.execute("DELETE FROM public.intocables_migration_plan WHERE snapshot_id=%s",(snapshot,))
                raw.execute("DELETE FROM public.intocables_sqlite_snapshots WHERE snapshot_id=%s",(snapshot,))
                raw.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
                raw.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))

    def test_fail_closed(self):
        with patch.dict(os.environ,{"DATABASE_URL":"","POSTGRES_URI":"","NF_INTOCABLES_DB_POSTGRES_URI":"","REQUIRE_POSTGRES":"1"}):
            with self.assertRaises(RuntimeError):
                database.connect(":memory:")

if __name__=="__main__":
    unittest.main()


