"""Adaptador clip.cafe (search/): phrasefind JSON -> Candidate; 429/nao-JSON nomeados."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.assets.search import clipcafe  # noqa: E402

FIXTURE = {
    "total": 300,
    "slop": 2,
    "results": [{
        "clipID": 6828891, "slug": "oh-my-god-s1466", "movie_slug": "i-now-pronounce-you-chuck-andamp-larry-2007",
        "movie_title": "I Now Pronounce You Chuck & Larry", "movie_year": 2007, "imdb": "tt0762107",
        "title": "Oh, my God.", "lineText": "Oh, my God.", "season": 0, "episode": 0, "duration": 59,
        "resolution": "1920x1042", "quality": "Full HD", "audioLangs": ["en", "hi"], "subLangs": ["en", "es"],
        "matchIn": "vector", "matchLang": "", "scene": [{"k": "setting", "v": "bedroom"}, {"k": "emotion", "v": "angry"}],
        "hlsUrl": "https://clip.cafe/hls/tt0762107/oh-my-god-s1466/master.m3u8",
        "mp4Url": "https://clip.cafe/videos/oh-my-god-s1466.mp4", "sim": 0.697,
    }],
    "related": [], "didYouMean": [], "vector": {"used": True, "strong": 0, "count": 300, "next": 1},
}


class FakeResp:
    def __init__(self, body: bytes, status=200, ctype="application/json"):
        self._body, self.status, self._ctype = body, status, ctype

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_transport(payload, status=200, ctype="application/json"):
    def _t(url, headers=None, timeout=30):
        return FakeResp(json.dumps(payload).encode() if isinstance(payload, dict) else payload, status, ctype)
    return _t


class TestClipCafeSearch(unittest.TestCase):
    def test_mapeia_candidate(self):
        cli = clipcafe.ClipCafeClient(transport=fake_transport(FIXTURE))
        res = cli.search("couple arguing", scope="visual", limit=8)
        self.assertEqual(res.total, 300)
        self.assertIsNone(res.error)
        c = res.candidates[0]
        self.assertEqual((c.provider, c.id), ("clipcafe", "6828891"))
        self.assertEqual(c.slug, "oh-my-god-s1466")
        self.assertEqual(c.duration_s, 59)
        self.assertEqual(c.resolution, "1920x1042")
        self.assertEqual(c.source_title, "I Now Pronounce You Chuck & Larry")
        self.assertEqual(c.scene, {"setting": "bedroom", "emotion": "angry"})
        self.assertAlmostEqual(c.score, 0.697)
        self.assertEqual(c.match_in, "vector")
        self.assertTrue(c.media_url.endswith("/oh-my-god-s1466.mp4"))
        self.assertTrue(c.poster_url.endswith("img800/oh-my-god-s1466.jpg"))
        self.assertIn("oh-my-god-s1466", c.page_url)
        self.assertEqual(c.query, "couple arguing")
        self.assertEqual(c.scope, "visual")

    def test_scope_dialego_escopo_no_url(self):
        urls = []

        def t(url, headers=None, timeout=30):
            urls.append(url)
            return FakeResp(json.dumps(FIXTURE).encode())

        clipcafe.ClipCafeClient(transport=t).search("hello there", scope="dialog")
        self.assertIn("onlyTranscript=on", urls[0])
        self.assertIn("phrasefind=hello", urls[0].replace("+", " "))

    def test_429_vira_erro_nomeado(self):
        cli = clipcafe.ClipCafeClient(transport=fake_transport({"rateLimited": True, "retry_after": 17}, status=429))
        res = cli.search("couple arguing", scope="visual")
        self.assertEqual(res.candidates, [])
        self.assertIsNotNone(res.error)
        self.assertEqual(res.error.code, "rate_limited")
        self.assertEqual(res.error.retry_after, 17)

    def test_html_vira_non_json(self):
        cli = clipcafe.ClipCafeClient(transport=fake_transport(b"<html>erro</html>", ctype="text/html"))
        res = cli.search("couple arguing", scope="visual")
        self.assertEqual(res.error.code, "non_json")

    def test_anchor(self):
        cli = clipcafe.ClipCafeClient(transport=fake_transport({"startSec": 12.5, "endSec": 15.0, "exact": True, "lang": "en"}))
        a = cli.anchor("6828891", "oh my god")
        self.assertEqual(a["startSec"], 12.5)
        self.assertEqual(a["endSec"], 15.0)

    def test_anchor_sem_janela_valida_e_none(self):
        cli = clipcafe.ClipCafeClient(transport=fake_transport({"startSec": 15.0, "endSec": 12.5}))
        self.assertIsNone(cli.anchor("6828891", "oh my god"))

    def test_hit_sem_id_fora(self):
        payload = dict(FIXTURE)
        payload["results"] = [dict(FIXTURE["results"][0], clipID=None),
                              FIXTURE["results"][0]]
        cli = clipcafe.ClipCafeClient(transport=fake_transport(payload))
        res = cli.search("couple arguing", scope="visual")
        self.assertEqual([c.id for c in res.candidates], ["6828891"])


if __name__ == "__main__":
    unittest.main()
