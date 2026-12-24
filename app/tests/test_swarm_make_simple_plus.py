"""F7 (swarm-simplificacao): `swarm make --ids` -> clip.json simple-plus + `_fontes/<v>/broll.md`. Transporte falso, sem rede, sem render, sem subprocesso."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex  # noqa: E402
from factories.agents.swarm import make, replay  # noqa: E402
from factories.agents.swarm.agentes import pool  # noqa: E402
from factories.edit import broll_plan as BP, recipe as R  # noqa: E402
from tests.test_swarm_pool import _rodar  # noqa: E402


def _sha(p: Path) -> str:
    return hashlib.sha1(p.read_bytes()).hexdigest()


class CtxFalso:
    """`ctx.ask` falso: devolve `mostrar`/`busca` para todo ponto pedido (ou falha). Conta as chamadas por capacidade."""

    def __init__(self, falha=False):
        self.calls, self.falha, self.users = [], falha, []

    def ask(self, capability, prompt_id, user, validate, **kw):
        self.calls.append(capability)
        self.users.append(user)
        if self.falha:
            raise RuntimeError("modelo caiu")
        ids = [ln.split(":")[0].lstrip("- ") for ln in user.splitlines() if ln.startswith("- p")]
        data = {"pontos": [{"id": i, "mostrar": f"imagem de {i}", "busca": f"search footage {i}"} for i in ids]}
        assert validate(data) is None
        return SimpleNamespace(data=data, model="nvidia/fake:free")


class Cliente:
    def __init__(self):
        self.budget = SimpleNamespace(session=0)


def _momento_longo(doc):
    """Candidato do pool com duração entre 38 e 55 s (clipe típico de simple-plus)."""
    for cd in doc["candidates"]:
        m = cd["moment"]
        if 38 <= m["end"] - m["start"] <= 55:
            return m
    raise AssertionError("fixture sem momento de 38-55 s")


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, _, _ = _rodar()
        cls.moment = _momento_longo(cls.doc)
        cls.fx = replay.load()

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.root = Path(self._t.name)
        self.c = replay._campaign(self.root, self.fx)
        run = self.c.runs / "20261209-000000_swarm"
        run.mkdir(parents=True)
        (run / "run.json").write_text(json.dumps({"episode": replay.EPISODE}), encoding="utf-8")
        (run / "moments.json").write_text(json.dumps({"moments": [self.moment]}), encoding="utf-8")
        self.run = run
        self.pre_chamadas, self.render_chamadas = [], []

    def tearDown(self):
        self._t.cleanup()

    # --- funções injetadas
    def spec_fn(self, c, ns, momento=None):
        m = momento
        recipe = R.load(ns.recipe)
        spec = {"schema": "clip/1", "recipe": ns.recipe, "campaign": c.name, "episode": ns.episode, "segments": [[m["start"], m["end"]]], "cameras": [],
                "hook": m.get("overlay", []), "title": m.get("title", ""), "tags": [], "triggers": [], "id": ns.id, "nome": ns.name}
        return spec, recipe, self.fx["words"], []

    def preflight_fn(self, c, spec, recipe, escopo="completo"):
        """Faz o papel do pré-voo para o gate: lê o plano da versão e acusa `broll_pendente`.
        No escopo roteiro (RF1) o material de B-roll não reprova — só o pré-voo completo acusa."""
        self.pre_chamadas.append(spec)
        if escopo == "roteiro":
            return {"rc": 0, "erros": [], "avisos": [], "md": str(spec.parent.parent / "preflight.md"), "falha": ""}
        pl = BP.carregar(spec.parent / "broll.md")
        erros = [f"pré-voo ERRO [{f['codigo']}] {f['t']:.1f}s: {f['msg']}" for f in pl["achados"] if f["nivel"] == "ERRO"]
        return {"rc": 0, "erros": erros, "avisos": [], "md": str(spec.parent.parent / "preflight.md"), "falha": ""}

    def render_fn(self, c, spec, recipe, versao, cid):
        self.render_chamadas.append((spec, recipe, versao, cid))
        return {"ok": False, "falha": "render de teste não deve rodar"}

    def rodar(self, ctx=None, indice=None, render=False, recipe="", resolvidos=None):
        ctx = ctx or CtxFalso()
        a = Namespace(recipe=recipe, render=render, version="")
        res = resolvidos or [{"ep": replay.EPISODE, "run": self.run, "moment": self.moment}]
        out = make.make_ids(self.c, a, res, Cliente(), lambda ep, run: ctx, preflight_fn=self.preflight_fn, render_fn=self.render_fn,
                            score_fn=lambda *x: {"ok": False}, spec_fn=self.spec_fn, indice=indice if indice is not None else [], log=lambda *x: None)
        return out, ctx


class MakeIds(Base):
    def test_make_ids_gera_clip_simple_plus(self):
        out, _ = self.rodar()
        r = out[0]
        from core.cliplayout import read_spec as _rs_sp
        spec = _rs_sp(Path(r["spec"]))
        self.assertEqual(spec["recipe"], "podcasts/cheio/limpa")
        p = Path(r["spec"])
        self.assertEqual((p.name, p.parent.name, p.parent.parent.name), ("clip.yaml", "a", "_fontes"))
        self.assertRegex(p.parent.parent.parent.name, r"^\d{3} ")                  # cortes/<NNN Título>/
        self.assertTrue(Path(r["broll_md"]).is_file())

    def test_make_recusa_outra_receita(self):
        for ruim in ("podcasts/dividido", "podcasts/interludio/simples", "standard"):
            with self.assertRaises(SystemExit):
                make.exigir_cheio_limpa(ruim)
        for ok in ("", "podcasts/cheio/limpa", "podcasts/cheio/limpa", "simple-plus"):
            self.assertEqual(make.exigir_cheio_limpa(ok), make.CHEIO_LIMPA)
        with self.assertRaises(SystemExit):
            self.rodar(recipe="podcasts/dividido")

    def test_make_gera_broll_md_cadencia(self):
        out, _ = self.rodar()
        dur_txt = Path(out[0]["broll_md"]).read_text(encoding="utf-8")
        h, rows = BP.parse_doc(dur_txt)
        from core.cliplayout import read_spec as _rs_sp2
        spec = _rs_sp2(Path(out[0]["spec"]))
        rec = R.load(make.CHEIO_LIMPA)
        dur = sum(b - a for a, b in spec["segments"]) / rec["speed"]
        self.assertGreaterEqual(len(rows), 5)
        self.assertIn("cadência", h)
        fins = [0.0] + [r["fim"] for r in rows]
        for k, r in enumerate(rows):
            self.assertLessEqual(r["fim"] - r["inicio"], 2.0 + 1e-6)
            self.assertLessEqual(r["inicio"] - fins[k], 5.0 + 1e-6, f"fala sem B-roll antes do ponto {r['n']}")
            if k:
                self.assertGreaterEqual(r["inicio"] - fins[k], 3.0 - 0.02)                 # spacing_s da receita
            self.assertLessEqual(r["fim"], dur - 1.0 + 1e-6)                               # nunca no último 1 s
            self.assertTrue(r["busca"] and r["busca"] != "—")
        self.assertLessEqual(dur - rows[-1]["fim"], 5.0 + 1e-6)
        hook = next((ph["end"] for ph in spec.get("phases", []) if ph["role"] == "hook"), 0.0)
        self.assertGreaterEqual(rows[0]["inicio"], hook - 1e-6)

    def test_make_broll_llm_falha_usa_busca_do_codigo(self):
        out, ctx = self.rodar(ctx=CtxFalso(falha=True))
        md = Path(out[0]["broll_md"]).read_text(encoding="utf-8")
        h, rows = BP.parse_doc(md)
        self.assertTrue(out[0]["passos"]["broll_plan"]["sem_ia"])
        self.assertIn("sem_ia", h)
        for r in rows:
            self.assertNotIn(r["busca"], ("", "—"))
            self.assertIn("sem_ia", r["mostrar"])
        self.assertEqual(out[0]["status"], "reprovado_no_preflight")                      # plano sai igual; faltam os arquivos

    def test_make_uma_chamada_por_clipe(self):
        out, ctx = self.rodar()
        _, rows = BP.parse_doc(Path(out[0]["broll_md"]).read_text(encoding="utf-8"))
        lotes = -(-len(rows) // 8)                                                # F3 (PRD-2): teto de 8 pontos/lote
        self.assertEqual(set(ctx.calls), {"broll_plan"})                          # só broll_plan; nenhuma do creator
        self.assertEqual(len(ctx.calls), lotes)
        self.assertEqual(out[0]["passos"]["broll_plan"]["requisicoes_llm"], lotes)
        for user in ctx.users:
            self.assertNotRegex(user, r"\d+\.\d+\s*s\b")                                       # a IA nunca vê segundos

    def test_make_nao_renderiza_com_broll_pendente(self):
        out, _ = self.rodar(render=True)
        r = out[0]
        self.assertEqual(r["status"], "reprovado_no_preflight")
        self.assertTrue(any("broll_pendente" in m for m in r["motivos"]))
        self.assertEqual(self.render_chamadas, [])
        self.assertEqual(list(Path(r["clip_dir"]).glob("*.mp4")), [])

    def test_make_preserva_linhas_ok(self):
        out, ctx = self.rodar()
        md = Path(out[0]["broll_md"])
        h, rows = BP.parse_doc(md.read_text(encoding="utf-8"))
        rows[0].update(arquivo="canelo.mp4", src_start=3.0, status="ok")
        rows[1].update(status="sem_material")
        md.write_bytes(BP.render(rows, h).encode("utf-8"))
        sha_spec, sha_md = _sha(Path(out[0]["spec"])), _sha(md)
        out2, ctx2 = self.rodar()
        self.assertEqual(ctx2.calls, [])                                                    # mesma linha do tempo: 0 chamada
        self.assertEqual((_sha(Path(out2[0]["spec"])), _sha(md)), (sha_spec, sha_md))      # nada sobrescrito
        self.assertEqual(Path(out2[0]["clip_dir"]), Path(out[0]["clip_dir"]))              # mesma pasta (estado do run)
        _, rows2 = BP.parse_doc(md.read_text(encoding="utf-8"))
        self.assertEqual([r["status"] for r in rows2[:2]], ["ok", "sem_material"])

    def test_make_nova_linha_do_tempo_mescla_linhas_ok(self):
        out, _ = self.rodar()
        md = Path(out[0]["broll_md"])
        h, rows = BP.parse_doc(md.read_text(encoding="utf-8"))
        rows[0].update(arquivo="canelo.mp4", src_start=3.0, status="ok")
        md.write_bytes(BP.render(rows, h).encode("utf-8"))
        spec_p = Path(out[0]["spec"])
        from core.cliplayout import read_spec as _rs_sp3
        spec = _rs_sp3(spec_p)
        spec["segments"][0][1] -= 0.01                                                    # fim do corte mexeu: outra linha do tempo, mesmos pontos
        spec_p.write_text(json.dumps(spec), encoding="utf-8")
        # RF4 (PRD-2): a linha `ok` só sobrevive porque o arquivo valida no índice injetado (porta do PRD-1)
        idx = [{"arquivo": "canelo.mp4", "nome": "canelo.mp4", "dur_s": 20.0, "termos": {"search": 2.0, "footage": 2.0}, "origem": "assets/ep",
                "flags": {"revisado": True, "sensitive": False, "ai_generated": False, "licenca": "third-party"}}]
        out2, ctx2 = self.rodar(indice=idx)
        self.assertEqual(set(ctx2.calls), {"broll_plan"})
        self.assertEqual(len(ctx2.calls), out2[0]["passos"]["broll_plan"]["requisicoes_llm"])   # F3: nº de lotes executados
        _, rows2 = BP.parse_doc(md.read_text(encoding="utf-8"))
        self.assertEqual((rows2[0]["status"], rows2[0]["arquivo"]), ("ok", "canelo.mp4"))   # linha ok do usuário sobreviveu

    def test_make_reaproveita_a_biblioteca(self):
        # arquivo da biblioteca que casa com todas as buscas ("search"), 8 s: serve a vários pontos com src_start diferentes
        idx = [{"arquivo": "asset:abc123def456", "nome": "x.mp4", "dur_s": 20.0, "termos": {"search": 2.0, "footage": 2.0}, "origem": "assets/ep",
                "flags": {"revisado": True, "sensitive": False, "ai_generated": False, "licenca": "third-party"}}]
        out, _ = self.rodar(indice=idx)
        _, rows = BP.parse_doc(Path(out[0]["broll_md"]).read_text(encoding="utf-8"))
        oks = [r for r in rows if r["status"] == "ok"]
        self.assertGreaterEqual(len(oks), 2)
        self.assertEqual({r["arquivo"] for r in oks}, {"asset:abc123def456"})
        self.assertEqual(len({r["src_start"] for r in oks}), len(oks))                      # janelas diferentes do mesmo arquivo
        self.assertEqual(out[0]["passos"]["broll_plan"]["reuso"], len(oks))


class Localizar(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.root = Path(self._t.name)
        s = replay.settings.load()
        (self.root / s.paths.pastas["documentos"]).mkdir(parents=True)
        from core.paths import Campaign
        self.c = Campaign(root=self.root)
        for n, (ep, ids) in enumerate({"ep1": ["m001", "m002"], "ep2": ["m001", "m003"]}.items()):
            d = self.c.runs / f"2026120{n + 1}-000000_swarm"
            d.mkdir(parents=True)
            (d / "run.json").write_text(json.dumps({"episode": ep}), encoding="utf-8")
            (d / "moments.json").write_text(json.dumps({"moments": [{"id": i} for i in ids]}), encoding="utf-8")

    def tearDown(self):
        self._t.cleanup()

    def test_id_repetido_entre_episodios(self):
        with self.assertRaises(SystemExit) as cm:
            make.localizar_momentos(self.c, ["m001"], "all")
        self.assertIn("ep1", str(cm.exception))
        self.assertIn("ep2", str(cm.exception))
        r = make.localizar_momentos(self.c, ["m001"], "ep2")
        self.assertEqual([(x["ep"], x["moment"]["id"]) for x in r], [("ep2", "m001")])
        r = make.localizar_momentos(self.c, ["ep1:m001", "m002", "m003"], "all")
        self.assertEqual([x["ep"] for x in r], ["ep1", "ep1", "ep2"])
        with self.assertRaises(SystemExit):
            make.localizar_momentos(self.c, ["m003"], "ep1")                                # m003 só existe em ep2
        with self.assertRaises(SystemExit):
            make.localizar_momentos(self.c, ["m999"], "all")


if __name__ == "__main__":
    unittest.main()
