"""F8.0 (swarm-simplificacao): congela o contrato dos 5 comandos mantidos: `swarm post`, `swarm visual-plan`, `swarm interludes`, `swarm visual` e `swarm make --recipes`.

(a) `--help` (flags e padrões) contra `tests/golden/swarm_contrato/<cmd>.help.txt`.
(b) saída em disco com transporte falso (0 requisição, sem render): nomes de arquivo e chaves dos JSON contra `tests/golden/swarm_contrato/saidas.json`.
Regerar de propósito (só com decisão do usuário): `SWARM_CONTRATO_UPDATE=1`. `swarm interludes` roda render/preflight de modelos gerados: aqui só help + assinaturas + chaves do documento."""
from __future__ import annotations

import contextlib
import inspect
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.agents.swarm import make, postpack, replay  # noqa: E402
from factories.agents.swarm.agentes import interlude_designer as ID, visual_check, visual_planner as VP  # noqa: E402
from tests.test_swarm_make_simple_plus import Base  # noqa: E402

GOLD = APP / "tests" / "golden" / "swarm_contrato"
UPDATE = os.environ.get("SWARM_CONTRATO_UPDATE") == "1"
COMANDOS = {"post": ["swarm", "post"], "visual-plan": ["swarm", "visual-plan"], "interludes": ["swarm", "interludes"],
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
    def test_help_dos_5_comandos(self):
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
            "make.write_mass_result": sig(make.write_mass_result), "ID.run_clip": sig(ID.run_clip), "ID.post_render": sig(ID.post_render),
            "visual_check.check_video": sig(visual_check.check_video), "visual_check.extract_frames": sig(visual_check.extract_frames),
            "ID.OUT_NAME": ID.OUT_NAME, "ID.RECIPE": ID.RECIPE, "make.ADV": make.ADV,
        }
        _Gold.check(self, "assinaturas", atual)

    def test_documento_do_interludes_tem_as_chaves_lidas_pela_cli(self):
        """`cmd_interludes` lê estas chaves de `run_clip`; o `run_clip` as escreve (checagem sobre o código-fonte)."""
        src = inspect.getsource(ID.run_clip)
        for k in ("requisicoes_total", "requisicoes_por_fase", "tipos_novos", "montagem", '"ok"', '"spec"', "interludes_swarm.json"):
            self.assertIn(k, src)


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
            r = {"clip": "C01", "label": "C01", "recipe": "standard,standard-interludes", "status": "ok", "motivos": [], "requisicoes": 2, "spec": "clip.json", "post": "post.md",
                 "saidas": {"standard": {"mp4": "x/standard.mp4", "status": "ok", "erros": [], "avisos": [], "score": {"ok": True, "dur_s": 30, "wpm": 150, "lufs": -14, "gap_visual_max_s": 2, "fora_da_meta": []}}}}
            p = make.write_mass_result(run, [r])
            txt = p.read_text(encoding="utf-8")
            doc = json.loads((run / "resultado.json").read_text(encoding="utf-8"))
        _Gold.check(self, "mass_result", {"arquivos": ["RESULTADO.md", "resultado.json"], "schema": doc["schema"], "clip": _keys(doc["clips"]["C01"], 0),
                                          "cabecalhos": [ln for ln in txt.splitlines() if ln.startswith(("#", "| clipe"))][:3]})


class Saidas(Base):
    """Fixture da F7: clipe real em `cortes/<NNN Título>/_fontes/a/clip.json` gerado por `make_ids`; ctx falso."""

    def _clipe(self):
        out, _ = self.rodar()
        return Path(out[0]["spec"])

    def test_post(self):
        spec = self._clipe()

        class Ctx:
            def __init__(s, real):
                s.__dict__.update(real.__dict__)
                s._real = real
                s.calls = []

            def ask(s, capability, prompt_id, user, validate, **kw):
                s.calls.append((capability, prompt_id))
                d = {"packages": [{"id": "post", "titles": ["A fight story you have not heard"], "tags": ["boxing"], "caption_short": "Short caption here.",
                                   "youtube_description": "A long description about boxing and the fight that nobody remembers.", "keywords": ["boxing"], "hashtags": ["#boxing"],
                                   "cta_question": "Who wins?"}]}
                assert validate(d) is None
                return SimpleNamespace(data=d, model="nvidia/fake")

            def __getattr__(s, k):
                return getattr(s._real, k)
        real_make_ctx = make.make_ctx

        def fake_ctx(c, client, catalog, run, episode=""):
            return Ctx(real_make_ctx(c, client, catalog, run, episode))
        cl = SimpleNamespace(budget=SimpleNamespace(session=0))
        with mock.patch.object(make, "make_ctx", fake_ctx):
            pk = postpack.run(self.c, spec.parent.parent.parent.name.split()[0], "clip", False, cl, {}, self.run, replay.EPISODE, log=lambda *x: None)
        pasta = spec.parent.parent.parent
        side = json.loads((spec.parent / "clip.post.json").read_text(encoding="utf-8"))
        _Gold.check(self, "post", {"retorno": _keys(pk, 0), "post.json": _keys(side, 0), "md": Path(pk["md"]).name, "pacote": Path(pk["pacote"]).name,
                                   "arquivos": [a for a in _arquivos(self.root) if a.startswith("cortes/") and a.endswith(("post.md", "post.json"))],
                                   "pasta": re.sub(r"^\d{3} .*$", "<NNN Titulo>", pasta.name)})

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
        _Gold.check(self, "visual_plan", {"retorno": _keys(r, 0), "arquivos": [out.name, Path(r["md"]).name], "spec": _keys(json.loads(out.read_text(encoding="utf-8")), 0),
                                          "md_cabecalho": Path(r["md"]).read_text(encoding="utf-8").splitlines()[0]})


if __name__ == "__main__":
    unittest.main()
