"""Contrato factory/1 e descoberta de comandos (cli/registry.py): todas as factories reais válidas, sem comando duplicado, shims vivos."""
import argparse
import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cli import factory_contract as fc  # noqa: E402
from cli import main as climain  # noqa: E402
from cli import registry  # noqa: E402

COMANDOS_ANTIGOS = {"units", "find", "llm-prepare", "llm-ingest", "eval", "blind", "score", "assets-scan", "assets-check", "assets-describe", "assets-index", "clip", "render",
                    "assets-find", "assets-fetch", "assets-migrate", "assets-migrate-schema", "assets-catalog", "assets-stage", "assets-adopt", "assets-describe-episode", "assets-preview", "assets-preview-exclude", "assets-preview-list", "asset-search", "seams", "align", "captions", "ref-add", "ref-analyze", "ref-style", "clip-score", "clip-variants", "interlude-list", "interlude-proof", "test",
                    "transcribe", "context", "track", "validate", "recipe", "cutout", "words", "signals", "download-episode", "download-asset",
                    "llm-models-refresh", "llm-ping", "prompts-check", "llm-budget", "llm-task-smoke",
                    "doctor", "status", "runs", "clip-audit", "faces", "post-seo", "post-build", "post-check", "clip-rename", "cortes-migrate",
                    "campaign-init", "campaign-tracking", "post-send", "post-upload", "post", "post-job", "submit-queue", "postiz-accounts", "contentrewards-links", "contentrewards", "delete-post", "swarm",
                    "list", "show", "validate-effect", "index", "explain-order", "eval-effect", "scan-sounds",
                    "clip-review",
                    "clip-broll-status", "clip-pendencias", "handoff",
                    # F9: camada de intencao e gatilhos por campanha
                    "gatilhos-draft", "gatilhos-approve", "gatilhos-show", "swarm-fx", "eval-effects",
                    "workflow",   # F9 (workflow-desacoplado)
                    "highlights",  # automação do EP (2026-12-27): fase automática do workflow
                    "scraper"}    # scraper desacoplado (F3; F9 adiciona o subcomando metrics)


def doc(nome, comandos):
    return {"schema": "factory/1", "nome": nome, "camada": "dados", "descricao": "x", "entradas": [], "saidas": [], "versao": "1", "comandos": comandos}


def make_pkg(root: Path, pkg: str, factories: dict) -> None:
    """factories: nome -> (factory.json dict ou None, cli.py texto ou None). Cria o pacote `pkg` em root/pkg."""
    (root / pkg).mkdir()
    (root / pkg / "__init__.py").write_text("", encoding="utf-8")
    for n, (fj, cli) in factories.items():
        d = root / pkg / n
        d.mkdir()
        (d / "__init__.py").write_text("", encoding="utf-8")
        if fj is not None:
            (d / "factory.json").write_text(json.dumps(fj), encoding="utf-8")
        if cli is not None:
            (d / "cli.py").write_text(cli, encoding="utf-8")


def cli_src(*cmds):
    return "def register(sub):\n" + "".join(f"    sub.add_parser({c!r})\n" for c in cmds) + "    pass\n"


class TestContratoReal(unittest.TestCase):
    def test_todas_as_factories_validas(self):
        self.assertEqual(fc.validate_dir(), [])

    def test_pastas_com_cli_tem_factory_json_e_vice_versa(self):
        self.assertEqual(fc.scan(), ([], []))

    def test_todo_comando_antigo_continua_registrado(self):
        p = climain.build_parser()
        sub = next(a for a in p._actions if isinstance(a, argparse._SubParsersAction))
        self.assertEqual(set(sub.choices), COMANDOS_ANTIGOS)

    def test_comandos_declarados_batem_com_os_registrados(self):
        self.assertEqual(sorted(registry.register_all(argparse.ArgumentParser().add_subparsers(), {})), sorted(COMANDOS_ANTIGOS - {"test"}))

    def test_imports_diretos_sem_shim(self):
        from cli.main import main
        from factories.reference.reference import REF_ROOT, analyze, slugify
        self.assertIs(main, climain.main)
        self.assertEqual(REF_ROOT.name, "referencias")
        self.assertEqual(slugify("A b!"), "a-b")
        self.assertTrue(callable(analyze))


class TestHelpFluxo(unittest.TestCase):
    """Task 2: helps de post-job/submit-queue ganham a seção Fluxo."""

    def test_fluxo_nos_helps_registrados(self):
        p = climain.build_parser()
        sub = next(a for a in p._actions if isinstance(a, argparse._SubParsersAction))
        for nome in ("post-job", "submit-queue"):
            with self.subTest(cmd=nome):
                texto = sub.choices[nome].format_help()
                self.assertIn("Fluxo:", texto)
                self.assertIn("submit_at", texto)
                self.assertIn("expired", texto)

    def test_docs_apontam_fluxo_novo_post_job_submit_queue(self):
        raiz = Path(__file__).resolve().parents[2]
        agents = (raiz / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("post-job", agents)
        self.assertIn("submit-queue --campaign <c> --submit", agents)
        self.assertIn("2026-12-30-next-command-helper-design", agents)
        manual = (raiz / "docs" / "planejamento" / "arquitetura"
                  / "23-manual-operacional-agente.md").read_text(encoding="utf-8")
        self.assertIn("Fluxo novo (kazlic e marcas browse)", manual)
        self.assertIn("não submeter antes do `submit_at`", manual)
        self.assertIn("não forçar expired sem OK", manual)
        self.assertIn("não usar `post-send` como caminho da marca", manual)
        # fluxo velho preservado (Postiz segue válido p/ outras campanhas)
        self.assertIn("post-send/post-upload", manual)


class TestValidador(unittest.TestCase):
    def test_validate(self):
        self.assertEqual(fc.validate(doc("a", ["x"]), "a"), [])
        self.assertTrue(any("nome" in e for e in fc.validate(doc("a", ["x"]), "b")))
        self.assertTrue(any("schema" in e for e in fc.validate({**doc("a", ["x"]), "schema": "factory/2"})))
        for campo in fc.REQUIRED:
            d = doc("a", ["x"]); del d[campo]
            self.assertTrue(any(campo in e for e in fc.validate(d)), campo)
        self.assertTrue(fc.validate(doc("a", [])))
        self.assertTrue(fc.validate(doc("a", ["x", "x"])))
        self.assertTrue(fc.validate([]))


class TestRegistroSintetico(unittest.TestCase):
    def _run(self, factories, donos=None):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        pkg = "fakepkg_" + str(abs(hash(tmp.name)))
        make_pkg(root, pkg, factories)
        sys.path.insert(0, str(root)); self.addCleanup(sys.path.remove, str(root))
        self.addCleanup(lambda: [sys.modules.pop(k) for k in list(sys.modules) if k.startswith(pkg)])
        importlib.invalidate_caches()
        sub = argparse.ArgumentParser().add_subparsers()
        return registry.register_all(sub, donos or {}, package=pkg, root=root / pkg)

    def test_descobre_sem_lista_manual(self):
        r = self._run({"a": (doc("a", ["um"]), cli_src("um")), "b": (doc("b", ["dois", "tres"]), cli_src("dois", "tres"))})
        self.assertEqual(r, {"um": "a", "dois": "b", "tres": "b"})

    def test_colisao_entre_factories(self):
        with self.assertRaises(registry.RegistryError) as cm:
            self._run({"a": (doc("a", ["x"]), cli_src("x")), "b": (doc("b", ["x"]), cli_src("x"))})
        self.assertIn("colisão", str(cm.exception)); self.assertIn("'a'", str(cm.exception)); self.assertIn("'b'", str(cm.exception))

    def test_colisao_com_comando_do_nucleo(self):
        with self.assertRaises(registry.RegistryError):
            self._run({"a": (doc("a", ["test"]), cli_src("test"))}, {"test": "cli"})

    def test_cli_sem_factory_json_falha(self):
        with self.assertRaises(registry.RegistryError) as cm:
            self._run({"a": (None, cli_src("x"))})
        self.assertIn("a: tem cli.py mas não tem factory.json", str(cm.exception))

    def test_factory_json_sem_cli_falha(self):
        with self.assertRaises(registry.RegistryError):
            self._run({"a": (doc("a", ["x"]), None)})

    def test_comandos_declarados_diferentes_falha(self):
        with self.assertRaises(registry.RegistryError) as cm:
            self._run({"a": (doc("a", ["x", "y"]), cli_src("x"))})
        self.assertIn("declara", str(cm.exception))

    def test_sem_register_falha(self):
        with self.assertRaises(registry.RegistryError):
            self._run({"a": (doc("a", ["x"]), "pass\n")})


if __name__ == "__main__":
    unittest.main()
