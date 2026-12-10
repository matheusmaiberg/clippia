"""Guardas de arquitetura (passo 3 da desacoplagem): árvore final, imports entre camadas e arquivos que viajam intactos.

Camadas: cli -> factories -> core. O core não importa factories nem cli; uma factory não importa o `cli.py` de outra
(nem a camada `cli/`); nada de caminhos antigos (editing, factories.core, factories.cli, factories.clipping).
"""
import ast
import hashlib
import json
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from cli import factory_contract as fc  # noqa: E402

SHA1_PROMPT_MOMENTS = "e48b62009ceb01f0ebab6582337b752d1b90fd7c"      # moments_v1.md (conteúdo vigente desde o release limpo)
SHA1_GSAP = "68fc38bddccecaeead4b9336b6f8b26e5969f96c"              # motion/styles/_vendor/gsap.min.js (versão vigente)


def _sha1(p: Path) -> str:
    """sha1 do texto com CRLF normalizado: o checkout (core.autocrlf) não muda o hash."""
    return hashlib.sha1(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def py_files(base: Path):
    return [p for p in sorted(base.rglob("*.py")) if "__pycache__" not in p.parts and "golden" not in p.parts]


def imports_of(path: Path, base: Path) -> list[str]:
    """Nomes absolutos dos módulos importados (inclui imports dentro de funções; relativos resolvidos contra `base`, a raiz do app)."""
    pacote = list(path.relative_to(base).with_suffix("").parts)
    if pacote[-1] == "__init__":
        pacote = pacote[:-1]
        dir_pkg = pacote
    else:
        dir_pkg = pacote[:-1]
    out = []
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            out += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            if n.level:
                raiz = dir_pkg[: len(dir_pkg) - (n.level - 1)] if n.level > 1 else dir_pkg
                mod = ".".join(raiz + ([n.module] if n.module else []))
            else:
                mod = n.module or ""
            out.append(mod)
            out += [f"{mod}.{a.name}" if mod else a.name for a in n.names]        # `from x import y` também pode ser submódulo y
    return out


class TestArvore(unittest.TestCase):
    def test_pastas_antigas_nao_existem(self):
        for rel in ("editing", "factories/core", "factories/clipping", "factories/cli.py", "factories/moments/prompts"):
            self.assertFalse((APP / rel).exists(), f"{rel} não deveria existir (foi unificada/movida)")

    def test_pastas_do_alvo_existem(self):
        for rel in ("core", "cli", "prompts", "tests", "factories/edit/recipes", "factories/motion/styles", "run.py"):
            self.assertTrue((APP / rel).exists(), rel)

    def test_toda_factory_tem_contrato_e_nome_igual_a_pasta(self):
        self.assertEqual(fc.validate_dir(fc.FACTORIES_DIR), [])
        pastas = sorted(p.name for p in fc.FACTORIES_DIR.iterdir() if p.is_dir() and p.name != "__pycache__")
        for nome in pastas:
            d = fc.FACTORIES_DIR / nome
            if (d / "cli.py").exists() or (d / "factory.json").exists():
                self.assertEqual(fc.load(d)["nome"], nome)
        self.assertIn("edit", pastas)

    def test_factory_sem_cli_nem_json_so_se_for_biblioteca(self):
        # `sources` é biblioteca (sem comandos, sem factory.json); qualquer outra pasta precisa do contrato.
        for d in sorted(p for p in fc.FACTORIES_DIR.iterdir() if p.is_dir() and p.name != "__pycache__"):
            if d.name not in ("sources", *fc.GRUPOS):
                self.assertTrue((d / "factory.json").exists(), f"{d.name}: sem factory.json")


class TestIntactos(unittest.TestCase):
    def test_prompt_moments_sha1_e_caminho_novo(self):
        p = APP / "prompts" / "moments_v1.md"
        self.assertEqual(_sha1(p), SHA1_PROMPT_MOMENTS)
        from factories.moments import llm
        self.assertEqual(llm.PROMPT.resolve(), p.resolve())
        # Normalize line endings for cross-platform comparison (CRLF vs LF)
        expected = p.read_text(encoding="utf-8").replace("{T_MIN}", "25").replace("\r\n", "\n")
        actual = llm.render_prompt(25.0).replace("\r\n", "\n")
        self.assertEqual(actual, expected)

    def test_vendor_gsap_intacto_e_caminhos_do_motor(self):
        from factories.edit import advanced, recipe
        self.assertEqual(_sha1(advanced.VENDOR_GSAP), SHA1_GSAP)
        self.assertEqual(advanced.VENDOR_GSAP.resolve(), (APP / "factories" / "motion" / "styles" / "_vendor" / "gsap.min.js").resolve())
        self.assertEqual(recipe.RECIPES_ROOT.resolve(), (APP / "factories" / "edit" / "recipes").resolve())
        self.assertTrue(list(recipe.RECIPES_ROOT.glob("*/*/recipe.json")))

    def test_project_root_e_assets(self):
        from core import paths
        self.assertTrue((paths.PROJECT_ROOT / "app" / "run.py").exists())
        self.assertEqual(paths.ASSETS_ROOT, paths.PROJECT_ROOT / "content" / "assets")

    def test_settings_yaml_existem(self):
        from core import settings
        for nome in ("paths", "naming", "campaigns"):
            p = settings.PROJECT_ROOT / "settings" / f"{nome}.yaml"
            self.assertTrue(p.is_file(), f"settings/{nome}.yaml é a fonte única de caminhos/nomes/apelidos")


class TestDependencias(unittest.TestCase):
    def test_core_nao_importa_factories_nem_cli(self):
        ruins = []
        for p in py_files(APP / "core"):
            for m in imports_of(p, APP):
                if m.split(".")[0] in ("factories", "cli", "editing"):
                    ruins.append(f"{p.relative_to(APP)} -> {m}")
        self.assertEqual(ruins, [])

    def test_core_settings_nao_importa_factories_nem_cli(self):
        p = APP / "core" / "settings.py"
        ruins = [m for m in imports_of(p, APP) if m.split(".")[0] in ("factories", "cli")]
        self.assertEqual(ruins, [])

    def test_factory_nao_importa_cli_de_outra_nem_a_camada_cli(self):
        ruins = []
        for d in sorted(p for p in fc.FACTORIES_DIR.iterdir() if p.is_dir()):
            for p in py_files(d):
                for m in imports_of(p, APP):
                    partes = m.split(".")
                    if partes[0] == "cli":
                        ruins.append(f"{p.relative_to(APP)} -> {m} (camada cli)")
                    elif partes[0] == "factories" and len(partes) >= 3 and partes[2] == "cli" and partes[1] != d.name:
                        ruins.append(f"{p.relative_to(APP)} -> {m} (cli.py de outra factory)")
        self.assertEqual(ruins, [])

    def test_sem_imports_de_caminhos_antigos(self):
        ruins = []
        for p in py_files(APP):
            if p.resolve() == Path(__file__).resolve():
                continue
            for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                mods = [a.name for a in n.names] if isinstance(n, ast.Import) else ([n.module or ""] if isinstance(n, ast.ImportFrom) and not n.level else [])
                for m in mods:
                    if m.split(".")[0] == "editing" or m.startswith(("factories.core", "factories.cli", "factories.clipping")):
                        ruins.append(f"{p}: {m}")
        self.assertEqual(ruins, [])

    def test_gp1_2_porta_unica_cliplayout(self):
        """GP1.2: Fora de core/cliplayout.py, zero `c.cortes /` e zero `re.fullmatch(r"C\d+")` no código fonte (factories/core)."""
        import re
        ruins_cortes = []
        ruins_regex = []
        cliplayout_path = APP / "core" / "cliplayout.py"
        # Verificar apenas código fonte (factories e core), não testes
        source_dirs = [APP / "core", APP / "factories"]
        for src_dir in source_dirs:
            for p in py_files(src_dir):
                if p == cliplayout_path:
                    continue
                text = p.read_text(encoding="utf-8")
                # c.cortes /
                for m in re.finditer(r"c\.cortes\s*/\s*", text):
                    line_no = text[:m.start()].count("\n") + 1
                    ruins_cortes.append(f"{p.relative_to(APP)}:{line_no}: c.cortes /")
                # re.fullmatch(r"C\d+")
                for m in re.finditer(r're\.fullmatch\(r?"C\\\\d+"\)', text):
                    line_no = text[:m.start()].count("\n") + 1
                    ruins_regex.append(f"{p.relative_to(APP)}:{line_no}: re.fullmatch C\\d+")
        if ruins_cortes:
            self.fail("GP1.2 violado: c.cortes / fora de cliplayout.py:\n  " + "\n  ".join(ruins_cortes))
        if ruins_regex:
            self.fail("GP1.2 violado: re.fullmatch C\\d+ fora de cliplayout.py:\n  " + "\n  ".join(ruins_regex))

    def test_context_importa_so_core_stdlib_yaml(self):
        """G-ARQ.1: `factories.context` só importa core, stdlib, yaml e a si mesma."""
        std = set(sys.stdlib_module_names)
        ruins = []
        for p in py_files(APP / "factories" / "context"):
            for m in imports_of(p, APP):
                raiz = m.split(".")[0]
                if raiz == "factories":
                    if m != "factories.context" and not m.startswith("factories.context."):
                        ruins.append(f"{p.relative_to(APP)} -> {m}")
                elif raiz not in ("core", "yaml") and raiz not in std:
                    ruins.append(f"{p.relative_to(APP)} -> {m}")
        self.assertEqual(ruins, [])

    def test_nenhuma_factory_importa_context(self):
        """G-ARQ.2: a factory `context` é folha — ninguém a importa."""
        ruins = []
        for d in sorted(p for p in fc.FACTORIES_DIR.iterdir() if p.is_dir() and p.name != "context"):
            for p in py_files(d):
                for m in imports_of(p, APP):
                    if m == "factories.context" or m.startswith("factories.context."):
                        ruins.append(f"{p.relative_to(APP)} -> {m}")
        self.assertEqual(ruins, [])

    def test_context_neutro_quanto_a_campanha(self):
        """G-NEUTRO: nomes de campanha/marca não vazam para o código nem para o yaml."""
        import yaml

        proibidos = {
            "boxe",
            "boxing",
            "podcast",
            "doublecoverage",
            "fanduel",
            "betmgm",
            "budweiser",
            "fathead",
            "reebok",
            "showtime",
            "dazn",
            "top rank",
            "k-1",
        }
        camps = APP.parent / "settings" / "campaigns.yaml"
        dados = yaml.safe_load(camps.read_text(encoding="utf-8")) or {}
        for chave, valor in (dados.get("aliases") or {}).items():
            proibidos.add(str(chave).lower())
            proibidos.update(parte.lower() for parte in str(valor).replace("\\", "/").split("/") if parte)
        marcas = APP.parent / "docs" / "planejamento" / "03_estilo" / "marcas_bloqueadas.json"
        if marcas.is_file():
            for marca in (json.loads(marcas.read_text(encoding="utf-8")).get("marcas") or []):
                proibidos.add(str(marca).lower())
        proibidos.discard("campanhas")
        ruins = []
        base = APP / "factories" / "context"
        for p in sorted(x for x in base.rglob("*") if x.suffix in (".py", ".json", ".yaml", ".yml")):
            texto = p.read_text(encoding="utf-8").lower()
            for termo in proibidos:
                if termo and termo in texto:
                    ruins.append(f"{p.relative_to(APP)}: {termo}")
        self.assertEqual(ruins, [])

    def test_effects_imports_only_core(self):
        """GG3: effects importa SÓ core; não importa factories.edit, factories.motion, cli."""
        ruins = []
        effects_dir = APP / "factories" / "effects"
        if effects_dir.exists():
            for p in py_files(effects_dir):
                for m in imports_of(p, APP):
                    partes = m.split(".")
                    if partes[0] == "factories" and len(partes) >= 2 and partes[1] in ("edit", "motion", "agents", "campaign", "transcribe", "stages", "status", "cutout", "reference", "audit", "assets", "vision"):
                        ruins.append(f"{p.relative_to(APP)} -> {m} (factory {partes[1]} não permitida)")
                    elif partes[0] == "cli":
                        ruins.append(f"{p.relative_to(APP)} -> {m} (camada cli não permitida)")
        self.assertEqual(ruins, [])


if __name__ == "__main__":
    unittest.main()
