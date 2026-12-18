"""Testes do comportamento de `defaults` de receita na campanha (campanha.json).

Precedência: recipe < campaign defaults < spec.overrides.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import campaign_cfg  # noqa: E402
from core.paths import Campaign  # noqa: E402
from core.policy import FilePolicy, campaign_defaults, merge_recipe_overrides  # noqa: E402


class CampaignDefaultsPolicyTests(unittest.TestCase):
    def test_filepolicy_le_defaults_dict(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "campanha.json").write_text(json.dumps({
                "t_min": 0,
                "defaults": {
                    "layout": {"type": "split", "webcam_top": 0.62},
                    "music": {"enabled": False},
                },
            }), encoding="utf-8")
            p = FilePolicy().load(Campaign(root=root))
        self.assertEqual(p.defaults, {
            "layout": {"type": "split", "webcam_top": 0.62},
            "music": {"enabled": False},
        })

    def test_filepolicy_defaults_ausente_vazio(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "campanha.json").write_text(json.dumps({"t_min": 1}), encoding="utf-8")
            p = FilePolicy().load(Campaign(root=root))
        self.assertEqual(p.defaults, {})

    def test_filepolicy_defaults_nao_dict_ignorado(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "campanha.json").write_text(json.dumps({"defaults": ["x"]}), encoding="utf-8")
            p = FilePolicy().load(Campaign(root=root))
        self.assertEqual(p.defaults, {})

    def test_campaign_defaults_helper(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "campanha.json").write_text(json.dumps({"defaults": {"speed": 1.1}}), encoding="utf-8")
            self.assertEqual(campaign_defaults(Campaign(root=root)), {"speed": 1.1})

    def test_campaign_cfg_expoe_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".clippia").mkdir()
            (root / ".clippia" / "campanha.json").write_text(json.dumps({
                "defaults": {"color_grade": {"enabled": True, "preset": "warm"}},
            }), encoding="utf-8")
            cfg = campaign_cfg.load(Campaign(root=root))
        self.assertEqual(cfg["defaults"], {"color_grade": {"enabled": True, "preset": "warm"}})

    def test_campaign_cfg_defaults_ausente_padrao_vazio(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".clippia").mkdir()
            (root / ".clippia" / "campanha.json").write_text(json.dumps({"t_min": 0}), encoding="utf-8")
            cfg = campaign_cfg.load(Campaign(root=root))
        self.assertEqual(cfg["defaults"], {})


class MergeRecipeOverridesTests(unittest.TestCase):
    def test_precedencia_defaults_depois_spec_vence(self):
        # recipe é a base (aplicado por recipe.load); aqui testamos defaults < spec.overrides
        merged = merge_recipe_overrides(
            {"layout": {"type": "split", "webcam_top": 0.60}, "speed": 1.0},
            {"layout": {"webcam_top": 0.55}},
        )
        self.assertEqual(merged, {"layout": {"type": "split", "webcam_top": 0.55}, "speed": 1.0})

    def test_defaults_vazio_nao_muda_overrides(self):
        self.assertEqual(merge_recipe_overrides({}, {"speed": 1.1}), {"speed": 1.1})
        self.assertEqual(merge_recipe_overrides(None, {"speed": 1.1}), {"speed": 1.1})

    def test_overrides_vazio_retorna_defaults(self):
        self.assertEqual(merge_recipe_overrides({"speed": 1.1}, {}), {"speed": 1.1})
        self.assertEqual(merge_recipe_overrides({"speed": 1.1}, None), {"speed": 1.1})

    def test_ambos_vazios(self):
        self.assertEqual(merge_recipe_overrides(None, None), {})

    def test_nao_muta_entrada(self):
        defaults = {"layout": {"type": "split"}}
        overrides = {"layout": {"webcam_top": 0.5}}
        merged = merge_recipe_overrides(defaults, overrides)
        merged["layout"]["webcam_top"] = 9
        self.assertEqual(defaults, {"layout": {"type": "split"}})
        self.assertEqual(overrides, {"layout": {"webcam_top": 0.5}})


class RecipeLoadPrecedenceTests(unittest.TestCase):
    def test_campaign_defaults_aplicados_antes_do_spec_override(self):
        # Simula a precedência real usada nos call sites:
        # recipe < campaign defaults < spec.overrides
        from factories.edit import recipe as recipe_mod

        # Usa uma receita real do repo; "gaming/gameplay" existe (conforme teste existente).
        nome = "gaming/gameplay"
        defaults = {"speed": 1.05, "post": {"title_max": 77}}
        spec_ov = {"speed": 1.2}
        merged = merge_recipe_overrides(defaults, spec_ov)
        r = recipe_mod.load(nome, merged)
        self.assertEqual(r["speed"], 1.2)  # spec vence defaults
        self.assertEqual(r["post"]["title_max"], 77)  # default da campanha vence receita
        # campo não tocado pela campanha/spec continua o da receita
        base = recipe_mod.load(nome)
        self.assertEqual(r["post"]["base_tags"], base["post"]["base_tags"])

    def test_sem_defaults_comportamento_igual(self):
        from factories.edit import recipe as recipe_mod

        nome = "gaming/gameplay"
        base = recipe_mod.load(nome, {"speed": 1.1})
        via_merge = recipe_mod.load(nome, merge_recipe_overrides({}, {"speed": 1.1}))
        self.assertEqual(base, via_merge)


if __name__ == "__main__":
    unittest.main()
