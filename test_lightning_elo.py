import unittest
from unittest.mock import patch
from datetime import datetime
import captains
import lightning


class EloTests(unittest.TestCase):
    def test_api_uses_club_id_and_real_rating(self):
        for raw,expected in [([{"clubId":"5360","skillRating":"1623"}],1623),
                             ([{"clubId":"5360","skillRating":"0"}],0),
                             ([{"clubId":"777","skillRating":"1623"}],None),
                             ([{"clubId":"5360"}],None),
                             ([{"clubId":"5360","skillRating":True}],None)]:
            with patch.object(captains,"ea",return_value=raw) as ea:
                self.assertEqual(captains.club_skill_rating("5360"),expected)
                ea.assert_called_once_with("clubs/overallStats",{"clubIds":"5360"})

    def test_rank_any_size_and_order(self):
        for count in (4,5,8,16,24,128):
            teams=[f"Club {i}" for i in range(1,count+1)]
            with patch.object(captains,"search",side_effect=lambda team:[(team.split()[-1],team)]), patch.object(captains,"club_skill_rating",side_effect=lambda cid:1000+int(cid)):
                a,ids,ratings=lightning.rank_teams(teams,{})
                b,_,_=lightning.rank_teams(teams[::-1],{})
                self.assertEqual(a,b)
                self.assertEqual(a,teams[::-1])
                self.assertEqual(ratings[a[0]],1000+count)
                self.assertEqual(len(ids),count)

    def test_missing_and_duplicate_are_rejected(self):
        with patch.object(captains,"search",side_effect=lambda team:[("123",team)]),patch.object(captains,"club_skill_rating",return_value=1500):
            with self.assertRaisesRegex(ValueError,"duplicado"):lightning.rank_teams(["Uno","Dos"],{})
        with patch.object(captains,"search",return_value=[("123","Uno")]),patch.object(captains,"club_skill_rating",return_value=None):
            with self.assertRaisesRegex(ValueError,"Uno"):lightning.rank_teams(["Uno"],{})

    def test_explicit_id_and_tie_break(self):
        teams,aliases=lightning.parse_seed_input("1- Club A | EA ID: 123456789\n2- Club B")
        self.assertEqual(teams,["Club A","Club B"])
        with patch.object(captains,"club_by_id",return_value=[("123456789","Official")]),patch.object(captains,"search",return_value=[("99","Club B")]),patch.object(captains,"club_skill_rating",return_value=1500):
            ordered,_,_=lightning.rank_teams(teams,aliases)
            self.assertEqual(ordered,["Club B","Club A"])

    def test_groups_balanced_and_deterministic(self):
        teams=[str(i) for i in range(16)]
        t=dict(seed=teams,interval=20,elo={team:2000-i for i,team in enumerate(teams)})
        start=datetime(2026,12,25,22,20)
        lightning.setup_group_format(t,"groups",start)
        self.assertEqual(t["groups"],[["0","3","4","7","8","11","12","15"],["1","2","5","6","9","10","13","14"]])
        old=t["league"]
        lightning.setup_group_format(t,"groups",start)
        self.assertEqual(old,t["league"])
        lightning.setup_group_format(t,"groups_double",start)
        self.assertEqual(set(sum(t["groups"][:2],[])),set(teams[:8]))
        self.assertEqual(set(sum(t["groups"][2:],[])),set(teams[8:]))


if __name__=="__main__":unittest.main()
