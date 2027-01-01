import unittest
from unittest.mock import patch
from club_hub import clean_matches, competition_cards, club_hub
from monid_free import news_items, public_news, FREE, free_price

class ClubHubTests(unittest.TestCase):
    def test_news_checks_author_date_and_unique_status(self):
        valid={"url":"https://x.com/AFJSpain/status/123456789",
               "author":{"handle":"AFJSpain"},"text":"Publicación oficial https://example.com/a",
               "postedAt":"2026-12-24T13:51:08Z"}
        posts=[valid,valid,{**valid,"author":{"handle":"other"}},
               {**valid,"url":"https://x.com/other/status/123456788"},
               {**valid,"url":"https://x.com/AFJSpain/status/123456790","postedAt":"unknown"}]
        parsed=news_items({"posts":posts},"AFJSpain")
        self.assertEqual(len(parsed),1)
        self.assertEqual(parsed[0]["text"],"Publicación oficial")
        self.assertEqual(parsed[0]["id"],"123456789")

    def test_news_requires_zero_cost(self):
        provider,endpoint=FREE["xnews"]
        meta={"provider":provider,"endpoint":endpoint,"tags":["free"],"price":{"type":"PER_CALL","amount":{"value":0,"currency":"USD"}}}
        self.assertTrue(free_price(meta,provider,endpoint))
        self.assertFalse(free_price({**meta,"credentialSource":"workspace"},provider,endpoint))
        self.assertFalse(free_price({**meta,"price":{"type":"PER_CALL","amount":{"value":0.001,"currency":"USD"}}},provider,endpoint))
        self.assertEqual(public_news()["cost_limit"],0)

    def test_verified_matches_and_exact_club(self):
        m={"id":"1","opponent":"Rival","played_at":"2026-12-23","home_goals":1,"away_goals":0}
        self.assertEqual(len(clean_matches([m,m,{**m,"id":"2","away_goals":None}])),1)
        self.assertEqual(clean_matches([m])[0]["outcome"],"W")
        rows=[{"team":"Los Intocables Academy","position":1,"points":50},{"team":"Los Intocables FC","position":9,"points":0}]
        c=competition_cards([{"id":"vpg","name":"VPG","standings":rows}])[0]
        self.assertEqual((c["position"],c["points"]),("9","0"))

    @patch("monid_free.run_free",side_effect=AssertionError("Public endpoint cannot call Monid"))
    @patch("club_hub.tournament_cards", return_value=[])
    @patch("club_hub.detailed_matches", return_value={"matches":[]})
    def test_public_dashboard_only_reads_cached_data(self, *_):
        import club_hub as hub
        with patch.object(hub,"_CACHE",None),patch.object(hub,"_CACHE_AT",0):
            data=club_hub([],force=True)
            self.assertEqual(data["monid_cost_limit"],0)
            self.assertIn("AFJSpain",data["news"]["sources"])
            self.assertEqual(data["matches"],[])
            self.assertIs(club_hub([]),data)

if __name__=="__main__":
    unittest.main()
