"""F3 do PRD receitas-yaml-camadas: presets por família visual com alias dos nomes antigos (gate G3)."""
import sys
import unittest
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import naming  # noqa: E402
from factories.edit import recipe as R  # noqa: E402

# nome antigo -> nome novo (Apêndice A do plano)
MAPA = {
    "podcasts/simple": "podcasts/cheio",
    "podcasts/simple/title": "podcasts/cheio/titulo",
    "podcasts/simple/plus": "podcasts/cheio/limpa",
    "podcasts/simple/plus-hasta": "podcasts/cheio/limpa-hasta",
    "podcasts/simple/plus-hook-first": "podcasts/cheio/gancho",
    "podcasts/interlude": "podcasts/interludio",
    "podcasts/interlude/cards": "podcasts/interludio/cartoes",
    "podcasts/interlude/plain": "podcasts/interludio/simples",
    "podcasts/split": "podcasts/dividido",
    "podcasts/split/cards": "podcasts/dividido/cartoes",
    "podcasts/split/papel": "podcasts/dividido/papel",
    "podcasts/split/video": "podcasts/dividido/video",
    "podcasts/dark-motivation": "podcasts/janela-escura",
    "podcasts/elegant": "podcasts/janela-elegante",
    "gaming/split-uefn": "gaming/gameplay",
    "gaming/split-uefn-emiru": "gaming/gameplay/emiru",
}


class PresetsRenomeados(unittest.TestCase):
    def test_nomes_novos_existem_e_carregam(self):
        for novo in MAPA.values():
            with self.subTest(novo=novo):
                self.assertTrue(R.recipe_file(novo).is_file(), novo)
                self.assertEqual(R.load(novo)["name"], novo)

    def test_nomes_antigos_resolvem_com_aviso(self):
        for antigo, novo in MAPA.items():
            with self.subTest(antigo=antigo):
                naming._avisados.discard(antigo)  # aviso é 1x/processo: outro teste pode ter consumido
                with warnings.catch_warnings(record=True) as w:
                    warnings.simplefilter("always")
                    self.assertEqual(naming.canonical(antigo), novo)
                self.assertTrue(any("depreca" in str(x.message).lower() for x in w), [str(x.message) for x in w])
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    self.assertEqual(R.load(antigo)["name"], novo)

    def test_sem_categoria_resolve(self):
        casos = {"simple-plus": "podcasts/cheio/limpa", "dark-motivation": "podcasts/janela-escura",
                 "split-uefn-emiru": "gaming/gameplay/emiru", "cheio-limpa": "podcasts/cheio/limpa",
                 "dividido-papel": "podcasts/dividido/papel", "janela-elegante": "podcasts/janela-elegante"}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for antigo, novo in casos.items():
                with self.subTest(antigo=antigo):
                    self.assertEqual(naming.canonical(antigo), novo)

    def test_alias_antigos_legados_apontam_para_os_novos(self):
        legados = {"podcasts/simple-title": "podcasts/cheio/titulo", "podcasts/standard": "podcasts/interludio/simples",
                   "podcasts/advanced-papel": "podcasts/dividido/papel", "podcasts/split-video": "podcasts/dividido/video"}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for antigo, novo in legados.items():
                self.assertEqual(naming.canonical(antigo), novo)

    def test_spec_congelado_legado_resolve_pelo_nome_antigo(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            rec = R.load("podcasts/simple/plus")     # como um spec antigo em clip.json
        self.assertEqual(rec["name"], "podcasts/cheio/limpa")
        self.assertTrue((rec.get("broll") or {}).get("enabled"))


if __name__ == "__main__":
    unittest.main()
