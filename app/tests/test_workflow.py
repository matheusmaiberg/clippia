"""F9 / G9: `clippia workflow` (status, run, phase, make) com subprocesso falso e campanha temporária."""
import argparse
import ast
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cli import main as climain  # noqa: E402
from cli import registry  # noqa: E402
from factories.workflow import cli as W  # noqa: E402

DIR = Path(__file__).resolve().parents[1] / "factories" / "workflow"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = Path(self.tmp.name)
        self.c = SimpleNamespace(**{p: r / p for p in ("bruto", "transcricao", "documentos", "runs", "cortes", "cache")})
        for p in vars(self.c).values():
            p.mkdir()
        # mínimo que o handoff (best-effort no fim do run) lê da campanha
        self.c.root = r
        self.c.name = "camp"
        self.c.transcript = lambda ep="ep1": self.c.transcricao / f"{ep}.json"
        self.c.audio = lambda ep="ep1": self.c.transcricao / "audio" / f"{ep}.wav"
        self.c.documento = lambda nome: self.c.documentos / nome
        self._camp, self._exec = W._campanha, W.EXEC
        W._campanha = lambda a: (self.c, "ep1")
        self.chamadas, self.rc = [], {}
        W.EXEC = self._falso

    def tearDown(self):
        W._campanha, W.EXEC = self._camp, self._exec
        self.tmp.cleanup()

    def _falso(self, argv):
        self.chamadas.append(argv)
        return self.rc.get(" ".join(argv[:3]), 0)

    def touch(self, rel, t=None):
        pasta, resto = rel.split("/", 1)
        p = getattr(self.c, pasta) / resto
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
        if pasta == "runs" and not (p.parent / "run.json").exists():
            (p.parent / "run.json").write_text(json.dumps({"episode": "ep1"}))
        if t:
            os.utime(p, (t, t))

    def args(self, **kw):
        return argparse.Namespace(**{"campaign": "camp", "episode": "episodio", "until": "", "nome": "", "ids": "", "render": False, **kw})

    def rodar(self, fn, a):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                r = fn(a)
            except SystemExit as e:
                r = e
        return r, buf.getvalue()


class TestWorkflow(Base):
    def test_g91_status_lista_e_proximo(self):
        self.touch("bruto/a.mp4")
        self.touch("transcricao/ep1.json")
        r, out = self.rodar(W.cmd_status, self.args())
        estados = {l["fase"]: l["estado"] for l in r["fases"]}
        self.assertEqual(estados["download"], "pronta")
        self.assertEqual(estados["transcribe"], "pronta")
        self.assertEqual(estados["units"], "falta")          # sem cache/units/*.json: conservador
        self.assertEqual(estados["gatilhos"], "manual")
        self.assertIn("próximo: clippia units --campaign camp --episode ep1", out)   # captions ja pronta (plataforma)

    def test_units_pronta_com_cache_mais_novo_que_a_transcricao(self):
        self.touch("transcricao/ep1.json", time.time() - 500)
        self.touch("cache/units/deadbeefcafe.json", time.time() - 100)
        r, _ = self.rodar(W.cmd_status, self.args())
        self.assertEqual({l["fase"]: l["estado"] for l in r["fases"]}["units"], "pronta")

    def test_units_desatualizada_com_cache_velho(self):
        self.touch("transcricao/ep1.json", time.time() - 100)
        self.touch("cache/units/deadbeefcafe.json", time.time() - 500)
        r, _ = self.rodar(W.cmd_status, self.args())
        self.assertEqual({l["fase"]: l["estado"] for l in r["fases"]}["units"], "falta")

    def test_transcricao_plataforma_conta_como_pronta(self):
        self.touch("bruto/a.mp4")
        self.touch("transcricao/ep1.yt.json")
        r, _ = self.rodar(W.cmd_status, self.args())
        estados = {l["fase"]: l["estado"] for l in r["fases"]}
        self.assertEqual(estados["captions"], "pronta")
        self.assertEqual(estados["transcribe"], "pronta")   # plataforma OU whisper
        self.assertNotEqual({l["fase"]: l["comando"] for l in r["fases"]}["transcribe"],
                            {l["fase"]: l["comando"] for l in r["fases"]}["captions"])

    def test_g91_cobre_fases_do_mapa(self):
        nomes = [f["nome"] for f in W._fases()]
        for n in ("download", "captions", "transcribe", "units", "episode_map", "pool", "nota", "moments", "clip_json", "broll", "preflight", "render"):
            self.assertIn(n, nomes)

    def test_submit_queue_depois_do_post_send_manual(self):
        fases = W._fases()
        nomes = [f["nome"] for f in fases]
        self.assertIn("submit_queue", nomes)
        self.assertLess(nomes.index("post_send"), nomes.index("submit_queue"))
        f = fases[nomes.index("submit_queue")]
        self.assertEqual(f["comando"], ["submit-queue", "--campaign", "{campaign}"])
        self.assertEqual(f["precisa"], ["documentos/posts.yaml"])
        self.assertEqual(f["gera"], ["documentos/posts.yaml"])
        self.assertIs(f["manual"], True)
        self.assertIn("submit no CR/Whop apos o atraso", f["motivo"])
        # trava: fase manual nunca executa o subprocesso (workflow run/phase
        # só imprime) — submit real jamais sai do workflow sozinho.
        r, out = self.rodar(W.cmd_phase, self.args(nome="submit_queue"))
        self.assertEqual(r["parou_em"], "submit_queue")
        self.assertEqual(self.chamadas, [])
        self.assertIn("comando que falta: clippia submit-queue --campaign camp", out)

    def test_status_mostra_submit_queue_como_manual(self):
        r, out = self.rodar(W.cmd_status, self.args())
        estados = {l["fase"]: l["estado"] for l in r["fases"]}
        self.assertEqual(estados["submit_queue"], "manual")
        self.assertIn("[manual] submit_queue", out)
        cmd = {l["fase"]: l["comando"] for l in r["fases"]}["submit_queue"]
        self.assertEqual(cmd, "clippia submit-queue --campaign camp")

    def test_post_documenta_passo_real_post_job(self):
        post = next(f for f in W._fases() if f["nome"] == "post")
        self.assertIn("post-job", post["motivo"])
        self.assertEqual(post["gera"], [])  # semântica de `pronta` global intocada

    def test_g91_artefato_velho_nao_e_pronto(self):
        self.touch("transcricao/ep1.json", time.time())
        self.touch("runs/r1_swarm/episode_map.phase.json", time.time() - 500)
        r, _ = self.rodar(W.cmd_status, self.args())
        self.assertEqual({l["fase"]: l["estado"] for l in r["fases"]}["episode_map"], "falta")

    def test_fase_do_swarm_so_conta_o_run_do_proprio_episodio(self):
        self.touch("transcricao/ep1.json", time.time() - 900)
        self.touch("runs/r1_swarm/episode_map.phase.json", time.time() - 500)
        (self.c.runs / "r1_swarm" / "run.json").write_text(json.dumps({"episode": "ep2"}))
        r, _ = self.rodar(W.cmd_status, self.args())
        self.assertEqual({l["fase"]: l["estado"] for l in r["fases"]}["episode_map"], "falta")
        self.touch("runs/r2_swarm/episode_map.phase.json", time.time() - 400)      # run.json do ep1
        r, _ = self.rodar(W.cmd_status, self.args())
        self.assertEqual({l["fase"]: l["estado"] for l in r["fases"]}["episode_map"], "pronta")

    def test_g92_run_na_ordem_e_para_na_manual(self):
        self.touch("bruto/a.mp4")
        self.touch("transcricao/ep1.json")
        r, out = self.rodar(W.cmd_run, self.args())
        self.assertEqual(self.chamadas[0][0], "units")
        ate = [c[3] for c in self.chamadas if c[:2] == ["swarm", "run"] and "--until" in c]
        self.assertEqual(ate, ["episode_map", "pool", "nota"])
        self.assertEqual([c for c in self.chamadas if c[0] == "highlights"],
                         [["highlights", "--campaign", "camp", "--episode", "ep1"]])  # fase automática após moments
        self.assertEqual(r["parou_em"], "gatilhos")
        self.assertIn("comando que falta: clippia gatilhos-approve", out)
        # handoff best-effort roda TAMBÉM no caminho de parada manual
        self.assertTrue((self.c.documentos / "handoff-ep1.md").is_file())

    def test_captions_falha_cai_para_transcribe(self):
        # EP sem legendas de plataforma (local ou VOD sem captions): captions é
        # provisória, Whisper é a reserva — a falha dela NÃO aborta o run.
        self.touch("bruto/a.mp4")
        self.rc["captions --campaign camp"] = 1
        r, out = self.rodar(W.cmd_run, self.args())
        comandos = [c[0] for c in self.chamadas]
        self.assertIn("transcribe", comandos)
        self.assertLess(comandos.index("captions"), comandos.index("transcribe"))
        self.assertIn("AVISO captions", out)
        self.assertEqual(r["parou_em"], "gatilhos")

    def test_exec_usa_o_mesmo_checkout(self):
        import subprocess as _sp
        capturado = {}

        class _FakePopen:
            def __init__(self, argv, **kw):
                capturado["argv"] = argv
                self.stdout = iter([])

            def wait(self):
                return 0

        orig = W.subprocess.Popen
        W.subprocess.Popen = _FakePopen  # type: ignore[assignment]
        try:
            W._exec(["transcribe", "--campaign", "x"])
        finally:
            W.subprocess.Popen = orig  # type: ignore[assignment]
        argv = capturado["argv"]
        self.assertEqual(argv[0], sys.executable)
        self.assertTrue(argv[1].endswith("run.py"))
        self.assertEqual(argv[2:], ["transcribe", "--campaign", "x"])

    def test_g92_until_para_antes(self):
        self.touch("bruto/a.mp4")
        self.touch("transcricao/ep1.json")
        r, _ = self.rodar(W.cmd_run, self.args(until="units"))
        self.assertEqual(r["executadas"], ["units"])
        self.assertEqual(len(self.chamadas), 1)

    def test_g92_falha_para_o_laco(self):
        self.touch("bruto/a.mp4")
        self.touch("transcricao/ep1.json")
        self.rc["swarm run --until"] = 3
        r, out = self.rodar(W.cmd_run, self.args())
        self.assertIsInstance(r, SystemExit)
        self.assertEqual(r.code, 3)
        self.assertIn("FALHOU em 'episode_map'", out)
        self.assertEqual(sum(1 for c in self.chamadas if c[0] == "swarm"), 1)

    def test_g92_download_ausente_para_com_motivo(self):
        r, out = self.rodar(W.cmd_run, self.args())
        self.assertEqual(r["parou_em"], "download")
        self.assertEqual(self.chamadas, [])

    def test_g92_phase_e_make(self):
        self.rodar(W.cmd_phase, self.args(nome="units"))
        self.assertEqual(self.chamadas[-1][0], "units")
        r, _ = self.rodar(W.cmd_phase, self.args(nome="gatilhos"))
        self.assertEqual(r["parou_em"], "gatilhos")
        self.assertEqual(len(self.chamadas), 1)
        self.rodar(W.cmd_make, self.args(ids="m101,m203"))
        self.assertEqual(self.chamadas[-1][:2], ["swarm", "make"])
        self.assertIn("m101,m203", self.chamadas[-1])
        self.assertNotIn("--render", self.chamadas[-1])
        self.rodar(W.cmd_make, self.args(ids="m101", render=True))
        self.assertIn("--render", self.chamadas[-1])

    def test_g93_nunca_contorna_o_humano(self):
        for nome in ("gatilhos", "review", "render", "clip_json", "post"):
            self.rodar(W.cmd_phase, self.args(nome=nome))
        self.rodar(W.cmd_run, self.args())
        for c in self.chamadas:
            self.assertNotIn(c[0], ("clip-review", "gatilhos-approve", "render"))
            self.assertNotIn("--render", c)
        n = len(self.chamadas)
        for argv in (["clip-review"], ["gatilhos-approve"], ["render"], ["swarm", "make", "--render"]):
            with self.assertRaises(SystemExit):
                W._roda(argv)
        self.assertEqual(len(self.chamadas), n)

    def test_valor_vazio_some_com_a_flag(self):
        f = {"comando": ["x", "--campaign", "{campaign}", "--ids", "{ids}"]}
        self.assertEqual(W._argv(f, self.args(campaign=""), "e"), ["x"])

    def test_g94_sem_import_de_factory(self):
        for p in DIR.glob("*.py"):
            for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                mods = [n.module or ""] if isinstance(n, ast.ImportFrom) else [x.name for x in n.names] if isinstance(n, ast.Import) else []
                for m in mods:
                    self.assertFalse(m.startswith(("factories", "cli")), f"{p.name}: {m}")

    def test_g95_ajuda_enxuta_e_comandos_antigos_vivos(self):
        p = climain.build_parser()
        self.assertIn("workflow", p.description)
        self.assertIn("swarm", p.description)
        for oculto in climain.OCULTOS:
            self.assertNotRegex(p.description, rf"(?m)^  {oculto}\s")
            with self.assertRaises(SystemExit) as e, contextlib.redirect_stdout(io.StringIO()):
                p.parse_args([oculto, "--help"])
            self.assertEqual(e.exception.code, 0)

    def test_g97_tamanho_sem_classes(self):
        src = (DIR / "cli.py").read_text(encoding="utf-8")
        self.assertLessEqual(len(src.splitlines()), 150)
        self.assertFalse([n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ClassDef)])

    def test_g98_sem_flag_de_caminho(self):
        src = (DIR / "cli.py").read_text(encoding="utf-8")
        for flag in ("--out", "--dir", "--path"):
            self.assertNotIn(f'"{flag}"', src)

    def test_contrato_registro(self):
        doc = json.loads((DIR / "factory.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["comandos"], ["workflow"])
        registry.discover()


def _pendencias_md(pronto: bool, bloqueios: str = "", acao: str = "revisao_humana") -> str:
    checks = "\n".join(
        f"- [{'x' if pronto or i else ' '}] `{cid}`: {'ok' if pronto or i else '1 ERRO(s)'} (fonte: x)"
        for i, cid in enumerate(("preflight_sem_erro", "broll_sem_pendencia_bloqueante", "camera_decisao_explicita", "post_nao_stale")))
    return ("# PENDENCIAS — C001 Teste va\n\n"
            f"- status: **{'pronto_para_revisao_humana' if pronto else 'pendente'}**\n"
            f"- pronto_para_revisao_humana: **{'sim' if pronto else 'nao'}**\n"
            f"- proxima_acao: `{acao}`\n\n"
            "## Gate (checklist derivado; nao aprova conteudo)\n" + checks + "\n"
            + (f"- bloqueios: {bloqueios}\n" if bloqueios else ""))


class TestWorkflowPendencias(Base):
    """Fase 3 PRD #3: status aponta PENDENCIAS.md + gate §4.3 (sim/não + motivo), só leitura."""

    def _grava(self, clip: str, texto: str, t: float) -> Path:
        vdir = self.c.cortes / clip / "_fontes" / "a"
        vdir.mkdir(parents=True, exist_ok=True)
        p = vdir / "pendencias.md"
        p.write_text(texto, encoding="utf-8")
        os.utime(p, (t, t))
        return p

    def test_gate_sim_aponta_pendencias_e_motivo_checks_ok(self):
        agora = time.time()
        self._grava("C001 Teste", _pendencias_md(True), agora - 10)
        r, out = self.rodar(W.cmd_status, self.args())
        self.assertIn("pronto pra revisão humana: sim", out)
        self.assertIn("C001 Teste", out)
        self.assertIn("pendencias.md", out)
        self.assertEqual(r["pendencias"][0]["veredito"], "sim")
        self.assertTrue(r["pendencias"][0]["pronto"])
        self.assertIn("4/4", r["pendencias"][0]["motivo"])
        self.assertEqual(self.chamadas, [])          # status nunca executa comando

    def test_gate_nao_mostra_motivo_dos_bloqueios(self):
        agora = time.time()
        bloq = "preflight_sem_erro:1 ERRO(s), broll_sem_pendencia_bloqueante:bloqueios: broll_pendente"
        self._grava("C001 Teste", _pendencias_md(False, bloq, "resolver_broll"), agora - 10)
        r, out = self.rodar(W.cmd_status, self.args())
        self.assertIn("pronto pra revisão humana: não", out)
        self.assertIn("broll_pendente", out)
        self.assertFalse(r["pendencias"][0]["pronto"])
        self.assertIn("broll_pendente", r["pendencias"][0]["motivo"])
        self.assertEqual(r["pendencias"][0]["proxima_acao"], "resolver_broll")

    def test_gate_desatualizado_quando_preflight_e_mais_novo(self):
        agora = time.time()
        p = self._grava("C001 Teste", _pendencias_md(True), agora - 500)
        pf = p.parent / "preflight.md"
        pf.write_text("x", encoding="utf-8")
        os.utime(pf, (agora - 10, agora - 10))
        r, out = self.rodar(W.cmd_status, self.args())
        self.assertIn("pronto pra revisão humana: não", out)
        self.assertIn("desatualizado", r["pendencias"][0]["motivo"])
        self.assertFalse(r["pendencias"][0]["pronto"])

    def test_gate_ilegivel_vira_nao_sem_quebrar_status(self):
        self._grava("C001 Teste", "lixo sem gate\n", time.time() - 10)
        r, out = self.rodar(W.cmd_status, self.args())
        self.assertIn("pronto pra revisão humana: não", out)
        self.assertFalse(r["pendencias"][0]["pronto"])

    def test_sem_pendencias_mas_com_spec_aponta_a_falta(self):
        vdir = self.c.cortes / "C001 Teste" / "_fontes" / "a"
        vdir.mkdir(parents=True)
        (vdir / "clip.json").write_text("{}", encoding="utf-8")
        r, out = self.rodar(W.cmd_status, self.args())
        self.assertIn("pronto pra revisão humana: não", out)
        self.assertIn("sem PENDENCIAS.md", out)
        self.assertEqual(len(r["pendencias"]), 1)

    def test_sem_clipes_sem_linha_de_pendencias(self):
        r, out = self.rodar(W.cmd_status, self.args())
        self.assertEqual(r["pendencias"], [])
        self.assertNotIn("[pendencias]", out)

    def test_multiplos_clipes_ordenados_por_arquivo(self):
        agora = time.time()
        self._grava("C002 Teste", _pendencias_md(True), agora - 10)
        self._grava("C001 Teste", _pendencias_md(False, "post_nao_stale:post_stale", "atualizar_post"), agora - 10)
        r, _ = self.rodar(W.cmd_status, self.args())
        self.assertEqual(len(r["pendencias"]), 2)
        self.assertLess(r["pendencias"][0]["arquivo"], r["pendencias"][1]["arquivo"])


if __name__ == "__main__":
    unittest.main()
