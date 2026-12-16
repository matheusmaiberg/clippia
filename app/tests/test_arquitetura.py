"""Guardas de arquitetura (passo 3 da desacoplagem): árvore final, imports entre camadas e arquivos que viajam intactos.

Camadas: cli -> factories -> core. O core não importa factories nem cli; uma factory não importa o `cli.py` de outra
(nem a camada `cli/`); nada de caminhos antigos (editing, factories.core, factories.cli, factories.clipping).
"""
import ast
import hashlib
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
        self.assertEqual(_sha1(p), SHA1_PROMPT_MOMENTS)          # v1 CONGELADO: não muda um byte
        p2 = APP / "prompts" / "moments_v3.md"                    # v3 em uso (nota_viral v3; banda por placeholder)
        from factories.moments import llm
        self.assertEqual(llm.PROMPT.resolve(), p2.resolve())
        # Normalize line endings for cross-platform comparison (CRLF vs LF)
        from core import prompt_store
        regra = prompt_store.load("dur_rule").render()
        expected = (p2.read_text(encoding="utf-8")
                    .replace("{T_MIN}", "25").replace("{DUR_MIN}", "25").replace("{DUR_MAX}", "60")
                    .replace("{HOOK_MAX}", "3.5").replace("{DUR_RULE}", regra).replace("\r\n", "\n"))
        actual = llm.render_prompt(25.0).replace("\r\n", "\n")
        self.assertEqual(actual, expected)

    def test_vendor_gsap_intacto_e_caminhos_do_motor(self):
        from factories.edit import advanced, recipe
        self.assertEqual(_sha1(advanced.VENDOR_GSAP), SHA1_GSAP)
        self.assertEqual(advanced.VENDOR_GSAP.resolve(), (APP / "factories" / "motion" / "styles" / "_vendor" / "gsap.min.js").resolve())
        self.assertEqual(recipe.RECIPES_ROOT.resolve(), (APP / "factories" / "edit" / "recipes").resolve())
        self.assertTrue(recipe.recipe_names())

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

    def test_swarm_so_importa_do_edit_pela_api(self):
        """G4.1: `agents/swarm` importa de `factories.edit` apenas `api` (exceções: lista vazia)."""
        EXCECOES: list[str] = []
        ruins = []
        for p in py_files(APP / "factories" / "agents" / "swarm"):
            for m in imports_of(p, APP):
                t = m.split(".")
                if t[:2] == ["factories", "edit"] and len(t) >= 3 and t[2] != "api":
                    ruins.append(f"{p.relative_to(APP)} -> {m}")
        self.assertEqual([r for r in ruins if r not in EXCECOES], [])

    def test_factories_exceto_edit_so_importam_do_edit_pela_api(self):
        """Generalização de `test_swarm_so_importa_do_edit_pela_api`: toda factory exceto `edit`
        importa de `factories.edit` apenas via `api` (terceiro segmento != "api" é violação; exceções: lista vazia)."""
        EXCECOES: list[str] = []
        ruins = []
        for d in sorted(p for p in fc.FACTORIES_DIR.iterdir() if p.is_dir() and p.name != "edit"):
            for p in py_files(d):
                for m in imports_of(p, APP):
                    t = m.split(".")
                    if t[:2] == ["factories", "edit"] and len(t) >= 3 and t[2] != "api":
                        ruins.append(f"{p.relative_to(APP)} -> {m}")
        self.assertEqual([r for r in ruins if r not in EXCECOES], [])

    def test_factories_exceto_vision_so_importam_de_vision_pela_api(self):
        """Toda factory exceto `vision` importa de `factories.vision` apenas via `api`
        (terceiro segmento != "api" é violação; exceções: lista vazia)."""
        EXCECOES: list[str] = []
        ruins = []
        for d in sorted(p for p in fc.FACTORIES_DIR.iterdir() if p.is_dir() and p.name != "vision"):
            for p in py_files(d):
                for m in imports_of(p, APP):
                    t = m.split(".")
                    if t[:2] == ["factories", "vision"] and len(t) >= 3 and t[2] != "api":
                        ruins.append(f"{p.relative_to(APP)} -> {m}")
        self.assertEqual([r for r in ruins if r not in EXCECOES], [])

    def test_factories_exceto_moments_so_importam_de_moments_pela_api(self):
        """Toda factory exceto `moments` importa de `factories.moments` apenas via `api`
        (terceiro segmento != "api" é violação; exceções: lista vazia)."""
        EXCECOES: list[str] = []
        ruins = []
        for d in sorted(p for p in fc.FACTORIES_DIR.iterdir() if p.is_dir() and p.name != "moments"):
            for p in py_files(d):
                for m in imports_of(p, APP):
                    t = m.split(".")
                    if t[:2] == ["factories", "moments"] and len(t) >= 3 and t[2] != "api":
                        ruins.append(f"{p.relative_to(APP)} -> {m}")
        self.assertEqual([r for r in ruins if r not in EXCECOES], [])

    def test_factories_exceto_motion_so_importam_de_motion_pela_api(self):
        """Toda factory exceto `motion` importa de `factories.motion` apenas via `api`
        (terceiro segmento != "api" é violação). Exceção nomeada (D1/X1/X2): `edit/render.py`
        importa `interludes` lazy porque o módulo carrega catálogo/IA no import
        (`interludes.py` chama `ai_templates.load_all()`); `interludes` fica fora da fachada."""
        EXCECOES = {("factories/edit/render.py", "factories.motion.interludes")}
        ruins = []
        for d in sorted(p for p in fc.FACTORIES_DIR.iterdir() if p.is_dir() and p.name != "motion"):
            for p in py_files(d):
                rel = p.relative_to(APP).as_posix()
                for m in imports_of(p, APP):
                    t = m.split(".")
                    if t[:2] == ["factories", "motion"] and len(t) >= 3 and t[2] != "api":
                        ruins.append((rel, m))
        self.assertEqual([r for r in ruins if r not in EXCECOES], [])

    def test_edit_nao_importa_swarm(self):
        """G4.3: dependência de mão única (swarm -> edit)."""
        ruins = [f"{p.relative_to(APP)} -> {m}" for p in py_files(APP / "factories" / "edit") for m in imports_of(p, APP)
                 if m.startswith("factories.agents.swarm")]
        self.assertEqual(ruins, [])

    def test_edit_nao_importa_effects_core(self):
        """edit importa de `factories.effects` só pela fachada `api` (nada de `effects.core.*`)."""
        ruins = [f"{p.relative_to(APP)} -> {m}" for p in py_files(APP / "factories" / "edit") for m in imports_of(p, APP)
                 if m == "factories.effects.core" or m.startswith("factories.effects.core.")]
        self.assertEqual(ruins, [])

    def test_vision_nao_importa_edit_camera(self):
        """`vision` n?o importa `factories.edit.camera` (frame_rgb/scene_cuts moram em `core.frame`)."""
        ruins = [f"{p.relative_to(APP)} -> {m}" for p in py_files(APP / "factories" / "vision") for m in imports_of(p, APP)
                 if m == "factories.edit.camera" or m.startswith("factories.edit.camera.")]
        self.assertEqual(ruins, [])

    def test_vision_nao_importa_edit_fora_do_cli(self):
        """Fora do `cli.py`, `vision` não importa `factories.edit` (a dependência reversa foi quebrada por `core.dictmerge`)."""
        EXCECOES: list[str] = []
        cli = (APP / "factories" / "vision" / "cli.py").resolve()
        ruins = []
        for p in py_files(APP / "factories" / "vision"):
            if p.resolve() == cli:
                continue
            for m in imports_of(p, APP):
                if m == "factories.edit" or m.startswith("factories.edit."):
                    ruins.append(f"{p.relative_to(APP)} -> {m}")
        self.assertEqual([r for r in ruins if r not in EXCECOES], [])

    def test_edit_api_sem_logica(self):
        """G4.2: `edit/api.py` só tem import/`__all__`: 0 def/class, <= 40 linhas."""
        p = APP / "factories" / "edit" / "api.py"
        self.assertLessEqual(len(p.read_text(encoding="utf-8").splitlines()), 40)
        ruins = [n for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda))]
        self.assertEqual(ruins, [])

    def test_effects_api_sem_logica(self):
        """`effects/api.py` só tem import/`__all__`: 0 def/class/lambda, <= 40 linhas (espelho de `test_edit_api_sem_logica`)."""
        p = APP / "factories" / "effects" / "api.py"
        self.assertLessEqual(len(p.read_text(encoding="utf-8").splitlines()), 40)
        ruins = [n for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda))]
        self.assertEqual(ruins, [])

    def test_vision_api_sem_logica(self):
        """`vision/api.py` só tem import/`__all__`: 0 def/class/lambda, <= 40 linhas (espelho de `test_effects_api_sem_logica`)."""
        p = APP / "factories" / "vision" / "api.py"
        self.assertLessEqual(len(p.read_text(encoding="utf-8").splitlines()), 40)
        ruins = [n for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda))]
        self.assertEqual(ruins, [])

    def test_vision_api_reexporta(self):
        """`vision/api.py` re-exporta os mesmos objetos dos módulos (identidade, não cópia)."""
        from factories.vision import api, autocam, face, track, trackdoc
        self.assertIs(api.track, track)
        self.assertIs(api.trackdoc, trackdoc)
        self.assertIs(api.TrackDocument, trackdoc.TrackDocument)
        self.assertIs(api.TrackSemChavesError, trackdoc.TrackSemChavesError)
        self.assertIs(api.face, face)
        self.assertIs(api.autocam, autocam)

    def test_moments_api_sem_logica(self):
        """`moments/api.py` só tem import/`__all__`: 0 def/class/lambda, <= 40 linhas (espelho de `test_effects_api_sem_logica`)."""
        p = APP / "factories" / "moments" / "api.py"
        self.assertLessEqual(len(p.read_text(encoding="utf-8").splitlines()), 40)
        ruins = [n for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda))]
        self.assertEqual(ruins, [])

    def test_moments_api_reexporta(self):
        """`moments/api.py` re-exporta os mesmos módulos (identidade, não cópia)."""
        from factories.moments import api, features, heuristic, llm, signals
        self.assertIs(api.heuristic, heuristic)
        self.assertIs(api.features, features)
        self.assertIs(api.llm, llm)
        self.assertIs(api.signals, signals)

    def test_motion_api_sem_logica(self):
        """`motion/api.py` só tem import/`__all__`: 0 def/class/lambda, <= 40 linhas (espelho de `test_effects_api_sem_logica`)."""
        p = APP / "factories" / "motion" / "api.py"
        self.assertLessEqual(len(p.read_text(encoding="utf-8").splitlines()), 40)
        ruins = [n for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda))]
        self.assertEqual(ruins, [])

    def test_motion_api_reexporta(self):
        """`motion/api.py` re-exporta `elements` (identidade) e não expõe/carrega `interludes`."""
        from factories.motion import api, elements
        self.assertIs(api.elements, elements)
        self.assertNotIn("interludes", api.__all__)
        self.assertNotIn("interludes", vars(api))

    def test_campaign_api_sem_logica(self):
        """`campaign/api.py` só tem import/`__all__`: 0 def/class/lambda, <= 40 linhas (espelho de `test_effects_api_sem_logica`)."""
        p = APP / "factories" / "campaign" / "api.py"
        self.assertLessEqual(len(p.read_text(encoding="utf-8").splitlines()), 40)
        ruins = [n for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda))]
        self.assertEqual(ruins, [])

    def test_campaign_api_reexporta(self):
        """`campaign/api.py` re-exporta `TrackingFile` (identidade, não cópia)."""
        from factories.campaign import api, tracking
        self.assertIs(api.TrackingFile, tracking.TrackingFile)

    def test_transcribe_api_sem_logica(self):
        """`transcribe/api.py` só tem import/`__all__`: 0 def/class/lambda, <= 40 linhas (espelho de `test_effects_api_sem_logica`)."""
        p = APP / "factories" / "transcribe" / "api.py"
        self.assertLessEqual(len(p.read_text(encoding="utf-8").splitlines()), 40)
        ruins = [n for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda))]
        self.assertEqual(ruins, [])

    def test_transcribe_api_reexporta(self):
        """`transcribe/api.py` re-exporta `transcribe_words` (identidade, não cópia)."""
        from factories.transcribe import api, transcribe as mod
        self.assertIs(api.transcribe_words, mod.transcribe_words)

    def test_factories_com_api_so_sao_importadas_pela_api(self):
        """Toda factory que tem `api.py` só é importada de fora pela `api` (exceção nomeada: edit/render.py -> factories.motion.interludes, lazy por carga pesada no import)."""
        EXCECOES: set[tuple[str, str]] = {("factories/edit/render.py", "factories.motion.interludes")}
        alvos = [(d, nome) for d, nome in fc.iter_dirs() if (d / "api.py").is_file()]
        ruins = []
        for d_fonte, nome_fonte in fc.iter_dirs():
            for p in py_files(d_fonte):
                rel = p.relative_to(APP).as_posix()
                for m in imports_of(p, APP):
                    t = m.split(".")
                    if t[0] != "factories" or len(t) < 3:
                        continue
                    for _d_alvo, nome_alvo in alvos:
                        partes = nome_alvo.split(".")
                        if nome_fonte == nome_alvo or nome_fonte.startswith(nome_alvo + "."):
                            continue
                        if t[1:1 + len(partes)] != partes:
                            continue
                        if len(t) > 1 + len(partes) and t[1 + len(partes)] == "api":
                            continue
                        if (rel, m) in EXCECOES:
                            continue
                        ruins.append(f"{rel} -> {m}")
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
