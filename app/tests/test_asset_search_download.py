"""`download-asset --from clipcafe:<id>`: preview->janela->cauda existente com origin."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.download import asset  # noqa: E402
from factories.assets.search import preview as sprev  # noqa: E402
from factories.assets.search.candidates import Candidate  # noqa: E402
from test_download import campanha_com_clip, fake_runner_com_folha, fake_describer  # noqa: E402


CAND = Candidate(provider="clipcafe", id="111", slug="man-walking-rain", title="Man walking in rain",
                 page_url="https://clip.cafe/some-movie/man-walking-rain",
                 media_url="https://clip.cafe/videos/man-walking-rain.mp4",
                 duration_s=40, source_title="Some Movie", source_year=2020, imdb="tt1",
                 score=0.81, match_in="vector", scene={"setting": "rain"},
                 query="man walking away in the rain", scope="visual")


def fake_runner_clip(cmd, capture_output=True, text=True, timeout=120):
    """ffmpeg falso: sheet() grava a folha; o recorte vira um arquivo de video fake."""
    class R:
        returncode = 0
        stderr = ""
    out = Path(cmd[-1])
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() in (".jpg", ".jpeg"):
        out.write_bytes(b"\xff\xd8fake-sheet")
    else:
        out.write_bytes(b"fake-video-bytes")
    return R()


def fake_probe(path):
    return {"duration_s": 12.5, "width": 1280, "height": 720, "has_audio": False}


def fake_preview_verdict(sheet, conceito):
    return {"concept_visible": True, "text_in_image": [], "logo_visible": False,
            "sensitive": "", "best_window": [8.0, 12.5]}, None


class TestDownloadFromClipCafe(unittest.TestCase):
    def _download(self, c, **kw):
        return asset.download_asset_from_candidate(
            c, "1 Teste", CAND, runner=fake_runner_com_folha([]),
            describer_sheet=fake_describer([]),
            probe=fake_probe, preview_describer=fake_preview_verdict, **kw)

    def test_preview_aprovado_baixa_e_grava_origin(self):
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        br = Path(tempfile.mkdtemp())
        calls = []

        def runner(cmd, capture_output=True, text=True, timeout=120):
            calls.append(cmd)
            return fake_runner_clip(cmd, capture_output, text, timeout)

        r = asset.download_asset_from_candidate(
            c, "1 Teste", CAND, conceito="", runner=runner,
            describer_sheet=fake_describer([]), probe=fake_probe, preview_describer=fake_preview_verdict,
            br_root=br)
        self.assertTrue(r["descrito"])
        man = json.loads(r["manifest"].read_text(encoding="utf-8"))
        item = man["items"][r["sha1"]]
        o = item["origin"]
        self.assertEqual(o["provider"], "clipcafe")
        self.assertEqual(o["clip_id"], "111")
        self.assertEqual(o["slug"], "man-walking-rain")
        self.assertAlmostEqual(o["sim"], 0.81)
        # janela do preview (clampada) vira o recorte pedido
        self.assertEqual(item["clip"]["requested"], {"start_s": 8.0, "dur_s": 4.5})
        # conceito so da query gravada na busca
        self.assertEqual(o["query"], "man walking away in the rain")

    def test_preview_bloqueado_nao_baixa(self):
        c = campanha_com_clip(Path(tempfile.mkdtemp()))

        def verdict(sheet, conceito):
            return {"concept_visible": False, "text_in_image": [], "logo_visible": False,
                    "sensitive": "", "best_window": [0, 5]}, None

        with self.assertRaises(SystemExit) as cm:
            asset.download_asset_from_candidate(
                c, "1 Teste", CAND, runner=fake_runner_com_folha([]),
                describer_sheet=fake_describer([]), probe=fake_probe, preview_describer=verdict,
                br_root=Path(tempfile.mkdtemp()))
        self.assertIn("preview", str(cm.exception).lower())

    def test_override_dispensam_preview(self):
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        br = Path(tempfile.mkdtemp())

        def runner(cmd, capture_output=True, text=True, timeout=120):
            return fake_runner_clip(cmd, capture_output, text, timeout)

        def boom(sheet, conceito):
            raise AssertionError("preview nao podia ser chamado com override")

        r = asset.download_asset_from_candidate(
            c, "1 Teste", CAND, runner=runner, describer_sheet=fake_describer([]),
            probe=fake_probe, preview_describer=boom, override_window=(2.0, 6.0), br_root=br)
        man = json.loads(r["manifest"].read_text(encoding="utf-8"))
        self.assertEqual(man["items"][r["sha1"]]["clip"]["requested"], {"start_s": 2.0, "dur_s": 4.0})
        self.assertEqual(man["items"][r["sha1"]]["origin"]["window_source"], "override")

    def test_denylist_bloqueia_from_sem_preview(self):
        """Bloqueante 1 da revisao: excluido na denylist aborta no --from, antes do preview."""
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        br = Path(tempfile.mkdtemp())
        from factories.assets.search import preview as _sp
        prev_root = _sp._root(br)
        prev_root.mkdir(parents=True)
        (prev_root / "index.jsonl").write_text(json.dumps(
            {"video_id": "clipcafe:111", "url": "", "titulo": "", "conceito": "x",
             "veredito": "excluido", "motivo": "texto queimado", "asset_sha12": None,
             "baixado_em": "2026-01-01", "source": "clipcafe"}) + "\n", encoding="utf-8")

        def boom(sheet, conceito):
            raise AssertionError("excluido nao pode gerar preview")

        with self.assertRaises(SystemExit) as cm:
            asset.download_asset_from_candidate(
                c, "1 Teste", CAND, runner=fake_runner_com_folha([]),
                describer_sheet=fake_describer([]), probe=fake_probe, preview_describer=boom, br_root=br)
        self.assertIn("denylist", str(cm.exception))

    def test_conceito_invisivel_nao_denlista(self):
        """Bloqueante 3: conceito invisivel aborta este download SEM denylist permanente."""
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        br = Path(tempfile.mkdtemp())

        def runner(cmd, capture_output=True, text=True, timeout=120):
            return fake_runner_clip(cmd, capture_output, text, timeout)

        def verdict(sheet, conceito):
            return {"concept_visible": False, "text_in_image": [], "logo_visible": False,
                    "sensitive": "", "best_window": [0, 5]}, None

        with self.assertRaises(SystemExit):
            asset.download_asset_from_candidate(
                c, "1 Teste", CAND, runner=runner, describer_sheet=fake_describer([]),
                probe=fake_probe, preview_describer=verdict, br_root=br)
        idx = br / "research-previews" / "index.jsonl"
        if idx.is_file():
            linhas = [json.loads(l) for l in idx.read_text(encoding="utf-8").splitlines() if l.strip()]
            self.assertFalse(any(e.get("veredito") == "excluido" for e in linhas), linhas)
        else:
            self.assertFalse(idx.exists())

    def test_override_fora_dos_limites_erra(self):
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        with self.assertRaises(SystemExit) as cm:
            asset.download_asset_from_candidate(
                c, "1 Teste", CAND, runner=fake_runner_com_folha([]),
                describer_sheet=fake_describer([]), probe=fake_probe, preview_describer=fake_preview_verdict,
                override_window=(38.0, 45.0), br_root=Path(tempfile.mkdtemp()))
        self.assertIn("alem do fim", str(cm.exception))

    def test_skip_preview_sem_janela_erra(self):
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        with self.assertRaises(SystemExit) as cm:
            asset.download_asset_from_candidate(
                c, "1 Teste", CAND, runner=fake_runner_com_folha([]),
                describer_sheet=fake_describer([]), probe=fake_probe, preview_describer=fake_preview_verdict,
                skip_preview=True, br_root=Path(tempfile.mkdtemp()))
        self.assertIn("sem janela", str(cm.exception))

    def test_resolve_candidate_ref_invalida(self):
        for ref in ("clipcafe:../evil", "yt:123", ":123", "clipcafe:"):
            with self.assertRaises(SystemExit):
                asset._resolve_candidate(ref, br_root=Path(tempfile.mkdtemp()))

    def test_validate_cli_combinacoes(self):
        import argparse
        from factories.download.cli import _validate_download_asset_args

        def ns(**kw):
            d = dict(from_ref="", url="", start=None, dur=None, concept="", skip_preview=False)
            d.update(kw)
            return argparse.Namespace(**d)

        _validate_download_asset_args(ns(url="u", start=0, dur=2))          # ok
        _validate_download_asset_args(ns(from_ref="clipcafe:1"))             # ok
        _validate_download_asset_args(ns(from_ref="clipcafe:1", start=0, dur=2))  # ok (override)
        for bad in (ns(from_ref="clipcafe:1", url="u"),
                    ns(url="u"), ns(url="u", start=0), ns(url="u", dur=2),
                    ns(from_ref="clipcafe:1", start=0),
                    ns(), ns(url="u", start=0, dur=2, concept="x")):
            with self.assertRaises(SystemExit):
                _validate_download_asset_args(bad)

    def test_reuso_mesmo_clip_janela(self):
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        br = Path(tempfile.mkdtemp())

        def runner(cmd, capture_output=True, text=True, timeout=120):
            return fake_runner_clip(cmd, capture_output, text, timeout)

        r1 = asset.download_asset_from_candidate(
            c, "1 Teste", CAND, runner=runner, describer_sheet=fake_describer([]),
            probe=fake_probe, preview_describer=fake_preview_verdict, br_root=br)
        r2 = asset.download_asset_from_candidate(
            c, "1 Teste", CAND, runner=runner, describer_sheet=fake_describer([]),
            probe=fake_probe, preview_describer=fake_preview_verdict, br_root=br)
        self.assertEqual(r1["sha1"], r2["sha1"])
        self.assertTrue(r2["reutilizado"])


if __name__ == "__main__":
    unittest.main()
