import unittest
from datetime import datetime, date
from lightning import parse_teams,league_schedule,cup_sizes,qualify,standings,creation_date_field
class TournamentTests(unittest.TestCase):
 def test_import(self):
  self.assertEqual(parse_teams("1-Club A\n📲 600000000\n2-Club B\n3-Club A"),["Club A","Club B"])
 def test_creation_date_shortcuts(self):
  field=creation_date_field(date(2026,12,31))
  self.assertIn('value="2026-12-31">Hoy · jueves 31 de diciembre',field)
  self.assertIn('value="2027-01-01">Mañana · viernes 1 de enero de 2027',field)
  self.assertIn('value="2027-01-30"',field)
  self.assertIn('type="date" name="date" required value="2026-12-31"',field)
  self.assertIn('value="other">Otra fecha',field)
  self.assertEqual(field.count('<option '),32)
 def test_fifty(self):
  teams=[f"Club {i}" for i in range(50)]
  start=datetime(2026,12,8,22,20)
  league=league_schedule(teams,start,20)
  self.assertEqual(len(league),3)
  for day in league:self.assertEqual(len({x for m in day for x in [m["a"],m["b"]]}),50)
  pairs={frozenset((m["a"],m["b"])) for day in league for m in day}
  self.assertEqual(len(pairs),75)
  t=dict(teams=teams,seed=teams,league=league,cups=[],sizes=cup_sizes(50,3),date="2026-12-08",start="22:20",interval=20)
  qualify(t);self.assertFalse(t["cups"])
  for day in league:
   for m in day:m["score"]=[1,0]
  qualify(t)
  self.assertEqual([len(c["teams"]) for c in t["cups"]],[17,17,16])
  self.assertEqual(len({x for c in t["cups"] for x in c["teams"]}),50)
  self.assertTrue(all(x["pj"]==3 for x in standings(t)))
if __name__=="__main__":unittest.main()

