"""post.json (PRD docs/prds/post-json): F0 rede de proteção e F1 contrato puro."""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.cliplayout import artifact, clip_dir, layout_of  # noqa: E402
from core.paths import Campaign  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "post"


class Baseline(unittest.TestCase):
    """F0: registra o ANTES. Na F2 estes valores mudam de propósito (G-SEMREDUNDANTE)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.c = Campaign(self.tmp)
        self.c.cortes.mkdir(parents=True, exist_ok=True)
        self.folder = clip_dir(self.c, "8 Clipe-008")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _onde(self, nome: str, versao: str = "e") -> str:
        p = artifact(self.folder, "C08", versao, nome)
        return "raiz" if p.parent == self.folder else p.relative_to(self.folder).parent.as_posix()

    def test_layout_novo(self):
        self.assertEqual(layout_of(self.folder), "novo")

    def test_nomes_que_hoje_vao_para_a_raiz(self):
        """Hoje TODO .md com versão e o post.md vão para a raiz (P2 do PRD); post.json ainda não existe como nome fixo."""
        antes = {n: self._onde(n) for n in ("simple-plus-e.mp4", "simple-plus-e.md", "post.md", "simple.md", "interlude.md", "split.md")}
        self.assertEqual(antes, {n: "raiz" for n in antes})

    def test_nomes_que_hoje_ficam_em_fontes(self):
        for n in ("clip.json", "saida.json", "preflight.md", "review.json"):
            self.assertEqual(self._onde(n), "_fontes/e", n)

    def test_post_json_hoje_cai_na_pasta_da_versao(self):
        """Caracterização do defeito: sem nome fixo, post.json iria para _fontes/<v>/ (F2 muda para _fontes/)."""
        self.assertEqual(self._onde("post.json"), "_fontes/e")


class Fixture(unittest.TestCase):
    def test_clip_c08_sem_caminho_do_usuario(self):
        txt = (FIXTURES / "clip_c08.json").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"[A-Za-z]:[\/]", txt.replace("https://", "").replace("http://", "")))
        spec = json.loads(txt)
        self.assertEqual(spec["schema"], "clip/1")
        self.assertEqual(spec["id"], "C08")


if __name__ == "__main__":
    unittest.main()
