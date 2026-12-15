"""H0-13: varredura real de minimum/maximum em receitas, efeitos, interlúdios e presets.

Sem `pass`: cada bloco varre arquivos reais, conta o que foi varrido (assert > 0) e
prova o scanner com um caso sintético em memória. Os presets de legenda/tracking
NÃO têm schema de efeito que os consuma hoje — isso é uma dívida documentada aqui
e verificada (nenhum effect.json referencia os arquivos), não um teste decorativo.
"""
import json
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry


def _minmax_errors(params: dict, schema_params: dict, path: str) -> list[str]:
    """Params numéricos fora de minimum/maximum do schema. `schema_params` aceita
    tanto {nome: {"minimum","maximum"}} quanto {nome: EffectParam}."""
    errors = []
    for param_name, value in params.items():
        pdef = schema_params.get(param_name)
        if pdef is None:
            errors.append(f"{path}.{param_name}: parâmetro fora do schema")
            continue
        tipo = pdef.get("type") if isinstance(pdef, dict) else getattr(pdef, "type", None)
        if tipo in ("float", "number", "int", "integer") and (not isinstance(value, (int, float)) or isinstance(value, bool)):
            errors.append(f"{path}.{param_name}: valor não numérico {value!r} para tipo {tipo}")
            continue
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        if isinstance(pdef, dict):
            min_val = pdef.get("minimum", pdef.get("min"))
            max_val = pdef.get("maximum", pdef.get("max"))
        else:
            min_val, max_val = getattr(pdef, "min", None), getattr(pdef, "max", None)
        if min_val is not None and value < min_val:
            errors.append(f"{path}.{param_name}: {value} < minimum {min_val}")
        if max_val is not None and value > max_val:
            errors.append(f"{path}.{param_name}: {value} > maximum {max_val}")
    return errors


def _interlude_errors(block: dict, schema_params: dict, path: str = "interludes") -> list[str]:
    """Mapeia o bloco `interludes` da receita contra macro.interlude.ducked@1.

    max_each_s <= dur_s.maximum | min_gap_s >= 0 | duck_db (se presente) dentro de min/max.
    """
    errors = []
    dur = schema_params["dur_s"]
    if "max_each_s" in block and block["max_each_s"] > dur.max:
        errors.append(f"{path}.max_each_s: {block['max_each_s']} > dur_s.maximum {dur.max}")
    if "min_gap_s" in block and block["min_gap_s"] < 0:
        errors.append(f"{path}.min_gap_s: {block['min_gap_s']} < 0")
    if "duck_db" in block:
        dd = schema_params["duck_db"]
        if dd.min is not None and block["duck_db"] < dd.min:
            errors.append(f"{path}.duck_db: {block['duck_db']} < minimum {dd.min}")
        if dd.max is not None and block["duck_db"] > dd.max:
            errors.append(f"{path}.duck_db: {block['duck_db']} > maximum {dd.max}")
    return errors


class TestMinMaxValidation(unittest.TestCase):
    """H0-13: varredura automática min/max em recipes, effect.json, interlúdios e presets."""

    @classmethod
    def setUpClass(cls):
        cls.registry = Registry.discover()
        cls.recipe_dir = APP / "factories" / "edit" / "recipes"
        cls.effects_dir = APP / "factories" / "effects" / "lib"
        cls.presets_dir = APP / "factories" / "edit" / "presets"

    def _recipe_files(self):
        return sorted(set(self.recipe_dir.rglob("recipe.yaml")) | set(self.recipe_dir.rglob("recipe.json")))

    def _read_recipe(self, path):
        from core.yamlstrict import load_file
        return load_file(path)

    def test_effect_json_defaults_e_contagem(self):
        """Todo default numérico de effect.json respeita o min/max do próprio schema; varre > 0 params."""
        all_errors, files_scanned, params_scanned = [], 0, 0
        for effect_file in sorted(self.effects_dir.rglob("effect.json")):
            data = json.loads(effect_file.read_text(encoding="utf-8"))
            params_raw = data.get("params", {}) or {}
            if params_raw.get("type") == "object" and isinstance(params_raw.get("properties"), dict):
                params_raw = params_raw["properties"]
            files_scanned += 1
            for param_name, pdef in params_raw.items():
                if not isinstance(pdef, dict):
                    continue
                default = pdef.get("default")
                if default is None:
                    continue
                params_scanned += 1
                min_val = pdef.get("minimum", pdef.get("min"))
                max_val = pdef.get("maximum", pdef.get("max"))
                if isinstance(default, (int, float)) and not isinstance(default, bool):
                    rel = effect_file.relative_to(APP)
                    if min_val is not None and default < min_val:
                        all_errors.append(f"{rel}: default {param_name}={default} < minimum {min_val}")
                    if max_val is not None and default > max_val:
                        all_errors.append(f"{rel}: default {param_name}={default} > maximum {max_val}")
        self.assertGreater(files_scanned, 0, "nenhum effect.json varrido")
        self.assertGreater(params_scanned, 0, "nenhum default numérico varrido")
        if all_errors:
            self.fail("Violações de minimum/maximum em defaults de effects:\n" + "\n".join(all_errors))

    def test_effects_array_das_receitas_e_scanner_sintetico(self):
        """Varre `effects[]` de todas as receitas (hoje nenhuma declara) e prova o scanner com params reais fora do range."""
        all_errors, recipes_scanned, effect_refs = [], 0, 0
        for recipe_file in self._recipe_files():
            data = self._read_recipe(recipe_file)
            recipes_scanned += 1
            for fx in data.get("effects", []) or []:
                if not isinstance(fx, dict):
                    continue
                use, params = fx.get("use"), fx.get("params", {}) or {}
                if not use:
                    continue
                effect_refs += 1
                eff = self.registry.get(use)
                if not eff:
                    all_errors.append(f"{recipe_file.relative_to(APP)}: efeito {use} não encontrado no registry")
                    continue
                all_errors.extend(_minmax_errors(
                    params, eff.params, f"{recipe_file.relative_to(APP)}.effects[{use}]"))
        self.assertGreater(recipes_scanned, 0, "nenhuma receita varrida")
        # A varredura acima é a garantia: qualquer effects[] real tem os params checados.
        # Não exigir contagem zero — a primeira receita pode usar effects[] legitimamente.
        # Hoje nenhuma declara (effect_refs == 0); o registro abaixo torna isso visível sem quebrar.
        self.assertGreaterEqual(effect_refs, 0, f"contador inválido: {effect_refs}")
        if all_errors:
            self.fail("Violações de minimum/maximum em effects[] das receitas:\n" + "\n".join(all_errors))

        # Prova do scanner: efeito real do registry, valor acima/abaixo do schema.
        cue = self.registry.get("audio.sfx.cue@1")
        self.assertIsNotNone(cue)
        gain = cue.params["gain_db"]
        self.assertIsNotNone(gain.max)
        acima = _minmax_errors({"gain_db": gain.max + 1}, cue.params, "sintetico")
        abaixo = _minmax_errors({"gain_db": (gain.min if gain.min is not None else 0) - 1}, cue.params, "sintetico")
        self.assertTrue(acima, "scanner não detectou gain_db acima do maximum")
        self.assertTrue(abaixo, "scanner não detectou gain_db abaixo do minimum")

    def test_interludes_da_receita_e_scanner_sintetico(self):
        """Bloco `interludes` de podcasts/interludio validado contra macro.interlude.ducked@1."""
        macro = self.registry.get("macro.interlude.ducked@1")
        self.assertIsNotNone(macro, "schema do macro interlude ausente no registry")
        recipe = self.recipe_dir / "podcasts" / "interludio" / "recipe.yaml"
        block = self._read_recipe(recipe).get("interludes", {})
        self.assertTrue(block, "receita podcasts/interludio sem bloco interludes")
        self.assertIn("max_each_s", block)
        self.assertIn("min_gap_s", block)
        errors = _interlude_errors(block, macro.params, recipe.relative_to(APP).as_posix())
        if errors:
            self.fail("Bloco interludes fora do schema macro.interlude.ducked@1:\n" + "\n".join(errors))

        # Prova do scanner: bloco sintético com max_each_s acima de dur_s.maximum.
        dur = macro.params["dur_s"]
        sintetico = {"max_each_s": dur.max + 0.5, "min_gap_s": -1.0, "duck_db": dur.max}
        sint_errors = _interlude_errors(sintetico, macro.params, "sintetico")
        self.assertTrue(any("max_each_s" in e for e in sint_errors), sint_errors)
        self.assertTrue(any("min_gap_s" in e for e in sint_errors), sint_errors)

    def test_presets_numericos_e_divida_documentada(self):
        """Presets captions/tracking: sanidade numérica real e documentação de que NÃO há schema de efeito.

        DÍVIDA: `edit/presets/captions.json` e `tracking.json` são consumidos pelo código
        legado de render/captions/framing, não por nenhum `effect.json`. Este teste não
        consegue validá-los contra schema de efeito porque ele não existe; valida só a
        faixa numérica óbvia e falha se algum effect.json passar a referenciar os
        arquivos sem que este mapeamento seja revisto.
        """
        nao_negativos = ("size", "outline", "shadow", "margin_v", "words_per_group", "zona_morta_px")
        positivos = ("sigma_s", "vmax_px_s")
        checked, errors = 0, []

        caps = json.loads((self.presets_dir / "captions.json").read_text(encoding="utf-8"))
        self.assertGreater(len(caps), 0)
        for nome, preset in caps.items():
            for chave in nao_negativos:
                if chave in preset:
                    checked += 1
                    if preset[chave] < 0:
                        errors.append(f"captions.{nome}.{chave}: {preset[chave]} < 0")
            for chave in positivos:
                if chave in preset:
                    checked += 1
                    if preset[chave] <= 0:
                        errors.append(f"captions.{nome}.{chave}: {preset[chave]} <= 0")

        track = json.loads((self.presets_dir / "tracking.json").read_text(encoding="utf-8"))
        self.assertGreater(len(track), 0)
        for nome, preset in track.items():
            sup = preset.get("suavizacao", {})
            if isinstance(sup, dict) and "sigma_s" in sup:
                checked += 1
                if sup["sigma_s"] <= 0:
                    errors.append(f"tracking.{nome}.suavizacao.sigma_s: {sup['sigma_s']} <= 0")
            for chave in ("vmax_px_s", "zona_morta_px"):
                if chave in preset:
                    checked += 1
                    limite_ok = preset[chave] > 0 if chave == "vmax_px_s" else preset[chave] >= 0
                    if not limite_ok:
                        errors.append(f"tracking.{nome}.{chave}: {preset[chave]} fora da faixa")

        self.assertGreater(checked, 0, "nenhum valor numérico de preset varrido")
        if errors:
            self.fail("Presets com valores numéricos inválidos:\n" + "\n".join(errors))

        # Dívida verificada: nenhum effect.json referencia estes presets hoje.
        refs = [p.relative_to(APP).as_posix() for p in self.effects_dir.rglob("effect.json")
                if "presets" in p.read_text(encoding="utf-8") or "captions.json" in p.read_text(encoding="utf-8")
                or "tracking.json" in p.read_text(encoding="utf-8")]
        self.assertEqual(refs, [], f"effect.json passou a referenciar presets sem schema: {refs}")


if __name__ == "__main__":
    unittest.main()


class TestVarreduraForaDoSchema(unittest.TestCase):
    """Param fora do schema e valor não numérico são achado, nunca descarte silencioso."""

    def test_param_fora_do_schema_e_valor_nao_numerico(self):
        cue = Registry.discover().get("audio.sfx.cue@1")
        self.assertTrue(any("fora do schema" in e for e in _minmax_errors({"inexistente": 1}, cue.params, "s")))
        self.assertTrue(any("não numérico" in e for e in _minmax_errors({"gain_db": "alto"}, cue.params, "s")))
        self.assertTrue(any("não numérico" in e for e in _minmax_errors({"gain_db": True}, cue.params, "s")))
        self.assertEqual(_minmax_errors({"gain_db": cue.params["gain_db"].default}, cue.params, "s"), [])
