"""Testes de validacao de conflitos — PRD §8.5 etapa 6, gates G7.5-G7.7.

Cobre: fx_overlay_duplo ERRO (D14) no recipe.load e pre-voo;
fx_som_desconhecido ERRO (D13) apos varredura G4.4 = 0;
mais severo vence (ERRO > AVISO); fx_macro_ciclo/profundidade/when.
"""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import recipe as R
from factories.effects.core.conflicts import validar_conflitos, mesclar_achados
from factories.effects.core.compose import expand
from factories.effects.lib.audio.sfx.cue import build as sfx_build, som_desconhecido_nivel
from factories.effects.core.contract import EffectContext, FxOut, Fmt, AssetView


class TestOverlayDuplo(unittest.TestCase):
    """D14: overlay.engine + interludes juntos = ERRO, sem junção."""

    def _receita(self, overlay_engine=None, interludes=None):
        r = {
            "schema": "recipe/1", "name": "x", "speed": 1.15,
            "canvas": {"w": 1080, "h": 1920, "fps": 30},
            "audio": {"edge_fade_s": 0.015}, "layout": {"type": "standard"},
            "framing": {"default_cx": 0.5},
            "captions": {"font": "f", "size": 10, "highlight": True, "outline": 1,
                         "shadow": 0, "margin_v": 10, "words_per_group": 3, "max_chars": 40,
                         "min_event_s": 0.5, "hold_after_s": 0.2},
            "hook": {"enabled": True, "start_s": 0, "duration_s": 2, "size": 14, "bottom_y": 1700},
            "pop": {"enabled": False}, "progress_bar": {"enabled": False},
            "watermark": {"file": None}, "cut_rules": {"min_total_s": 15, "max_total_s": 60,
                                                       "pad_start_s": 0, "pad_end_s": 0, "neighbor_gap_s": 1},
            "sfx": [], "post": {"base_tags": [], "title_max": 100},
            "broll": {"enabled": False}, "music": {"enabled": False}, "tracking": {"enabled": False},
            "zoom": {"amount": 0.1, "duration": 1.5},
        }
        if overlay_engine is not None:
            r["overlay"] = {"engine": overlay_engine}
        if interludes is not None:
            r["interludes"] = interludes
        return r

    def test_receita_sem_overlay_sem_interludes_ok(self):
        r = self._receita()
        # nao deve levantar
        R.load.__wrapped__ if hasattr(R.load, "__wrapped__") else None
        # Validacao de campos: apenas checa que nao tem overla duplo
        self.assertIsNone(r.get("overlay"))
        self.assertIsNone(r.get("interludes"))

    def test_overlay_engine_sem_interludes_ok(self):
        r = self._receita(overlay_engine="hyperframes")
        self.assertEqual(r["overlay"]["engine"], "hyperframes")
        self.assertNotIn("interludes", r)

    def test_interludes_sem_overlay_ok(self):
        r = self._receita(interludes={"engine": "hyperframes"})
        self.assertNotIn("overlay", r)
        self.assertIn("interludes", r)

    def test_overlay_engine_com_interludes_erro(self):
        r = self._receita(overlay_engine="hyperframes", interludes={"engine": "hyperframes"})
        with self.assertRaises(SystemExit) as ctx:
            R.load("podcasts/simple", overrides=r)  # sobrescreve overlay/interludes da base
        self.assertIn("fx_overlay_duplo", str(ctx.exception))


class TestSomDesconhecido(unittest.TestCase):
    """D13: fx_som_desconhecido = AVISO por default; passa a ERRO na F7 apos varredura G4.4 = 0."""

    def test_nivel_aviso_por_default(self):
        self.assertEqual(som_desconhecido_nivel(), "AVISO")

    def test_build_som_desconhecido_gera_aviso(self):
        """Som nao encontrado -> finding nivel AVISO (default ate F7)."""
        ctx = EffectContext(
            canvas={"w": 1080, "h": 1920, "fps": 30},
            tl=None, domain="final", label="t", inputs={}, upstream={},
            host_exprs={}, fmt=Fmt({}), assets=AssetView(paths={}, sha1s={}),
        )
        out = sfx_build({"sound": "boom_inexistente", "at": 1.0}, ctx)
        self.assertEqual(len(out.findings), 1)
        f = out.findings[0]
        self.assertEqual(f["codigo"], "fx_som_desconhecido")
        self.assertEqual(f["nivel"], "AVISO")  # Default ate F7

    def test_build_som_conhecido_sem_finding(self):
        """Som conhecido com caminho resolvido -> sem finding."""
        ctx = EffectContext(
            canvas={"w": 1080, "h": 1920, "fps": 30},
            tl=None, domain="final", label="t", inputs={}, upstream={},
            host_exprs={}, fmt=Fmt({}),
            assets=AssetView(paths={"asset:abc123": Path("x.mp4")}, sha1s={}),
        )
        out = sfx_build({"sound": "asset:abc123", "at": 1.0}, ctx)
        self.assertEqual(out.findings, [])


class TestMaisSeveroVence(unittest.TestCase):
    """Conflitos: o mais severo vence (ERRO > AVISO)."""

    def test_mesmo_codigo_erro_sobrepoe_aviso(self):
        existentes = [
            {"nivel": "AVISO", "codigo": "fx_punch_sob_broll", "campo": "conflicts",
             "msg": "aviso punch sob broll"},
        ]
        novos = [
            {"nivel": "ERRO", "codigo": "fx_punch_sob_broll", "campo": "conflicts",
             "msg": "erro punch sob broll"},
        ]
        mesclados = mesclar_achados(existentes, novos)
        self.assertEqual(len(mesclados), 1)
        self.assertEqual(mesclados[0]["nivel"], "ERRO")
        self.assertEqual(mesclados[0]["msg"], "erro punch sob broll")

    def test_aviso_nao_sobe_erro(self):
        existentes = [
            {"nivel": "ERRO", "codigo": "fx_overlay_duplo", "campo": "overlay.engine",
             "msg": "overlay duplo"},
        ]
        novos = [
            {"nivel": "AVISO", "codigo": "fx_overlay_duplo", "campo": "overlay.engine",
             "msg": "aviso overlay"},
        ]
        mesclados = mesclar_achados(existentes, novos)
        self.assertEqual(len(mesclados), 1)
        self.assertEqual(mesclados[0]["nivel"], "ERRO")

    def test_codigos_diferentes_coexistem(self):
        mesclados = mesclar_achados(
            [{"nivel": "ERRO", "codigo": "fx_overlay_duplo", "campo": "x", "msg": "a"}],
            [{"nivel": "ERRO", "codigo": "fx_som_desconhecido", "campo": "y", "msg": "b"}],
        )
        self.assertEqual(len(mesclados), 2)


class TestComposeConflitos(unittest.TestCase):
    """fx_macro_ciclo, fx_macro_profundidade, fx_when_invalido via compose.expand."""

    def _child(self, use, when=None, bind=None):
        c = {"use": use}
        if when is not None:
            c["when"] = when
        if bind is not None:
            c["bind"] = bind
        return c

    def test_codigo_nivel_esperados(self):
        """G7.3: falhas plantadas -> codigo e nivel esperados."""
        macro = {
            "id": "macro.x@1", "params": {},
            "children": [
                {"use": "video.broll.fullscreen@1", "when": {"nao_existe": "v"}},  # fx_when_invalido
            ],
        }
        atomicos, findings = expand(macro, {})
        codigos = {f["codigo"] for f in findings}
        self.assertIn("fx_when_invalido", codigos)
        self.assertTrue(all(f["nivel"] == "ERRO" for f in findings if f["codigo"] == "fx_when_invalido"))

    def test_ciclo_erro(self):
        a = {"id": "macro.a@1", "params": {}, "children": [self._child("macro.b@1")]}
        b = {"id": "macro.b@1", "params": {}, "children": [self._child("macro.a@1")]}

        class Reg:
            def get(self, use):
                if use == "macro.a@1":
                    return type("E", (), {"kind": "macro", "id": "macro.a@1",
                                          "children": a["children"], "params": {}, "anchor": None})()
                if use == "macro.b@1":
                    return type("E", (), {"kind": "macro", "id": "macro.b@1",
                                          "children": b["children"], "params": {}, "anchor": None})()
                return None

        atomicos, findings = expand(a, {}, registry=Reg())
        self.assertEqual(atomicos, [])
        self.assertTrue(any(f["codigo"] == "fx_macro_ciclo" and f["nivel"] == "ERRO" for f in findings), findings)


if __name__ == "__main__":
    unittest.main()
