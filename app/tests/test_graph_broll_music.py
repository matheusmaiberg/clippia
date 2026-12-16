import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import graph, recipe as R  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402


def _build(**kw):
    r = R.load("podcasts/cheio/limpa")
    tl = Timeline([(0.0, 10.0)], r["speed"])
    return r, graph.build(r, {}, tl, Path("src.mp4"), "x.ass", None, [], [], [], src_w=1920, src_h=1080, **kw)


class BrollMusic(unittest.TestCase):
    def test_sem_extras_nao_ha_broll_nem_musica(self):
        _, p = _build()
        self.assertNotIn("br0", p.filter)
        self.assertNotIn("sidechaincompress", p.filter)

    def test_broll_entra_deslizando_e_vem_antes_da_legenda(self):
        r, p = _build(broll=[{"file": "C:/b.mp4", "src_start": 20.0, "start": 4.4, "end": 6.4}])
        self.assertIn("overlay=x='W*pow(1-clip((t-4.4000)/0.1200,0,1),3)'", p.filter)
        self.assertIn("gblur=sigma=28:sigmaV=0", p.filter)           # rastro só no deslize
        self.assertIn("fade=t=in:st=4.4000:d=0.0600:alpha=1", p.filter)
        self.assertIn("pow(1-clip((t-4.4000)/0.4000,0,1),3)", p.filter)  # assentamento de escala
        self.assertLess(p.filter.index("[bo0]"), p.filter.index("ass=x.ass"))
        self.assertIn(["-ss", "20.000", "-t", "2.300", "-i", "C:/b.mp4"], p.inputs)

    def test_broll_corte_seco_sem_in_s(self):
        r = R.load("podcasts/cheio/limpa")
        r["broll"]["in_s"] = 0
        tl = Timeline([(0.0, 10.0)], r["speed"])
        p = graph.build(r, {}, tl, Path("s.mp4"), "x.ass", None, [], [], [], src_w=1920, src_h=1080,
                        broll=[{"file": "C:/b.mp4", "src_start": 0.0, "start": 1.0, "end": 2.0}])
        self.assertIn("overlay=x='0':y=0", p.filter)

    def test_musica_com_ducking_antes_do_loudnorm(self):
        _, p = _build(music={"file": "m.mp3", "start_s": 5.0, "volume": 0.18, "fade_s": 1.5})
        self.assertIn("sidechaincompress", p.filter)
        self.assertLess(p.filter.index("sidechaincompress"), p.filter.index("loudnorm"))
        self.assertIn(["-ss", "5.000", "-i", "m.mp3"], p.inputs)


if __name__ == "__main__":
    unittest.main()
