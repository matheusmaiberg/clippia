"""Task 3: confirmar asset + encaixar no slot (gate determinístico, duas etapas)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.cliplayout import episode_assets_dir, episode_manifest_dir, version_dir  # noqa: E402
from factories.edit import broll_fit as BF  # noqa: E402
from factories.edit import broll_plan as BP  # noqa: E402


SHA = "a" * 40


def item_base(*, human_reviewed=None, read_by="visao x", ai_generated=False, sensitive="",
              license_="third-party", duration_s=10.0, file="x.mp4"):
    it = {"file": file, "sha1": SHA, "duration_s": duration_s,
          "defaults": {"license": license_, "ai_generated": ai_generated},
          "visual": {"description": "ring", "tags": [], "read_by": read_by, "sensitive": sensitive}}
    if human_reviewed is not None:
        it["human_reviewed"] = human_reviewed
    return it


class FakeCampaign:
    def __init__(self, root: Path):
        self.root = root
        self.name = "fake"

    def episode_id(self, ep=""):
        return str(ep or "")


class MotivoEncaixe(unittest.TestCase):
    def test_sem_confirmacao_humana_nao_encaixa(self):
        item = item_base(human_reviewed=None, read_by="visao x")
        self.assertEqual(BF.motivo_encaixe(item, True, 2.0), "nao_confirmado")

    def test_sensitive_e_ia_negam_com_motivo(self):
        self.assertEqual(BF.motivo_encaixe({**item_base(human_reviewed={"by": "o"}), "visual": {"sensitive": "logo"}}, True, 2.0), "sensivel")
        self.assertEqual(BF.motivo_encaixe(item_base(human_reviewed={"by": "o"}, ai_generated=True), True, 2.0), "ia")

    def test_human_reviewed_true_puro_e_nao_confirmado(self):
        item = item_base(human_reviewed=True)
        self.assertEqual(BF.motivo_encaixe(item, True, 2.0), "nao_confirmado")

    def test_cada_motivo_na_ordem_do_gate(self):
        ok = item_base(human_reviewed={"by": "o"})
        self.assertIsNone(BF.motivo_encaixe(ok, True, 2.0))
        self.assertEqual(BF.motivo_encaixe(None, False, 2.0), "arquivo_ausente")
        self.assertEqual(BF.motivo_encaixe(None, True, 2.0), "sem_manifesto")
        self.assertEqual(BF.motivo_encaixe(item_base(human_reviewed={"by": "o"}, ai_generated=None), True, 2.0), "ia")
        self.assertEqual(BF.motivo_encaixe(item_base(human_reviewed={"by": "o"}, license_="unknown"), True, 2.0), "licenca_desconhecida")
        self.assertEqual(BF.motivo_encaixe(item_base(human_reviewed={"by": "o"}, license_=None), True, 2.0), "licenca_desconhecida")
        self.assertEqual(BF.motivo_encaixe(ok, True, 11.0), "duracao_incoerente")
        self.assertEqual(BF.motivo_encaixe(ok, True, -1.0), "duracao_incoerente")


class EncaixarEConfirmar(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.root = Path(self._t.name)
        self.c = FakeCampaign(self.root)
        self.clip = self.root / "cortes" / "001 Teste"
        self.vdir = version_dir(self.clip, "")
        self.vdir.mkdir(parents=True, exist_ok=True)
        self.md = self.vdir / BP.NOME
        rows = [
            {"n": 1, "inicio": 3.0, "fim": 5.0, "palavra": "Canelo", "mostrar": "ring", "busca": "canelo ring",
             "arquivo": None, "src_start": None, "status": "pendente"},
            {"n": 2, "inicio": 8.0, "fim": 10.0, "palavra": "belt", "mostrar": "belt", "busca": "belt",
             "arquivo": "outro.mp4", "src_start": 1.0, "status": "ok"},
        ]
        self.md.write_text(BP.render(rows, "# Plano de B-roll - teste"), encoding="utf-8")
        self.broll_dir = episode_assets_dir(self.root, "ep1") / "broll"
        self.broll_dir.mkdir(parents=True, exist_ok=True)
        (self.broll_dir / "x.mp4").write_bytes(b"video-x")
        mdir = episode_manifest_dir(self.root, "ep1")
        mdir.mkdir(parents=True, exist_ok=True)
        self.manifest = mdir / "manifesto.json"
        self.manifest.write_text(json.dumps({
            "schema": "episode-assets/2", "episode": "ep1",
            "items": {SHA: item_base(human_reviewed={"by": "op", "at": "2026-12-18"})},
        }), encoding="utf-8")

    def tearDown(self):
        self._t.cleanup()

    def test_encaixe_so_toca_arquivo_src_e_status(self):
        antes = self.md.read_text(encoding="utf-8")
        res = BF.encaixar(self.c, self.clip, "", 1, SHA, "ep1", src_start=2.0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["arquivo"], "x.mp4")
        depois_header, depois = BP.parse_doc(self.md.read_text(encoding="utf-8"))
        _, originais = BP.parse_doc(antes)
        self.assertEqual(depois_header, antes.split("| n |")[0].rstrip("\n\n"))
        self.assertEqual([(r["inicio"], r["fim"], r["palavra"]) for r in depois],
                         [(r["inicio"], r["fim"], r["palavra"]) for r in originais])
        self.assertEqual((depois[0]["arquivo"], depois[0]["src_start"], depois[0]["status"]),
                         ("x.mp4", 2.0, "ok"))
        self.assertEqual((depois[1]["arquivo"], depois[1]["src_start"], depois[1]["status"]),
                         ("outro.mp4", 1.0, "ok"))

    def test_recusa_sem_confirmacao_nao_escreve_nada(self):
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        del m["items"][SHA]["human_reviewed"]
        self.manifest.write_text(json.dumps(m), encoding="utf-8")
        antes = self.md.read_text(encoding="utf-8")
        with self.assertRaises(SystemExit) as cm:
            BF.encaixar(self.c, self.clip, "", 1, SHA, "ep1")
        self.assertIn("nao_confirmado", str(cm.exception))
        self.assertEqual(self.md.read_text(encoding="utf-8"), antes)

    def test_confirmar_grava_marcador_sem_inventar_licenca_ia(self):
        m = json.loads(self.manifest.read_text(encoding="utf-8"))
        del m["items"][SHA]["human_reviewed"]
        m["items"][SHA]["defaults"]["ai_generated"] = None
        self.manifest.write_text(json.dumps(m), encoding="utf-8")
        out = BF.confirmar_asset(self.root, "ep1", SHA, "op")
        self.assertEqual(out["human_reviewed"]["by"], "op")
        self.assertTrue(out["human_reviewed"]["at"])
        depois = json.loads(self.manifest.read_text(encoding="utf-8"))["items"][SHA]
        self.assertEqual(depois["human_reviewed"]["by"], "op")
        self.assertIsNone(depois["defaults"]["ai_generated"])          # nunca inventa não-IA
        # e daí encaixa (motivo vira outro gate, não nao_confirmado)
        self.assertNotEqual(BF.motivo_encaixe(depois, True, 2.0), "nao_confirmado")


if __name__ == "__main__":
    unittest.main()
