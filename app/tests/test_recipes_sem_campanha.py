"""G0.6 — receita genérica não carrega dado de campanha (apelido, hashtag conhecida ou marca bloqueada).
Receita que É de uma campanha declara `campanha` e o apelido precisa existir em settings/campaigns.yaml."""
import json
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import settings  # noqa: E402
from factories.edit import recipe as R  # noqa: E402

REPO = APP.parent
BRANDS = REPO / "docs" / "planejamento" / "03_estilo" / "marcas_bloqueadas.json"
HASHTAGS = {"fortnitecreative", "uefn"}          # hashtags de campanha conhecidas


def _norm(s: str) -> str:
    return s.strip().lstrip("#").strip().casefold()


def _strings(x, path: str = ""):
    if isinstance(x, str):
        yield path, x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from _strings(v, f"{path}.{k}" if path else k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _strings(v, f"{path}[{i}]")


def _vocab() -> set[str]:
    aliases = {_norm(a) for a in settings.load().campaigns.aliases}
    brands = {_norm(m) for m in json.loads(BRANDS.read_text(encoding="utf-8"))["marcas"]}
    return aliases | brands | HASHTAGS


def _names() -> list[str]:
    return sorted(p.parent.relative_to(R.RECIPES_ROOT).as_posix() for p in R.RECIPES_ROOT.rglob("recipe.json"))


class ReceitaSemCampanha(unittest.TestCase):
    def test_receita_com_campanha_declara_apelido_existente(self):
        aliases = settings.load().campaigns.aliases
        for name in _names():
            raw = R._read(name)
            if "campanha" not in raw:
                continue
            with self.subTest(receita=name):
                self.assertIsInstance(raw["campanha"], str)
                self.assertIn(raw["campanha"], aliases)

    def test_receita_generica_nao_carrega_dado_de_campanha(self):
        vocab = _vocab()
        falhas: list[str] = []
        for name in _names():
            if "campanha" in R._read(name):
                continue                      # receita de campanha: pode nomear a campanha
            resolved = R.load(name)
            for campo, valor in _strings(resolved):
                if _norm(valor) in vocab:
                    falhas.append(f"{name}: {campo} = {valor!r}")
            if resolved.get("post", {}).get("base_tags"):
                falhas.append(f"{name}: post.base_tags = {resolved['post']['base_tags']!r}")
        self.assertEqual(falhas, [], "dado de campanha em receita genérica:\n" + "\n".join(falhas))


if __name__ == "__main__":
    unittest.main()
