"""F6 (workflow-desacoplado): `make_ids` com o `montar_spec` REAL sobre o golden do Benavidez.
Só o pré-voo, o render e o score são injetados; a IA do plano de B-roll devolve resposta fixa. Sem rede, sem ffmpeg, sem subprocesso.
Liga o que A7 do PRD apontou separado: clip.json real -> `broll.md` -> `broll_plan.carregar` -> `render.resolve_extras`."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.cliplayout import clip_dir  # noqa: E402
from core.paths import ASSETS_ROOT  # noqa: E402
from factories.agents.swarm import make, replay  # noqa: E402
from factories.edit import broll_plan as BP, recipe as R, render as RD, validar  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402
from tests.test_swarm_make_simple_plus import CtxFalso, Cliente, _momento_longo  # noqa: E402
from tests.test_swarm_pool import _rodar  # noqa: E402


class MakeIdsReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, _, _ = _rodar()
        cls.moment = _momento_longo(cls.doc)
        cls.fx = replay.load()

    def setUp(self):
        # Rodada 7 (câmeras automáticas no montar): o vídeo fake não tem frames
        # p/ o MediaPipe ler — detector injetado (centro fixo), resto do montar real.
        import factories.vision.face as _VF
        self._detect_orig = _VF.detect_center
        _VF.detect_center = lambda _s, _t, _roi, _sw, _sh=None, prefer=None: (960.0, 360.0)
        self._t = tempfile.TemporaryDirectory(prefix="make-real-")
        self.root = Path(self._t.name)
        self.c = replay._campaign(self.root, self.fx)
        (self.c.bruto).mkdir(parents=True, exist_ok=True)
        (self.c.bruto / "raw.mp4").write_bytes(b"")                      # só o caminho: nada lê o vídeo (receita com tracking, sem ffmpeg)
        fy = self.c.documento("fontes.yaml")
        fy.parent.mkdir(parents=True, exist_ok=True)
        fy.write_text(f"fontes:\n  {replay.EPISODE}:\n    arquivo: raw.mp4\n    tipo: download\n", encoding="utf-8")
        run = self.c.runs / "20261210-000000_swarm"
        run.mkdir(parents=True)
        (run / "run.json").write_text(json.dumps({"episode": replay.EPISODE}), encoding="utf-8")
        (run / "moments.json").write_text(json.dumps({"moments": [self.moment]}), encoding="utf-8")
        self.run = run
        self.pre, self.rend, self.sc = [], [], []

    def tearDown(self):
        import factories.vision.face as _VF
        _VF.detect_center = self._detect_orig
        self._t.cleanup()

    def preflight_fn(self, c, spec, recipe, escopo="completo"):
        self.pre.append((spec, escopo))
        return {"rc": 0, "erros": [], "avisos": [], "md": str(spec.parent.parent / "preflight.md"), "falha": ""}

    def render_fn(self, c, spec, recipe, versao, cid):
        self.rend.append(cid)
        return {"ok": False, "falha": "render de teste não deve rodar"}

    def rodar(self, ctx=None):
        ctx = ctx or CtxFalso()
        a = Namespace(recipe="", render=False, version="")
        res = [{"ep": replay.EPISODE, "run": self.run, "moment": self.moment}]
        out = make.make_ids(self.c, a, res, Cliente(), lambda ep, run: ctx, preflight_fn=self.preflight_fn, render_fn=self.render_fn,
                            score_fn=lambda *x: self.sc.append(x) or {"ok": False}, indice=[], log=lambda *x: None)   # spec_fn NÃO injetado: montar_spec real
        return out[0], ctx

    def test_g61_clip_json_real_validado_por_validar(self):
        from core.cliplayout import read_spec as _rs_mir
        r, _ = self.rodar()
        self.assertNotEqual(r["status"], "falhou", r["motivos"])
        spec = _rs_mir(Path(r["spec"]))
        self.assertEqual(spec["recipe"], "podcasts/cheio/limpa")
        self.assertEqual(spec["episode"], replay.EPISODE)
        self.assertTrue(spec["segments"])
        achados = validar.validate_clip(spec)
        self.assertEqual([f for f in achados if f["nivel"] == "ERRO"], [], achados)
        self.assertEqual([f for f in achados if f["nivel"] != "ERRO"], [], achados)       # nem AVISO de campo desconhecido
        self.assertEqual(self.pre, [(Path(r["spec"]), "roteiro"), (Path(r["spec"]), "completo")])   # RF1: gate de roteiro antes do broll_plan + completo antes do render
        self.assertEqual((self.rend, self.sc), ([], []))                                  # sem --render: nada renderizado

    # A receita aponta para um whoosh da biblioteca legada de assets (content/assets), dado local
    # não versionado: sem o arquivo, `resolve_extras` levanta SystemExit. Em checkout limpo (CI) é pulado.
    @unittest.skipUnless((ASSETS_ROOT / "sons" / "whoosh" / "dragon-studio-simple-whoosh-382724.mp3").is_file(),
                         "assets locais ausentes (content/assets)")
    def test_g62_plano_carregar_e_resolve_extras_so_ok(self):
        r, ctx = self.rodar()
        self.assertEqual(ctx.calls, ["broll_plan"])
        md = Path(r["broll_md"])
        self.assertTrue(md.is_file())
        h, rows = BP.parse_doc(md.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(rows), 3)
        self.assertTrue(all(x["status"] == "pendente" for x in rows))
        pl0 = BP.carregar(md)                                                              # tudo pendente: 1 achado por linha, nenhum item
        self.assertEqual(pl0["items"], [])
        self.assertEqual(sum(f["codigo"] == "broll_pendente" for f in pl0["achados"]), len(rows))
        pasta = clip_dir(self.c, Path(r["clip_dir"]).name) / "assets"                      # B-roll do clipe: cortes/<pasta>/assets/<nome>
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "canelo.mp4").write_bytes(b"x")
        (pasta / "canelo2.mp4").write_bytes(b"x")
        rows[0].update(arquivo="canelo.mp4", src_start=3.0, status="ok")
        rows[1].update(arquivo="canelo2.mp4", src_start=1.0, status="ok")
        rows[2].update(status="sem_material")
        md.write_bytes(BP.render(rows, h).encode("utf-8"))
        from core.cliplayout import read_spec as _rs_mir2
        spec = _rs_mir2(Path(r["spec"]))
        self.assertFalse(spec.get("broll"))                                                # o spec não traz broll: o render lê o broll.md
        (pasta / "musica.mp3").write_bytes(b"x")                                           # trilha em tmp: a receita aponta para um arquivo absoluto da máquina de quem escreveu
        recipe = R.load(spec["recipe"], spec.get("overrides"))
        recipe["music"] = {**recipe.get("music", {}), "enabled": True, "file": str(pasta / "musica.mp3")}
        tl = Timeline([tuple(s) for s in spec["segments"]], recipe["speed"])
        broll, music, warns = RD.resolve_extras(spec, recipe, tl, self.c, Path(r["clip_dir"]), md)
        self.assertEqual([b["file"] for b in broll], [str(pasta / "canelo.mp4"), str(pasta / "canelo2.mp4")])
        self.assertEqual(len(broll), 2)                                                    # `pendente` e `sem_material` ficam de fora
        self.assertEqual([b["src_start"] for b in broll], [3.0, 1.0])
        for b, row in zip(broll, rows):                                                    # o render alinha ao quadro: tolerância de 1 quadro
            self.assertAlmostEqual(b["start"], row["inicio"], delta=0.05)
        self.assertEqual(music["file"], str(pasta / "musica.mp3"))                          # trilha padrão da receita resolvida (arquivo tmp, não o da máquina)
        pl = BP.carregar(md, lambda n: (pasta / n).exists())
        self.assertEqual(len(pl["items"]), 2)
        self.assertEqual(sum(f["codigo"] == "broll_pendente" for f in pl["achados"]), len(rows) - 3)   # só as `pendente` restantes

    def test_g63_nada_fora_da_pasta_temporaria(self):
        r, _ = self.rodar()
        for k in ("clip_dir", "spec", "broll_md"):
            self.assertTrue(Path(r[k]).resolve().is_relative_to(self.root.resolve()), (k, r[k]))
        escritos = [p for p in self.root.rglob("*") if p.is_file()]
        self.assertTrue(any(p.name == "clip.yaml" for p in escritos))
        self.assertEqual([p for p in escritos if p.suffix == ".mp4" and p.parent.name != "bruto"], [])


if __name__ == "__main__":
    unittest.main()


class AcharMp4(unittest.TestCase):
    def test_prefere_o_nome_dobrado_que_o_render_grava(self):
        import tempfile
        from pathlib import Path
        from factories.agents.swarm import make
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d) / "020 m554"
            pasta.mkdir()
            (pasta / "simple-plus-a-a.mp4").write_bytes(b"x")
            self.assertEqual(make.achar_mp4(pasta, "C20", "a", "simple-plus-a").name, "simple-plus-a-a.mp4")
