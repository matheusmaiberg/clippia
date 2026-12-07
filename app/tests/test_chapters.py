"""T1.3: capítulos do episódio (YouTube UTF-16 -> episode_map -> janelas fixas de 120 s)."""
from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import chapters  # noqa: E402
from core.contracts import UnitIndex  # noqa: E402
from core.paths import Campaign  # noqa: E402


class ChaptersTests(unittest.TestCase):
    def test_youtube_le_utf16_com_bom_e_ordena(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".clippia").mkdir()
            doc = {"chapters": [{"title": "B", "start_time": 60, "end_time": 200},
                                {"title": "A", "start_time": 0, "end_time": 90}]}
            (root / ".clippia" / "yt_raw.json").write_text(json.dumps(doc), encoding="utf-16")
            got = chapters.load(Campaign(root=root))
        self.assertEqual([c["title"] for c in got], ["A", "B"])
        # o fim do capítulo A é truncado no começo do B (sem sobreposição)
        self.assertEqual((got[0]["start"], got[0]["end"]), (0.0, 60.0))
        self.assertEqual((got[1]["start"], got[1]["end"]), (60.0, 200.0))

    def test_sem_yt_usa_janelas_fixas_de_120s(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "transcricao").mkdir()
            (root / "transcricao" / "yt_meta.json").write_text(json.dumps({"duration": 300}), encoding="utf-8")
            got = chapters.load(Campaign(root=root), "ep")
        self.assertEqual([(c["start"], c["end"]) for c in got], [(0.0, 120.0), (120.0, 240.0), (240.0, 300.0)])

    def test_episode_map_quando_nao_ha_youtube(self):
        units = {"schema": "units/1", "source_sha1": "x", "params": {}, "units": [
            {"uid": "u0000", "w0": 0, "w1": 1, "start": 0.0, "end": 30.0, "text": "a"},
            {"uid": "u0001", "w0": 1, "w1": 2, "start": 30.0, "end": 70.0, "text": "b"},
        ]}
        idx = UnitIndex.from_doc(units)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            run = root / ".clippia" / "runs" / "20261207-000000_swarm"
            run.mkdir(parents=True)
            (run / "episode_map.json").write_text(json.dumps({"data": {"chapters": [
                {"title": "primeiro", "u_start": "u0000", "u_end": "u0000"},
                {"title": "segundo", "u_start": "u0001", "u_end": "u0001"}]}}), encoding="utf-8")
            with mock.patch("core.units_index.units_for", return_value=(types.SimpleNamespace(key="k"), idx)):
                got = chapters.load(Campaign(root=root), "ep")
        self.assertEqual(got, [{"title": "primeiro", "start": 0.0, "end": 30.0},
                               {"title": "segundo", "start": 30.0, "end": 70.0}])

    def test_benavidez_tem_os_20_capitulos_do_youtube(self):
        try:
            c = Campaign.find("david-benavidez")
        except SystemExit:
            self.skipTest("campanha david-benavidez não está nesta máquina")
        got = chapters.load(c, "benavidez")
        self.assertEqual(len(got), 20)
        self.assertEqual(got[0], {"title": "Intro", "start": 0.0, "end": 53.0})
        self.assertEqual(got[-1]["end"], 1484.0)


if __name__ == "__main__":
    unittest.main()
