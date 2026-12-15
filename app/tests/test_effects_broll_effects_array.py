"""`effects[]` da receita declara o B-roll sem mudar um byte do filtro (opção A da H2).

A identidade do efeito vem de `recipe["effects"]`; params e formatos continuam
derivados de `recipe["broll"]` e do item do clip, então o filtro é idêntico ao
caminho de fallback (receita sem `effects[]`).
"""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import graph, recipe as recipe_mod
from factories.edit.timeline import Timeline
from factories.effects.core.contract import AssetView


def _tl(recipe: dict) -> Timeline:
    return Timeline(segments=[(0.0, 8.0)], speed=float(recipe.get("speed", 1.0)))


def _broll_item() -> dict:
    return {"file": "C:/assets/broll.mp4", "src_start": 1.25, "start": 2.0, "end": 4.0}


def _assets(item: dict) -> AssetView:
    p = Path(item["file"])
    return AssetView(paths={item["file"]: p})


def _layer(recipe: dict, item: dict):
    return graph._broll_layer(recipe, _tl(recipe), [item], 1, "bg", assets=_assets(item))


class TestBrollEffectsArray(unittest.TestCase):
    def test_effects_array_resolve_o_broll_fullscreen(self):
        r = {"effects": [{"id": "broll-smooth", "use": "video.broll.fullscreen@1"}]}
        eff = graph._broll_effect_from_effects(graph.get_registry(), r["effects"])
        self.assertIsNotNone(eff)
        self.assertEqual(eff.id, "video.broll.fullscreen@1")

    def test_macro_que_expande_para_fullscreen_tambem_serve(self):
        r = {"effects": [{"id": "broll-smooth", "use": "macro.broll.smooth@1"}]}
        eff = graph._broll_effect_from_effects(graph.get_registry(), r["effects"])
        self.assertIsNotNone(eff)
        self.assertEqual(eff.id, "video.broll.fullscreen@1")

    def test_filtro_com_effects_igual_ao_fallback(self):
        item = _broll_item()
        base = recipe_mod.load("podcasts/cheio/limpa")
        com = dict(base)
        sem = {k: v for k, v in base.items() if k != "effects"}
        self.assertTrue(com.get("effects"), "receita plus deve declarar effects[]")

        fg_com, inputs_com, last_com = _layer(com, item)
        fg_sem, inputs_sem, last_sem = _layer(sem, item)

        self.assertEqual(fg_com, fg_sem)
        self.assertEqual(inputs_com, inputs_sem)
        self.assertEqual(last_com, last_sem)
        self.assertTrue(fg_com)

    def test_effects_com_macro_igual_ao_fallback(self):
        item = _broll_item()
        base = recipe_mod.load("podcasts/cheio/limpa")
        sem = {k: v for k, v in base.items() if k != "effects"}
        com_macro = {**sem, "effects": [{"id": "broll-smooth", "use": "macro.broll.smooth@1"}]}

        self.assertEqual(_layer(com_macro, item), _layer(sem, item))

    def test_preflight_e_render_leem_o_mesmo_effects(self):
        """G-FONTE: o efeito que o pré-voo considera ativo (`ativos_do_clip`) é o que o render usa no B-roll."""
        from factories.effects.core import conflicts as CF
        base = recipe_mod.load("podcasts/cheio/limpa")
        spec = {"id": "C01", "segments": [[0.0, 10.0]], "broll": [_broll_item()]}
        reg = graph.get_registry()
        ativos = [a["id"] for a in CF.ativos_do_clip(spec, reg, base) if a.get("slot") == "V20"]
        render_eff = graph._broll_effect_from_effects(reg, base.get("effects"))
        self.assertEqual(ativos, [render_eff.id])


if __name__ == "__main__":
    unittest.main()
