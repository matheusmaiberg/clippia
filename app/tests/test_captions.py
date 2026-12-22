"""Captions: legenda automática do YouTube (json3) -> <ep>.yt.json provisório no schema do Whisper."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import Campaign  # noqa: E402
from core.sources import load as fontes_load  # noqa: E402
from factories.stages import captions  # noqa: E402
from factories.stages.units import build_units  # noqa: E402

DOC = {"events": [
    {"tStartMs": 0, "dDurationMs": 9000, "segs": []},
    {"tStartMs": 79, "dDurationMs": 3520, "segs": [
        {"utf8": "Peter"}, {"utf8": " Yan", "tOffsetMs": 201}, {"utf8": " is", "tOffsetMs": 440}]},
    {"tStartMs": 2109, "dDurationMs": 1490, "aAppend": 1, "segs": [{"utf8": "\n"}]},
    {"tStartMs": 2119, "dDurationMs": 2520, "segs": [
        {"utf8": ">> best"}, {"utf8": " fighter.", "tOffsetMs": 520}]},
    {"tStartMs": 9000, "dDurationMs": 1000, "segs": [
        {"utf8": "much"}, {"utf8": " later", "tOffsetMs": 300}]},
]}


def fake_runner_ok(calls, doc):
    def run(cmd, **kw):
        calls.append(cmd)
        lang = cmd[cmd.index("--sub-langs") + 1]
        out = Path(str(cmd[cmd.index("-o") + 1]).replace("%(ext)s", f"{lang}.json3"))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(doc), encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    return run


def fake_runner_sem_legenda(calls):
    def run(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout="", stderr="no subtitles")
    return run


class CaptionsTests(unittest.TestCase):
    def test_converte_sem_marcador_e_com_tempos_monotonicos(self):
        conv = captions.converter(DOC, video_id="abc123", lang="en-orig", fetched_at="2026-12-19T16:00:00-03:00")
        words = [w for s in conv["segments"] for w in s["words"]]
        self.assertEqual([w["w"] for w in words],
                         ["Peter", "Yan", "is", "best", "fighter.", "much", "later"])
        self.assertEqual(words[0]["s"], 0.079)
        self.assertEqual(words[-1]["e"], 10.0)
        self.assertTrue(all(w["e"] > w["s"] for w in words))
        self.assertTrue(all(b["s"] >= a["s"] for a, b in zip(words, words[1:])))
        self.assertEqual(conv["source"], "youtube-auto")
        self.assertEqual(conv["duration"], 10.0)
        # gap grande quebra em 2 segmentos
        self.assertEqual(len(conv["segments"]), 2)

    def test_units_aceita_o_documento_convertido(self):
        conv = captions.converter(DOC, video_id="abc123", lang="en-orig")
        units = build_units(conv, max_dur=12.0, gap=0.7, min_words=4)
        self.assertTrue(any(u["text"] == "Peter Yan is best fighter." for u in units))

    def test_run_baixa_grava_e_depois_usa_cache(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            c = SimpleNamespace(transcricao=root / "transcricao", cache_dir=root / "cache")
            calls = []
            r = captions.run(c, "ep001", "https://www.youtube.com/watch?v=4WM8wqQEEQw",
                             runner=fake_runner_ok(calls, DOC))
            self.assertFalse(r["cache"])
            self.assertEqual(r["palavras"], 7)
            self.assertEqual(r["lang"], "en-orig")
            self.assertTrue(r["arquivo"].exists())
            self.assertTrue(r["txt"].exists())
            n = len(calls)
            r2 = captions.run(c, "ep001", "https://www.youtube.com/watch?v=4WM8wqQEEQw",
                              runner=fake_runner_ok(calls, DOC))
            self.assertTrue(r2["cache"])
            self.assertEqual(len(calls), n)

    def test_yt_dlp_sem_proxy_e_com_js_runtime(self):
        # Mesmo root cause do download: proxy do ambiente -> player API 403,
        # yt-dlp não acha formato/legendas; node resolve os JS challenges.
        import os
        from unittest import mock

        seen = []
        base = fake_runner_ok([], DOC)

        def run(cmd, **kw):
            seen.append((cmd, kw))
            return base(cmd, **kw)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            c = SimpleNamespace(transcricao=root / "transcricao", cache_dir=root / "cache")
            with mock.patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1"}), \
                    mock.patch.object(captions.shutil, "which", return_value=r"C:\node\node.exe"):
                captions.run(c, "ep001", "https://www.youtube.com/watch?v=4WM8wqQEEQw", runner=run)
        cmd, kw = seen[0]
        self.assertEqual(cmd[cmd.index("--js-runtimes") + 1], "node")
        self.assertNotIn("HTTP_PROXY", kw.get("env") or {})

    def test_run_sem_legendas_falha_claro(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            c = SimpleNamespace(transcricao=root / "transcricao", cache_dir=root / "cache")
            with self.assertRaises(SystemExit) as cm:
                captions.run(c, "ep001", "https://www.youtube.com/watch?v=4WM8wqQEEQw",
                             runner=fake_runner_sem_legenda([]))
            self.assertIn("sem legendas automáticas", str(cm.exception))

    def test_units_for_plataforma_primeiro_whisper_reserva(self):
        from core.units_index import platform_transcript_path, units_for
        import factories.stages  # noqa: F401  (registra o estágio units)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            c = Campaign(root=root)
            tr = c.transcricao
            tr.mkdir(parents=True, exist_ok=True)
            conv = captions.converter(DOC, video_id="abc123", lang="en-orig")
            (tr / "ep001.yt.json").write_text(json.dumps(conv), encoding="utf-8")
            (tr / "ep001.json").write_text(json.dumps(conv), encoding="utf-8")
            # plataforma vence mesmo com a oficial presente (velocidade)
            self.assertEqual(platform_transcript_path(c, "ep001").name, "ep001.yt.json")
            _, idx = units_for(c, "ep001")
            self.assertTrue(any(u.text == "Peter Yan is best fighter." for u in idx.units))
            (tr / "ep001.yt.json").unlink()
            self.assertEqual(platform_transcript_path(c, "ep001").name, "ep001.json")

    def test_srt_vira_palavras_no_schema(self):
        srt = ("1\n00:00:00,000 --> 00:00:02,000\nHe was eleven years old\n\n"
               "2\n00:00:03,000 --> 00:00:05,500\nsparring <i>Henry</i> Cejudo.\n")
        conv = captions.converter_srt(srt, video_id="2962393040", lang="en")
        words = [w for s in conv["segments"] for w in s["words"]]
        self.assertEqual([w["w"] for w in words],
                         ["He", "was", "eleven", "years", "old", "sparring", "Henry", "Cejudo."])
        self.assertTrue(all(w["e"] > w["s"] for w in words))
        self.assertEqual(conv["source"], "twitch-srt")
        self.assertEqual(conv["duration"], 5.5)

    def test_run_twitch_baixa_srt_e_grava_tw(self):
        def fake_runner_srt(cmd, **kw):
            out = Path(str(cmd[cmd.index("-o") + 1]).replace("%(ext)s", "en.srt"))
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text("1\n00:00:01,000 --> 00:00:03,000\nHello Twitch world\n", encoding="utf-8")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            c = SimpleNamespace(transcricao=root / "transcricao", cache_dir=root / "cache")
            r = captions.run(c, "ep009", "https://www.twitch.tv/videos/2962393040", runner=fake_runner_srt)
            self.assertEqual(Path(r["arquivo"]).name, "ep009.tw.json")
            self.assertEqual(r["plataforma"], "twitch")
            self.assertEqual(r["palavras"], 3)

    def test_fontes_carrega_url(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "documentos").mkdir(parents=True)
            (root / "documentos" / "fontes.yaml").write_text(
                "fontes:\n  ep001:\n    arquivo: raw.mp4\n    tipo: download\n"
                "    url: \"https://www.youtube.com/watch?v=4WM8wqQEEQw\"\n", encoding="utf-8")
            f = fontes_load(Campaign(root=root))[0]
            self.assertEqual(f.url, "https://www.youtube.com/watch?v=4WM8wqQEEQw")


if __name__ == "__main__":
    unittest.main()
