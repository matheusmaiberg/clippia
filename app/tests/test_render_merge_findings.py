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
        policy = SimpleNamespace(marca_dagua="nenhuma", defaults={})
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
            st.enter_context(mock.patch.object(render, "resolve_track", lambda *a, **k: (None, [], None)))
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
        policy = SimpleNamespace(marca_dagua="nenhuma", defaults={})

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
            st.enter_context(mock.patch.object(render, "resolve_track", lambda *a, **k: (None, [], None)))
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


class TestSfxAusentePreflight(unittest.TestCase):
    """Rodada guillaume: sfx[].file da receita inexistente = ERRO nomeado no pré-voo, não no render."""

    def test_sfx_inexistente_vira_erro_nomeado(self):
        from factories.edit.timeline import Timeline
        r = {"sfx": [{"file": "{assets}/sons/riser/fantasma.mp3", "at_s": 0.0}]}
        c = SimpleNamespace(cache_dir=Path(tempfile.gettempdir()))
        with mock.patch.object(render.recipe_mod, "resolve_path", lambda f, c: Path("/tmp") / "fantasma.mp3"):
            pf = render.audio_findings(r, Timeline([(0.0, 6.0)], 1.0), c)
        erros = [f for f in pf if f["codigo"] == "sfx_ausente" and f["nivel"] == "ERRO"]
        self.assertEqual(len(erros), 1, pf)
        self.assertIn("fantasma.mp3", erros[0]["msg"])

    def test_sfx_existente_sem_erro(self):
        from factories.edit.timeline import Timeline
        with tempfile.TemporaryDirectory() as td:
            arq = Path(td) / "riser.mp3"
            arq.write_bytes(b"x")
            r = {"sfx": [{"file": "{assets}/riser.mp3", "at_s": 0.0}]}
            c = SimpleNamespace(cache_dir=Path(tempfile.gettempdir()))
            with mock.patch.object(render.recipe_mod, "resolve_path", lambda f, c: arq):
                pf = render.audio_findings(r, Timeline([(0.0, 6.0)], 1.0), c)
            self.assertEqual([f for f in pf if f["codigo"] == "sfx_ausente"], [])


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


class TestCreditosFor(unittest.TestCase):
    """`creditos_for` (post/1): créditos estruturados dos sidecars; PD/CC0/sem licença omite, dedup por texto."""

    def _arquivo(self, td, nome, *, author="Jane Doe", licenca="CC BY 4.0", com_sidecar=True):
        import json
        p = Path(td) / nome
        p.write_bytes(b"x")
        if com_sidecar:
            Path(str(p) + ".meta.json").write_text(
                json.dumps({"source": {"author": author, "site": "Wikimedia Commons",
                                       "license": licenca, "page": "https://example.org/foto"}}), encoding="utf-8")
        return p

    def _creditos(self, **kw):
        args = {"foto_files": [], "pop_files": [], "broll_files": [], "vsrc_credit": None}
        args.update(kw)
        return render.creditos_for({}, **args)

    def test_broll_cc_by_vira_item_broll_com_autor_e_licenca(self):
        with tempfile.TemporaryDirectory() as td:
            b = self._arquivo(td, "broll.mp4", author="John Clip")
            out = self._creditos(broll_files=[b])
        self.assertEqual(len(out), 1, out)
        self.assertEqual(out[0]["tipo"], "broll")
        self.assertIn("John Clip", out[0]["texto"])
        self.assertEqual(out[0].get("licenca"), "CC BY 4.0")

    def test_broll_sem_sidecar_e_foto_pd_cc0_omitem(self):
        with tempfile.TemporaryDirectory() as td:
            sem = self._arquivo(td, "sem.mp4", com_sidecar=False)
            pd = self._arquivo(td, "pd.jpg", licenca="Public domain")
            cc0 = self._arquivo(td, "cc0.jpg", licenca="CC0")
            sem_lic = self._arquivo(td, "semlic.jpg", licenca="")
            out = self._creditos(foto_files=[pd, cc0, sem_lic], broll_files=[sem])
        self.assertEqual(out, [])

    def test_foto_e_pop_cc_by_tipo_foto_com_licenca_e_sem_duplicar(self):
        with tempfile.TemporaryDirectory() as td:
            f = self._arquivo(td, "foto.jpg")
            out = self._creditos(foto_files=[f], pop_files=[f])
        self.assertEqual(len(out), 1, out)
        self.assertEqual(out[0]["tipo"], "foto")
        self.assertIn("Jane Doe", out[0]["texto"])
        self.assertEqual(out[0].get("licenca"), "CC BY 4.0")

    def test_vsrc_credit_vira_item_video(self):
        out = self._creditos(vsrc_credit="Canal Exemplo")
        self.assertEqual(out, [{"texto": "Video: Canal Exemplo", "tipo": "video"}])

    def _broll_episodio(self, td, sidecar, *, imagem=False):
        """Layout real do episódio: assets/ep1/broll/clip.mp4 + _manifest/clip.mp4.meta.json (video-meta/1).
        `imagem=True` adiciona o sidecar image-style (CC BY) ao lado do arquivo, como no teste de fallback."""
        import json
        broll = Path(td) / "assets" / "ep1" / "broll"
        broll.mkdir(parents=True)
        p = broll / "clip.mp4"
        p.write_bytes(b"x")
        if imagem:
            Path(str(p) + ".meta.json").write_text(json.dumps(
                {"source": {"author": "John Clip", "site": "Wikimedia Commons",
                            "license": "CC BY 4.0", "page": "https://example.org/foto"}}), encoding="utf-8")
        man = Path(td) / "assets" / "ep1" / "_manifest"
        man.mkdir(parents=True)
        (man / "clip.mp4.meta.json").write_text(
            sidecar if isinstance(sidecar, str) else json.dumps(sidecar, ensure_ascii=False), encoding="utf-8")
        return p

    def _item_fallback_imagem(self):
        return {"texto": "B-roll: John Clip / Wikimedia Commons / CC BY 4.0 (https://example.org/foto)",
                "tipo": "broll", "licenca": "CC BY 4.0"}

    def test_broll_episodio_usa_credito_do_sidecar_do_manifesto(self):
        with tempfile.TemporaryDirectory() as td:
            b = self._broll_episodio(td, {"credito": "Canal X — Vídeo (https://exemplo)",
                                          "defaults": {"licenca": "terceiros"}})
            out = self._creditos(broll_files=[b])
        self.assertEqual(out, [{"texto": "Canal X — Vídeo (https://exemplo)", "tipo": "broll",
                                "licenca": "terceiros"}])

    def test_broll_episodio_sem_credito_no_sidecar_omite(self):
        with tempfile.TemporaryDirectory() as td:
            b = self._broll_episodio(td, {"defaults": {"licenca": "terceiros"}})
            out = self._creditos(broll_files=[b])
        self.assertEqual(out, [])

    def test_broll_episodio_sidecar_quebrado_omite_sem_crashar(self):
        with tempfile.TemporaryDirectory() as td:
            b = self._broll_episodio(td, "{quebrado")
            out = self._creditos(broll_files=[b])
        self.assertEqual(out, [])

    def test_broll_episodio_quebrado_com_imagem_cai_no_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            b = self._broll_episodio(td, "{quebrado", imagem=True)
            out = self._creditos(broll_files=[b])
        self.assertEqual(out, [self._item_fallback_imagem()])

    def test_broll_episodio_sem_credito_com_imagem_cai_no_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            b = self._broll_episodio(td, {"defaults": {"licenca": "terceiros"}}, imagem=True)
            out = self._creditos(broll_files=[b])
        self.assertEqual(out, [self._item_fallback_imagem()])

    def test_broll_episodio_pd_com_imagem_cai_no_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            b = self._broll_episodio(td, {"credito": "Canal X — Vídeo (https://exemplo)",
                                          "defaults": {"licenca": "public domain"}}, imagem=True)
            out = self._creditos(broll_files=[b])
        self.assertEqual(out, [self._item_fallback_imagem()])

    def test_broll_episodio_valido_suprime_o_fallback_imagem(self):
        with tempfile.TemporaryDirectory() as td:
            b = self._broll_episodio(td, {"credito": "Canal X — Vídeo (https://exemplo)",
                                          "defaults": {"licenca": "terceiros"}}, imagem=True)
            out = self._creditos(broll_files=[b])
        self.assertEqual(out, [{"texto": "Canal X — Vídeo (https://exemplo)", "tipo": "broll",
                                "licenca": "terceiros"}])


SPEC_POST = {**SPEC,
             "campaign": "teste-campanha",
             "title": "Boxer Proves Everyone Wrong In Gym Story",
             "caption_short": "A young boxer was told he did not belong, then he proved everyone wrong #boxing #gymstory",
             "description_yt": "A young boxer walks into a famous gym and earns respect after a hard win. "
                               "He tells the full story in this short clip.\n\n#boxing #gymstory",
             "cta_question": "Have you ever proved someone wrong?",
             "hashtags": ["boxing", "gymstory"],
             "keywords": ["boxing story", "gym story", "underdog story"]}


def _run_render_em(root: Path, out_dir: Path, spec: dict, version_letter: str, layout: str = "legado") -> dict:
    """Molde de `_run_render_real` num `root`/`out_dir` dados (permite renders repetidos na mesma pasta)."""
    recipe = dict(RECIPE)
    recipe["post"] = {"title_max": 100, "base_tags": []}
    policy = SimpleNamespace(marca_dagua="nenhuma", defaults={})

    def fake_call(cmd, cwd=None):
        Path(cmd[-1]).write_bytes(b"mp4")
        return 0

    with ExitStack() as st:
        st.enter_context(mock.patch.object(render, "output_root", lambda p: p))
        st.enter_context(mock.patch.object(render, "layout_of", lambda p: layout))
        st.enter_context(mock.patch.object(render, "next_version", lambda *a, **k: version_letter))
        st.enter_context(mock.patch.object(render, "version_dir",
                                           lambda d, v: d / "_fontes" / v if layout == "novo" else d / "v"))
        if layout == "novo":
            # Efêmero dentro do tmp, sem TTL real e sem a guarda de identidade barrar o 2º render
            # (o objeto do teste é o post, não a guarda): cache/rebaixamento ficam sob `root`.
            st.enter_context(mock.patch.object(render, "render_cache_dir",
                                               lambda camp, folder, v: root / "cache" / (v or "a")))
            st.enter_context(mock.patch.object(render, "limpar_cache_render", lambda camp: 0))
            st.enter_context(mock.patch.object(render, "find_identical_version", lambda *a, **k: None))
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
        st.enter_context(mock.patch.object(render, "resolve_track", lambda *a, **k: (None, [], None)))
        st.enter_context(mock.patch.object(render, "probe_video", lambda p: {"w": 1920, "h": 1080}))
        st.enter_context(mock.patch.object(render.advanced, "apply_caption_fixes", lambda w, f: w))
        st.enter_context(mock.patch.object(render.captions, "build_ass", lambda *a, **k: ""))
        st.enter_context(mock.patch.object(render.graph, "build",
                                           lambda *a, **k: graph.Plan("", [], "[ca]", [])))
        st.enter_context(mock.patch.object(render, "measure_loudness",
                                           lambda *a, **k: ({"input_i": "-20", "input_tp": "-2", "input_lra": "7",
                                                             "input_thresh": "-30", "target_offset": "0"}, "")))
        st.enter_context(mock.patch.object(render, "verify_loudness", lambda *a, **k: {"ok": True}))
        st.enter_context(mock.patch.object(render.subprocess, "call", side_effect=fake_call))
        c = SimpleNamespace(cache_dir=root / "cache", root=root) if layout == "novo" else SimpleNamespace(cache_dir=root / "cache")
        return render.render(c, dict(spec), out_dir, dry=False)


class TestRenderGravaPostYaml(unittest.TestCase):
    """F3: o render grava `_fontes/post.yaml` + `post.md` derivado e nunca sobrescreve o existente."""

    def test_render_grava_post_yaml_e_md_derivado_sem_sobrescrever(self):
        from factories.edit import post, post_io
        policy = SimpleNamespace(marca_dagua="nenhuma", defaults={})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "clipe"
            out_dir.mkdir()
            _run_render_em(root, out_dir, SPEC_POST, "a")
            self.assertEqual({p.name for p in out_dir.glob("*.mp4")}, {"cheio-a.mp4"})
            self.assertEqual({p.name for p in out_dir.glob("*.md")}, {"post.md"})
            caminho = post_io.post_path(out_dir)
            self.assertEqual(caminho, out_dir / "_fontes" / "post.yaml")
            self.assertTrue(caminho.is_file())
            carregado = post_io.load_post(out_dir)
            self.assertEqual([f for f in post.validate(carregado, policy) if f["nivel"] == "ERRO"], [])
            yaml1 = caminho.read_bytes()
            md1 = (out_dir / "post.md").read_bytes()
            self.assertEqual(md1, post.render_md(carregado).encode("utf-8"))
            _run_render_em(root, out_dir, SPEC_POST, "b")          # outra versão, mesmo texto
            self.assertEqual(caminho.read_bytes(), yaml1)
            self.assertEqual((out_dir / "post.md").read_bytes(), md1)
            self.assertEqual(list(out_dir.rglob("*.creditos.txt")), [])

    def test_render_novo_grava_post_yaml_na_promocao(self):
        """Layout novo: a chamada pós-`saida.json` usa o `clip.yaml` da versão (`_spec_path(vdir)`).

        Pina o que o helper compartilhado com o legado não pina: conjuntos da raiz após
        promoção/rebaixamento e `base.clip_json`/`clip_json_sha1` do spec novo — um
        `spec_path` errado degrada em silêncio (warning) sem este caso.
        """
        from core.hashing import sha1_file
        from factories.edit import post, post_io
        policy = SimpleNamespace(marca_dagua="nenhuma", defaults={})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "clipe"
            out_dir.mkdir()
            _run_render_em(root, out_dir, SPEC_POST, "a", layout="novo")
            self.assertEqual({p.name for p in out_dir.glob("*.mp4")}, {"cheio-a.mp4"})
            self.assertEqual({p.name for p in out_dir.glob("*.md")}, {"post.md"})
            self.assertEqual(list(out_dir.rglob("*.creditos.txt")), [])
            caminho = post_io.post_path(out_dir)
            self.assertEqual(caminho, out_dir / "_fontes" / "post.yaml")
            self.assertTrue(caminho.is_file())
            carregado = post_io.load_post(out_dir)
            self.assertEqual(carregado["base"]["clip_json"], "clip.yaml")
            self.assertEqual(carregado["base"]["versao"], "a")
            self.assertEqual(carregado["base"]["clip_json_sha1"],
                             sha1_file(out_dir / "_fontes" / "a" / "clip.yaml"))
            self.assertEqual([f for f in post.validate(carregado, policy) if f["nivel"] == "ERRO"], [])
            yaml1 = caminho.read_bytes()
            md1 = (out_dir / "post.md").read_bytes()
            self.assertEqual(md1, post.render_md(carregado).encode("utf-8"))
            _run_render_em(root, out_dir, SPEC_POST, "b", layout="novo")          # outra versão, mesmo texto
            self.assertEqual({p.name for p in out_dir.glob("*.mp4")}, {"cheio-b.mp4"})   # a rebaixada saiu da raiz
            self.assertEqual({p.name for p in out_dir.glob("*.md")}, {"post.md"})
            self.assertEqual(caminho.read_bytes(), yaml1)
            self.assertEqual((out_dir / "post.md").read_bytes(), md1)
            self.assertEqual(list(out_dir.rglob("*.creditos.txt")), [])

    def test_post_md_manual_fica_intacto_apos_o_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "clipe"
            out_dir.mkdir()
            manual = b"post escrito a mao, sem cabecalho\n"
            (out_dir / "post.md").write_bytes(manual)
            info = _run_render_em(root, out_dir, SPEC_POST, "a")
            self.assertEqual((out_dir / "post.md").read_bytes(), manual)
            self.assertTrue(any(w.startswith("[post_md_manual]") for w in info["warnings"]), info["warnings"])


class ResolveTrackTests(unittest.TestCase):
    def test_devolve_trackdocument_e_avisos_formatados(self):
        from factories.vision import track as T
        from factories.vision.trackdoc import TrackDocument
        doc = {"chaves": [[0.0, 900.0, 0.1, 0.0]], "janela_px": 500.0,
               "metricas": {"blocos": 1, "deteccao": 0.9, "terco_central": 1.0, "ec": 1.0},
               "avisos": ["tracking_sem_rosto: bloco 1.00-2.00s fica em cx=960 (padrão)", "aviso seco"]}
        recipe = {"tracking": {"enabled": True}}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(T, "track_for_clip", lambda *a, **k: doc):
            chaves, avisos, td = render.resolve_track(
                SimpleNamespace(cache_dir=tmp), {}, recipe, None, Path("s.mp4"), Path(tmp), "C01")
        self.assertIsInstance(td, TrackDocument)
        self.assertEqual(chaves, [[0.0, 900.0, 0.1, 0.0]])
        self.assertEqual(avisos, ["[tracking_sem_rosto] bloco 1.00-2.00s fica em cx=960 (padrão)", "aviso seco"])
        self.assertIs(render.resolve_track(SimpleNamespace(), {}, {}, None, Path("s.mp4"), Path(tmp), "C01")[2], None)
