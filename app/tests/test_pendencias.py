"""PENDENCIAS.md (Fase 1 PRD workflow-pendencias-pos-make): gerador deterministico, sem LLM."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.cliplayout import version_dir  # noqa: E402
from factories.edit import broll_plan as BP, pendencias  # noqa: E402


def _spec(*, episode="ep1", recipe="podcasts/cheio/limpa", hook=None, cameras=None, no_camera=False, camera_decision=None, camera_refs_faltantes=None):
    s = {
        "schema": "clip/1",
        "recipe": recipe,
        "campaign": "fake",
        "episode": episode,
        "segments": [[1.0, 2.0]],
        "cameras": cameras or [],
        "hook": hook or ["HOOK"],
        "title": "T",
        "tags": [],
        "triggers": [],
        "id": "C001",
        "nome": "Teste",
    }
    if no_camera:
        s["no_camera"] = True
    if camera_decision is not None:
        s["camera_decision"] = camera_decision
    if camera_refs_faltantes is not None:
        s["camera_refs_faltantes"] = camera_refs_faltantes
    return s


def _write_spec(clip_folder: Path, version: str, spec: dict) -> Path:
    vdir = version_dir(clip_folder, version)
    vdir.mkdir(parents=True, exist_ok=True)
    p = vdir / "clip.yaml"
    # YAML simples e suficiente (o gerador lê via read_spec/yamlstrict, mas para teste
    # usamos JSON num clip.json? não: spec_path prefere yaml; read_spec suporta json por extensão.)
    # Mais simples: escrever JSON com nome clip.json (legível pelo read_spec).
    p = vdir / "clip.json"
    p.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def _write_broll(vdir: Path, rows, header="# Plano de B-roll — teste"):
    (vdir / "broll.md").write_text(BP.render(rows, header), encoding="utf-8")


def _write_preflight(vdir: Path, achados_md: str) -> Path:
    p = vdir / "preflight.md"
    p.write_text(
        "# Pré-voo — C001 Teste\n\n"
        "Duração final 10.0 s — texto na tela: HOOK — título: T\n\n"
        "## Roteiro como o espectador vê (ordem de reprodução)\n"
        "| t (s) | quem | fala |\n|---|---|---|\n| 0.0 | ? | hi |\n\n"
        "## Fotos que deslizam\n- nenhum\n\n"
        "## Achados determinísticos\n"
        + achados_md + "\n\n"
        "## Para a revisão com a skill `clip-preflight`\n- ...\n",
        encoding="utf-8",
    )
    return p


def _rows_pendente():
    return [
        {"n": 1, "inicio": 3.1, "fim": 5.1, "palavra": "Canelo", "mostrar": "Canelo", "busca": "canelo boxing",
         "arquivo": None, "src_start": None, "status": "pendente"},
        {"n": 2, "inicio": 8.0, "fim": 10.0, "palavra": "belt", "mostrar": "belt", "busca": "boxing belt",
         "arquivo": "belt.mp4", "src_start": 1.0, "status": "ok"},
        {"n": 3, "inicio": 12.0, "fim": 14.0, "palavra": "crowd", "mostrar": "crowd", "busca": "crowd",
         "arquivo": None, "src_start": None, "status": "sem_material"},
    ]


class FakeCampaign:
    def __init__(self, root: Path):
        self.root = root
        self.cameras = root / "cameras"
        self.cameras.mkdir(parents=True, exist_ok=True)
        self.cortes = root / "cortes"
        self.cortes.mkdir(parents=True, exist_ok=True)

    def documento(self, nome):
        return self.root / "documentos" / nome


class PendenciasGerador(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.root = Path(self._t.name)
        self.c = FakeCampaign(self.root)
        self.clip = self.c.cortes / "001 Teste"
        self.vdir = version_dir(self.clip, "a")
        self.vdir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self._t.cleanup()

    def test_lista_broll_pendente_camera_refs_faltantes_hook_sem_payoff(self):
        # receita com broll habilitado e SEM tracking (camera refs aplicáveis)
        rec = {"name": "fake/broll_camera", "broll": {"enabled": True}, "framing": {"default_cx": 960}, "tracking": {}}
        spec = _spec(camera_refs_faltantes=["cam_a.jpg", "cam_b.jpg"])
        sp = _write_spec(self.clip, "a", spec)
        _write_broll(self.vdir, _rows_pendente())
        _write_preflight(self.vdir, "\n".join([
            "- **ERRO** `broll_pendente` [material_pendente] (3.1s): ponto 1 (3.10-5.10s, \"Canelo\") sem B-roll (fonte: preflight.md)",
            "- **AVISO** `camera_refs_faltantes` [estrutural] (0.0s): referências de câmera ausentes/ilegíveis (cam_a.jpg, cam_b.jpg)",
            "- **AVISO** `hook_sem_payoff` [factual] (0.0s): hook de tela não referencia o payoff",
        ]))
        estado = pendencias.gerar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp, recipe_obj=rec)
        md = pendencias.render_md(estado)

        self.assertIn("broll_pendente", md)
        self.assertIn("camera_refs_faltantes", md)
        self.assertIn("hook_sem_payoff", md)
        # códigos + fonte presentes
        self.assertIn("fonte: preflight.md", md)
        self.assertIn("fonte: broll.md", md)
        self.assertIn("fonte: spec+receita+cameras.json", md)
        # broll seção
        self.assertIn("pendente=1", md)
        self.assertIn("sem_material=1", md)
        self.assertIn("ok=1", md)
        self.assertIn("arquivo_esperado=—", md)  # pendente sem arquivo
        # gate
        self.assertFalse(estado["gate"]["pronto_para_revisao_humana"])
        motivos = " ".join(estado["gate"]["motivos"])
        self.assertIn("preflight_sem_erro", motivos)
        self.assertIn("broll_sem_pendencia_bloqueante", motivos)
        self.assertIn("camera_decisao_explicita", motivos)

    def test_broll_ok_sem_arquivo_reportado(self):
        spec = _spec(no_camera=True, camera_decision="no_camera")
        sp = _write_spec(self.clip, "a", spec)
        rows = [{"n": 1, "inicio": 3.1, "fim": 5.1, "palavra": "Canelo", "mostrar": "Canelo", "busca": "canelo boxing",
                 "arquivo": "sumiu.mp4", "src_start": 1.0, "status": "ok"}]
        _write_broll(self.vdir, rows)
        _write_preflight(self.vdir, "- **ERRO** `broll_pendente` [material_pendente] (3.1s): ponto 1: status ok mas o arquivo 'sumiu.mp4' não existe")
        estado = pendencias.gerar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        b = estado["broll"]
        self.assertEqual(b["contagem"]["pendente"], 0)  # a linha em si é ok, mas arquivo falta
        self.assertEqual(len(b["arquivos_esperados_pendentes"]), 1)
        self.assertEqual(b["arquivos_esperados_pendentes"][0]["motivo"], "ok_sem_arquivo")
        self.assertFalse(estado["gate"]["pronto_para_revisao_humana"])

    def test_camera_refs_faltantes_sem_decisao_bloqueia_gate(self):
        rec = {"name": "fake/broll_camera", "broll": {"enabled": True}, "framing": {"default_cx": 960}, "tracking": {}}
        spec = _spec(camera_refs_faltantes=["cam_a.jpg"])
        sp = _write_spec(self.clip, "a", spec)
        _write_broll(self.vdir, [{"n": 1, "inicio": 3.1, "fim": 5.1, "palavra": "x", "mostrar": "x", "busca": "x",
                                  "arquivo": "x.mp4", "src_start": 0.0, "status": "ok"}])
        # cria arquivo para o ok não acusar ausente
        (self.clip / "assets").mkdir(parents=True, exist_ok=True)
        (self.clip / "assets" / "x.mp4").write_bytes(b"x")
        _write_preflight(self.vdir, "- **AVISO** `camera_refs_faltantes` [estrutural] (0.0s): refs faltantes")
        estado = pendencias.gerar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp, recipe_obj=rec)
        self.assertFalse(estado["gate"]["pronto_para_revisao_humana"])
        cam_check = [x for x in estado["gate"]["checks"] if x["id"] == "camera_decisao_explicita"][0]
        self.assertFalse(cam_check["ok"])
        self.assertEqual(cam_check["motivo"], "refs_faltantes_sem_decisao")
        self.assertTrue(estado["camera"]["bloqueada"])

    def test_camera_no_camera_explicito_libera(self):
        spec = _spec(no_camera=True, camera_decision="no_camera", camera_refs_faltantes=["cam_a.jpg"])
        sp = _write_spec(self.clip, "a", spec)
        _write_broll(self.vdir, [])
        # sem broll.md e receita cheia-limpa habilita broll: então haverá ausência de plano, mas gate de broll olha bloqueios preflight/pendentes
        _write_preflight(self.vdir, "- nenhum achado determinístico")
        estado = pendencias.gerar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        cam_check = [x for x in estado["gate"]["checks"] if x["id"] == "camera_decisao_explicita"][0]
        self.assertTrue(cam_check["ok"])

    def test_post_stale_bloqueia_gate(self):
        rec = {"name": "fake/simple", "broll": {"enabled": False}, "framing": {"default_cx": 960}, "tracking": {}}
        spec = _spec(no_camera=True, camera_decision="no_camera")
        sp = _write_spec(self.clip, "a", spec)
        _write_preflight(self.vdir, "- nenhum achado determinístico")
        # post.yaml existente com base divergente (campos_sha1 não bate com spec vigente)
        post_dir = self.clip / "_fontes"
        post_dir.mkdir(parents=True, exist_ok=True)
        post = {
            "schema": "post/1",
            "base": {"versao": "a", "clip_json": "clip.json", "clip_json_sha1": "diferente",
                     "texto_sha1": "x", "campos_sha1": {"title": "velho"}, "trechos": [[1.0, 2.0]]},
            "origem": {"gerado_por": "render", "em": "2026-01-01T00:00:00", "conteudo_sha1": "z"},
            "titulo": "t", "legenda_instagram": "i", "legenda_tiktok": "t", "descricao_youtube": "d",
            "hashtags": ["#a"], "cta": "c", "fonte_midia": "nao_citar", "creditos_necessarios": [],
            "claim_check": "ok", "confirmacao_humana_necessaria": False,
        }
        from core import yamlstrict
        yamlstrict.write_canonical(post_dir / "post.yaml", post)

        estado = pendencias.gerar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp, recipe_obj=rec)
        self.assertTrue(estado["post"]["existe"])
        self.assertTrue(estado["post"]["stale"])
        post_check = [x for x in estado["gate"]["checks"] if x["id"] == "post_nao_stale"][0]
        self.assertFalse(post_check["ok"])
        self.assertEqual(estado["proxima_acao"], "atualizar_post")

    def test_post_ausente_nao_bloqueia_montagem(self):
        rec = {"name": "fake/simple", "broll": {"enabled": False}, "framing": {"default_cx": 960}, "tracking": {}}
        spec = _spec(no_camera=True, camera_decision="no_camera")
        sp = _write_spec(self.clip, "a", spec)
        _write_preflight(self.vdir, "- nenhum achado determinístico")
        estado = pendencias.gerar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp, recipe_obj=rec)
        self.assertFalse(estado["post"]["existe"])
        post_check = [x for x in estado["gate"]["checks"] if x["id"] == "post_nao_stale"][0]
        self.assertTrue(post_check["ok"])

    def test_parse_preflight_md(self):
        md = """## Achados determinísticos
- **ERRO** `broll_pendente` [material_pendente] (3.1s): ponto 1 sem B-roll
- **AVISO** `hook_sem_payoff` [factual] (0.0s): hook sem lastro
- nenhum achado determinístico
"""
        achados = pendencias.parse_preflight_md(md)
        self.assertEqual([a["codigo"] for a in achados], ["broll_pendente", "hook_sem_payoff"])
        self.assertEqual(achados[0]["nivel"], "ERRO")
        self.assertEqual(achados[1]["nivel"], "AVISO")

    def test_gerar_e_gravar_cria_arquivo(self):
        spec = _spec(no_camera=True, camera_decision="no_camera")
        sp = _write_spec(self.clip, "a", spec)
        _write_broll(self.vdir, [])
        _write_preflight(self.vdir, "- nenhum achado determinístico")
        estado = pendencias.gerar_e_gravar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        out = Path(estado["pendencias_md"])
        self.assertTrue(out.is_file())
        self.assertEqual(out.name, "pendencias.md")
        self.assertEqual(out.parent.name, "a")
        txt = out.read_text(encoding="utf-8")
        self.assertIn("## Gate (checklist derivado; nao aprova conteudo)", txt)
        self.assertIn("## Proxima acao", txt)

    def test_post_yaml_invalido_bloqueia_gate(self):
        rec = {"name": "fake/simple", "broll": {"enabled": False}, "framing": {"default_cx": 960}, "tracking": {}}
        spec = _spec(no_camera=True, camera_decision="no_camera")
        sp = _write_spec(self.clip, "a", spec)
        _write_preflight(self.vdir, "- nenhum achado determinístico")
        post_dir = self.clip / "_fontes"
        post_dir.mkdir(parents=True, exist_ok=True)
        (post_dir / "post.yaml").write_text(":\n  - [", encoding="utf-8")  # yaml quebrado
        estado = pendencias.gerar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp, recipe_obj=rec)
        self.assertTrue(estado["post"]["existe"])
        self.assertTrue(estado["post"]["stale"])
        post_check = [x for x in estado["gate"]["checks"] if x["id"] == "post_nao_stale"][0]
        self.assertFalse(post_check["ok"])

    def test_broll_plano_invalido_bloqueia(self):
        rec = {"name": "fake/broll", "broll": {"enabled": True}, "framing": {"default_cx": 960}, "tracking": {}}
        spec = _spec(no_camera=True, camera_decision="no_camera")
        sp = _write_spec(self.clip, "a", spec)
        (self.vdir / "broll.md").write_text("nada de tabela aqui", encoding="utf-8")
        _write_preflight(self.vdir, "- nenhum achado determinístico")
        estado = pendencias.gerar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp, recipe_obj=rec)
        self.assertFalse(estado["gate"]["pronto_para_revisao_humana"])
        b = estado["broll"]
        self.assertTrue(any(a.get("codigo") == "broll_plano_invalido" for a in (b.get("achados_plano") or [])))
        check = [x for x in estado["gate"]["checks"] if x["id"] == "broll_sem_pendencia_bloqueante"][0]
        self.assertFalse(check["ok"])
        self.assertIn("broll_plano_invalido", check["motivo"])

    def test_gerar_com_spec_path_flat_ao_lado_do_spec(self):
        # spec flat em _fontes/ (legado): a saída deve ficar ao lado do spec resolvido.
        fonts = self.clip / "_fontes"
        fonts.mkdir(parents=True, exist_ok=True)
        spec = _spec(no_camera=True, camera_decision="no_camera")
        sp = fonts / "clip.json"
        sp.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
        (fonts / "preflight.md").write_text(
            "# Pré-voo\n\n## Achados determinísticos\n- nenhum achado determinístico\n", encoding="utf-8"
        )
        rec = {"name": "fake/simple", "broll": {"enabled": False}, "framing": {"default_cx": 960}, "tracking": {}}
        estado = pendencias.gerar_e_gravar(c=self.c, clip_folder=self.clip, version="", spec_path_in=sp, recipe_obj=rec)
        out = Path(estado["pendencias_md"])
        self.assertEqual(out.parent, fonts)
        self.assertEqual(out.name, "pendencias.md")
        self.assertEqual(estado["version"], "")


class PendenciasMakeIdsIntegracao(unittest.TestCase):
    def test_make_ids_nao_quebra_quando_pendencias_levanta_systemexit(self):
        # Regressão: gerar_e_gravar pode levantar SystemExit (ex.: spec ilegível); make_ids
        # não pode rebaixar um resultado já calculado para 'falhou'.
        from tests.test_swarm_pool import _rodar
        from tests.test_swarm_make_simple_plus import CtxFalso, Cliente, _momento_longo
        from factories.agents.swarm import replay, make
        from factories.edit import recipe as R, api as EDIT_API

        doc, _, _ = _rodar()
        moment = _momento_longo(doc)
        fx = replay.load()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            c = replay._campaign(root, fx)
            run = c.runs / "20261209-000000_swarm"
            run.mkdir(parents=True)
            (run / "run.json").write_text(json.dumps({"episode": replay.EPISODE}), encoding="utf-8")
            (run / "moments.json").write_text(json.dumps({"moments": [moment]}), encoding="utf-8")

            def spec_fn(c, ns, momento=None):
                m = momento
                recipe = R.load(ns.recipe)
                spec = {"schema": "clip/1", "recipe": ns.recipe, "campaign": c.name, "episode": ns.episode, "segments": [[m["start"], m["end"]]], "cameras": [],
                        "hook": m.get("overlay", []), "title": m.get("title", ""), "tags": [], "triggers": [], "id": ns.id, "nome": ns.name}
                return spec, recipe, fx["words"], []

            def preflight_fn(c, spec, recipe):
                return {"rc": 0, "erros": [], "avisos": [], "md": str(spec.parent / "preflight.md"), "falha": ""}

            original = EDIT_API.pendencias.gerar_e_gravar
            EDIT_API.pendencias.gerar_e_gravar = lambda **kw: (_ for _ in ()).throw(SystemExit("boom"))
            try:
                a = Namespace(recipe="", render=False, version="")
                res = [{"ep": replay.EPISODE, "run": run, "moment": moment}]
                out = make.make_ids(c, a, res, Cliente(), lambda ep, run: CtxFalso(), preflight_fn=preflight_fn,
                                    render_fn=lambda *x: {"ok": False}, score_fn=lambda *x: {"ok": False}, spec_fn=spec_fn, indice=[], log=lambda *x: None)
            finally:
                EDIT_API.pendencias.gerar_e_gravar = original
            r = out[0]
            self.assertEqual(r["status"], "aprovado_no_preflight")
            self.assertTrue(any("pendencias: SystemExit" in m for m in r["motivos"]))
            self.assertNotIn("pendencias_md", r)


if __name__ == "__main__":
    unittest.main()
