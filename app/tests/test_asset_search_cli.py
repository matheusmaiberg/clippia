"""`clippia asset search`: library + external (clip.cafe falso), denylist com backfill."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.assets import search as search_pkg  # noqa: E402
from factories.assets.search import clipcafe  # noqa: E402

HIT = {"clipID": 111, "slug": "man-walking-rain", "movie_slug": "some-movie-2020",
       "movie_title": "Some Movie", "movie_year": 2020, "imdb": "tt1", "title": "Man walking",
       "lineText": "", "duration": 40, "resolution": "1280x720", "quality": "HD",
       "audioLangs": ["en"], "subLangs": ["en"], "matchIn": "vector", "sim": 0.8,
       "scene": [{"k": "setting", "v": "rain"}], "mp4Url": "https://clip.cafe/videos/man-walking-rain.mp4",
       "hlsUrl": "https://clip.cafe/hls/tt1/man-walking-rain/master.m3u8"}


class Resp:
    def __init__(self, body):
        self._b = body

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def make_a(**kw):
    import argparse
    d = dict(q=["man", "walking"], scope="visual", provider="clipcafe", limit=8,
             external_only=False, library_only=False, campaign="", domain="", all_domains=False,
             year_start="", year_end="", duration_min="", duration_max="", genre="", type="",
             rated="", title="", sort="", concept="")
    d.update(kw)
    return argparse.Namespace(**d)


class TestAssetSearch(unittest.TestCase):
    def test_external_vem_e_cache_gravado(self):
        payload = {"total": 12, "results": [HIT], "related": ["x"]}
        client = clipcafe.ClipCafeClient(transport=lambda u, headers=None, timeout=30: Resp(json.dumps(payload).encode()))
        with tempfile.TemporaryDirectory() as td:
            br = Path(td)
            dados = search_pkg.buscar(make_a(), client=client, br_root=br)
            self.assertIsNone(dados["external_error"])
            self.assertEqual(dados["total_external"], 12)
            self.assertEqual(dados["external"][0]["id"], "111")
            self.assertEqual(dados["external"][0]["ref"], "clipcafe:111")
            gravado = br / "research-previews" / "clipcafe-111" / "candidate.json"
            self.assertTrue(gravado.is_file())
            self.assertEqual(json.loads(gravado.read_text(encoding="utf-8"))["slug"], "man-walking-rain")

    def test_excluido_filtrado_com_backfill(self):
        payload = {"total": 3, "results": [HIT, dict(HIT, clipID=222, slug="outro"), dict(HIT, clipID=333, slug="terceiro")]}
        client = clipcafe.ClipCafeClient(transport=lambda u, headers=None, timeout=30: Resp(json.dumps(payload).encode()))
        with tempfile.TemporaryDirectory() as td:
            br = Path(td)
            idx = br / "research-previews"
            idx.mkdir(parents=True)
            (idx / "index.jsonl").write_text(
                json.dumps({"video_id": "clipcafe:111", "url": "", "titulo": "", "conceito": "x",
                            "veredito": "excluido", "motivo": "texto", "asset_sha12": None, "baixado_em": "2026-01-01"}) + "\n",
                encoding="utf-8")
            dados = search_pkg.buscar(make_a(limit=2), client=client, br_root=br)
            self.assertEqual(dados["excluded_count"], 1)
            self.assertEqual([c["id"] for c in dados["external"]], ["222", "333"])

    def test_limit_fora_da_faixa_erra(self):
        client = clipcafe.ClipCafeClient(transport=lambda u, headers=None, timeout=30: Resp(b"{}"))
        for bad in (0, -3, 500):
            with self.assertRaises(SystemExit):
                search_pkg.buscar(make_a(limit=bad), client=client, br_root=None)

    def test_flags_exclusivas_erra(self):
        with self.assertRaises(SystemExit):
            search_pkg.buscar(make_a(external_only=True, library_only=True),
                              client=None, br_root=None)

    def test_429_nao_derruba_library(self):
        client = clipcafe.ClipCafeClient(transport=lambda u, headers=None, timeout=30: Resp(json.dumps({"rateLimited": True, "retry_after": 9}).encode()))
        # Resp sem status 429: o adapter le o corpo; library vazia por filtro impossivel -> so checa o erro nomeado
        dados = search_pkg.buscar(make_a(), client=client, br_root=Path("C:/Users/mathe/AppData/Local/Temp/opencode/cejailha")
                                  if False else None)
        self.assertEqual(dados["external_error"]["code"], "rate_limited")


if __name__ == "__main__":
    unittest.main()
