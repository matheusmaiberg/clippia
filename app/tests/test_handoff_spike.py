"""Spike de handoff (docs/superpowers/plans/2026-12-18-handoff-spike-kdenlive.md):
núcleo do pacote — segmentos origem→final (cold open), legenda SRT com jitter de
borda, repasse de b-roll, degradação de spec legado e guardas da v1."""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit.handoff import montar_pacote, render_srt, roteiro_md, validar_v1  # noqa: E402
from factories.edit.handoff_formats import escrever_kdenlive, montar_fcpxml, montar_otio  # noqa: E402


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


class FormatosTests(unittest.TestCase):
    def setUp(self):
        self.pacote = montar_pacote(SPEC, WORDS, RECIPE)
        self.url = Path("C:/media/episódio um.mp4").resolve().as_uri()

    def test_otio_ordem_e_ranges_da_origem(self):
        d = montar_otio(self.pacote, self.url)
        self.assertEqual(d["OTIO_SCHEMA"], "Timeline.1")
        clips = d["tracks"]["children"][0]["children"]
        self.assertEqual([c["source_range"]["start_time"]["value"] for c in clips], [30.0, 10.0])
        self.assertEqual([c["source_range"]["duration"]["value"] for c in clips], [10.0, 10.0])
        self.assertIn("%20", clips[0]["media_reference"]["target_url"])

    def test_fcpxml_offsets_acumulados(self):
        root = ET.fromstring(montar_fcpxml(self.pacote, self.url))
        clips = root.findall(".//asset-clip")
        self.assertEqual(len(clips), 2)
        self.assertEqual([c.get("offset") for c in clips], ["0s", "300/30s"])
        self.assertEqual([c.get("duration") for c in clips], ["300/30s", "300/30s"])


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


if __name__ == "__main__":
    unittest.main()
