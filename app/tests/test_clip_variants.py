"""MVP clip-variants/1: validação, expansão determinística (sem drift de payoff), slots de teste e remapeamento conservador de B-roll."""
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
        # cauda (payoff) é idêntica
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
        # Convenção do PRD/CLI: <clipe>/<metadados>/variants.yaml
        meta = _settings().naming.clipes["metadados"]
        clip = Path("C:/tmp/010 Mingi babies")
        self.assertEqual(clip / meta / "variants.yaml", clip / "_fontes" / "variants.yaml")
        self.assertTrue(str(V._slot_dir(clip, "a")).replace("\\", "/").endswith(f"/{meta}/_tests/a"))


class BrollConservador(unittest.TestCase):
    def _spec(self, segs, broll):
        return {"segments": [list(s) for s in segs], "broll": broll}

    def test_dropa_broll_da_abertura_e_mantem_payoff_remapeado(self):
        # timeline original: [0-5, 100-110] speed 1.0 => payoff começa em 5s final
        # broll na abertura: 1-3s final (origem 1-3, cai no first_second 0-5) -> DROP
        # broll no payoff: 7-9s final (origem 102-104, cai no payoff 100-110) -> KEEP, remap
        spec_antigo = self._spec([(0.0, 5.0), (100.0, 110.0)], [
            {"file": "a.mp4", "start": 1.0, "end": 3.0, "origem": "manual"},
            {"file": "b.mp4", "start": 7.0, "end": 9.0, "origem": "manual"},
        ])
        # variante: first_second menor [0-2], payoff igual [100-110] => payoff começa em 2s final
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
        # dois segmentos de payoff separados; broll que mapeia start no 1º e end no 2º => drop (conservador)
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
        # _fontes/_tests/<id>/ tem spec, mas não é versão entregue/promovida.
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
        # sem flags de diretório de saída (regra dura)
        for flag in ("out", "dir", "output", "output_dir", "out_dir"):
            self.assertFalse(hasattr(a, flag), flag)


if __name__ == "__main__":
    unittest.main()
