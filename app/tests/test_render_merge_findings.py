"""O render leva `plan.findings` para `info["warnings"]` e copia os avisos de interlúdios."""
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import graph, render
from factories.edit import validar as validar_mod


RECIPE = {
    "name": "simple",
    "canvas": {"w": 1080, "h": 1920, "fps": 30, "source_w": 1920},
    "speed": 1.0,
    "audio": {},
    "cut_rules": {"min_total_s": 0, "max_total_s": 999},
    "watermark": {"file": ""},
    "sfx": [],
    "pop": {},
    "layout": {"type": "standard"},
    "captions": {"font": {}},
    "encode": {"preset": "x", "crf": 18, "audio_bitrate": "128k"},
}
_LOAD_REAL = render.recipe_mod.load
SPEC = {"schema": "clip/1", "id": "C01", "recipe": "podcasts/cheio", "segments": [[0.0, 6.0]]}


def _run_render(findings: list[dict], interludes: bool = False, recipe_extra: dict | None = None, real_build: bool = False) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        out_dir = root / "clipe"
        out_dir.mkdir()
        fontes = out_dir / "_fontes"
        iseq = [] if not interludes else [{"id": "i0", "type": "x", "t0": 0.0, "t1": 1.0}]
        inter_info = {"nivel_entregue": "N2", "avisos": [{"codigo": "fx_som_desconhecido", "msg": "inter"}]}
        validar = SimpleNamespace(validate_clip=lambda s: [], validate_recipe=lambda r: [], fmt=str)
        policy = SimpleNamespace(marca_dagua="nenhuma")
        with ExitStack() as st:
            st.enter_context(mock.patch.object(render, "output_root", lambda p: p))
            st.enter_context(mock.patch.object(render, "layout_of", lambda p: "legado"))
            st.enter_context(mock.patch.object(render, "next_version", lambda *a, **k: "a"))
            st.enter_context(mock.patch.object(render, "version_dir", lambda d, v: d / "v"))
            st.enter_context(mock.patch.object(validar_mod, "validate_clip", lambda s: []))
            st.enter_context(mock.patch.object(validar_mod, "validate_recipe", lambda r: []))
            st.enter_context(mock.patch.object(validar_mod, "split", lambda fs: ([], list(fs))))
            st.enter_context(mock.patch.object(validar_mod, "fmt", str))
            st.enter_context(mock.patch.object(render, "FilePolicy", lambda: SimpleNamespace(load=lambda c: policy)))
            st.enter_context(mock.patch.object(render.recipe_mod, "load", lambda *a, **k: ({**_LOAD_REAL('podcasts/cheio'), **recipe_extra} if real_build else dict(RECIPE))))
            st.enter_context(mock.patch.object(render, "resolve", SimpleNamespace(load_words=lambda *a, **k: [])))
            st.enter_context(mock.patch.object(render, "find_source", lambda c, s: root / "src.mp4"))
            st.enter_context(mock.patch.object(render, "resolve_pops", lambda *a, **k: ([], [])))
            st.enter_context(mock.patch.object(render, "resolve_photos", lambda *a, **k: ([], [])))
            st.enter_context(mock.patch.object(render, "validate_interludes", lambda *a, **k: (iseq, [], {})))
            st.enter_context(mock.patch.object(render, "make_interludes", lambda *a, **k: (None, [], inter_info)))
            st.enter_context(mock.patch.object(render, "resolve_extras", lambda *a, **k: ([], None, [])))
            st.enter_context(mock.patch.object(render, "resolve_track", lambda *a, **k: (None, [])))
            st.enter_context(mock.patch.object(render, "probe_video", lambda p: {"w": 1920, "h": 1080}))
            st.enter_context(mock.patch.object(render.advanced, "apply_caption_fixes", lambda w, f: w))
            st.enter_context(mock.patch.object(render.captions, "build_ass", lambda *a, **k: ""))
            if not real_build:
                st.enter_context(mock.patch.object(render.graph, "build",
                                                   lambda *a, **k: graph.Plan("", [], "[ca]", list(findings))))
            st.enter_context(mock.patch.object(render, "measure_loudness",
                                               lambda *a, **k: (None, "")))
            return render.render(SimpleNamespace(cache_dir=root / "cache"), dict(SPEC), out_dir, dry=True)


def _run_render_real(findings: list[dict], loudnorm: bool = False) -> dict:
    """Render com `dry=False`, ffmpeg e medição mockados (nenhum processo real)."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        out_dir = root / "clipe"
        out_dir.mkdir()
        recipe = dict(RECIPE)
        recipe["post"] = {"title_max": 100, "base_tags": []}
        if loudnorm:
            recipe["audio"] = {"loudnorm": {"I": -14, "TP": -1, "LRA": 11}}
        policy = SimpleNamespace(marca_dagua="nenhuma")

        def fake_call(cmd, cwd=None):
            Path(cmd[-1]).write_bytes(b"mp4")
            return 0

        with ExitStack() as st:
            st.enter_context(mock.patch.object(render, "output_root", lambda p: p))
            st.enter_context(mock.patch.object(render, "layout_of", lambda p: "legado"))
            st.enter_context(mock.patch.object(render, "next_version", lambda *a, **k: "a"))
            st.enter_context(mock.patch.object(render, "version_dir", lambda d, v: d / "v"))
            st.enter_context(mock.patch.object(validar_mod, "validate_clip", lambda s: []))
            st.enter_context(mock.patch.object(validar_mod, "validate_recipe", lambda r: []))
            st.enter_context(mock.patch.object(validar_mod, "split", lambda fs: ([], list(fs))))
            st.enter_context(mock.patch.object(validar_mod, "fmt", str))
            st.enter_context(mock.patch.object(render, "FilePolicy", lambda: SimpleNamespace(load=lambda c: policy)))
            st.enter_context(mock.patch.object(render.recipe_mod, "load", lambda *a, **k: dict(recipe)))
            st.enter_context(mock.patch.object(render, "resolve", SimpleNamespace(load_words=lambda *a, **k: [])))
            st.enter_context(mock.patch.object(render, "find_source", lambda c, s: root / "src.mp4"))
            st.enter_context(mock.patch.object(render, "resolve_pops", lambda *a, **k: ([], [])))
            st.enter_context(mock.patch.object(render, "resolve_photos", lambda *a, **k: ([], [])))
            st.enter_context(mock.patch.object(render, "validate_interludes", lambda *a, **k: ([], [], {})))
            st.enter_context(mock.patch.object(render, "make_interludes", lambda *a, **k: (None, [], {})))
            st.enter_context(mock.patch.object(render, "resolve_extras", lambda *a, **k: ([], None, [])))
            st.enter_context(mock.patch.object(render, "resolve_track", lambda *a, **k: (None, [])))
            st.enter_context(mock.patch.object(render, "probe_video", lambda p: {"w": 1920, "h": 1080}))
            st.enter_context(mock.patch.object(render.advanced, "apply_caption_fixes", lambda w, f: w))
            st.enter_context(mock.patch.object(render.captions, "build_ass", lambda *a, **k: ""))
            st.enter_context(mock.patch.object(render.graph, "build",
                                               lambda *a, **k: graph.Plan("", [], "[ca]", [dict(f) for f in findings])))
            st.enter_context(mock.patch.object(render, "measure_loudness",
                                               lambda *a, **k: ({"input_i": "-20", "input_tp": "-2", "input_lra": "7",
                                                                 "input_thresh": "-30", "target_offset": "0"}, "")))
            st.enter_context(mock.patch.object(render, "verify_loudness", lambda *a, **k: {"ok": True}))
            st.enter_context(mock.patch.object(render.subprocess, "call", side_effect=fake_call))
            return render.render(SimpleNamespace(cache_dir=root / "cache"), dict(SPEC), out_dir, dry=False)


class TestRenderMergeFindings(unittest.TestCase):
    def test_findings_do_plan_entram_em_warnings(self):
        info = _run_render([{"codigo": "fx_som_desconhecido", "msg": "x"}])
        self.assertIn("[fx_som_desconhecido] x", info["warnings"])

    def test_finding_de_interludio_entra_em_warnings(self):
        info = _run_render([], interludes=True)
        self.assertTrue(any("[fx_som_desconhecido] inter" in w for w in info["warnings"]), info["warnings"])

    def test_findings_entram_sem_dry(self):
        """Render real (ffmpeg mockado): `plan.findings` vira warning mesmo com dry=False."""
        info = _run_render_real([{"codigo": "fx_som_desconhecido", "msg": "sem dry"}])
        self.assertIn("[fx_som_desconhecido] sem dry", info["warnings"])

    def test_duas_passadas_loudnorm_nao_duplicam_warning(self):
        """Com loudnorm, `make_plan` roda duas vezes; o achado não pode virar duas linhas iguais."""
        f = {"codigo": "fx_som_desconhecido", "msg": "repetido"}
        info = _run_render_real([f], loudnorm=True)
        ocorrencias = [w for w in info["warnings"] if "[fx_som_desconhecido] repetido" in w]
        self.assertEqual(len(ocorrencias), 1, info["warnings"])


if __name__ == "__main__":
    unittest.main()


class TestRenderRealCueBed(unittest.TestCase):
    """`graph.build` REAL (sem mock): cue/bed da receita chegam a `warnings` do render (risco 1) e são os mesmos do pré-voo (G-FONTE)."""
    EXTRA = {"sfx_cues": [{"sound": "synth:naoexiste_a", "at": 1.0}, {"sound": "synth:naoexiste_b", "at": 2.0}],
             "music_bed": {"file": "trilhas/ausente.wav", "start_s": 0.0}}

    def test_render_real_leva_cue_e_bed_ao_relatorio(self):
        with mock.patch.object(render.recipe_mod, "resolve_path", lambda f, c: Path(f)):
            info = _run_render([], recipe_extra=self.EXTRA, real_build=True)
        w = info["warnings"]
        self.assertTrue(any("naoexiste_a" in x for x in w), w)
        self.assertTrue(any("naoexiste_b" in x for x in w), w)          # dois sons distintos: dois avisos
        self.assertTrue(any("trilha nao resolvida: trilhas/ausente.wav" in x for x in w), w)
        self.assertEqual(len(w), len(set(w)), w)

    def test_preflight_e_render_leem_os_mesmos_achados(self):
        from factories.edit.timeline import Timeline
        with mock.patch.object(render.recipe_mod, "resolve_path", lambda f, c: Path(f)):
            info = _run_render([], recipe_extra=self.EXTRA, real_build=True)
        c = SimpleNamespace(cache_dir=Path(tempfile.gettempdir()))
        r = {**_LOAD_REAL('podcasts/cheio'), **self.EXTRA}
        with mock.patch.object(render.recipe_mod, "resolve_path", lambda f, c: Path(f)):
            pf = render.audio_findings(r, Timeline([(0.0, 6.0)], 1.0), c)
        textos = {render.finding_text(f) for f in pf}
        self.assertEqual(len(textos), 3, textos)
        for t in textos:
            self.assertIn(t, info["warnings"])


class TestGFonteEffectsSinteticos(unittest.TestCase):
    """G-FONTE além do B-roll (fixtures sintéticas): o que o pré-voo lê do áudio (`render.audio_findings`, chamado por
    `helpers._preflight`) é o que o render reporta; e `effects[]` com sfx.cue, music.bed-ducked e macro.interlude.ducked
    é lido pela única fonte de conflitos do pré-voo (`helpers._fx_conflitos`), sem duplicar achados.
    Achado de arquitetura: o render NÃO lê conflitos de `spec.effects`; só o pré-voo (que bloqueia)."""
    EXTRA = {"sfx_cues": [{"sound": "synth:fantasma", "at": 1.0}], "music_bed": {"file": "trilhas/ausente.wav", "start_s": 0.0},
             "effects": [{"id": "cue", "use": "audio.sfx.cue@1"}, {"id": "bed", "use": "audio.music.bed-ducked@1"}]}
    SPEC_FX = {"id": "C01", "segments": [[0.0, 20.0]], "effects": [
        {"id": "i1", "use": "macro.interlude.ducked@1", "t0": 3.0, "params": {"type": "stat-counter", "type_params": {}}},
        {"id": "i2", "use": "macro.interlude.ducked@1", "t0": 4.0, "params": {"type": "stat-counter", "type_params": {}}},
        {"id": "c1", "use": "audio.sfx.cue@1", "t0": 3.5, "params": {"sound": "synth:fantasma"}},
        {"id": "b1", "use": "audio.music.bed-ducked@1", "t0": 0.0, "t1": 20.0, "params": {}}]}

    def test_audio_do_preflight_igual_ao_do_render(self):
        from factories.edit.timeline import Timeline
        with mock.patch.object(render.recipe_mod, "resolve_path", lambda f, c: Path(f)):
            info = _run_render([], recipe_extra=self.EXTRA, real_build=True)
            r = {**_LOAD_REAL('podcasts/cheio'), **self.EXTRA}
            pf = render.audio_findings(r, Timeline([(0.0, 6.0)], 1.0), SimpleNamespace(cache_dir=Path(tempfile.gettempdir())))
        textos = {render.finding_text(f) for f in pf}
        self.assertTrue(any("fantasma" in t for t in textos), textos)
        for t in textos:
            self.assertIn(t, info["warnings"])

    def test_conflitos_do_preflight_sao_deterministicos_e_sem_duplicata(self):
        from factories.edit import helpers
        r = {**_LOAD_REAL('podcasts/cheio'), **self.EXTRA}
        a = helpers._fx_conflitos(self.SPEC_FX, r)
        b = helpers._fx_conflitos(self.SPEC_FX, r)
        self.assertEqual(a, b)
        gap = [f for f in a if f["codigo"] == "fx_conflito_min_gap_s"]
        self.assertEqual(len(gap), 1, a)                       # dois interlúdios a 1 s: um achado, sem ida e volta
        self.assertEqual(gap[0]["nivel"], "ERRO")
        chaves = [(f["codigo"], f.get("msg")) for f in a]
        self.assertEqual(len(chaves), len(set(chaves)), a)
