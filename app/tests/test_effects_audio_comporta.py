"""G-COMPORTA do áudio: ffmpeg real em sinal sintético (lavfi) pelo caminho `graph.audio_plan`
(a mesma cadeia do render). Mede com Goertzel sobre o PCM de saída: som no instante certo,
ganho certo, voz intacta. Validar só a sintaxe do grafo não conta."""
import array
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import graph
from factories.edit.timeline import Timeline
from factories.effects.core.contract import AssetView, Fmt

SR = 48000
F_VOZ, F_CUE, F_BED = 440, 1000, 660
DUR = 6.0


# `sine` do lavfi tem amplitude 0.125: `volume=amp*8` entrega a amplitude `amp` pedida.
def _tone(path: Path, freq: int, dur: float, amp: float = 0.5) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate={SR}:duration={dur}",
                    "-af", f"volume={amp * 8}", "-ac", "1", str(path)], check=True)


def _pcm(path: Path) -> list[float]:
    with wave.open(str(path)) as w:
        raw = w.readframes(w.getnframes())
        ch = w.getnchannels()
    a = array.array("h", raw)
    return [a[i] / 32768.0 for i in range(0, len(a), ch)]


def _amp(x: list[float], f: int, t0: float, t1: float) -> float:
    """Amplitude do tom `f` em [t0,t1) (Goertzel); seno de amplitude A devolve ~A."""
    seg = x[int(t0 * SR):int(t1 * SR)]
    n = len(seg)
    k = 2 * math.cos(2 * math.pi * f / SR)
    s1 = s2 = 0.0
    for v in seg:
        s1, s2 = v + k * s1 - s2, s1
    p = s1 * s1 + s2 * s2 - k * s1 * s2
    return 2 * math.sqrt(max(p, 0.0)) / n


def _db(a: float) -> float:
    return 20 * math.log10(max(a, 1e-9))


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
class TestAudioComporta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        cls.voz, cls.cue, cls.bed = d / "voz.wav", d / "cue.wav", d / "bed.wav"
        _tone(cls.voz, F_VOZ, DUR)
        _tone(cls.cue, F_CUE, 0.5)
        _tone(cls.bed, F_BED, 8.0)
        cls.tl = Timeline(segments=[(0.0, DUR)], speed=1.0)
        cls.assets = AssetView(paths={"synth:thud": cls.cue, "bed.wav": cls.bed})
        cls.base = cls._render({})
        cls.mix = cls._render({"sfx_cues": [{"sound": "synth:thud", "at": 2.0, "gain_db": -6}],
                                    "music_bed": {"file": "bed.wav", "start_s": 0.0, "gain_db": -12, "duck_db": -9}})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def _render(cls, extra: dict) -> list[float]:
        r = {"canvas": {"w": 1080, "h": 1920, "fps": 30, "source_w": 1920}, "audio": {"edge_fade_s": 0.015}, **extra}
        ap = graph.audio_plan(r, cls.tl, cls.voz, [], None, assets=cls.assets)
        out = Path(cls.tmp.name) / f"out{abs(hash(repr(extra)))}.wav"
        cmd = ["ffmpeg", "-v", "error", "-y"]
        for a in ap.inputs:
            cmd += a
        cmd += ["-filter_complex", ap.filter, "-map", ap.audio_label, "-ac", "1", "-ar", str(SR), str(out)]
        p = subprocess.run(cmd, capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
        return _pcm(out)

    def test_cue_toca_no_instante_certo(self):
        antes = _amp(self.mix, F_CUE, 1.0, 1.9)
        durante = _amp(self.mix, F_CUE, 2.05, 2.45)
        depois = _amp(self.mix, F_CUE, 3.0, 4.0)
        self.assertLess(antes, 0.01)
        self.assertLess(depois, 0.01)
        self.assertGreater(durante, 0.15)

    def test_cue_tem_o_ganho_pedido(self):
        # fonte 0.5 de amplitude, -6 dB => ~0.25 (tolerância 1 dB)
        self.assertAlmostEqual(_db(_amp(self.mix, F_CUE, 2.05, 2.45)), _db(0.5) - 6, delta=1.0)

    def test_voz_intacta_fora_do_cue(self):
        for t0, t1 in ((0.5, 1.5), (3.0, 5.0)):
            self.assertAlmostEqual(_db(_amp(self.mix, F_VOZ, t0, t1)), _db(_amp(self.base, F_VOZ, t0, t1)), delta=0.5)
        # durante o cue a voz também não muda (amix sem normalizar)
        self.assertAlmostEqual(_db(_amp(self.mix, F_VOZ, 2.05, 2.45)), _db(_amp(self.base, F_VOZ, 2.05, 2.45)), delta=0.5)
        self.assertLess(_amp(self.base, F_CUE, 0.0, DUR), 0.01)

    def test_bed_presente_e_abaixo_da_voz_com_ducking(self):
        bed = _amp(self.mix, F_BED, 3.0, 5.0)
        voz = _amp(self.mix, F_VOZ, 3.0, 5.0)
        self.assertGreater(bed, 0.005)
        self.assertLess(bed, 0.5 * 10 ** (-12 / 20) + 0.01)   # nunca acima do ganho pedido (-12 dB de 0.5)
        self.assertLess(bed, voz)
        self.assertLess(_amp(self.base, F_BED, 3.0, 5.0), 0.005)

    def test_ducking_mede_reducao_real_do_bed(self):
        # Achado: duck_db vira o THRESHOLD do sidechaincompress (ratio 10), não "X dB de redução":
        # quanto mais negativo, MAIS a voz comprime a trilha. Medimos contra o ganho sem compressão.
        def bed(duck):
            x = self._render({"music_bed": {"file": "bed.wav", "start_s": 0.0, "gain_db": -12, "duck_db": duck}})
            return _db(_amp(x, F_BED, 3.0, 5.0))
        livre = _db(0.5) - 12                      # trilha sem ducking
        leve, forte = bed(-12), bed(-18)
        self.assertLess(leve, livre - 1.0)         # voz tocando reduz a trilha de fato
        self.assertLess(forte, leve - 3.0)         # e duck_db mais negativo reduz mais


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
class TestDuckWindowComporta(unittest.TestCase):
    """macro.interlude.ducked -> audio.music.duck-window@1: voz tocando + trilha; mede a trilha caindo na janela e voltando."""

    def test_trilha_cai_na_janela_e_volta(self):
        from factories.effects.core import compose
        from factories.effects.core.contract import EffectContext
        from factories.effects.core.registry import get_registry
        reg = get_registry()
        atomicos, fs = compose.expand_effect(reg.get("macro.interlude.ducked@1"),
                                             {"type": "stat-counter", "type_params": {}, "duck_db": -12}, registry=reg)
        self.assertEqual([f for f in fs if f["nivel"] == "ERRO"], [])
        duck = next(a for a in atomicos if a.use == "audio.music.duck-window@1")
        self.assertEqual(duck.params["gain_db"], -12)
        params = {**duck.params, "at": 2.0}
        eff = reg.get("audio.music.duck-window@1")
        ctx = EffectContext(canvas={"w": 1080, "h": 1920, "fps": 30, "source_w": 1920}, tl=Timeline(segments=[(0.0, DUR)], speed=1.0),
                            domain="final", label="A30", inputs={}, upstream={}, host_exprs={}, fmt=Fmt(fmt_map={}), assets=AssetView())
        params.setdefault("dur", 2.0)
        out = eff.build(params, ctx)
        self.assertEqual([f for f in out.findings if f["nivel"] == "ERRO"], [], out.findings)
        dur = params.setdefault("dur", 2.0)
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            voz, bed, wav = d / "voz.wav", d / "bed.wav", d / "out.wav"
            _tone(voz, F_VOZ, DUR)
            _tone(bed, F_BED, DUR)
            fc = f"[1:a]{out.filters[0]}[b];[0:a][b]amix=inputs=2:normalize=0[o]"
            p = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(voz), "-i", str(bed), "-filter_complex", fc,
                                "-map", "[o]", "-ac", "1", "-ar", str(SR), str(wav)], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            x = _pcm(wav)
        antes = _amp(x, F_BED, 0.5, 1.8)
        dentro = _amp(x, F_BED, 2.0 + 0.5, 2.0 + dur - 0.5)
        depois = _amp(x, F_BED, 2.0 + dur + 0.5, DUR - 0.2)
        self.assertAlmostEqual(_db(dentro) - _db(antes), -12, delta=1.0)     # cai o ganho pedido
        self.assertAlmostEqual(_db(depois) - _db(antes), 0, delta=0.5)       # e volta
        # voz intacta o tempo todo
        for t0, t1 in ((0.5, 1.8), (2.5, 3.5), (4.5, 5.5)):
            self.assertAlmostEqual(_db(_amp(x, F_VOZ, t0, t1)), _db(0.5), delta=0.5)


if __name__ == "__main__":
    unittest.main()
