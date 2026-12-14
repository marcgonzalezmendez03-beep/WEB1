import json
import os
import sqlite3
import unittest
from unittest.mock import patch
from datetime import datetime
import httpx
import club_social as social


class TestSocial(unittest.TestCase):
    def setUp(self):
        self.html = """Temporada 12 · 2026 Activa
        LUNES 14 DE DICIEMBRE
        <p>23:00</p> Trequartista 0 - 1 Los Intocables
        <p>23:20</p> Los Intocables VS Pulchra Club
        MARTES 15 DE DICIEMBRE 23:00 Onibi eSports VS Los Intocables Contacto"""
        self.games = social.calendar(self.html, 2026)

    def at(self, hour, minute=0):
        now = datetime(2026,12,14,hour,minute,tzinfo=social.MADRID)
        return list(social.drafts("vpg", self.games, now))

    def test_preview_and_future_score(self):
        self.assertEqual(len(self.games),3)
        self.assertEqual(self.at(10),[])
        posts = self.at(20)
        self.assertEqual(len(posts),1)
        self.assertIn('Pulchra Club',posts[0][1])
        self.assertIn('23:20',posts[0][1])
        self.assertEqual(self.at(23,10),[])
        self.assertIn('Victoria',self.at(23,21)[0][1])

    def test_no_stale_or_conflicting(self):
        self.assertEqual(social.calendar(self.html,2027),[])
        self.games.append((self.games[1][0],'Los Intocables','Otro',None))
        self.assertEqual(self.at(20),[])

    def test_midnight_and_away_score(self):
        now = datetime(2026,12,15,0,20,tzinfo=social.MADRID)
        posts = list(social.drafts("vpg",self.games,now))
        self.assertEqual(len(posts),1)
        self.assertIn("Trequartista 0–1 Los Intocables",posts[0][1])

    def test_safety(self):
        for bad in ['@rival','https://spam','bye','a\nb']:
            self.assertFalse(social.safe(bad))

    @patch.dict(os.environ, {"BUFFER_API_KEY":"fake"})
    def test_delivery(self):
        class DB:
            def __init__(self):
                self.c = sqlite3.connect(':memory:', isolation_level=None)
            def execute(self, sql, args=()):
                return self.c.execute(sql.replace('now()', 'CURRENT_TIMESTAMP').replace('%s','?'),args)
        sends = []
        def mock(req):
            payload = json.loads(req.content)
            if 'organizations' in payload['query']:
                data = {"account":{"organizations":[{"id":"org"}]}}
            elif 'channels' in payload['query']:
                data = {"channels":[{"service":"twitter","isDisconnected":False,
                                     "externalLink":"https://x.com/club","id":"abc"}]}
            else:
                sends.append(payload['variables']['input'])
                if len(sends) == 2:
                    raise httpx.ReadTimeout("timeout")
                data = {"createPost":{"post":{"id":"ok","status":"sent"}}}
            return httpx.Response(200,json={"data":data})
        db = DB()
        with httpx.Client(transport=httpx.MockTransport(mock)) as client:
            with self.assertRaises(ValueError):
                social.dispatch(db,client,'wrong',self.at(20))
            for _ in range(2):
                social.dispatch(db,client,'club',self.at(20))
            self.assertEqual(len(sends),1)
            self.assertEqual(sends[0]['channelId'],'abc')
            with self.assertRaises(httpx.ReadTimeout):
                social.dispatch(db,client,'club',self.at(23,30))
            social.dispatch(db,client,'club',self.at(23,30))
            self.assertEqual(len(sends),2)
        db.c.close()
