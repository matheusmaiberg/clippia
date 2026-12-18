"""MVP clip-variants/1: validaÃ§Ã£o, expansÃ£o determinÃ­stica (sem drift de payoff), slots de teste e remapeamento conservador de B-roll."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import variants as V  # noqa: E402
from core.settings import load as _settings  # noqa: E402


def _doc():
    return {
        "schema": "clip-variants/1",
        "campaign": "guillaume-dulude",
        "episode": "ep1",
        "clip_id": "C009",
        "name": "Mingi babies rule",
        "moment": "m153",
        "recipe": "podcasts/janela-elegante",
        "defaults": {
            "title": "Mingi babies",
            "caption": "",
            "payoff_segments": ["5830.29-5854.35", "5865.51-5875.97"],
        },
        "variants": [
            {"id": "a", "goal": "curiosity", "hook": ["Hook A line 1", "Hook A line 2"], "first_second": ["5813.57-5821.45"]},
            {"id": "b", "goal": "shock", "hook": ["Hook B line 1", "Hook B line 2"], "first_second": ["5815.91-5821.45"]},
        ],
    }


def _erros(doc):
    return [f for f in V.validate(doc) if f["nivel"] == "ERRO"]


class Validacao(unittest.TestCase):
    def test_doc_valido_passa(self):
        self.assertEqual(_erros(_doc()), [])

    def test_campo_obrigatorio_ausente(self):
        d = _doc()
        del d["defaults"]
        msgs = " ".join(e["msg"] for e in _erros(d))
        self.assertIn("defaults", msgs)

    def test_campo_desconhecido_rejeitado(self):
        d = _doc()
        d["extra"] = "nope"
        self.assertTrue(any("desconhecido" in e["msg"] for e in _erros(d)))

    def test_id_duplicado(self):
        d = _doc()
        d["variants"][1]["id"] = "a"
        self.assertTrue(any("duplicado" in e["msg"] for e in _erros(d)))

    def test_variante_nao_pode_ter_payoff_segments(self):
        d = _doc()
        d["variants"][0]["payoff_segments"] = ["1-2"]
        msgs = " ".join(e["msg"] for e in _erros(d))
        self.assertIn("payoff_segments", msgs)

    def test_variante_nao_pode_ter_segments_completo(self):
        d = _doc()
        d["variants"][0]["segments"] = ["1-2"]
        self.assertTrue(any("segments" in e["msg"] for e in _erros(d)))

    def test_segmento_invalido(self):
        d = _doc()
        d["defaults"]["payoff_segments"] = ["oops"]
        self.assertTrue(_erros(d))

    def test_segmento_sobreposto(self):
        d = _doc()
        d["defaults"]["payoff_segments"] = ["10-20", "15-25"]
        self.assertTrue(any("sobrep" in e["msg"].lower() for e in _erros(d)))

    def test_first_second_sobrepoe_payoff(self):
        d = _doc()
        d["variants"][0]["first_second"] = ["5830.0-5831.0"]  # dentro do payoff
        self.assertTrue(any("sobrep" in e["msg"].lower() for e in _erros(d)))

    def test_hook_vazio_rejeitado(self):
        d = _doc()
        d["variants"][0]["hook"] = ["   "]
        self.assertTrue(any("hook" in e["msg"].lower() for e in _erros(d)))

    def test_winner_inexistente_rejeitado(self):
        d = _doc()
        d["winner"] = "z"
        self.assertTrue(any("winner" in e["msg"] for e in _erros(d)))

    def test_primeiro_segundo_longo_e_aviso(self):
        d = _doc()
        d["variants"][0]["first_second"] = ["1-10"]  # 9s
        achados = V.validate(d)
        self.assertFalse([f for f in achados if f["nivel"] == "ERRO"])
        self.assertTrue(any(f["nivel"] == "AVISO" and f["codigo"] == "first_second_longo" for f in achados))

    def test_first_second_apos_payoff_aviso(self):
        d = _doc()
        d["variants"][0]["first_second"] = ["9000-9010"]  # depois do payoff
        achados = V.validate(d)
        self.assertFalse([f for f in achados if f["nivel"] == "ERRO"])
        self.assertTrue(any(f["codigo"] == "first_second_apos_payoff" for f in achados))

    def test_validate_strict_levanta_systemexit(self):
        d = _doc()
        d["variants"][1]["id"] = "a"
        with self.assertRaises(SystemExit) as cm:
            V.validate_strict(d, source="x.yaml")
        self.assertIn("x.yaml", str(cm.exception))


class Expansao(unittest.TestCase):
    def test_segments_sao_first_second_mais_payoff(self):
        exp = V.expand(_doc())
        self.assertEqual(len(exp), 2)
        a, b = exp
        self.assertEqual(a.segments, [(5813.57, 5821.45), (5830.29, 5854.35), (5865.51, 5875.97)])
        self.assertEqual(b.segments, [(5815.91, 5821.45), (5830.29, 5854.35), (5865.51, 5875.97)])

    def test_payoff_identico_nas_variantes(self):
        a, b = V.expand(_doc())
        self.assertEqual(a.payoff_segments, b.payoff_segments)
        self.assertEqual(a.payoff_segments, [(5830.29, 5854.35), (5865.51, 5875.97)])

    def test_hooks_diferem_payoff_nao_muda(self):
        a, b = V.expand(_doc())
        self.assertNotEqual(a.hook, b.hook)
        self.assertNotEqual(a.first_second, b.first_second)
        # cauda (payoff) Ã© idÃªntica
        self.assertEqual(a.segments[len(a.first_second):], b.segments[len(b.first_second):])
        self.assertEqual(a.segments[1:], b.segments[1:])

    def test_defaults_propagam(self):
        a, _ = V.expand(_doc())
        self.assertEqual(a.title, "Mingi babies")
        self.assertEqual(a.caption, "")

    def test_deterministico(self):
        self.assertEqual(V.expand(_doc()), V.expand(_doc()))


class NoDriftPayoff(unittest.TestCase):
    def test_mudar_first_second_nao_altera_payoff(self):
        d = _doc()
        base = V.expand(d)
        d["variants"][0]["first_second"] = ["5800.0-5801.0"]
        d["variants"][0]["hook"] = ["Outro hook"]
        novo = V.expand(d)
        self.assertEqual(base[0].payoff_segments, novo[0].payoff_segments)
        self.assertEqual(base[1].segments, novo[1].segments)  # variante b intacta
        self.assertEqual(novo[0].segments[-2:], [(5830.29, 5854.35), (5865.51, 5875.97)])


class Paths(unittest.TestCase):
    def test_slot_dir_fica_em_fontes_tests(self):
        clip = Path("C:/tmp/010 Mingi babies")
        slot = V._slot_dir(clip, "a")
        meta = _settings().naming.clipes["metadados"]
        self.assertEqual(slot, clip / meta / "_tests" / "a")

    def test_slot_dir_rejeita_id_perigoso(self):
        clip = Path("C:/tmp/010 Mingi babies")
        for ruim in ("../x", "a/b", "..", "."):
            with self.assertRaises(SystemExit):
                V._slot_dir(clip, ruim)

    def test_default_variants_file_usa_metadados(self):
        # ConvenÃ§Ã£o do PRD/CLI: <clipe>/<metadados>/variants.yaml
        meta = _settings().naming.clipes["metadados"]
        clip = Path("C:/tmp/010 Mingi babies")
        self.assertEqual(clip / meta / "variants.yaml", clip / "_fontes" / "variants.yaml")
        self.assertTrue(str(V._slot_dir(clip, "a")).replace("\\", "/").endswith(f"/{meta}/_tests/a"))


class BrollConservador(unittest.TestCase):
    def _spec(self, segs, broll):
        return {"segments": [list(s) for s in segs], "broll": broll}

    def test_dropa_broll_da_abertura_e_mantem_payoff_remapeado(self):
        # timeline original: [0-5, 100-110] speed 1.0 => payoff comeÃ§a em 5s final
        # broll na abertura: 1-3s final (origem 1-3, cai no first_second 0-5) -> DROP
        # broll no payoff: 7-9s final (origem 102-104, cai no payoff 100-110) -> KEEP, remap
        spec_antigo = self._spec([(0.0, 5.0), (100.0, 110.0)], [
            {"file": "a.mp4", "start": 1.0, "end": 3.0, "origem": "manual"},
            {"file": "b.mp4", "start": 7.0, "end": 9.0, "origem": "manual"},
        ])
        # variante: first_second menor [0-2], payoff igual [100-110] => payoff comeÃ§a em 2s final
        spec_novo = self._spec([(0.0, 2.0), (100.0, 110.0)], list(spec_antigo["broll"]))
        mantidos, avisos = V.remap_brolls_conservador(spec_novo, spec_antigo, [(100.0, 110.0)], 1.0)
        self.assertEqual(len(mantidos), 1)
        self.assertEqual(mantidos[0]["file"], "b.mp4")
        # origem 102-104 no timeline novo (offset do payoff = 2s) => 4-6s final
        self.assertAlmostEqual(mantidos[0]["start"], 4.0, places=3)
        self.assertAlmostEqual(mantidos[0]["end"], 6.0, places=3)
        self.assertTrue(any(a["codigo"] == "broll_variante_abertura_drop" for a in avisos))

    def test_sem_spec_antigo_dropa_tudo(self):
        spec_novo = self._spec([(0.0, 2.0), (100.0, 110.0)], [{"file": "x.mp4", "start": 1.0, "end": 2.0}])
        mantidos, avisos = V.remap_brolls_conservador(spec_novo, None, [(100.0, 110.0)], 1.0)
        self.assertEqual(mantidos, [])
        self.assertTrue(avisos)

    def test_broll_que_cruza_gap_de_payoff_e_dropado(self):
        # dois segmentos de payoff separados; broll que mapeia start no 1Âº e end no 2Âº => drop (conservador)
        spec_antigo = self._spec([(0.0, 2.0), (100.0, 110.0), (200.0, 210.0)], [
            {"file": "c.mp4", "start": 5.0, "end": 15.0, "origem": "manual"},  # origem 103-203 (cruza gap)
        ])
        spec_novo = self._spec([(0.0, 1.0), (100.0, 110.0), (200.0, 210.0)], list(spec_antigo["broll"]))
        mantidos, _ = V.remap_brolls_conservador(spec_novo, spec_antigo, [(100.0, 110.0), (200.0, 210.0)], 1.0)
        self.assertEqual(mantidos, [])

    def test_sem_broll_noop(self):
        spec_novo = self._spec([(0.0, 1.0), (100.0, 110.0)], [])
        mantidos, avisos = V.remap_brolls_conservador(spec_novo, None, [(100.0, 110.0)], 1.0)
        self.assertEqual((mantidos, avisos), ([], []))


class BuildArgs(unittest.TestCase):
    def test_sem_run_fake(self):
        from types import SimpleNamespace
        c = SimpleNamespace(name="guillaume-dulude")
        doc = _doc()
        ev = V.expand(doc)[0]
        a = V._build_args(c, {**doc, "episode": "ep1"}, ev)
        self.assertEqual(a.run, "")
        self.assertEqual(a.moment, "")
        self.assertEqual(a.units, "")
        self.assertEqual(a.segs, "5813.57-5821.45,5830.29-5854.35,5865.51-5875.97")
        self.assertEqual(a.hook, "Hook A line 1|Hook A line 2")
        self.assertEqual(a.version, "a")
        self.assertEqual(a.episode, "ep1")


class SlotNaoPromovido(unittest.TestCase):
    def test_slot_tests_nao_vira_vigente(self):
        # _fontes/_tests/<id>/ tem spec, mas nÃ£o Ã© versÃ£o entregue/promovida.
        import tempfile
        from core.cliplayout import promoted_clip
        from factories.edit.post_io import vigente
        with tempfile.TemporaryDirectory() as td:
            clip = Path(td) / "010 Mingi babies"
            meta = _settings().naming.clipes["metadados"]
            slot = clip / meta / "_tests" / "a"
            slot.mkdir(parents=True)
            (slot / "clip.yaml").write_text("schema: clip/1\n", encoding="utf-8")
            # sem saida.json, sem mp4 na raiz, sem spec direto em _fontes/
            self.assertIsNone(promoted_clip(clip))
            self.assertIsNone(vigente(clip))


class Cli(unittest.TestCase):
    def test_subcomando_sem_flag_de_output(self):
        import argparse
        from factories.edit import cli as ECLI
        p = argparse.ArgumentParser()
        sub = p.add_subparsers(dest="cmd")
        ECLI.register(sub)
        a = p.parse_args(["clip-variants", "--campaign", "x/y", "--clip", "C01"])
        self.assertEqual(a.clip, "C01")
        self.assertEqual(a.file, "")
        self.assertEqual(a.render_variant, "")
        self.assertEqual(a.promote, "")
        # sem flags de diretÃ³rio de saÃ­da (regra dura)
        for flag in ("out", "dir", "output", "output_dir", "out_dir"):
            self.assertFalse(hasattr(a, flag), flag)

    def test_render_e_promote_sao_explicitos_e_sem_dir_saida(self):
        import argparse
        from factories.edit import cli as ECLI
        p = argparse.ArgumentParser()
        sub = p.add_subparsers(dest="cmd")
        ECLI.register(sub)
        a = p.parse_args(["clip-variants", "--campaign", "x/y", "--clip", "C01", "--render", "a"])
        self.assertEqual(a.render_variant, "a")
        self.assertEqual(a.promote, "")
        b = p.parse_args(["clip-variants", "--campaign", "x/y", "--clip", "C01", "--promote", "b"])
        self.assertEqual(b.promote, "b")
        self.assertEqual(b.render_variant, "")
        for flag in ("out", "dir", "output", "output_dir", "out_dir"):
            self.assertFalse(hasattr(a, flag), flag)
            self.assertFalse(hasattr(b, flag), flag)


class TraceMerge(unittest.TestCase):
    def test_merge_preserva_promocao_e_test_render_quando_spec_igual(self):
        import tempfile
        from core.atomicio import write_json, read_json
        with tempfile.TemporaryDirectory() as td:
            clip = Path(td) / "010 Mingi babies"
            meta = _settings().naming.clipes["metadados"]
            slot = clip / meta / "_tests"
            slot.mkdir(parents=True)
            trace = {
                "schema": "clip-variants-trace/1",
                "resultados": [
                    {"id": "a", "spec_sha1": "aaa", "test_render": {"mp4_sha1": "m1", "promoted": False}, "promocao": {"version_canonica": "c", "mp4_sha1": "p1"}, "mp4_cache": [{"mp4": "x.mp4", "sha1": "h1", "cache": ".clippia/cache/mp4/h1.mp4"}]},
                    {"id": "b", "spec_sha1": "bbb"},
                ],
            }
            write_json(slot / "trace.json", trace, indent=2)
            old = V.load_trace(clip)
            # preserva quando spec igual
            r = {"id": "a", "spec_sha1": "aaa", "mp4_cache": []}
            old_r = V._trace_result(old, "a")
            self.assertEqual(old_r["promocao"]["version_canonica"], "c")
            # simula lÃ³gica de merge como em gerar_specs_preflight
            if old_r.get("promocao"):
                r["promocao"] = old_r["promocao"]
            if old_r.get("test_render") and old_r.get("spec_sha1") == r.get("spec_sha1"):
                r["test_render"] = old_r["test_render"]
            self.assertEqual(r["promocao"]["version_canonica"], "c")
            self.assertEqual(r["test_render"]["mp4_sha1"], "m1")

    def test_merge_descarta_test_render_quando_spec_muda(self):
        old = {"resultados": [{"id": "a", "spec_sha1": "old", "test_render": {"mp4_sha1": "m1"}, "promocao": {"version_canonica": "c"}}]}
        r = {"id": "a", "spec_sha1": "new", "mp4_cache": []}
        old_r = V._trace_result(old, "a")
        if old_r.get("promocao"):
            r["promocao"] = old_r["promocao"]
        if old_r.get("test_render") and old_r.get("spec_sha1") == r.get("spec_sha1"):
            r["test_render"] = old_r["test_render"]
        self.assertEqual(r["promocao"]["version_canonica"], "c")
        self.assertNotIn("test_render", r)

    def test_merge_trace_result_atualiza_sem_perder_outras_variantes(self):
        import tempfile
        from core.atomicio import write_json, read_json
        with tempfile.TemporaryDirectory() as td:
            clip = Path(td) / "010 Mingi babies"
            meta = _settings().naming.clipes["metadados"]
            slot = clip / meta / "_tests"
            slot.mkdir(parents=True)
            write_json(slot / "trace.json", {"schema": "clip-variants-trace/1", "resultados": [{"id": "a", "spec_sha1": "aaa"}, {"id": "b", "spec_sha1": "bbb"}]}, indent=2)
            V._merge_trace_result(clip, "a", {"test_render": {"mp4_sha1": "x", "promoted": False}})
            trace = read_json(slot / "trace.json")
            by = {r["id"]: r for r in trace["resultados"]}
            self.assertEqual(by["a"]["test_render"]["mp4_sha1"], "x")
            self.assertEqual(by["b"]["spec_sha1"], "bbb")  # nÃ£o perdeu
            # atualiza de novo sem duplicar
            V._merge_trace_result(clip, "a", {"promocao": {"version_canonica": "d"}})
            trace2 = read_json(slot / "trace.json")
            self.assertEqual(len(trace2["resultados"]), 2)
            by2 = {r["id"]: r for r in trace2["resultados"]}
            self.assertEqual(by2["a"]["promocao"]["version_canonica"], "d")
            self.assertEqual(by2["a"]["test_render"]["mp4_sha1"], "x")


class LetraCanonica(unittest.TestCase):
    def test_pula_ids_de_variante(self):
        import tempfile
        from core.atomicio import write_json
        with tempfile.TemporaryDirectory() as td:
            clip = Path(td) / "010 Mingi babies"
            clip.mkdir(parents=True)
            # sem versÃµes existentes: next_version retornaria "a", mas "a"/"b" sÃ£o ids de variante
            v = V._letra_canonica_livre(clip, {"a", "b"})
            self.assertEqual(v, "c")

    def test_nao_colide_com_versao_existente(self):
        import tempfile
        from core.atomicio import write_json
        with tempfile.TemporaryDirectory() as td:
            clip = Path(td) / "010 Mingi babies"
            (clip / "_fontes" / "c").mkdir(parents=True)
            # "a","b" bloqueados por variante; "c" existe como dir de versÃ£o; deve pular
            v = V._letra_canonica_livre(clip, {"a", "b"})
            self.assertNotIn(v, {"a", "b"})
            self.assertNotEqual(v, "c")


class RenderTestVariant(unittest.TestCase):
    def test_renderiza_slot_sem_promover_e_atualiza_trace(self):
        import tempfile
        from unittest import mock
        from core.atomicio import write_json, read_json

        with tempfile.TemporaryDirectory() as td:
            clip = Path(td) / "010 Mingi babies"
            meta = _settings().naming.clipes["metadados"]
            slot_a = clip / meta / "_tests" / "a"
            slot_a.mkdir(parents=True)
            spec = {"schema": "clip/1", "id": "C010", "name": "Mingi babies", "campaign": "guillaume-dulude", "episode": "ep1", "recipe": "podcasts/janela-elegante", "segments": [[5813.57, 5821.45], [5830.29, 5854.35]], "hook": ["h1", "h2"]}
            V._write_spec(slot_a, spec)
            write_json(clip / meta / "_tests" / "trace.json", {"schema": "clip-variants-trace/1", "resultados": [{"id": "a", "spec_sha1": V._spec_sha1(spec)}]}, indent=2)

            camp = mock.Mock()
            camp.name = "guillaume-dulude"
            camp.root = Path(td)
            camp.episode_id = mock.Mock(return_value="ep1")
            fake_info = {"mp4": str(slot_a / "janela-elegante-a.mp4"), "mp4_sha1": "deadbeef", "content_hash": "abc", "recipe": "podcasts/janela-elegante", "warnings": []}
            fake_ref = mock.Mock()
            fake_ref.folder.resolve.return_value = clip.resolve()
            with mock.patch("factories.edit.variants.parse_clip_ref", return_value=fake_ref), \
                 mock.patch("factories.edit.variants.campaign_root_of", return_value=Path(td)), \
                 mock.patch("core.cliplayout.layout_of", return_value="novo"), \
                 mock.patch("factories.edit.render.render", return_value=fake_info) as mk_render:
                info = V.render_test_variant(camp, _doc() | {"clip_id": "C010"}, Path(td) / "variants.yaml", clip_folder=clip, variant_id="a")

            mk_render.assert_called_once()
            _, kwargs = mk_render.call_args
            self.assertFalse(kwargs["promote"])
            self.assertEqual(kwargs["slot_dir"], slot_a)
            self.assertEqual(kwargs["cache_version"], "test-a")
            self.assertEqual(kwargs["version"], "a")

            trace = read_json(clip / meta / "_tests" / "trace.json")
            by = {r["id"]: r for r in trace["resultados"]}
            self.assertFalse(by["a"]["test_render"]["promoted"])
            self.assertEqual(by["a"]["test_render"]["variant_id"], "a")
            self.assertEqual(by["a"]["test_render"]["mp4_sha1"], "deadbeef")
            self.assertNotIn("promocao", by["a"])

    def test_render_slot_cacheia_mp4_anterior(self):
        import tempfile
        from unittest import mock
        from core.atomicio import read_json

        with tempfile.TemporaryDirectory() as td:
            clip = Path(td) / "010 Mingi babies"
            meta = _settings().naming.clipes["metadados"]
            slot_a = clip / meta / "_tests" / "a"
            slot_a.mkdir(parents=True)
            spec = {"schema": "clip/1", "id": "C010", "name": "Mingi babies", "campaign": "guillaume-dulude", "episode": "ep1", "recipe": "podcasts/janela-elegante", "segments": [[5813.57, 5821.45], [5830.29, 5854.35]], "hook": ["h1", "h2"]}
            V._write_spec(slot_a, spec)
            # MP4 prÃ©-existente no slot (serÃ¡ sobrescrito pelo render explÃ­cito)
            old_mp4 = slot_a / "janela-elegante-a.mp4"
            old_mp4.write_bytes(b"old-mp4-content")
            from core.hashing import sha1_file
            old_sha1 = sha1_file(old_mp4)

            camp = mock.Mock()
            camp.name = "guillaume-dulude"
            camp.root = Path(td)
            camp.episode_id = mock.Mock(return_value="ep1")
            fake_info = {"mp4": str(old_mp4), "mp4_sha1": "newsha", "content_hash": "abc", "recipe": "podcasts/janela-elegante", "warnings": []}
            fake_ref = mock.Mock()
            fake_ref.folder.resolve.return_value = clip.resolve()
            with mock.patch("factories.edit.variants.parse_clip_ref", return_value=fake_ref), \
                 mock.patch("factories.edit.variants.campaign_root_of", return_value=clip), \
                 mock.patch("core.cliplayout.layout_of", return_value="novo"), \
                 mock.patch("factories.edit.render.render", return_value=fake_info):
                V.render_test_variant(camp, _doc() | {"clip_id": "C010"}, Path(td) / "variants.yaml", clip_folder=clip, variant_id="a")

            # mp4 antigo foi para cache por sha1
            cache = clip / ".clippia" / "cache" / "mp4" / f"{old_sha1}.mp4"
            self.assertTrue(cache.is_file())
            self.assertEqual(cache.read_bytes(), b"old-mp4-content")
            trace = read_json(clip / meta / "_tests" / "trace.json")
            by = {r["id"]: r for r in trace["resultados"]}
            self.assertEqual(by["a"]["mp4_cache"][0]["sha1"], old_sha1)


class PromoverVencedor(unittest.TestCase):
    def test_promove_com_letra_nova_sem_colidir_com_id_variante(self):
        import tempfile
        from unittest import mock
        from core.atomicio import read_json

        with tempfile.TemporaryDirectory() as td:
            clip = Path(td) / "010 Mingi babies"
            meta = _settings().naming.clipes["metadados"]
            slot_a = clip / meta / "_tests" / "a"
            slot_a.mkdir(parents=True)
            spec = {"schema": "clip/1", "id": "C010", "name": "Mingi babies", "campaign": "guillaume-dulude", "episode": "ep1", "recipe": "podcasts/janela-elegante", "segments": [[5813.57, 5821.45], [5830.29, 5854.35]], "hook": ["h1", "h2"]}
            V._write_spec(slot_a, spec)

            # _persistir_spec devolve spec em _fontes/c/clip.yaml (letra canÃ´nica nova, != "a"/"b")
            canon_spec = clip / meta / "c" / "clip.yaml"

            camp = mock.Mock()
            camp.name = "guillaume-dulude"
            camp.root = Path(td)
            camp.episode_id = mock.Mock(return_value="ep1")
            fake_ref = mock.Mock()
            fake_ref.folder.resolve.return_value = clip.resolve()
            fake_info = {"mp4": str(clip / "janela-elegante-c.mp4"), "mp4_sha1": "canonsha", "content_hash": "ch", "recipe": "podcasts/janela-elegante", "warnings": []}

            with mock.patch("factories.edit.variants.parse_clip_ref", return_value=fake_ref), \
                 mock.patch("core.cliplayout.layout_of", return_value="novo"), \
                 mock.patch("core.policy.FilePolicy.load", return_value=mock.Mock(defaults={})), \
                 mock.patch("core.policy.campaign_defaults", return_value={}), \
                 mock.patch("factories.edit.recipe.load", return_value={"name": "podcasts/janela-elegante", "version": 1}), \
                 mock.patch("factories.edit.helpers.validar_spec_estrito", return_value=None), \
                 mock.patch("factories.edit.helpers._persistir_spec", return_value=canon_spec) as mk_persist, \
                 mock.patch("factories.edit.resolve.load_words", return_value=[]), \
                 mock.patch("factories.edit.helpers._preflight", return_value=None) as mk_pre, \
                 mock.patch("factories.edit.render.render", return_value=fake_info) as mk_render:
                info = V.promover_vencedor(camp, _doc() | {"clip_id": "C010"}, Path(td) / "variants.yaml", clip_folder=clip, variant_id="a")

            # alocou letra canÃ´nica diferente do id da variante
            self.assertEqual(mk_persist.call_args.kwargs.get("version"), "c")  # nÃ£o "a" (id da variante)
            self.assertEqual(mk_render.call_args.kwargs["version"], "c")
            self.assertTrue(mk_render.call_args.kwargs["promote"])
            mk_pre.assert_called_once()

            self.assertEqual(info["version_canonica"], "c")
            self.assertNotEqual(info["version_canonica"], "a")

            trace = read_json(clip / meta / "_tests" / "trace.json")
            self.assertEqual(trace["winner"], "a")
            self.assertEqual(trace["winner_version_canonica"], "c")
            by = {r["id"]: r for r in trace["resultados"]}
            self.assertEqual(by["a"]["promocao"]["variant_id"], "a")
            self.assertEqual(by["a"]["promocao"]["version_canonica"], "c")



class LetraCanonicaRegressao(unittest.TestCase):
    def test_nao_reusa_letra_com_mp4_promovido_na_raiz(self):
        # next_version pula "c" pelo mp4 na raiz, mas o bump manual tambÃ©m nÃ£o pode voltar para "c".
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            clip = Path(td) / "010 Mingi babies"
            clip.mkdir(parents=True)
            (clip / "simple-plus-c.mp4").write_bytes(b"x")
            v = V._letra_canonica_livre(clip, {"a", "b"})
            self.assertNotIn(v, {"a", "b", "c"})


class RenderTestVariantFalha(unittest.TestCase):
    def test_falha_no_render_preserva_hash_cacheado_e_limpa_test_render_stale(self):
        import tempfile
        from unittest import mock
        from core.atomicio import write_json, read_json

        with tempfile.TemporaryDirectory() as td:
            clip = Path(td) / "010 Mingi babies"
            meta = _settings().naming.clipes["metadados"]
            slot_a = clip / meta / "_tests" / "a"
            slot_a.mkdir(parents=True)
            spec = {"schema": "clip/1", "id": "C010", "name": "Mingi babies", "campaign": "guillaume-dulude", "episode": "ep1", "recipe": "podcasts/janela-elegante", "segments": [[5813.57, 5821.45], [5830.29, 5854.35]], "hook": ["h1", "h2"]}
            V._write_spec(slot_a, spec)
            old_mp4 = slot_a / "janela-elegante-a.mp4"
            old_mp4.write_bytes(b"mp4-antigo")
            write_json(clip / meta / "_tests" / "trace.json", {
                "schema": "clip-variants-trace/1",
                "resultados": [{"id": "a", "spec_sha1": V._spec_sha1(spec), "test_render": {"mp4_sha1": "oldhash", "mp4": str(old_mp4), "promoted": False}}],
            }, indent=2)

            camp = mock.Mock()
            camp.name = "guillaume-dulude"
            camp.root = Path(td)
            camp.episode_id = mock.Mock(return_value="ep1")
            fake_ref = mock.Mock()
            fake_ref.folder.resolve.return_value = clip.resolve()
            with mock.patch("factories.edit.variants.parse_clip_ref", return_value=fake_ref), \
                 mock.patch("factories.edit.variants.campaign_root_of", return_value=Path(td)), \
                 mock.patch("core.cliplayout.layout_of", return_value="novo"), \
                 mock.patch("factories.edit.render.render", side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError):
                    V.render_test_variant(camp, _doc() | {"clip_id": "C010"}, Path(td) / "variants.yaml", clip_folder=clip, variant_id="a")

            self.assertFalse(old_mp4.exists())
            trace = read_json(clip / meta / "_tests" / "trace.json")
            r = [x for x in trace["resultados"] if x["id"] == "a"][0]
            self.assertNotIn("test_render", r)
            self.assertTrue(r["mp4_cache"])
            self.assertTrue(r["mp4_cache_hist"])


class ViewerPromiseContrato(unittest.TestCase):
    def test_schema_aceita_campos_de_promessa_viewer(self):
        d = _doc()
        d["variants"][0].update({"viewer_effect": "curiosidade", "promise_1s": "Tyson bites Holyfield ear", "payoff_proof": "u42", "context_ok": True})
        d["variants"][1].update({"viewer_effect": "tensao", "promise_1s": "Holyfield reacts to Tyson bite", "payoff_proof": "u50", "context_ok": {"ok": True, "note": "nomeado"}})
        self.assertEqual(_erros(d), [])
        a, b = V.expand(d)
        self.assertEqual(a.viewer_effect, "curiosidade")
        self.assertEqual(a.promise_1s, "Tyson bites Holyfield ear")
        self.assertEqual(b.promise_1s, "Holyfield reacts to Tyson bite")

    def test_promise_1s_repetida_rejeita(self):
        d = _doc()
        d["variants"][0]["promise_1s"] = "Same promise"
        d["variants"][1]["promise_1s"] = "same   promise"
        msgs = " ".join(e["msg"] for e in _erros(d))
        self.assertIn("promessa repetida", msgs.lower())

    def test_promise_1s_parcial_rejeita(self):
        d = _doc()
        d["variants"][0]["promise_1s"] = "Only one has promise"
        msgs = " ".join(e["msg"] for e in _erros(d))
        self.assertIn("todas as variantes", msgs.lower())

    def test_promise_1s_whitespace_sozinha_dispara_contrato(self):
        # chave presente (mesmo inválida) indica intenção de contrato: não pode escapar do gate
        d = _doc()
        d["variants"][0]["promise_1s"] = "   "
        msgs = " ".join(e["msg"] for e in _erros(d))
        self.assertIn("obrigatório", msgs.lower())

    def test_viewer_effect_invalido_rejeitado(self):
        d = _doc()
        d["variants"][0]["viewer_effect"] = "medo"
        self.assertTrue(_erros(d))

    def test_sem_campos_novos_continua_compativel(self):
        # garante retrocompat: doc antigo sem viewer_effect/promise_1s continua válido
        self.assertEqual(_erros(_doc()), [])

    def test_contrato_parcial_rejeita_campos_faltantes(self):
        # declarou promise_1s -> contrato completo obrigatório (viewer_effect/payoff_proof/context_ok)
        d = _doc()
        d["variants"][0]["promise_1s"] = "Promise A"
        d["variants"][1]["promise_1s"] = "Promise B"
        msgs = " ".join(e["msg"] for e in _erros(d))
        self.assertIn("viewer_effect", msgs)
        self.assertIn("payoff_proof", msgs)
        self.assertIn("context_ok", msgs)

    def test_context_ok_objeto_sem_note_rejeita_quando_false(self):
        d = _doc()
        d["variants"][0].update({"viewer_effect": "curiosidade", "promise_1s": "Promise A", "payoff_proof": "42s", "context_ok": {"ok": False}})
        d["variants"][1].update({"viewer_effect": "tensao", "promise_1s": "Promise B", "payoff_proof": "55s", "context_ok": {"ok": False}})
        msgs = " ".join(e["msg"] for e in _erros(d))
        self.assertIn("note", msgs.lower())

    def test_context_ok_objeto_true_sem_note_valido(self):
        # drift com core.viewer_promise: nota só é obrigatória quando context_ok=false
        d = _doc()
        d["variants"][0].update({"viewer_effect": "curiosidade", "promise_1s": "Promise A", "payoff_proof": "42s", "context_ok": {"ok": True}})
        d["variants"][1].update({"viewer_effect": "tensao", "promise_1s": "Promise B", "payoff_proof": "55s", "context_ok": {"ok": True}})
        self.assertEqual(_erros(d), [])

    def test_context_ok_false_sem_note_rejeita(self):
        # drift com core.viewer_promise: bool false sem nota deve ser rejeitado
        d = _doc()
        for i, (p, ve) in enumerate([("Promise A", "curiosidade"), ("Promise B", "tensao")]):
            d["variants"][i].update({"viewer_effect": ve, "promise_1s": p, "payoff_proof": "42s", "context_ok": False})
        msgs = " ".join(e["msg"] for e in _erros(d))
        self.assertIn("context_ok=false", msgs.lower())

    def test_context_ok_false_valido_quando_contrato_completo(self):
        d = _doc()
        for i, (p, ve) in enumerate([("Promise A", "curiosidade"), ("Promise B", "tensao")]):
            d["variants"][i].update({"viewer_effect": ve, "promise_1s": p, "payoff_proof": "42s", "context_ok": False, "context_note": "sem contexto"})
        self.assertEqual(_erros(d), [])


class BootstrapFromSpec(unittest.TestCase):
    def test_bootstrap_gera_template_valido_de_spec_multisegmento(self):
        spec = {
            "schema": "clip/1",
            "id": "C009",
            "name": "Mingi babies rule",
            "campaign": "guillaume-dulude",
            "episode": "ep1",
            "recipe": "podcasts/janela-elegante",
            "title": "Mingi babies",
            "moment_id": "m153",
            "hook": ["Hook A line 1", "Hook A line 2"],
            "segments": [[5813.57, 5821.45], [5830.29, 5854.35], [5865.51, 5875.97]],
        }
        doc = V.bootstrap_from_spec(spec, campaign="guillaume-dulude", episode="ep1", clip_id="C009", name="Mingi babies rule")
        self.assertEqual(doc["schema"], "clip-variants/1")
        self.assertEqual(doc["campaign"], "guillaume-dulude")
        self.assertEqual(doc["episode"], "ep1")
        self.assertEqual(doc["clip_id"], "C009")
        self.assertEqual(doc["moment"], "m153")
        self.assertEqual(doc["recipe"], "podcasts/janela-elegante")
        self.assertEqual(doc["defaults"]["payoff_segments"], ["5830.29-5854.35", "5865.51-5875.97"])
        self.assertEqual(doc["variants"][0]["first_second"], ["5813.57-5821.45"])
        self.assertEqual(doc["variants"][1]["first_second"], ["5813.57-5821.45"])
        self.assertEqual(doc["variants"][0]["hook"], ["Hook A line 1", "Hook A line 2"])
        # template válido (schema/contrato) e expansível
        self.assertEqual(_erros(doc), [])
        exp = V.expand(doc)
        self.assertEqual(exp[0].payoff_segments, exp[1].payoff_segments)
        self.assertNotEqual(exp[0].promise_1s, exp[1].promise_1s)  # comparável/rastreável

    def test_bootstrap_preserva_payoff_compartilhado(self):
        spec = {"segments": [[0.0, 1.0], [10.0, 20.0], [30.0, 40.0]], "hook": ["h1"], "title": "T", "recipe": "r", "episode": "ep1"}
        doc = V.bootstrap_from_spec(spec, campaign="c", episode="ep1", clip_id="C001", name="N")
        a, b = V.expand(doc)
        self.assertEqual(a.payoff_segments, b.payoff_segments)
        self.assertEqual(a.segments[1:], b.segments[1:])

    def test_bootstrap_split_first(self):
        spec = {"segments": [[0.0, 1.0], [2.0, 3.0], [10.0, 20.0]], "hook": ["h1"], "title": "T", "recipe": "r", "episode": "ep1"}
        doc = V.bootstrap_from_spec(spec, campaign="c", episode="ep1", clip_id="C001", name="N", split_first=2)
        self.assertEqual(doc["defaults"]["payoff_segments"], ["10-20"])
        self.assertEqual(doc["variants"][0]["first_second"], ["0-1", "2-3"])
        self.assertEqual(_erros(doc), [])

    def test_bootstrap_falha_com_segmento_unico(self):
        spec = {"segments": [[0.0, 10.0]], "hook": ["h1"], "title": "T", "recipe": "r", "episode": "ep1"}
        with self.assertRaises(SystemExit) as cm:
            V.bootstrap_from_spec(spec, campaign="c", episode="ep1", clip_id="C001", name="N")
        self.assertIn("apenas 1 segmento", str(cm.exception))

    def test_bootstrap_falha_sem_segments(self):
        spec = {"segments": [], "hook": ["h1"], "title": "T", "recipe": "r", "episode": "ep1"}
        with self.assertRaises(SystemExit):
            V.bootstrap_from_spec(spec, campaign="c", episode="ep1", clip_id="C001", name="N")

    def test_bootstrap_hook_string_e_fallback(self):
        spec = {"segments": [[0.0, 1.0], [10.0, 20.0]], "hook": "Linha 1|Linha 2", "title": "T", "recipe": "r", "episode": "ep1"}
        doc = V.bootstrap_from_spec(spec, campaign="c", episode="ep1", clip_id="C001", name="N")
        self.assertEqual(doc["variants"][0]["hook"], ["Linha 1", "Linha 2"])
        spec2 = {"segments": [[0.0, 1.0], [10.0, 20.0]], "title": "Titulo", "recipe": "r", "episode": "ep1"}
        doc2 = V.bootstrap_from_spec(spec2, campaign="c", episode="ep1", clip_id="C001", name="N")
        self.assertEqual(doc2["variants"][0]["hook"], ["Titulo"])


@unittest.skipUnless(__import__("shutil").which("ffmpeg") and __import__("shutil").which("ffprobe"),
                   "ffmpeg/ffprobe ausentes: validação operacional usa mídia sintética lavfi")
class _OperacionalBase:
    """Validação operacional do fluxo clip-variants sobre fixture SINTÉTICA em tempdir:
    --init -> editar A/B (contrato viewer/promessa) -> expandir (specs+preflight reais,
    gate do pré-voo) -> --render explícito da variante no slot de teste -> --promote do
    vencedor -> asserções em trace.json (test_render/promocao preservados; slots _tests
    nunca vazam para vigente()). Render/promote/preflight REAIS (ffmpeg lavfi, receita
    podcasts/cheio raiz, sem assets externos); campanha/clipe/mídia gerados no teste —
    nenhum caminho real do usuário é tocado."""

    EP = "ep-teste"
    _SENTENCES = [
        "Families follow one shared rule every single morning",
        "Parents speak calmly while children listen with full attention",
        "Shared meals bring warmth laughter stories and gentle habits",
        "Small routines shape trust respect patience and daily courage",
        "Morning sunlight fills the kitchen during quiet family breakfasts",
        "Evening walks end with stories about school work and plans",
        "Gentle words repair tension before small disagreements grow larger",
        "Children copy habits from adults during ordinary everyday moments",
        "Weekly traditions give families rhythm comfort memory and joy",
        "Kind attention turns regular days into meaningful shared time",
        "Simple rules help everyone feel safe welcome valued and heard",
        "Family stories carry lessons across generations with love",
    ]

    def setUp(self):
        import json as _json
        import subprocess
        import tempfile
        self._t = tempfile.TemporaryDirectory(prefix="clip-variants-e2e-")
        self.addCleanup(self._t.cleanup)
        from core.paths import Campaign
        from core.settings import load as _load_settings
        self.root = Path(self._t.name) / "camp-teste"
        self.c = Campaign(root=self.root)
        s = _load_settings()
        meta = s.naming.clipes["metadados"]
        bruto = self.root / "bruto"; bruto.mkdir(parents=True)
        docs = self.root / "documentos"; docs.mkdir()
        transc = self.root / "transcricao"; transc.mkdir()
        (self.root / "cortes").mkdir()
        # mídia sintética lavfi (vídeo+tom) cobrindo os trechos; receita cheio não exige assets
        src = bruto / "raw.mp4"
        r = subprocess.run(["ffmpeg", "-v", "error", "-y",
                            "-f", "lavfi", "-i", "testsrc2=size=540x960:rate=10:duration=45",
                            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=45",
                            "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
                            "-c:a", "aac", "-b:a", "64k", str(src)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        # palavras contínuas (0.4s), frases de 8 palavras alinhadas às fronteiras de corte
        words = []
        for k in range(104):
            toks = self._SENTENCES[(k // 8) % len(self._SENTENCES)].split()
            tok = toks[k % 8]
            if k % 8 == 7:
                tok += "."
            elif k % 8:
                tok = tok.lower()
            st = round(k * 0.4, 3)
            words.append({"w": tok, "s": st, "e": round(st + 0.35, 3), "p": 0.9})
        self.payoff_end = words[95]["e"]  # fim da palavra terminal da unidade 11
        (transc / f"{self.EP}.json").write_text(_json.dumps(
            {"duration": 45.0, "segments": [{"start": 0.0, "end": 41.6, "words": words}]}), encoding="utf-8")
        (docs / "fontes.yaml").write_text(
            f"fontes:\n  {self.EP}:\n    arquivo: raw.mp4\n    tipo: download\n", encoding="utf-8")
        (self.root / "campanha.json").write_text(_json.dumps({"marca_dagua": "nenhuma"}), encoding="utf-8")
        # spec baseline vigente (versão única 'a'): segmentos = [abertura, payoff]
        self.clip = self.root / "cortes" / "009 Shared family rule"
        self.meta = meta
        vdir = self.clip / meta / "a"; vdir.mkdir(parents=True)
        baseline = {
            "schema": "clip/1", "id": "C009", "name": "Shared family rule",
            "campaign": "camp-teste", "episode": self.EP, "recipe": "podcasts/cheio",
            "title": "Shared family rule",
            "hook": ["Families follow one shared rule", "see the quiet payoff"],
            "segments": [[0.0, 3.2], [9.6, self.payoff_end]],
            "source": str(src),
        }
        from core.yamlstrict import write_canonical as _wc
        _wc(vdir / "clip.yaml", baseline)
        self.baseline_spec = vdir / "clip.yaml"

    def _cli(self, *extra):
        import argparse
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest import mock
        from core.paths import Campaign
        from factories.edit import cli as ECLI
        p = argparse.ArgumentParser()
        ECLI.register(p.add_subparsers(dest="cmd"))
        a = p.parse_args(["clip-variants", "--campaign", "camp-teste", "--clip", "C009", *extra])
        with mock.patch.object(Campaign, "find", classmethod(lambda cls, name: self.c)), \
                redirect_stdout(StringIO()):
            return a.fn(a)

    def _trace(self):
        import json as _json
        p = self.clip / self.meta / "_tests" / "trace.json"
        return _json.loads(p.read_text(encoding="utf-8"))

    def _por_id(self, trace):
        return {r["id"]: r for r in trace["resultados"]}


class OperacionalE2E(_OperacionalBase, unittest.TestCase):
    def test_fluxo_operacional_init_expand_render_promote(self):
        from core.hashing import sha1_file
        from core.yamlstrict import load_file as _load_yaml, write_canonical as _wc
        from factories.edit.post_io import vigente

        # baseline é a vigente antes de qualquer variante
        self.assertEqual(vigente(self.clip), ("a", self.baseline_spec))

        # 1) --init: template a partir do spec vigente (payoff congelado, A/B iniciais)
        res = self._cli("--init")
        self.assertTrue(res["init"])
        vp = self.clip / self.meta / "variants.yaml"
        self.assertTrue(vp.is_file())
        doc = _load_yaml(vp)
        self.assertEqual(doc["defaults"]["payoff_segments"], [f"9.6-{self.payoff_end}"])
        self.assertEqual([v["first_second"] for v in doc["variants"]], [["0-3.2"], ["0-3.2"]])

        # 2) editar A/B: contrato viewer/promessa completo, hook/first_second distintos
        A, B = doc["variants"]
        A.update({"promise_1s": "Families follow one shared rule every morning",
                  "payoff_proof": "payoff states the shared rule", "context_ok": True,
                  "context_note": "", "viewer_effect": "curiosidade"})
        B.update({"hook": ["Morning light fills the kitchen", "quiet rules shape families"],
                  "first_second": ["3.2-6.4"],
                  "promise_1s": "Morning light reveals the quiet family routine",
                  "payoff_proof": "payoff states the shared rule", "context_ok": True,
                  "context_note": "", "viewer_effect": "admiracao"})
        _wc(vp, doc)
        self.assertEqual(_erros(doc), [])
        a_exp, b_exp = V.expand(doc)
        self.assertEqual(a_exp.payoff_segments, b_exp.payoff_segments)  # mesmo payoff
        self.assertEqual(b_exp.segments[1:], [(9.6, self.payoff_end)])
        self.assertNotEqual(a_exp.promise_1s, b_exp.promise_1s)

        # 3) expandir: specs+preflight por variante (gate real do pré-voo, sem ERRO)
        res = self._cli()
        self.assertEqual([v["status"] for v in res["variantes"]], ["ok", "ok"])
        for vid in ("a", "b"):
            slot = self.clip / self.meta / "_tests" / vid
            self.assertTrue((slot / "clip.yaml").is_file(), vid)
            self.assertTrue((slot / "preflight.md").is_file(), vid)
        trace = self._trace()
        by = self._por_id(trace)
        self.assertEqual(by["a"]["promise_1s"], A["promise_1s"])
        self.assertEqual(by["b"]["viewer_effect"], "admiracao")
        self.assertNotIn("test_render", by["a"])
        self.assertNotIn("promocao", by["a"])
        # slot de teste não vaza: vigente continua a baseline, raiz sem mp4
        self.assertEqual(vigente(self.clip), ("a", self.baseline_spec))
        self.assertEqual(list(self.clip.glob("*.mp4")), [])

        # 4) --render a: explícito, só no slot (não promove, sem post na raiz)
        res = self._cli("--render", "a")
        self.assertFalse(res["promoted"])
        slot_a = self.clip / self.meta / "_tests" / "a"
        slot_mp4 = Path(res["mp4"])
        self.assertTrue(slot_mp4.is_file())
        self.assertEqual(slot_mp4.parent, slot_a)
        by = self._por_id(self._trace())
        self.assertFalse(by["a"]["test_render"]["promoted"])
        self.assertEqual(by["a"]["test_render"]["mp4_sha1"], sha1_file(slot_mp4))
        self.assertNotIn("promocao", by["a"])
        self.assertEqual(list(self.clip.glob("*.mp4")), [])  # nada promovido à raiz
        self.assertEqual(vigente(self.clip), ("a", self.baseline_spec))  # _tests não vaza

        # 5) --promote a: vencedor vira versão canônica nova (letra != id de variante)
        res = self._cli("--promote", "a")
        self.assertTrue(res["promoted"])
        self.assertEqual(res["version_canonica"], "c")
        canon_mp4 = Path(res["mp4"])
        self.assertEqual(canon_mp4, self.clip / "cheio-c.mp4")
        self.assertTrue(canon_mp4.is_file())
        self.assertEqual(canon_mp4.read_bytes()[:8], slot_mp4.read_bytes()[:8])  # mesmo encode base
        self.assertEqual(vigente(self.clip)[0], "c")
        trace = self._trace()
        by = self._por_id(trace)
        self.assertEqual((trace["winner"], trace["winner_version_canonica"]), ("a", "c"))
        self.assertEqual(by["a"]["promocao"]["version_canonica"], "c")
        self.assertEqual(by["a"]["promocao"]["mp4_sha1"], sha1_file(canon_mp4))
        self.assertTrue(by["a"]["test_render"]["mp4_sha1"])  # test_render preservado

        # 6) re-expandir sem mudar o spec: test_render/promocao/winner preservados no trace
        self._cli()
        trace = self._trace()
        by = self._por_id(trace)
        self.assertEqual((trace["winner"], trace["winner_version_canonica"]), ("a", "c"))
        self.assertEqual(by["a"]["promocao"]["version_canonica"], "c")
        self.assertEqual(by["a"]["test_render"]["mp4_sha1"], sha1_file(slot_mp4))
        self.assertNotIn("promocao", by["b"])


class PromoverRollbackPreflight(_OperacionalBase, unittest.TestCase):
    """Regressão (review Task 8, Important): se o pré-voo da promoção reprova (ERRO),
    `promover_vencedor` NÃO pode deixar diretório de versão canônica órfão — rollback
    remove só o dir fresco criado por aquela promoção; slot/trace/versões pré-existentes
    ficam intactos e `vigente()` segue inequívoco."""

    def test_promote_com_preflight_reprovado_nao_deixa_orfao(self):
        from core.yamlstrict import load_file as _load_yaml, write_canonical as _wc
        from factories.edit.post_io import vigente

        self.assertEqual(vigente(self.clip), ("a", self.baseline_spec))
        self._cli("--init")
        res = self._cli()  # expansão com pré-voo ok (template do --init já é válido)
        self.assertEqual([v["status"] for v in res["variantes"]], ["ok", "ok"])

        # Operador edita o spec do slot para um corte que o pré-voo reprova
        # (último trecho termina no meio da frase seguinte -> ERRO final_incompleto).
        slot_a = self.clip / self.meta / "_tests" / "a"
        spec = _load_yaml(slot_a / "clip.yaml")
        spec["segments"][-1][1] = round(self.payoff_end + 0.8, 3)
        _wc(slot_a / "clip.yaml", spec)

        with self.assertRaises(SystemExit):
            self._cli("--promote", "a")

        # Rollback: nenhum dir de versão canônica órfão, vigente inalterado.
        self.assertFalse((self.clip / self.meta / "c").exists())
        self.assertEqual(vigente(self.clip), ("a", self.baseline_spec))
        self.assertEqual(list(self.clip.glob("*.mp4")), [])
        # Slot e trace intocados pelo rollback (promoção não registrada).
        self.assertTrue((slot_a / "clip.yaml").is_file())
        trace = self._trace()
        self.assertNotIn("winner", trace)
        self.assertNotIn("promocao", self._por_id(trace)["a"])


if __name__ == "__main__":
    unittest.main()
