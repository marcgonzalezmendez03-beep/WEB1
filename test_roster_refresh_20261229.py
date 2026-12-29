"""Regression tests for the one-time December 29 roster refresh."""
import json
import sqlite3
import unittest
from admin_panel import DEFAULT_ROSTER, apply_roster_refresh_20261229, apply_elliot_portrait_20261229, roster_read

class RosterRefreshTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.c.execute("CREATE TABLE roster_migrations (name TEXT PRIMARY KEY)")
        self.c.execute("CREATE TABLE roster_state (id INTEGER PRIMARY KEY, players TEXT NOT NULL)")
        self.c.execute("CREATE TABLE unrelated (value TEXT)")
        self.c.execute("INSERT INTO unrelated VALUES('do not touch')")
        self.original = [["ADRIAN","POR","1","/api/roster/portrait/old"],["ADRIAN","DFC","14"],["PENSUKU","LD","19"],["MANUEL","LD","18"],["CHOMIN","MC","16","none"],["EXPO","DC","7","none"],["CUSTOM","EI","88"]]
        self.c.execute("INSERT INTO roster_state VALUES(1,?)",(json.dumps(self.original),))

    def tearDown(self):
        self.c.close()

    def rows(self):
        return json.loads(self.c.execute("SELECT players FROM roster_state WHERE id=1").fetchone()[0])

    def test_refresh_updates_only_requested_rows(self):
        apply_roster_refresh_20261229(self.c)
        by_num = {p[2]:p for p in self.rows()}
        self.assertEqual(by_num["16"], ["TXOM1N","MC","16","/players/txom1n-20261229.webp"])
        for number, name, filename in [("1","ADRIAN","adrian-gk"),("19","PENSUKU","pensuku"),("18","MANUEL","manuel"),("15","ARIDAY","ariday"),("79","LUIS","luis")]:
            self.assertEqual(by_num[number][0], name)
            self.assertEqual(by_num[number][3], f"/players/{filename}-20261229.webp")
        for number in ("15","79"):
            self.assertEqual(by_num[number][1], "DFC")
        self.assertEqual(by_num["14"], self.original[1])
        self.assertEqual(by_num["88"], self.original[-1])
        self.assertEqual(self.c.execute("SELECT value FROM unrelated").fetchone()[0], "do not touch")

    def test_idempotent_and_manual_edits_remain(self):
        apply_roster_refresh_20261229(self.c)
        players = self.rows()
        players[0][3] = "none"
        self.c.execute("UPDATE roster_state SET players=? WHERE id=1", (json.dumps(players),))
        apply_roster_refresh_20261229(self.c)
        self.assertEqual(self.rows(), players)
        self.assertEqual(roster_read(self.c), players)

    def test_dorsal_conflict_keeps_existing_player(self):
        self.original.append(["OTHER","DFC","15"])
        self.c.execute("UPDATE roster_state SET players=? WHERE id=1", (json.dumps(self.original),))
        apply_roster_refresh_20261229(self.c)
        self.assertIn(["OTHER","DFC","15"], self.rows())
        self.assertFalse(any(p[0]=="ARIDAY" for p in self.rows()))

    def test_elliot_portrait_updates_once_and_preserves_role(self):
        self.original.append(["ELLIOT","MCO","11"])
        self.c.execute("UPDATE roster_state SET players=? WHERE id=1", (json.dumps(self.original),))
        apply_elliot_portrait_20261229(self.c)
        players = self.rows()
        self.assertEqual(players[:-1], self.original[:-1])
        self.assertEqual(players[-1], ["ELLIOT","MCO","11","/players/elliot-20261229.webp"])
        players[-1][3] = "none"
        self.c.execute("UPDATE roster_state SET players=? WHERE id=1", (json.dumps(players),))
        apply_elliot_portrait_20261229(self.c)
        self.assertEqual(self.rows(), players)

    def test_clean_install_roster(self):
        self.assertEqual(len(DEFAULT_ROSTER), 19)
        self.assertEqual(len({p[2] for p in DEFAULT_ROSTER}), 19)
        self.assertTrue(any(p[0]=="TXOM1N" and p[2]=="16" for p in DEFAULT_ROSTER))

if __name__ == "__main__":
    unittest.main()
