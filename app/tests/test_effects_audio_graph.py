"""Pós-revisão #1 — cadeia de áudio (sfx.cue, music.bed-ducked) no graph.py."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import graph
from factories.edit.timeline import Timeline
from factories.effects.core.contract import AssetView


def _recipe(**extra):
    r = {
        "canvas": {"w": 1080, "h": 1920, "fps": 30, "source_w": 1920},
        "audio": {"edge_fade_s": 0.015},
    }
    r.update(extra)
    return r


def _parse(line: str):
    """(rótulos de entrada, rótulos de saída) de uma linha de filter_complex."""
    ins = re.match(r"^((?:\[[^\]]+\])*)", line).group(1)
    outs = re.search(r"((?:\[[^\]]+\])*)$", line).group(1)
    return re.findall(r"\[([^\]]+)\]", ins), re.findall(r"\[([^\]]+)\]", outs)


def _check_labels(test, fg: list[str], externos: set[str]):
    """Todo rótulo produzido é consumido no máximo uma vez; todo consumido existe."""
    produzidos, consumidos = set(externos), []
    for line in fg:
        ins, outs = _parse(line)
        consumidos += [i for i in ins if not re.match(r"^\d+:", i)]
        produzidos.update(outs)
    for c in consumidos:
        test.assertIn(c, produzidos, f"rótulo consumido sem produtor: {c}")
        test.assertEqual(consumidos.count(c), 1, f"rótulo consumido {consumidos.count(c)}x: {c}")


class TestAudioTailSfxMusic(unittest.TestCase):
    def setUp(self):
        graph.reset_registry() if hasattr(graph, "reset_registry") else None
        self.tl = Timeline(segments=[(0.0, 6.0)], speed=1.0)
        self.assets = AssetView(paths={
            "synth:thud": Path("thud.wav"),
            "asset:aaaaaaaaaaaa": Path("trilha.wav"),
        })

    def test_sfx_cue_filtra_o_som_e_mistura_na_voz(self):
        r = _recipe(sfx_cues=[{"sound": "synth:thud", "at": 2.0, "gain_db": -3}])
        fg, inputs, audio, idx, _ = graph._audio_tail(r, self.tl, "[ca]", 1, [], None, assets=self.assets)
        self.assertEqual(inputs, [["-i", "thud.wav"]])
        self.assertEqual(idx, 2)
        som = [l for l in fg if l.startswith("[1:a]")]
        self.assertEqual(len(som), 1, fg)
        self.assertIn("adelay=2000|2000|2000", som[0])
        mix = [l for l in fg if "amix" in l]
        self.assertEqual(len(mix), 1)
        self.assertTrue(mix[0].startswith("[ca]"), mix)
        self.assertEqual(audio, "[" + _parse(fg[-1])[1][-1] + "]")
        # a voz não é filtrada com a cadeia do som
        self.assertFalse(any(l.startswith("[ca]atrim") for l in fg))
        _check_labels(self, fg, {"ca"})

    def test_music_bed_voz_comprime_a_trilha_e_rotulo_unico(self):
        r = _recipe(music_bed={"file": "asset:aaaaaaaaaaaa", "start_s": 1.0})
        fg, inputs, audio, idx, _ = graph._audio_tail(r, self.tl, "[ca]", 1, [], None, assets=self.assets)
        self.assertEqual(inputs, [["-i", "trilha.wav"]])
        self.assertEqual(idx, 2)
        self.assertTrue(any(l.startswith("[1:a]") and "atrim=start=1" in l for l in fg), fg)
        sc = [l for l in fg if "sidechaincompress" in l]
        self.assertEqual(len(sc), 1)
        ins, _ = _parse(sc[0])
        # entrada principal = trilha; sidechain (2a entrada) = cópia da voz
        self.assertTrue(ins[0].startswith("abed"), ins)
        self.assertTrue(ins[1].startswith("bk"), ins)
        self.assertTrue(any("asplit=2" in l and l.startswith("[ca]") for l in fg))
        self.assertTrue(any("amix" in l for l in fg))
        _check_labels(self, fg, {"ca"})

    def test_cue_e_bed_juntos_encadeiam_indices(self):
        r = _recipe(sfx_cues=[{"sound": "synth:thud", "at": 1.0}],
                    music_bed={"file": "asset:aaaaaaaaaaaa", "start_s": 0.0})
        fg, inputs, audio, idx, _ = graph._audio_tail(r, self.tl, "[ca]", 3, [], None, assets=self.assets)
        self.assertEqual(len(inputs), 2)
        self.assertEqual(idx, 5)
        self.assertTrue(any(l.startswith("[3:a]") for l in fg))
        self.assertTrue(any(l.startswith("[4:a]") for l in fg))
        _check_labels(self, fg, {"ca"})

    def test_som_desconhecido_nao_avanca_indice(self):
        """Som desconhecido -> finding AVISO em findings_out, grafo segue sem o som."""
        r = _recipe(sfx_cues=[{"sound": "synth:naoexiste", "at": 1.0}])
        findings_out = []
        fg, inputs, audio, idx, _ = graph._audio_tail(r, self.tl, "[ca]", 1, [], None, assets=self.assets, findings_out=findings_out)
        # Finding deve estar em findings_out
        self.assertEqual(len(findings_out), 1)
        self.assertEqual(findings_out[0]["codigo"], "fx_som_desconhecido")
        self.assertEqual(findings_out[0]["nivel"], "AVISO")
        # Grafo não deve ter entrada para o som inexistente
        self.assertEqual(len(inputs), 0)
        # Índice não avança quando o efeito não adiciona entrada
        self.assertEqual(idx, 1)

    def test_plan_carrega_findings(self):
        """Plan.findings traz o achado; filtro e entradas ficam inalterados (sem som, grafo igual)."""
        from factories.edit import recipe as R

        r = R.load("podcasts/simple")
        tl = Timeline([(10.0, 14.0), (20.0, 26.0)], r["speed"])
        sw = int(r["canvas"].get("source_w") or 1920)
        kw = {"src_w": sw, "src_h": round(sw * 9 / 16)}
        wm = Path("wm.png") if r["watermark"].get("file") else None
        base = graph.build(r, {}, tl, Path("src.mp4"), "x.ass", wm, [], [], [], **kw)
        com_cue = graph.build({**r, "sfx_cues": [{"sound": "synth:naoexiste", "at": 1.0}]},
                              {}, tl, Path("src.mp4"), "x.ass", wm, [], [], [], **kw)

        self.assertTrue(any(f.get("codigo") == "fx_som_desconhecido" for f in com_cue.findings), com_cue.findings)
        self.assertEqual(com_cue.filter, base.filter)
        self.assertEqual(com_cue.inputs, base.inputs)
        self.assertEqual(base.findings, [])

    def test_music_bed_caminho_simples_gera_bed(self):
        """`music_bed` com caminho simples usa assets.paths (sem resolver no manifesto) e monta o bed."""
        r = _recipe(music_bed={"file": "trilha.wav", "start_s": 0.0})
        assets = AssetView(paths={"trilha.wav": Path("trilha.wav")})
        fg, inputs, audio, idx, _ = graph._audio_tail(r, self.tl, "[ca]", 1, [], None, assets=assets)
        self.assertEqual(inputs, [["-i", "trilha.wav"]])
        self.assertTrue(any("bdk" in l for l in fg), fg)
        self.assertTrue(any("amx" in l for l in fg), fg)
        _check_labels(self, fg, {"ca"})

    def test_music_bed_caminho_ausente_gera_finding(self):
        """Caminho simples fora de assets.paths -> fx_asset_ausente, sem entrada e sem bed."""
        r = _recipe(music_bed={"file": "trilha.wav", "start_s": 0.0})
        findings_out = []
        fg, inputs, audio, idx, _ = graph._audio_tail(r, self.tl, "[ca]", 1, [], None,
                                                      assets=AssetView(), findings_out=findings_out)
        self.assertEqual(inputs, [])
        self.assertFalse(any("bdk" in l for l in fg), fg)
        self.assertEqual([f["codigo"] for f in findings_out], ["fx_asset_ausente"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
    def test_ffmpeg_aceita_o_grafo(self):
        r = _recipe(sfx_cues=[{"sound": "synth:thud", "at": 1.0, "gain_db": -3}],
                    music_bed={"file": "asset:aaaaaaaaaaaa", "start_s": 0.0})
        fg, inputs, audio, idx, _ = graph._audio_tail(r, self.tl, "[ca]", 1, [], None, assets=self.assets)
        cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-t", "4", "-i", "sine=frequency=220"]
        for _ in inputs:
            cmd += ["-f", "lavfi", "-t", "4", "-i", "sine=frequency=880"]
        fc = ";".join(["[0:a]anull[ca]"] + fg)
        cmd += ["-filter_complex", fc, "-map", audio, "-f", "null", "-"]
        p = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main()
