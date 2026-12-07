from lightning import split_groups, league_schedule
from datetime import datetime
import unittest
class GroupsTest(unittest.TestCase):
    def test_groups(self):
        teams=[str(i) for i in range(36)]
        groups=split_groups(teams)
        self.assertEqual([len(g) for g in groups],[12,12,12])
        self.assertEqual(sum(groups,[]),teams)
        for g in groups:
            rounds=league_schedule(g,datetime(2026,12,8,22,20),20)
            self.assertEqual([len(r) for r in rounds],[6,6,6])
    def test_remainder(self):
        with self.assertRaises(ValueError): split_groups(list(range(37)))
if __name__=='__main__': unittest.main()
