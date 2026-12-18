"""Diagnóstico de B-roll por slot (PRD broll-integracao-fluxo, Fase 1).
Cruza broll.md x manifesto/arquivo x preflight. Determinístico, sem LLM."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.cliplayout import episode_manifest_dir, version_dir  # noqa: E402
from factories.edit import broll_diag, broll_plan as BP  # noqa: E402


def _spec(*, episode="ep1", recipe="podcasts/cheio/limpa"):
    return {
        "schema": "clip/1",
        "recipe": recipe,
        "campaign": "fake",
        "episode": episode,
        "segments": [[1.0, 2.0]],
        "cameras": [],
        "hook": ["HOOK"],
        "title": "T",
        "tags": [],
        "triggers": [],
        "id": "C001",
        "nome": "Teste",
        "broll": [],
    }


def _write_spec(clip_folder: Path, version: str, spec: dict) -> Path:
    vdir = version_dir(clip_folder, version)
    vdir.mkdir(parents=True, exist_ok=True)
    p = vdir / "clip.json"
    p.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def _write_broll(vdir: Path, rows, header="# Plano de B-roll - teste"):
    (vdir / "broll.md").write_text(BP.render(rows, header), encoding="utf-8")


def _manifest_item(*, file, sha1="abc123", read_by="", ai_generated=None, sensitive="", duration_s=10.0,
                   credit="fonte teste", note="teste", frames=None, logo_ok=None, url="https://x.test/v",
                   human_reviewed=None):
    it = {
        "file": file,
        "sha1": sha1,
        "duration_s": duration_s,
        "width": 1920,
        "height": 1080,
        "frames": frames or f"{file}.frames.jpg",
        "used_in": [],
        "downloaded_at": "2026-01-01T00:00:00",
        "note": note,
        "url": url,
        "video_id": "v1",
        "title": "Video",
        "source": {"site": "youtube.com", "page": url, "title": "Video", "license": "unknown", "author": "", "description": "", "date": ""},
        "clip": {"start_s": 0.0, "duration_s": duration_s},
        "technical": {"duration_s": duration_s, "width": 1920, "height": 1080, "sha1": sha1},
        "defaults": {"license": "unknown", "ai_generated": ai_generated},
        "credit": credit,
        "visual": {
            "description": "desc",
            "how_to_use": "",
            "do_not_use": "",
            "pairs_with": [],
            "hook_lines": [],
            "objects": [],
            "tags": [],
            "scene": "",
            "framing": "",
            "people": [],
            "people_count": None,
            "focus": {"x": None, "y": None},
            "text_in_image": [],
            "energy": "",
            "tone": [],
            "color": "",
            "sensitive": sensitive,
            "read_by": read_by,
        },
    }
    if logo_ok is not None:
        it["logo_ok"] = logo_ok
    if human_reviewed is not None:
        it["human_reviewed"] = human_reviewed
    return it


def _write_manifest(c_root: Path, episode: str, items: dict[str, dict]):
    mdir = episode_manifest_dir(c_root, episode)
    mdir.mkdir(parents=True, exist_ok=True)
    (mdir / "manifesto.json").write_text(
        json.dumps({"schema": "episode-assets/2", "episode": episode, "items": items}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return mdir


class FakeCampaign:
    def __init__(self, root: Path):
        self.root = root
        self.name = "fake"
        self.cameras = root / "cameras"
        self.cameras.mkdir(parents=True, exist_ok=True)
        self.cortes = root / "cortes"
        self.cortes.mkdir(parents=True, exist_ok=True)

    def documento(self, nome):
        return self.root / "documentos" / nome

    def episode_id(self, ep=""):
        return str(ep or "")


class BrollDiag(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.root = Path(self._t.name)
        self.c = FakeCampaign(self.root)
        self.clip = self.c.cortes / "001 Teste"
        self.vdir = version_dir(self.clip, "a")
        self.vdir.mkdir(parents=True, exist_ok=True)
        self.assets = self.clip / "assets"
        self.assets.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self._t.cleanup()

    def _row(self, **kw):
        base = {"n": 1, "inicio": 3.1, "fim": 5.1, "palavra": "Canelo", "mostrar": "Canelo", "busca": "canelo boxing",
                "arquivo": None, "src_start": None, "status": "pendente"}
        base.update(kw)
        return base

    def test_pendente(self):
        spec = _spec()
        sp = _write_spec(self.clip, "a", spec)
        _write_broll(self.vdir, [self._row(status="pendente")])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        self.assertEqual(diag["resumo"]["pendente"], 1)
        self.assertEqual(diag["slots"][0]["classificacao"], "pendente")

    def test_sem_material_classifica_como_pendente(self):
        spec = _spec()
        sp = _write_spec(self.clip, "a", spec)
        _write_broll(self.vdir, [self._row(status="sem_material", arquivo=None, src_start=None)])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        self.assertEqual(diag["slots"][0]["classificacao"], "pendente")
        self.assertIn("sem_material", diag["slots"][0]["motivo"])

    def test_ok_arquivo_faltando(self):
        spec = _spec()
        sp = _write_spec(self.clip, "a", spec)
        _write_broll(self.vdir, [self._row(status="ok", arquivo="sumiu.mp4", src_start=1.0)])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        s = diag["slots"][0]
        self.assertEqual(s["classificacao"], "asset_faltando")
        self.assertFalse(s["checks"]["arquivo_existe"])

    def test_ok_sem_manifesto_e_nao_revisado(self):
        spec = _spec()
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        _write_broll(self.vdir, [self._row(status="ok", arquivo="clip.mp4", src_start=1.0)])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        s = diag["slots"][0]
        self.assertEqual(s["classificacao"], "nao_revisado")
        self.assertIn("sem_manifesto", s["motivo"])
        self.assertTrue(s["checks"]["arquivo_existe"])
        self.assertFalse(s["checks"]["manifesto_presente"])

    def test_ok_manifesto_nao_revisado_read_by_vazio(self):
        spec = _spec(episode="ep1")
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        _write_manifest(self.root, "ep1", {"h1": _manifest_item(file="clip.mp4", read_by="", ai_generated=False)})
        _write_broll(self.vdir, [self._row(status="ok", arquivo="clip.mp4", src_start=1.0)])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        s = diag["slots"][0]
        self.assertEqual(s["classificacao"], "nao_revisado")
        self.assertIn("read_by", s["motivo"])

    def test_ok_manifesto_nao_revisado_ai_null(self):
        spec = _spec(episode="ep1")
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        _write_manifest(self.root, "ep1", {"h1": _manifest_item(file="clip.mp4", read_by="claude 2026-01-01", ai_generated=None)})
        _write_broll(self.vdir, [self._row(status="ok", arquivo="clip.mp4", src_start=1.0)])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        s = diag["slots"][0]
        self.assertEqual(s["classificacao"], "nao_revisado")
        self.assertIn("ai_generated", s["motivo"])
        self.assertFalse(s["checks"]["ai_nao"])  # null = não confirmado (não "ok")
        self.assertTrue(s["checks"]["read_by_preenchido"])

    def test_ia(self):
        spec = _spec(episode="ep1")
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        _write_manifest(self.root, "ep1", {"h1": _manifest_item(file="clip.mp4", read_by="claude 2026-01-01", ai_generated=True)})
        _write_broll(self.vdir, [self._row(status="ok", arquivo="clip.mp4", src_start=1.0)])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        s = diag["slots"][0]
        self.assertEqual(s["classificacao"], "ia")

    def test_sensivel(self):
        spec = _spec(episode="ep1")
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        _write_manifest(self.root, "ep1", {"h1": _manifest_item(file="clip.mp4", read_by="claude 2026-01-01", ai_generated=False, sensitive="marca d'agua")})
        _write_broll(self.vdir, [self._row(status="ok", arquivo="clip.mp4", src_start=1.0)])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        s = diag["slots"][0]
        self.assertEqual(s["classificacao"], "sensivel")
        self.assertIn("marca d'agua", s["motivo"])

    def test_ok_limpo_auto_gates_passam_vira_logo_nao_conferido(self):
        spec = _spec(episode="ep1")
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        mdir = _write_manifest(self.root, "ep1", {"h1": _manifest_item(file="clip.mp4", read_by="claude 2026-01-01", ai_generated=False, sensitive="")})
        # cria frames.jpg para evidência completa
        (mdir / "clip.mp4.frames.jpg").write_bytes(b"jpg")
        _write_broll(self.vdir, [self._row(status="ok", arquivo="clip.mp4", src_start=1.0)])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        s = diag["slots"][0]
        # sem confirmação humana => nao_confirmado (Task 6: visão só descreve; nunca ok_limpo)
        self.assertEqual(s["classificacao"], "nao_confirmado")
        self.assertFalse(s["confirmado"])
        self.assertTrue(s["checks"]["arquivo_existe"])
        self.assertTrue(s["checks"]["manifesto_presente"])
        self.assertTrue(s["checks"]["read_by_preenchido"])
        self.assertTrue(s["checks"]["ai_nao"])
        self.assertTrue(s["checks"]["sem_sensivel"])
        self.assertTrue(s["checks"]["src_coerente"])
        self.assertTrue(s["checks"]["frames_existe"])
        self.assertFalse(s["checks"]["logo_confirmado"])
        self.assertIn("frames.jpg", s["motivo"])

    def test_logo_ok_humano_vira_ok_limpo(self):
        spec = _spec(episode="ep1")
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        mdir = _write_manifest(self.root, "ep1", {"h1": _manifest_item(file="clip.mp4", read_by="claude 2026-01-01", ai_generated=False, sensitive="", logo_ok=True)})
        (mdir / "clip.mp4.frames.jpg").write_bytes(b"jpg")
        _write_broll(self.vdir, [self._row(status="ok", arquivo="clip.mp4", src_start=1.0)])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        s = diag["slots"][0]
        self.assertEqual(s["classificacao"], "ok_limpo")
        self.assertTrue(s["checks"]["logo_confirmado"])

    def test_src_incoerente(self):
        spec = _spec(episode="ep1")
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        # asset dura 2s, mas slot pede src_start 1.5 + (5.1-3.1)=2s => 3.5s > 2s
        _write_manifest(self.root, "ep1", {"h1": _manifest_item(file="clip.mp4", read_by="claude 2026-01-01", ai_generated=False, duration_s=2.0)})
        _write_broll(self.vdir, [self._row(status="ok", arquivo="clip.mp4", src_start=1.5)])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        s = diag["slots"][0]
        self.assertEqual(s["classificacao"], "pendente")
        self.assertIn("src_incoerente", s["motivo"])
        self.assertFalse(s["checks"]["src_coerente"])

    def test_duracao_desconhecida_nao_bloqueia_mas_avisa(self):
        spec = _spec(episode="ep1")
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        item = _manifest_item(file="clip.mp4", read_by="claude 2026-01-01", ai_generated=False)
        item.pop("duration_s", None)
        item.pop("technical", None)
        item["human_reviewed"] = {"by": "op", "at": "2026-12-18"}   # confirmado: cai no logo_nao_conferido legado
        _write_manifest(self.root, "ep1", {"h1": item})
        _write_broll(self.vdir, [self._row(status="ok", arquivo="clip.mp4", src_start=1.0)])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        s = diag["slots"][0]
        self.assertEqual(s["classificacao"], "ok_limpo")
        self.assertTrue(s["checks"]["src_coerente"])
        self.assertIn("duracao_asset_desconhecida", s["motivo"])

    def test_preflight_achados_cruzados_por_ponto(self):
        spec = _spec(episode="ep1")
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        _write_manifest(self.root, "ep1", {"h1": _manifest_item(file="clip.mp4", read_by="claude 2026-01-01", ai_generated=None)})
        _write_broll(self.vdir, [self._row(status="ok", arquivo="clip.mp4", src_start=1.0)])
        # preflight com aviso para o mesmo arquivo
        pf = self.vdir / "preflight.md"
        pf.write_text(
            "# PF\n\n## Achados determinísticos\n"
            "- **AVISO** `broll_nao_revisado` [broll] (3.1s): B-roll clip.mp4 não revisado: leia _manifest/clip.mp4.frames.jpg e preencha defaults.ai_generated e visual.read_by no manifesto\n",
            encoding="utf-8")
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        s = diag["slots"][0]
        self.assertEqual(s["classificacao"], "nao_revisado")
        self.assertTrue(any(a["codigo"] == "broll_nao_revisado" for a in s["achados_preflight"]))

    def test_resumo_e_pendencias(self):
        spec = _spec(episode="ep1")
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "ok.mp4").write_bytes(b"fake")
        mdir = _write_manifest(self.root, "ep1", {"h1": _manifest_item(file="ok.mp4", read_by="claude 2026-01-01", ai_generated=False)})
        (mdir / "ok.mp4.frames.jpg").write_bytes(b"jpg")
        rows = [
            self._row(n=1, status="pendente"),
            self._row(n=2, status="ok", arquivo="sumiu.mp4", src_start=0.0, inicio=8.0, fim=10.0, palavra="x"),
            self._row(n=3, status="ok", arquivo="ok.mp4", src_start=0.0, inicio=12.0, fim=14.0, palavra="y"),
        ]
        _write_broll(self.vdir, rows)
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        r = diag["resumo"]
        self.assertEqual(r["total"], 3)
        self.assertEqual(r["pendente"], 1)
        self.assertEqual(r["asset_faltando"], 1)
        self.assertEqual(r["nao_confirmado"], 1)   # slot 3: baixado+descrito, sem confirmação humana
        self.assertEqual(len(diag["pendencias"]), 3)  # nao_confirmado também é pendência (não ok_limpo)

    def test_render_md_deterministico(self):
        spec = _spec()
        sp = _write_spec(self.clip, "a", spec)
        _write_broll(self.vdir, [self._row(status="pendente")])
        diag = broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)
        md1 = broll_diag.render_md(diag)
        md2 = broll_diag.render_md(diag)
        self.assertEqual(md1, md2)
        self.assertIn("B-roll diagn", md1)
        self.assertIn("=> **pendente**", md1)
        self.assertIn("motivo:", md1)


class FechamentoTask6(unittest.TestCase):
    """Task 6 (interino): diagnóstico expõe candidatos/confirmação e `proxima_acao` determinística.
    Slot pendente ⇒ download manual via `download-asset` (Tasks 4-5 adiadas: NUNCA `broll-discover`);
    baixado sem confirmação ⇒ classificação `nao_confirmado` (antes de `ok_limpo`)."""

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.root = Path(self._t.name)
        self.c = FakeCampaign(self.root)
        self.clip = self.c.cortes / "001 Teste"
        self.vdir = version_dir(self.clip, "a")
        self.vdir.mkdir(parents=True, exist_ok=True)
        self.assets = self.clip / "assets"
        self.assets.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self._t.cleanup()

    def _diag(self, rows, *, items=None):
        spec = _spec(episode="ep1")
        sp = _write_spec(self.clip, "a", spec)
        if items is not None:
            _write_manifest(self.root, "ep1", items)
            for it in items.values():
                (self.assets / it["file"]).parent.mkdir(parents=True, exist_ok=True)
                (self.assets / it["file"]).write_bytes(b"fake")
        _write_broll(self.vdir, rows)
        return broll_diag.diagnosticar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp)

    def _row(self, **kw):
        base = {"n": 1, "inicio": 3.1, "fim": 5.1, "palavra": "Canelo", "mostrar": "Canelo", "busca": "canelo boxing",
                "arquivo": None, "src_start": None, "status": "pendente"}
        base.update(kw)
        return base

    def test_slot_pendente_aponta_download_manual_como_proxima_acao(self):
        d = self._diag([self._row(status="pendente")])
        acao = d["slots"][0]["proxima_acao"]
        self.assertIn("download-asset", acao)
        self.assertNotIn("broll-discover", acao)
        self.assertFalse(d["slots"][0]["confirmado"])
        self.assertEqual(d["slots"][0]["candidatos"], [])

    def test_slot_baixado_nao_confirmado_aponta_confirmacao(self):
        item = _manifest_item(file="clip.mp4", read_by="claude 2026-01-01", ai_generated=False)
        d = self._diag([self._row(status="ok", arquivo="clip.mp4", src_start=1.0)], items={"h1": item})
        s = d["slots"][0]
        self.assertEqual(s["classificacao"], "nao_confirmado")
        self.assertFalse(s["confirmado"])
        self.assertIn("confirmar", s["proxima_acao"])
        self.assertTrue(any(cand["arquivo"] == "clip.mp4" for cand in s["candidatos"]))
        md = broll_diag.render_md(d)
        self.assertIn("proxima_acao", md)
        self.assertNotIn("broll-discover", md)

    def test_confirmado_pende_encaixe_e_ok_limpo_sai_com_ok(self):
        hr = {"by": "op", "at": "2026-12-18"}
        item = _manifest_item(file="clip.mp4", read_by="claude 2026-01-01", ai_generated=False, human_reviewed=hr)
        d = self._diag([self._row(status="pendente")], items={"h1": item})
        s = d["slots"][0]
        self.assertTrue(s["confirmado"])
        self.assertIn("encaixar", s["proxima_acao"])
        d2 = self._diag([self._row(status="ok", arquivo="clip.mp4", src_start=1.0)], items={"h1": item})
        self.assertEqual(d2["slots"][0]["classificacao"], "ok_limpo")
        self.assertEqual(d2["slots"][0]["proxima_acao"], "ok")


class IntegracaoPendencias(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.root = Path(self._t.name)
        self.c = FakeCampaign(self.root)
        self.clip = self.c.cortes / "001 Teste"
        self.vdir = version_dir(self.clip, "a")
        self.vdir.mkdir(parents=True, exist_ok=True)
        self.assets = self.clip / "assets"
        self.assets.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self._t.cleanup()

    def test_pendencias_inclui_diagnostico_broll_por_slot(self):
        from factories.edit import pendencias
        rec = {"name": "fake/broll_camera", "broll": {"enabled": True}, "framing": {"default_cx": 960}, "tracking": {}}
        spec = _spec(episode="ep1")
        spec["no_camera"] = True
        spec["camera_decision"] = "no_camera"
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        _write_manifest(self.root, "ep1", {"h1": _manifest_item(file="clip.mp4", read_by="", ai_generated=None)})
        _write_broll(self.vdir, [
            {"n": 1, "inicio": 3.1, "fim": 5.1, "palavra": "Canelo", "mostrar": "Canelo", "busca": "canelo boxing",
             "arquivo": None, "src_start": None, "status": "pendente"},
            {"n": 2, "inicio": 8.0, "fim": 10.0, "palavra": "belt", "mostrar": "belt", "busca": "belt",
             "arquivo": "clip.mp4", "src_start": 1.0, "status": "ok"},
        ])
        # preflight ausente: diagnostico ainda funciona
        estado = pendencias.gerar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp, recipe_obj=rec)
        diag = (estado.get("broll") or {}).get("diagnostico")
        self.assertIsNotNone(diag)
        self.assertEqual(diag["resumo"]["total"], 2)
        classes = {s["n"]: s["classificacao"] for s in diag["slots"]}
        self.assertEqual(classes[1], "pendente")
        self.assertEqual(classes[2], "nao_revisado")
        md = pendencias.render_md(estado)
        self.assertIn("diagnostico_slots:", md)
        self.assertIn("classificacao=pendente", md)
        self.assertIn("classificacao=nao_revisado", md)

    def test_pendencias_lista_nao_confirmado(self):
        from factories.edit import pendencias
        rec = {"name": "fake/broll_camera", "broll": {"enabled": True}, "framing": {"default_cx": 960}, "tracking": {}}
        spec = _spec(episode="ep1")
        spec["no_camera"] = True
        spec["camera_decision"] = "no_camera"
        sp = _write_spec(self.clip, "a", spec)
        (self.assets / "clip.mp4").write_bytes(b"fake")
        mdir = _write_manifest(self.root, "ep1", {"h1": _manifest_item(file="clip.mp4", read_by="claude 2026-01-01", ai_generated=False)})
        (mdir / "clip.mp4.frames.jpg").write_bytes(b"jpg")
        _write_broll(self.vdir, [
            {"n": 1, "inicio": 3.1, "fim": 5.1, "palavra": "Canelo", "mostrar": "Canelo", "busca": "canelo boxing",
             "arquivo": "clip.mp4", "src_start": 1.0, "status": "ok"},
        ])
        estado = pendencias.gerar(c=self.c, clip_folder=self.clip, version="a", spec_path_in=sp, recipe_obj=rec)
        diag = (estado.get("broll") or {}).get("diagnostico")
        self.assertEqual(diag["slots"][0]["classificacao"], "nao_confirmado")
        md = pendencias.render_md(estado)
        self.assertIn("nao_confirmado=1", md)


if __name__ == "__main__":
    unittest.main()
