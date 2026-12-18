"""Spike de handoff (docs/superpowers/plans/2026-12-18-handoff-spike-kdenlive.md):
núcleo do pacote — segmentos origem→final (cold open), legenda SRT com jitter de
borda, repasse de b-roll, degradação de spec legado e guardas da v1. Formatos
OTIO/FCPXML via OpenTimelineIO tipada (round-trip real); .kdenlive manual legível."""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit.handoff import montar_pacote, render_srt, roteiro_md, validar_v1  # noqa: E402
from factories.edit.handoff_formats import (  # noqa: E402
    escrever_fcpxml,
    escrever_kdenlive,
    escrever_otio,
    montar_timeline_otio,
)


def W(spec):
    return [{"w": " " + t, "s": s, "e": e, "p": 1.0} for t, s, e in spec]


SPEC = {"id": "C009", "title": "Big claim", "episode": "ep1", "source": "C:/ep.mp4",
        "segments": [[30.0, 40.0], [10.0, 20.0]],
        "parts_map": {"segments": [{"ordem": 0, "unidades": ["u200", "u201"]},
                                   {"ordem": 1, "unidades": ["u050"]}]},
        "broll": [{"file": "b1.mp4", "start": 2.0, "end": 4.0, "src_start": 1.5}]}
WORDS = W([("Cold", 30.2, 30.6), ("open.", 30.7, 31.2),
           ("Edge", 9.99, 10.4), ("Later", 10.5, 11.0), ("bit.", 11.1, 11.6)])
RECIPE = {"speed": 1.0, "canvas": {"fps": 30}}


class PacoteTests(unittest.TestCase):
    def test_cold_open_final_monotonico_e_nome_com_unidades(self):
        p = montar_pacote(SPEC, WORDS, RECIPE)
        self.assertEqual([s["final_s"] for s in p["segments"]], [[0.0, 10.0], [10.0, 20.0]])
        self.assertEqual([s["origem_s"] for s in p["segments"]], [[30.0, 40.0], [10.0, 20.0]])
        self.assertIn("u200", p["segments"][0]["nome"])

    def test_legenda_jitter_preso_ao_inicio_final_do_trecho(self):
        p = montar_pacote(SPEC, WORDS, RECIPE)
        cap = next(c for c in p["captions"] if "Edge" in c["texto"])
        self.assertEqual(cap["t0"], 10.0)
        self.assertEqual(p["captions"][0]["texto"], "Cold open.")
        self.assertIn("00:00:10,000 --> 00:00:11,600", render_srt(p["captions"]))

    def test_broll_tempos_finais_e_src_start_preservados(self):
        p = montar_pacote(SPEC, WORDS, RECIPE)
        self.assertEqual(p["broll"], [{"file": "b1.mp4", "start": 2.0, "end": 4.0, "src_start": 1.5}])

    def test_spec_legado_minimo_degrada(self):
        p = montar_pacote({"segments": [[0.0, 5.0]]}, [], {})
        self.assertEqual((p["title"], p["captions"], p["broll"], p["music_file"]), ("", [], [], None))
        self.assertIn("00:00", p["segments"][0]["nome"])

    def test_roteiro_md_lista_titulo_trechos_e_checklist(self):
        p = montar_pacote({**SPEC, "hook": ["Big claim"]}, WORDS, RECIPE)
        md = roteiro_md(p, ["C009.otio", "C009.fcpxml"])
        self.assertIn("Big claim", md)
        self.assertIn("u200", md)
        self.assertIn("- [ ] C009.otio", md)
        self.assertIn("## Resultado", md)

    def test_guardas_v1(self):
        with self.assertRaisesRegex(SystemExit, "velocidade"):
            validar_v1(SPEC, {"speed": 1.12})
        with self.assertRaisesRegex(SystemExit, "preroll"):
            validar_v1({**SPEC, "preroll": {"video": "x.mp4"}}, RECIPE)
        with self.assertRaisesRegex(SystemExit, "interlúdio"):
            validar_v1({**SPEC, "interludes": [{"tipo": "stat-counter"}]}, RECIPE)

    def test_segmentos_invalidos_recusados_nomeados(self):
        for segs, padrao in (([], "sem segmentos"), ([[10.0, 5.0]], "trecho 1"),
                             ([[5.0, 5.0]], "trecho 1"), ([[0.0, 10.0], [9.0, 8.0]], "trecho 2")):
            with self.assertRaisesRegex(SystemExit, padrao):
                montar_pacote({**SPEC, "segments": segs, "broll": []}, [], RECIPE)

    def test_broll_invalido_recusado_nomeado(self):
        casos = [
            [{"file": "b.mp4", "start": 5.0, "end": 5.0}],
            [{"file": "b.mp4", "start": -1.0, "end": 2.0}],
            [{"file": "b.mp4", "start": 18.0, "end": 25.0}],
            [{"file": "b.mp4", "start": 2.0, "end": 6.0}, {"file": "b.mp4", "start": 5.0, "end": 8.0}],
            [{"file": "b.mp4", "start": -0.0, "end": 2.0, "src_start": -1.0}],
        ]
        for broll in casos:
            with self.assertRaisesRegex(SystemExit, "B-roll"):
                montar_pacote({**SPEC, "broll": broll}, [], RECIPE)

    def test_legenda_trecho_repetido_nao_colapsa(self):
        spec = {"id": "C1", "segments": [[10.0, 20.0], [10.0, 20.0]], "broll": []}
        words = W([("Again", 10.5, 11.0), ("twice.", 11.1, 11.6)])
        p = montar_pacote(spec, words, RECIPE)
        self.assertEqual([(c["t0"], c["t1"]) for c in p["captions"]],
                         [(0.5, 1.6), (10.5, 11.6)])

    def test_hook_string_vira_um_item(self):
        p = montar_pacote({**SPEC, "hook": "Big claim|second"}, [], RECIPE)
        self.assertEqual(p["hook"], ["Big claim", "second"])
        self.assertIn("- Big claim", roteiro_md(p, []))

    def test_roteiro_avisa_musica_resolvida_fora_dos_projetos(self):
        p = montar_pacote(SPEC, [], RECIPE, music_file="C:/media/bed.mp3")
        md = roteiro_md(p, [])
        self.assertIn("bed.mp3", md)
        self.assertIn("fora dos projetos", md)


class FormatosOtioTests(unittest.TestCase):
    """Round-trip contra a lib tipada: relê o arquivo gerado, nunca a estrutura manual."""

    def setUp(self):
        try:
            import opentimelineio as otio  # noqa: F401
        except ImportError:
            self.skipTest("opentimelineio não instalado (extra handoff)")
        self.pacote = montar_pacote(SPEC, WORDS, RECIPE)
        self.fonte = Path("C:/media/episódio um.mp4")
        self.broll = Path("C:/media/b1.mp4")

    def test_timeline_tipada_v1_a1_v2_e_ranges(self):
        tl = montar_timeline_otio(self.pacote, self.fonte, broll_files=[self.broll],
                                  source_duration_s=100.0, broll_durations_s=[10.0])
        tracks = {t.name: t for t in tl.tracks}
        self.assertEqual(set(tracks), {"V1", "A1", "V2"})
        v1 = [c for c in tracks["V1"] if c.name]
        self.assertEqual([c.name for c in v1], [s["nome"] for s in self.pacote["segments"]])
        self.assertEqual([round(c.source_range.start_time.to_seconds(), 3) for c in v1], [30.0, 10.0])
        self.assertEqual([round(c.source_range.duration.to_seconds(), 3) for c in v1], [10.0, 10.0])
        # available_range cobre a mídia inteira (trim manual posterior não é truncado)
        ref = v1[0].media_reference
        self.assertEqual(round(ref.available_range.duration.to_seconds(), 3), 100.0)
        # Regressão Kdenlive: target_url como caminho Windows simples, nunca URI file://
        # (o import OTIO do Kdenlive junta URI como se fosse relativa ao projeto).
        self.assertEqual(ref.target_url, "C:/media/episódio um.mp4")
        self.assertFalse(ref.target_url.startswith("file:"))
        # A1 espelha V1 (mesmos ranges)
        a1 = [c for c in tracks["A1"] if c.name]
        self.assertEqual([c.source_range.start_time.to_seconds() for c in a1],
                         [c.source_range.start_time.to_seconds() for c in v1])
        # V2 = Gap + clip + Gap cobrindo a timeline inteira (20s)
        v2 = list(tracks["V2"])
        self.assertEqual([type(c).__name__ for c in v2], ["Gap", "Clip", "Gap"])
        self.assertEqual(round(v2[1].source_range.duration.to_seconds(), 3), 2.0)
        self.assertEqual(round(tl.duration().to_seconds(), 3), 20.0)

    def test_duracao_broll_none_cai_no_fallback(self):
        tl = montar_timeline_otio(self.pacote, self.fonte, broll_files=[self.broll],
                                  source_duration_s=100.0, broll_durations_s=[None])
        v2 = next(t for t in tl.tracks if t.name == "V2")
        clip = next(c for c in v2 if c.name)
        self.assertEqual(round(clip.media_reference.available_range.duration.to_seconds(), 3), 3.5)

    def test_roundtrip_otio_e_fcpxml_pela_lib(self):
        import tempfile
        import opentimelineio as otio
        with tempfile.TemporaryDirectory() as td:
            out_otio = escrever_otio(self.pacote, self.fonte, Path(td) / "x.otio",
                                     broll_files=[self.broll], source_duration_s=100.0,
                                     broll_durations_s=[10.0])
            relido = otio.adapters.read_from_file(str(out_otio))
            clips = relido.find_clips()
            self.assertEqual(len(clips), 5)  # V1(2) + A1(2) + V2(1)
            self.assertEqual(round(relido.duration().to_seconds(), 3), 20.0)
            out_fx = escrever_fcpxml(self.pacote, self.fonte, Path(td) / "x.fcpxml",
                                     source_duration_s=100.0)
            texto = out_fx.read_text(encoding="utf-8")
            ET.fromstring(texto)
            self.assertIn("C:/media/episódio um.mp4", texto)
            self.assertNotIn("file:///", texto)
            relido_fx = otio.adapters.read_from_file(str(out_fx), adapter_name="fcpx_xml")
            self.assertEqual(round(relido_fx.duration().to_seconds(), 3), 20.0)


MOLDE_MINIMO = """<mlt LC_NUMERIC="C" version="7.43.0" title="molde" producer="main" profile="custom">
  <profile description="custom" width="1920" height="1080" progressive="1" sample_aspect_num="1" sample_aspect_den="1" display_aspect_num="16" display_aspect_den="9" frame_rate_num="30" frame_rate_den="1" colorspace="709"/>
  <producer id="producer0" in="0" out="1349">
    <property name="length">1350</property>
    <property name="eof">pause</property>
    <property name="resource">file:///C:/molde/test45.mp4</property>
    <property name="mlt_service">avformat-novalidate</property>
    <property name="seekable">1</property>
  </producer>
  <playlist id="playlist0">
    <entry producer="producer0" in="0" out="299"/>
  </playlist>
  <tractor id="main" title="molde">
    <property name="mlt_service">mix</property>
    <track producer="playlist0"/>
  </tractor>
</mlt>
"""


class KdenliveTests(unittest.TestCase):
    def setUp(self):
        self.pacote = montar_pacote(SPEC, WORDS, RECIPE)

    def _molde(self, td, texto=MOLDE_MINIMO):
        p = Path(td) / "molde.kdenlive"
        p.write_text(texto, encoding="utf-8")
        return p

    def test_molde_invalido_recusa_nomeado(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(SystemExit, "molde"):
                escrever_kdenlive(self.pacote, Path("C:/ep.mp4"), self._molde(td, "<mlt/>"),
                                  Path(td) / "legendas.srt", Path(td) / "s.kdenlive")

    def test_injeta_segmentos_e_gera_xml_parseavel(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            fonte = Path("C:/media/ep um.mp4")
            out = escrever_kdenlive(self.pacote, fonte, self._molde(td),
                                    Path(td) / "legendas.srt", Path(td) / "s.kdenlive")
            root = ET.parse(out).getroot()
            av = [p for p in root.findall("producer")
                  if any(pr.get("name") == "mlt_service" and pr.text == "avformat-novalidate"
                         for pr in p.findall("property"))]
            self.assertEqual(len(av), 2)
            playlist = next(pl for pl in root.findall("playlist") if pl.get("id") == "playlist0")
            entries = playlist.findall("entry")
            self.assertEqual([e.get("producer") for e in entries], [p.get("id") for p in av])
            self.assertEqual([(int(e.get("in")), int(e.get("out"))) for e in entries],
                             [(0, 299), (0, 299)])
            recurso = {pr.get("name"): pr.text for pr in av[0].findall("property")}
            self.assertIn("%20", recurso["resource"])


class ResolucaoVersaoTests(unittest.TestCase):
    def _pasta(self, td, versoes):
        pasta = Path(td) / "009 Teste"
        for v in versoes:
            d = pasta / "_fontes" / v
            d.mkdir(parents=True, exist_ok=True)
            (d / "clip.yaml").write_text("schema: clip/1\n", encoding="utf-8")
        return pasta

    def test_versao_unica_sem_saida_resolve(self):
        import tempfile
        from factories.edit.cli import _spec_versao_handoff
        with tempfile.TemporaryDirectory() as td:
            pasta = self._pasta(td, ["a"])
            self.assertEqual(_spec_versao_handoff(pasta, ""), pasta / "_fontes" / "a" / "clip.yaml")

    def test_versao_explicita_inexistente_recusa_nomeado(self):
        import tempfile
        from factories.edit.cli import _spec_versao_handoff
        with tempfile.TemporaryDirectory() as td:
            pasta = self._pasta(td, ["a"])
            with self.assertRaisesRegex(SystemExit, "sem spec"):
                _spec_versao_handoff(pasta, "b")

    def test_pasta_sem_spec_recusa(self):
        import tempfile
        from factories.edit.cli import _spec_versao_handoff
        with tempfile.TemporaryDirectory() as td:
            pasta = Path(td) / "009 Teste"
            pasta.mkdir()
            with self.assertRaisesRegex(SystemExit, "sem spec"):
                _spec_versao_handoff(pasta, "")


class SemLibTests(unittest.TestCase):
    """Sem o extra instalado: o erro nomeia a dependência (nunca pula — é o ambiente que este teste cobre)."""

    def test_erros_nomeados_sem_lib(self):
        import builtins
        import factories.edit.handoff_formats as hf
        real_import = builtins.__import__

        def sem_otio(name, *args, **kwargs):
            if name == "opentimelineio":
                raise ImportError("sem otio")
            return real_import(name, *args, **kwargs)

        builtins.__import__ = sem_otio
        try:
            with self.assertRaisesRegex(SystemExit, "OpenTimelineIO"):
                hf.montar_timeline_otio(montar_pacote(SPEC, WORDS, RECIPE), Path("C:/ep.mp4"))
        finally:
            builtins.__import__ = real_import


if __name__ == "__main__":
    unittest.main()
