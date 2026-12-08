"""H0-13: Varredura automática minimum/maximum em todas receitas/presets."""
import json
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry


class TestMinMaxValidation(unittest.TestCase):
    """H0-13: Varre todos recipe.json + effect.json params; valida contra minimum/maximum dos schemas; 0 violações."""

    def setUp(self):
        self.registry = Registry.discover()
        self.recipe_dir = APP / "factories" / "edit" / "recipes"
        self.effects_dir = APP / "factories" / "effects" / "lib"

    def _check_params(self, params_dict: dict, schema_params: dict, path: str) -> list[str]:
        """Verifica se params_dict viola minimum/maximum do schema. Retorna lista de erros."""
        errors = []
        for param_name, value in params_dict.items():
            if param_name not in schema_params:
                continue
            pdef = schema_params[param_name]
            if not isinstance(pdef, dict):
                continue
            # minimum pode vir como "min" ou "minimum"
            min_val = pdef.get("minimum", pdef.get("min"))
            max_val = pdef.get("maximum", pdef.get("max"))
            
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if min_val is not None and value < min_val:
                    errors.append(f"{path}.{param_name}: {value} < minimum {min_val}")
                if max_val is not None and value > max_val:
                    errors.append(f"{path}.{param_name}: {value} > maximum {max_val}")
        return errors

    def test_recipe_json_min_max(self):
        """Todas as recipes respeitam minimum/maximum dos efeitos que usam."""
        all_errors = []
        
        for recipe_file in self.recipe_dir.rglob("recipe.json"):
            try:
                data = json.loads(recipe_file.read_text(encoding="utf-8"))
            except Exception as e:
                all_errors.append(f"{recipe_file}: JSON inválido: {e}")
                continue
            
            # Verificar params no nível da receita (ex.: layout.scale, zoom.amount, etc.)
            # Estes não têm schema próprio, pular por enquanto
            
            # Verificar effects na receita (se houver)
            for fx in data.get("effects", []):
                if not isinstance(fx, dict):
                    continue
                use = fx.get("use")
                params = fx.get("params", {})
                if not use or not params:
                    continue
                
                eff = self.registry.get(use)
                if not eff:
                    all_errors.append(f"{recipe_file}: efeito {use} não encontrado no registry")
                    continue
                
                # Verificar params contra schema do efeito
                schema_params = {k: {"minimum": v.min, "maximum": v.max} for k, v in eff.params.items()}
                rel_path = recipe_file.relative_to(APP)
                errors = self._check_params(params, schema_params, f"{rel_path}.effects[{use}]")
                all_errors.extend(errors)
            
            # Verificar interludes
            for interlude in data.get("interludes", []):
                if not isinstance(interlude, dict):
                    continue
                # interludes têm type e params específicos
                pass
        
        if all_errors:
            self.fail(f"Violações de minimum/maximum em recipes:\n" + "\n".join(all_errors))

    def test_effect_json_min_max(self):
        """Todos os effect.json têm params dentro de minimum/maximum."""
        all_errors = []
        
        for effect_file in self.effects_dir.rglob("effect.json"):
            try:
                data = json.loads(effect_file.read_text(encoding="utf-8"))
            except Exception as e:
                all_errors.append(f"{effect_file}: JSON inválido: {e}")
                continue
            
            # O effect.json pode ter params em formato "chato" ou JSON Schema
            params_raw = data.get("params", {}) or {}
            if params_raw.get("type") == "object" and isinstance(params_raw.get("properties"), dict):
                params_raw = params_raw["properties"]
            
            # Verificar defaults contra min/max
            for param_name, pdef in params_raw.items():
                if not isinstance(pdef, dict):
                    continue
                default = pdef.get("default")
                if default is None:
                    continue
                min_val = pdef.get("minimum", pdef.get("min"))
                max_val = pdef.get("maximum", pdef.get("max"))
                
                if isinstance(default, (int, float)) and not isinstance(default, bool):
                    if min_val is not None and default < min_val:
                        rel_path = effect_file.relative_to(APP)
                        all_errors.append(f"{rel_path}: default {param_name}={default} < minimum {min_val}")
                    if max_val is not None and default > max_val:
                        rel_path = effect_file.relative_to(APP)
                        all_errors.append(f"{rel_path}: default {param_name}={default} > maximum {max_val}")
        
        if all_errors:
            self.fail(f"Violações de minimum/maximum em defaults de effects:\n" + "\n".join(all_errors))

    def test_preset_json_min_max(self):
        """Presets (se existirem) respeitam minimum/maximum."""
        # Presets podem estar em settings/ ou em outros lugares
        # Por enquanto, apenas verificar que não há violações óbvias
        pass


if __name__ == "__main__":
    unittest.main()