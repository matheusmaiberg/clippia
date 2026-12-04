import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import graph, recipe as R  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402


class SplitTopCropFirst(unittest.TestCase):
    """Sem zoom, o topo do split recorta na fonte e escala só a janela (antes: upscale 4x do frame inteiro)."""

    def test_no_zoom_crops_source_then_scales_window(self):
        r = R.load("gaming/split-uefn")
        self.assertEqual(r["zoom"]["amount"], 0)
        tl = Timeline([(0.0, 2.0)], r["speed"])
        f = graph._split_top(r, tl, "1155", "320")[0]
        self.assertIn("crop=270:214:x='clip((1155)-135,0,1010)'", f)
        self.assertIn("y='clip((320)-107,0,506)'", f)
        self.assertIn("scale=1080:858,setsar=1[vtop]", f)
        self.assertNotIn("eval=frame", f)
        self.assertNotIn("scale=w='trunc(", f)

    def test_no_zoom_keeps_camera_windows_in_crop_expression(self):
        r = R.load("gaming/split-uefn-emiru")
        tl = Timeline([(0.0, 2.0)], r["speed"])
        cx, cy = graph.camera_exprs(280, 474, [[0.0, 2.0, 281, 475]], tl)
        f = graph._split_top(r, tl, cx, cy)[0]
        self.assertIn("crop=270:214:", f)
        self.assertIn("if(between(t,0.000,2.000),281,280)", f)
        self.assertIn("if(between(t,0.000,2.000),475,474)", f)

    def test_with_zoom_keeps_legacy_scale_first_filter(self):
        r = R.load("podcasts/split")
        self.assertGreater(r["zoom"]["amount"], 0)
        tl = Timeline([(0.0, 2.0)], r["speed"])
        f = graph._split_top(r, tl, "960", "400")[0]
        self.assertIn("scale=w='trunc(1920*1.2*", f)
        self.assertIn("eval=frame", f)
        self.assertIn("crop=1080:960:x='clip((960)*iw/1920-540,0,iw-1080)'", f)


if __name__ == "__main__":
    unittest.main()
