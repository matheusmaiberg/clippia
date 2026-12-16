"""F8.0 (swarm-simplificacao): congela o contrato dos 4 comandos mantidos: `swarm post`, `swarm visual-plan`, `swarm visual` e `swarm make --recipes`.

(a) `--help` (flags e padrões) contra `tests/golden/swarm_contrato/<cmd>.help.txt`.
(b) saída em disco com transporte falso (0 requisição, sem render): nomes de arquivo e chaves dos JSON contra `tests/golden/swarm_contrato/saidas.json`.
Regerar de propósito (só com decisão do usuário): `SWARM_CONTRATO_UPDATE=1`."""
from __future__ import annotations

import contextlib
import copy
import inspect
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.agents.swarm import make, postpack, replay  # noqa: E402
from factories.agents.swarm.agentes import visual_check, visual_planner as VP  # noqa: E402
from tests.test_swarm_make_simple_plus import Base  # noqa: E402

GOLD = APP / "tests" / "golden" / "swarm_contrato"
UPDATE = os.environ.get("SWARM_CONTRATO_UPDATE") == "1"
COMANDOS = {"post": ["swarm", "post"], "visual-plan": ["swarm", "visual-plan"],
            "visual": ["swarm", "visual"], "make": ["swarm", "make"]}


def _help(argv: list[str]) -> str:
    from cli.main import build_parser
    buf = io.StringIO()
    with mock.patch.dict(os.environ, {"COLUMNS": "110"}), contextlib.redirect_stdout(buf), self_exit():
        build_parser().parse_args([*argv, "--help"])
    return re.sub(r"[ \t]+\n", "\n", buf.getvalue())


@contextlib.contextmanager
def self_exit():
    try:
        yield
    except SystemExit:
        pass


def _keys(d, prof=1):
    """Chaves do JSON (até `prof` níveis), ordenadas: o contrato é o conjunto de chaves, não os valores."""
    if isinstance(d, dict):
        return sorted(d) if prof <= 0 else {k: _keys(v, prof - 1) for k, v in sorted(d.items())}
    return None


def _arquivos(root: Path) -> list[str]:
    out = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and ".clippia" not in p.parts and "documentos" not in p.parts:
            out.append(re.sub(r"\d{8}-\d{6}", "<ts>", p.relative_to(root).as_posix()))
    return out


class _Gold:
    """Lê/escreve o snapshot de `saidas.json` por chave (um caso por comando)."""
    path = GOLD / "saidas.json"

    @classmethod
    def check(cls, test: unittest.TestCase, nome: str, valor: dict):
        doc = json.loads(cls.path.read_text(encoding="utf-8")) if cls.path.exists() else {}
        if UPDATE:
            doc[nome] = valor
            GOLD.mkdir(parents=True, exist_ok=True)
            cls.path.write_text(json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        test.assertIn(nome, doc, "snapshot ausente (SWARM_CONTRATO_UPDATE=1 só com decisão do usuário)")
        test.assertEqual(json.loads(json.dumps(valor, sort_keys=True)), doc[nome])


class Ajuda(unittest.TestCase):
    def test_help_dos_comandos(self):
        for nome, argv in COMANDOS.items():
            with self.subTest(comando=nome):
                txt = _help(argv)
                self.assertIn("usage:", txt)
                f = GOLD / f"{nome}.help.txt"
                if UPDATE:
                    GOLD.mkdir(parents=True, exist_ok=True)
                    f.write_text(txt, encoding="utf-8", newline="\n")
                self.assertEqual(txt, f.read_text(encoding="utf-8"))

    def test_make_recipes_flags(self):
        txt = _help(["swarm", "make"])
        for flag in ("--recipes", "--clips", "--ids", "--render"):
            self.assertIn(flag, txt)


class Assinaturas(unittest.TestCase):
    """Pontos de entrada que os comandos usam (cli.py chama por estes nomes)."""

    def test_assinaturas(self):
        sig = lambda f: str(inspect.signature(f))  # noqa: E731
        atual = {
            "postpack.run": sig(postpack.run), "make.write_plan": sig(make.write_plan), "make.mass_one": sig(make.mass_one),
            "make.write_mass_result": sig(make.write_mass_result),
            "visual_check.check_video": sig(visual_check.check_video), "visual_check.extract_frames": sig(visual_check.extract_frames),
            "make.ADV": make.ADV,
        }
        _Gold.check(self, "assinaturas", atual)


class Visual(unittest.TestCase):
    def test_check_video_chaves(self):
        n = 3
        data = {"frames": [{k: k != "covers_face_or_watermark" and k != "third_party_logo" for k in visual_check.FRAME_KEYS} for _ in range(n)],
                "overall": {**{k: False for k in visual_check.OVERALL_KEYS}, "verdict": "ok", "summary": "x"}}

        class Ctx:
            calls = []

            def ask(self, capability, prompt_id, user, validate, **kw):
                assert capability == "vision_check" and prompt_id == "visual_check"
                assert validate(data) is None
                return SimpleNamespace(data=data, model="nvidia/fake", cached=False)
        with mock.patch.object(visual_check, "extract_frames", lambda mp4, n=10, width=540: [(float(i), b"jpg") for i in range(n)]):
            doc = visual_check.check_video(Ctx(), Path("x/C01/a.mp4"), n)
        _Gold.check(self, "visual_check", {"doc": _keys(doc, 0), "overall": _keys(doc["overall"], 0), "achados": [a["code"] for a in doc["achados"]]})


class Mass(unittest.TestCase):
    def test_resultado_em_massa(self):
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "20261201_make"
            run.mkdir()
            r = {"clip": "C01", "label": "C01", "recipe": "standard", "status": "ok", "motivos": [], "requisicoes": 2, "spec": "clip.json", "post": "post.md",
                 "saidas": {"standard": {"mp4": "x/standard.mp4", "status": "ok", "erros": [], "avisos": [], "score": {"ok": True, "dur_s": 30, "wpm": 150, "lufs": -14, "gap_visual_max_s": 2, "fora_da_meta": []}}}}
            p = make.write_mass_result(run, [r])
            txt = p.read_text(encoding="utf-8")
            doc = json.loads((run / "resultado.json").read_text(encoding="utf-8"))
        _Gold.check(self, "mass_result", {"arquivos": ["RESULTADO.md", "resultado.json"], "schema": doc["schema"], "clip": _keys(doc["clips"]["C01"], 0),
                                          "cabecalhos": [ln for ln in txt.splitlines() if ln.startswith(("#", "| clipe"))][:3]})


class Saidas(Base):
    """Fixture da F7: clipe real em `cortes/<NNN Título>/_fontes/a/clip.json` gerado por `make_ids`; ctx falso."""

    def setUp(self):
        super().setUp()
        # O nome aleatório do tmpdir pode conter '_' (rejeitado pelo pattern ^[a-z0-9-]+$ de $.campanha no post/1):
        # renomeia a raiz para um nome seguro e reaponta campanha/run (o conteúdo se move junto).
        from core.paths import Campaign
        seguro = self.root.parent / f"clippia-campanha-teste-{os.getpid()}"
        if seguro.exists():
            shutil.rmtree(seguro)
        os.rename(self.root, seguro)
        self._t.name = str(seguro)
        self.root = seguro
        self.c = Campaign(root=self.root)
        self.run = self.c.runs / "20261209-000000_swarm"

    def _clipe(self):
        out, _ = self.rodar()
        return Path(out[0]["spec"])

    _DADOS_OK = {"packages": [{"id": "post", "titles": ["A fight story you have not heard"], "tags": ["boxing"], "caption_short": "Short caption here.",
                               "youtube_description": "A long description about boxing and the fight that nobody remembers. This moment shows a real turning point in the conversation, with a clear story, strong reactions and a finish that fans keep talking about long after the episode ends. Watch till the end and tell us who you think wins this fight. It is the kind of clip that deserves a second watch with the sound on.",
                               "keywords": ["boxing"], "hashtags": ["#boxing"],
                               "cta_question": "Who wins?"}]}

    def _run_post(self, spec, data, regen=False):
        """postpack.run com ctx falso (0 rede); chamadas em self._post_calls (lista viva, mesmo se run lançar)."""
        self._post_calls = []

        class Ctx:
            def __init__(s, real):
                s.__dict__.update(real.__dict__)
                s._real = real
                s.calls = self._post_calls

            def ask(s, capability, prompt_id, user, validate, **kw):
                s.calls.append((capability, prompt_id))
                d = copy.deepcopy(data)
                assert validate(d) is None
                return SimpleNamespace(data=d, model="nvidia/fake:free")

            def __getattr__(s, k):
                return getattr(s._real, k)
        real_make_ctx = make.make_ctx

        def fake_ctx(c, client, catalog, run, episode=""):
            return Ctx(real_make_ctx(c, client, catalog, run, episode))
        cl = SimpleNamespace(budget=SimpleNamespace(session=0))
        with mock.patch.object(make, "make_ctx", fake_ctx):
            return postpack.run(self.c, spec.parent.parent.parent.name.split()[0], spec.stem, regen, cl, {}, self.run, replay.EPISODE, log=lambda *x: None)

    def test_post(self):
        spec = self._clipe()
        pk = self._run_post(spec, self._DADOS_OK)
        pasta = spec.parent.parent.parent
        from factories.edit import post as post_mod, post_io
        from core.policy import FilePolicy
        p = post_io.load_post(pasta)
        self.assertIsNotNone(p)
        self.assertEqual([f for f in post_mod.validate(p, FilePolicy().load(self.c)) if f["nivel"] == "ERRO"], [])
        self.assertEqual((pasta / "post.md").read_bytes(), post_mod.render_md(p).encode("utf-8"))
        self.assertEqual(list((pasta / "_fontes").rglob("*.post.json")), [])
        _Gold.check(self, "post", {"retorno": _keys(pk, 0), "post.yaml": _keys(p, 0), "md": Path(pk["md"]).name, "pacote": Path(pk["pacote"]).name,
                                   "arquivos": [a for a in _arquivos(self.root) if a.startswith("cortes/") and a.endswith(("post.md", "post.yaml"))],
                                   "pasta": re.sub(r"^\d{3} .*$", "<NNN Titulo>", pasta.name)})

    def test_post_cache_ia_zero_requisicoes(self):
        spec = self._clipe()
        self._run_post(spec, self._DADOS_OK)
        self.assertEqual(len(self._post_calls), 1)
        pk = self._run_post(spec, self._DADOS_OK)
        self.assertEqual(self._post_calls, [])
        self.assertEqual(pk["requisicoes_nesta_execucao"], 0)

    def test_post_usuario_recusa_sem_regen(self):
        spec = self._clipe()
        self._run_post(spec, self._DADOS_OK)
        pasta = spec.parent.parent.parent
        from factories.edit import post_io
        p = post_io.load_post(pasta)
        p["origem"]["gerado_por"] = "usuario"          # conteudo_sha1 excludes `origem`: hash still honest, field alone refuses
        post_io.save_post(pasta, p)
        with self.assertRaises(SystemExit):
            self._run_post(spec, self._DADOS_OK)
        p = post_io.load_post(pasta)
        p["origem"]["gerado_por"] = "ia"
        p["titulo"] = "Titulo editado a mao"           # manual edit: conteudo_sha1 diverges
        post_io.save_post(pasta, p)
        with self.assertRaises(SystemExit):
            self._run_post(spec, self._DADOS_OK)

    def test_post_base_do_spec_escolhido_nao_do_vigente(self):
        """F5 fix: `base` descreve o spec do qual o texto derivou (o escolhido), mesmo com outra versão vigente."""
        spec_a = self._clipe()
        pasta = spec_a.parent.parent.parent
        from core import yamlstrict
        from core.cliplayout import read_spec
        from core.hashing import sha1_file
        from factories.edit import post as post_mod, post_io
        spec_g = {**read_spec(spec_a), "title": "Titulo da versao g completamente diferente"}
        gdir = pasta / "_fontes" / "g"
        gdir.mkdir(parents=True, exist_ok=True)
        yamlstrict.write_canonical(gdir / "clip.yaml", spec_g)
        (gdir / "saida.json").write_text(json.dumps({"promovida": True}), encoding="utf-8")
        self.assertEqual(post_io.vigente(pasta)[0], "g")     # setup: quem manda é a g
        self._run_post(spec_a, self._DADOS_OK)
        p = post_io.load_post(pasta)
        self.assertEqual(p["base"]["versao"], "a")
        self.assertEqual(p["base"]["clip_json"], "clip.yaml")
        self.assertEqual(p["base"]["clip_json_sha1"], sha1_file(spec_a))
        self.assertEqual(p["base"]["texto_sha1"], post_mod.texto_sha1(read_spec(spec_a)))
        self.assertEqual([f for f in post_mod.stale(p, read_spec(spec_a)) if f["nivel"] == "ERRO"], [])

    def test_mass_post_regenera_md_quando_md_sumiu(self):
        """F5 fix: post.yaml ia sem post.md NÃO é skip — o passo chama o postpack (cache) e o .md volta derivado."""
        spec = self._clipe()
        self._run_post(spec, self._DADOS_OK)
        pasta = spec.parent.parent.parent
        (pasta / "post.md").unlink()
        from core.cliplayout import read_spec
        from factories.edit import post as post_mod, post_io
        cid = read_spec(spec)["id"]
        mdir = self.run / "mass"
        mdir.mkdir(parents=True, exist_ok=True)
        (mdir / f"{cid}.json").write_text(json.dumps({"saidas": {"standard": {"mp4": "x.mp4"}}, "requisicoes": 0}), encoding="utf-8")
        a = SimpleNamespace(recipes="", post=True)
        cl = SimpleNamespace(budget=SimpleNamespace(session=0))
        res = make.mass_one(self.c, SimpleNamespace(), cl, {}, cid, a, self.run, log=lambda *x: None)
        self.assertNotIn("ja_existia", res["post"])
        self.assertTrue((pasta / "post.md").exists())
        self.assertEqual((pasta / "post.md").read_bytes(), post_mod.render_md(post_io.load_post(pasta)).encode("utf-8"))

    def test_post_invalido_retry_e_systemexit_sem_gravar(self):
        spec = self._clipe()
        dados = copy.deepcopy(self._DADOS_OK)
        dados["packages"][0].update(tags=[], hashtags=[])   # post fica com hashtags []: ERRO no validate post/1
        with self.assertRaises(SystemExit):
            self._run_post(spec, dados)
        self.assertEqual(len(self._post_calls), 2)     # 1 tentativa + 1 reparo
        pasta = spec.parent.parent.parent
        self.assertFalse((pasta / "_fontes" / "post.yaml").exists())

    def test_visual_plan(self):
        spec = self._clipe()
        res = {"plan": {"items": [{"id": "i1", "el": "texto", "text": "x"}]}, "chosen": {"model": "m", "slot": 1}, "candidatos": [], "stats": {"n_itens": 1, "n_cenas": 1, "elementos": ["texto"], "max_gap_s": 1.0, "dur_s": 30},
               "requests": 0, "findings": []}
        ctx = SimpleNamespace()
        cid = spec.parent.parent.parent.name.split()[0]
        with mock.patch.object(VP, "story_text_for", lambda *a, **k: ""), mock.patch.object(VP, "plan_clip", lambda *a, **k: res), \
                mock.patch.object(VP, "build_spec", lambda draft, plan: {"schema": "clip/1", "recipe": VP.RECIPE, "plan": plan}):
            r = make.write_plan(self.c, ctx, cid, 1, draft_path=spec, run=self.run, log=lambda *x: None)
        out = Path(r["spec"])
        from core.cliplayout import read_spec as _rs_vp
        _Gold.check(self, "visual_plan", {"retorno": _keys(r, 0), "arquivos": [out.name, Path(r["md"]).name], "spec": _keys(_rs_vp(out), 0),
                                          "md_cabecalho": Path(r["md"]).read_text(encoding="utf-8").splitlines()[0]})


if __name__ == "__main__":
    unittest.main()
