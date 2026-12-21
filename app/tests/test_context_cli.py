"""G5: comando `context` — escrita mínima, idempotência, RF3/RF4, `--check`, avisos."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import jsonschema_lite as JL  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.context import cli  # noqa: E402
from fixtures.context import build  # noqa: E402

SCHEMA_PATH = APP / "factories" / "context" / "schemas" / "context-1.schema.json"


def hash_arvore(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = hashlib.sha1(p.read_bytes()).hexdigest()
    return out


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def campanha(self, nome: str, builder) -> Campaign:
        return Campaign(builder(self.tmp / nome))

    def rodar(self, c: Campaign, **flags) -> tuple[str, dict]:
        """Executa `context` com a campanha apontada e as raízes de escrita no tmp."""
        dados = {"campaign": c.name, "episode": "", "no_write": False, "check": False}
        dados.update(flags)
        args = argparse.Namespace(**dados)
        buffer = io.StringIO()
        settings = SimpleNamespace(paths=SimpleNamespace(raiz_saida=self.tmp))
        with mock.patch.object(cli, "_campanha", return_value=c), mock.patch.object(
            cli, "_settings", return_value=settings
        ), redirect_stdout(buffer):
            m = cli.cmd_context(args)
        return buffer.getvalue(), m


class TestEscrita(Base):
    def test_g5_1_so_os_4_md_mudam(self):
        c = self.campanha("N1", build.campanha_nova)
        antes = hash_arvore(c.root)
        self.rodar(c)
        depois = hash_arvore(c.root)
        mudados = {k for k in set(antes) | set(depois) if antes.get(k) != depois.get(k)}
        self.assertEqual(
            mudados,
            {"documentos/checklist.md", "documentos/moments.md", "documentos/clips.md", "documentos/assets.md"},
        )
        self.assertEqual([p for p in c.root.rglob("*.tmp")], [])

    def test_g5_3_segunda_execucao_nao_escreve(self):
        c = self.campanha("N1", build.campanha_nova)
        self.rodar(c)
        mtimes = {p.name: p.stat().st_mtime_ns for p in c.documento("checklist.md").parent.glob("*.md")}
        antes = hash_arvore(c.root)
        _, m = self.rodar(c)
        depois = hash_arvore(c.root)
        self.assertEqual(antes, depois)
        self.assertEqual(mtimes, {p.name: p.stat().st_mtime_ns for p in c.documento("checklist.md").parent.glob("*.md")})
        self.assertEqual(set(m["arquivos"].values()), {"igual"})

    def test_g5_2_escrita_atomica_falha_no_3o(self):
        c = self.campanha("N1", build.campanha_nova)
        (c.documento("clips.md")).parent.mkdir(parents=True, exist_ok=True)
        (c.documento("clips.md")).write_text("<!-- GERADO por clippia context (antigo) -->\nantigo\n", encoding="utf-8")
        (c.documento("assets.md")).write_text("<!-- GERADO por clippia context (antigo) -->\nantigo\n", encoding="utf-8")
        chamadas = {"n": 0}
        real = os.replace

        def falhar(src, dst):
            chamadas["n"] += 1
            if chamadas["n"] == 3:
                raise OSError("WinError 5: arquivo aberto")
            return real(src, dst)

        with mock.patch("os.replace", side_effect=falhar):
            with self.assertRaises(SystemExit) as cm:
                self.rodar(c)
        self.assertEqual(cm.exception.code, 1)
        self.assertTrue((c.documento("checklist.md")).is_file())
        self.assertTrue((c.documento("moments.md")).is_file())
        self.assertIn("antigo", (c.documento("clips.md")).read_text(encoding="utf-8"))
        self.assertIn("antigo", (c.documento("assets.md")).read_text(encoding="utf-8"))
        self.assertEqual([p for p in c.root.rglob("*.tmp")], [])
        # próxima execução completa
        self.rodar(c)
        for nome in ("checklist.md", "moments.md", "clips.md", "assets.md"):
            self.assertIn("GERADO por clippia context", (c.documento(nome)).read_text(encoding="utf-8"))

    def test_rf4_arquivo_humano_protegido(self):
        c = self.campanha("N1", build.campanha_nova)
        (c.documento("checklist.md")).parent.mkdir(parents=True, exist_ok=True)
        (c.documento("checklist.md")).write_text("# checklist do usuário\n", encoding="utf-8")
        saida, m = self.rodar(c)
        self.assertEqual((c.documento("checklist.md")).read_text(encoding="utf-8"), "# checklist do usuário\n")
        self.assertEqual(m["arquivos"]["checklist.md"], "humano")
        self.assertIn("arquivo_humano", saida)
        for nome in ("moments.md", "clips.md", "assets.md"):
            self.assertEqual(m["arquivos"][nome], "escrito")

    def test_rf3_legado_nao_escreve(self):
        c = self.campanha("L1", build.campanha_legada)
        antes = hash_arvore(c.root)
        settings = SimpleNamespace(paths=SimpleNamespace(raiz_saida=Path("C:/nao/existe")))
        args = argparse.Namespace(campaign=c.name, episode="", no_write=False, check=False)
        buffer = io.StringIO()
        with mock.patch.object(cli, "_campanha", return_value=c), mock.patch.object(
            cli, "_settings", return_value=settings
        ), redirect_stdout(buffer):
            cli.cmd_context(args)
        saida = buffer.getvalue()
        self.assertEqual(hash_arvore(c.root), antes)
        self.assertIn("legado_somente_leitura", saida)
        self.assertIn("# Checklist", saida)
        self.assertIn("C01", saida)  # clipes de cuts/ listados

    def test_no_write_nao_escreve(self):
        c = self.campanha("N1", build.campanha_nova)
        antes = hash_arvore(c.root)
        _, m = self.rodar(c, no_write=True)
        self.assertEqual(hash_arvore(c.root), antes)
        self.assertEqual(set(m["arquivos"].values()), {"diferente"})


class TestCheck(Base):
    def test_g5_6_check_saida_1_quando_divergente(self):
        c = self.campanha("N1", build.campanha_nova)
        self.rodar(c)
        p = c.documento("checklist.md")
        p.write_text(p.read_text(encoding="utf-8") + "adulterado\n", encoding="utf-8")
        antes = hash_arvore(c.root)
        with self.assertRaises(SystemExit) as cm:
            self.rodar(c, check=True)
        self.assertEqual(cm.exception.code, 1)
        self.assertEqual(hash_arvore(c.root), antes)

    def test_g5_6_check_saida_0_quando_igual(self):
        c = self.campanha("N1", build.campanha_nova)
        self.rodar(c)
        antes = hash_arvore(c.root)
        self.rodar(c, check=True)
        self.assertEqual(hash_arvore(c.root), antes)


class TestAvisos(Base):
    def test_g5_7_avisos_n1(self):
        c = self.campanha("N1", build.campanha_nova)
        _, m = self.rodar(c, no_write=True)
        por_codigo = {a["codigo"]: a for a in m["avisos"]}
        codigos = [a["codigo"] for a in m["avisos"]]
        # Cada defeito plantado aparece uma vez, com o alvo certo.
        self.assertEqual(codigos.count("review_desatualizado"), 1)
        self.assertEqual(por_codigo["review_desatualizado"]["alvo"], "002 Clip Dois")
        self.assertEqual(codigos.count("clipe_sem_post_json"), 1)
        self.assertEqual(por_codigo["clipe_sem_post_json"]["alvo"], "002 Clip Dois")
        self.assertEqual(codigos.count("final_por_mtime"), 1)
        self.assertEqual(por_codigo["final_por_mtime"]["alvo"], "cortes/003 Clip Tres")
        # 003 tem só post.md (legado): não é aviso de post.json ausente.
        self.assertEqual(next(cl for cl in m["clipes"] if cl["n"] == 3)["post"], "legado")

    def test_g5_7_avisos_b15(self):
        c = self.campanha("B15", build.campanha_b15)
        # P3: moments.json sobrescrito (só ids).
        run = c.runs / "20261210-000010_swarm"
        (run / "moments.json").write_text(json.dumps({"ids": ["k001"]}), encoding="utf-8")
        _, m = self.rodar(c, no_write=True)
        codigos = [a["codigo"] for a in m["avisos"]]
        self.assertEqual(codigos.count("momento_em_2_clipes"), 2)
        self.assertEqual(codigos.count("moments_json_sobrescrito"), 1)
        self.assertEqual(codigos.count("usado_em_divergente"), 1)
        # Nenhum clipe da B15 tem MP4: não há `clipe_sem_post_json`.
        self.assertEqual(codigos.count("clipe_sem_post_json"), 0)
        alvo = next(a["alvo"] for a in m["avisos"] if a["codigo"] == "moments_json_sobrescrito")
        self.assertTrue(alvo.startswith(".clippia/runs/"))
        self.assertEqual(next(a["alvo"] for a in m["avisos"] if a["codigo"] == "usado_em_divergente"), "asset:ffffffffffff")
        for par in m["avisos"]:
            if par["codigo"] == "momento_em_2_clipes":
                self.assertIn("/", par["alvo"])

    def test_g5_7_avisos_transcricao_velha(self):
        c = self.campanha("V", build.campanha_units)
        _, m = self.rodar(c, no_write=True)
        codigos = [a["codigo"] for a in m["avisos"]]
        self.assertEqual(codigos.count("runs_transcricao_velha"), 1)
        self.assertEqual(codigos.count("units_nao_verificavel"), 1)
        velha = next(a for a in m["avisos"] if a["codigo"] == "runs_transcricao_velha")
        self.assertEqual(velha["nivel"], "ERRO")

    def test_g5_8_duas_lives_sem_episode(self):
        c = self.campanha("N2", build.campanha_duas_lives)
        _, m = self.rodar(c, no_write=True)
        self.assertEqual([e["id"] for e in m["episodios"]], ["epa", "epb"])
        from factories.context import render

        texto = render.checklist(m)
        self.assertIn("## Episódio epa", texto)
        self.assertIn("## Episódio epb", texto)
        arquivos = {"epa": "raw.mp4", "epb": "edited.mp4"}
        for ep in m["episodios"]:
            for comando in ep["comandos"].values():
                if not comando:
                    continue
                if comando.startswith("clippia download-episode"):
                    # download-episode não tem --episode; --arquivo identifica a live.
                    self.assertIn(f"--arquivo {arquivos[ep['id']]}", comando)
                elif comando.startswith("clippia "):
                    self.assertIn(f"--episode {ep['id']}", comando)
                else:
                    self.assertIn(ep["id"], comando)


class TestJson(Base):
    def test_dados_validam_contra_o_schema(self):
        c = self.campanha("N1", build.campanha_nova)
        _, m = self.rodar(c, no_write=True)
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        achados = JL.validate(m, schema, unknown_level="ERRO")
        self.assertEqual([a for a in achados if a["nivel"] == "ERRO"], [], achados)


if __name__ == "__main__":
    unittest.main()
