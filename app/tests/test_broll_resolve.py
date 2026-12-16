"""PRD-3 F1: contrato único de integração (RF2/RF4/RF5) — precedência `spec_efetivo`, resolver em
dois modos, montar sem preservar legado, guarda do graph (path absoluto ok, `asset:` cru = ERRO)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import broll_resolve as BR  # noqa: E402
from factories.edit import graph  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402
from factories.effects.core.contract import AssetView  # noqa: E402

PLANO = [{"file": "asset:abc123def456", "start": 10.0, "end": 12.0, "src_start": 1.0, "termo": "plano"}]
MANUAL = [{"file": "manual.mp4", "start": 5.0, "end": 7.0, "src_start": 0.0}]


class SpecEfetivo(unittest.TestCase):
    def test_manual_no_spec_ativo_vence_com_aviso(self):
        spec_ef, ach = BR.spec_efetivo({"broll": MANUAL}, PLANO)
        self.assertEqual(spec_ef["broll"], MANUAL)
        self.assertEqual([(f["nivel"], f["codigo"]) for f in ach], [("AVISO", "broll_plano_ignorado")])

    def test_preservado_sem_origem_perde_para_o_plano(self):
        spec_ef, ach = BR.spec_efetivo({"broll": MANUAL}, PLANO, origem="preservado")
        self.assertEqual(spec_ef["broll"], PLANO)
        self.assertEqual(ach, [])

    def test_preservado_com_origem_manual_vence(self):
        manual = [{**MANUAL[0], "origem": "manual"}]
        spec_ef, ach = BR.spec_efetivo({"broll": manual}, PLANO, origem="preservado")
        self.assertEqual(spec_ef["broll"], manual)
        self.assertEqual([f["codigo"] for f in ach], ["broll_plano_ignorado"])

    def test_sem_broll_no_spec_o_plano_manda_e_sem_plano_nada_muda(self):
        spec_ef, _ = BR.spec_efetivo({}, PLANO)
        self.assertEqual(spec_ef["broll"], PLANO)
        spec_ef, _ = BR.spec_efetivo({"broll": MANUAL}, None)
        self.assertEqual(spec_ef["broll"], MANUAL)

    def test_itens_preservaveis_so_autorais(self):
        itens = [MANUAL[0], {**MANUAL[0], "origem": "manual"}, {**MANUAL[0], "origem": "ia"}]
        self.assertEqual(BR.itens_preservaveis(itens), [itens[1]])
        self.assertEqual(BR.itens_preservaveis(None), [])


class Resolver(unittest.TestCase):
    def test_modo_findings_nao_levanta_e_resolve_absoluto(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "ok.mp4").write_bytes(b"v")
            itens, ach = BR.resolver(
                [{"file": str(d / "ok.mp4"), "start": 1.0, "end": 2.0},
                 {"file": str(d / "sumiu.mp4"), "start": 3.0, "end": 4.0},
                 {"file": "asset:inexistente", "start": 5.0, "end": 6.0}],
                resolve=lambda n: (_ for _ in ()).throw(SystemExit("asset nao encontrado")) if n.startswith("asset:") else Path(n))
            self.assertEqual(itens[0]["file"], str(d / "ok.mp4"))
            self.assertEqual([f["codigo"] for f in ach], ["broll_ausente", "broll_ausente"])
            self.assertTrue(all(f["nivel"] == "ERRO" for f in ach))

    def test_sem_resolve_so_repassa_achados(self):
        itens, ach = BR.resolver(MANUAL, achados=[{"nivel": "ERRO", "codigo": "broll_pendente", "t": 0.0, "msg": "x"}])
        self.assertEqual(itens, MANUAL)
        self.assertEqual([f["codigo"] for f in ach], ["broll_pendente"])


class ContratoGraph(unittest.TestCase):
    def _layer(self, file_ref):
        recipe = {"name": "fixture", "canvas": {"w": 1080, "h": 1920, "fps": 30, "source_w": 1080},
                  "broll": {"enabled": True}}
        tl = Timeline([(0, 40)])
        broll = [{"file": file_ref, "start": 5.0, "end": 7.0, "src_start": 0.0}]
        assets = AssetView(paths={file_ref: Path(file_ref)}, sha1s={})
        return graph._broll_layer(recipe, tl, broll, 1, "base", assets=assets)

    def test_asset_cru_e_path_relativo_sao_erro_nomeado(self):
        for ref in ("asset:abc123def456", "broll.mp4", "assets/broll.mp4"):
            with self.assertRaises(SystemExit) as cm:
                self._layer(ref)
            self.assertIn("contrato do graph", str(cm.exception), ref)

    def test_windows_absoluto_passa(self):
        fg, inputs, last = self._layer("C:/videos/broll.mp4")
        self.assertEqual(last, "bo0")
        self.assertIn("C:/videos/broll.mp4", str(inputs))

    def test_posix_absoluto_passa(self):
        fg, inputs, last = self._layer("/tmp/broll.mp4")
        self.assertEqual(last, "bo0")


if __name__ == "__main__":
    unittest.main()
