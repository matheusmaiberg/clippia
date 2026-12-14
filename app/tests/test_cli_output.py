"""Saída compacta/json e identidade do CLI (clippia, não `app/run.py`)."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cli import main as climain  # noqa: E402
from cli import output  # noqa: E402


def _fn_longo(_a):
    print("cabeçalho da operação")
    for i in range(20):
        print(f"  linha de progresso {i} " + "x" * 200)
    print("ERRO: exemplo")
    print("-> cuts/C01/standard.mp4")


class TestIdentidade(unittest.TestCase):
    def test_prog_e_ajuda_curta(self):
        p = climain.build_parser()
        self.assertEqual(p.prog, "clippia")
        ajuda = p.format_help()
        self.assertIn("usage: clippia <comando>", ajuda)
        self.assertIn("--version", ajuda)
        self.assertIn("--compact", ajuda)
        self.assertIn("--json", ajuda)
        self.assertNotIn("py -3.12", ajuda)
        self.assertLess(len(ajuda), 8200)  # índice curto; sobe para acomodar novos comandos (F9: gatilhos-*, swarm-fx, eval-effects)

    def test_sem_comando_mostra_ajuda(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = climain.main([])
        self.assertEqual(rc, 0)
        self.assertIn("usage: clippia <comando>", buf.getvalue())

    def test_flags_sao_aceitas_em_qualquer_posicao(self):
        self.assertEqual(climain._extrair_flags(["--compact", "clip", "--id", "C01"]),
                         (["clip", "--id", "C01"], "compacto"))
        self.assertEqual(climain._extrair_flags(["clip-score", "--json"]),
                         (["clip-score"], "json"))


class TestResumo(unittest.TestCase):
    def test_mantem_resultado_e_corta_detalhe(self):
        r = output.resumo("início\n  detalhe " + "y" * 300 + "\nERRO: ruim\n-> saida.mp4", "ok")
        self.assertIn("ERRO: ruim", r)
        self.assertIn("-> saida.mp4", r)
        self.assertTrue(all(len(l) <= 140 for l in r))

    def test_sem_saida(self):
        self.assertEqual(output.resumo("", "ok"), ["ok: sem saída de texto"])


class TestExecutar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        antigo = output._LOG_DIR
        output._LOG_DIR = Path(self.tmp.name)
        self.addCleanup(setattr, output, "_LOG_DIR", antigo)
        self.addCleanup(output.set_modo, "normal")

    def test_compacto_grava_log_e_imprime_resumo(self):
        output.set_modo("compacto")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            output.executar("clip", _fn_longo, None)
        texto = buf.getvalue()
        self.assertIn("clip: ok", texto)
        self.assertIn("ERRO: exemplo", texto)
        self.assertLess(len(texto), 1200)
        logs = list(Path(self.tmp.name).glob("*.log"))
        self.assertEqual([p.name for p in logs], ["ultimas-1000.log"])
        self.assertIn("linha de progresso 19", logs[0].read_text(encoding="utf-8-sig"))

    def test_json_e_um_objeto(self):
        output.set_modo("json")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            output.executar("clip", _fn_longo, None)
        objeto = json.loads(buf.getvalue().strip())
        self.assertEqual(objeto["comando"], "clip")
        self.assertEqual(objeto["status"], "ok")
        self.assertIn("ERRO: exemplo", objeto["resumo"])

    def test_json_inclui_dados_estruturados(self):
        def fn(_a):
            print("clip pronto")
            return {"mp4": "cuts/C01/split.mp4", "dur_s": 42.5, "avisos": 0}

        output.set_modo("json")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            output.executar("clip", fn, None)
        objeto = json.loads(buf.getvalue().strip())
        self.assertEqual(objeto["dados"], {"mp4": "cuts/C01/split.mp4", "dur_s": 42.5, "avisos": 0})

    def test_systemexit_0_nao_vira_erro(self):
        def fn(_a):
            print("tudo bem")
            raise SystemExit(0)

        output.set_modo("compacto")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            output.executar("test", fn, None)
        self.assertIn("test: ok", buf.getvalue())

    def test_json_preserva_dados_mesmo_com_exit_nao_zero(self):
        """Comando com resultado parcial (ex.: contentrewards com pendente) levanta
        SystemExit(1) com `.dados` anexado: o --json mantém `dados` e o exit."""
        def fn(_a):
            print("parcial coletado")
            print("ERRO: pendente: tiktok")
            e = SystemExit(1)
            e.dados = {"links": {"youtube": "https://www.youtube.com/shorts/x"}, "pendentes": {"tiktok": "ERROR"}}
            raise e

        output.set_modo("json")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit) as cm:
            output.executar("contentrewards", fn, None)
        self.assertEqual(cm.exception.code, 1)
        objeto = json.loads(buf.getvalue())
        self.assertEqual(objeto["status"], "erro")
        self.assertEqual(objeto["dados"]["pendentes"], {"tiktok": "ERROR"})
        self.assertEqual(objeto["dados"]["links"]["youtube"], "https://www.youtube.com/shorts/x")

    def test_systemexit_com_motivo_aparece_no_json(self):
        def fn(_a):
            raise SystemExit("spec não encontrado: layout versionado")

        output.set_modo("json")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit):
            output.executar("clip-audit", fn, None)
        objeto = json.loads(buf.getvalue())
        self.assertEqual(objeto["status"], "erro")
        self.assertIn("spec não encontrado: layout versionado", objeto["resumo"])
        self.assertNotEqual(objeto["resumo"], ["ERRO: sem saída de texto"])

    def test_caminhos_de_jsonl_nao_colidem_no_mesmo_segundo(self):
        # O log legível é um só (rolante); o .jsonl por comando continua único.
        self.assertNotEqual(output.caminho_jsonl("clip"), output.caminho_jsonl("clip"))
        self.assertEqual(output.caminho_log("clip"), output.caminho_rolling())

    def test_modo_normal_nao_captura(self):
        output.set_modo("normal")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            output.executar("clip", lambda _a: print("direto"), None)
        self.assertEqual(buf.getvalue().strip(), "direto")
        self.assertEqual(list(Path(self.tmp.name).glob("*.log")), [])


if __name__ == "__main__":
    unittest.main()
