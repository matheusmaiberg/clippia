"""G4.4: `montar_plano_broll` (agora em edit/broll_plan) com a IA injetada gera `broll.md` byte idêntico ao golden anterior à F4 (só o carimbo de hora é normalizado)."""
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import recipe as R  # noqa: E402

GOLDEN = Path(__file__).parent / "golden" / "broll_plano" / "broll.md"
FALAS = ("Canelo fought Bivol at the arena in Las Vegas and the money was huge for everybody there. "
         "Then the champion walked into the ring with the belt and the crowd went crazy before the bell. "
         "After that he trained at the gym every morning for the rematch with the old coach and his brother.").split()


class FakeC:
    name = "fake"

    def __init__(self, root: Path):
        self.root = root

    def documento(self, nome: str) -> Path:
        return self.root / "documentos" / nome


def _words():
    return [{"w": w, "s": round(i * 0.4, 2), "e": round(i * 0.4 + 0.35, 2)} for i, w in enumerate(FALAS)]


def _textos(pts):
    return {k: {"mostrar": f"cena {k + 1}", "busca": f"busca {p['palavra']}"} for k, p in enumerate(pts)}, "modelo-fixo", None


def gerar() -> str:
    from factories.edit import broll_plan as BP
    with tempfile.TemporaryDirectory() as t:
        c, md = FakeC(Path(t)), Path(t) / "broll.md"
        w = _words()
        spec = {"segments": [[0.0, w[-1]["e"]]]}
        recipe = R.load("podcasts/cheio/limpa")
        BP.montar_plano_broll(c, _textos, spec, recipe, w, md, cid="C99", mid="m001", titulo="Teste", versao="a", numero=99, indice=[])
        return re.sub(r"Gerado: \d{4}-\d\d-\d\d \d\d:\d\d", "Gerado: X", md.read_text(encoding="utf-8")).replace("\r\n", "\n")


class Golden(unittest.TestCase):
    def test_broll_md_byte_identico(self):
        self.assertEqual(gerar(), GOLDEN.read_text(encoding="utf-8").replace("\r\n", "\n"))


if __name__ == "__main__":
    unittest.main()
