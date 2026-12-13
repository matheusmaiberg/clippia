"""Layout de campanha: `<tipo>/<influenciador>/<campanha>` e `campaign-init`.

Compatibilidade testada aqui: o nível antigo `campanhas/` continua resolvível no
apelido, mas não é criado. Helpers replicados de `test_core.py` (que não é editado).
"""
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.atomicio import read_json, write_json  # noqa: E402

PASTAS_PADRAO = {"bruto": "bruto", "cortes": "cortes", "transcricao": "transcricao",
                 "documentos": "documentos", "assets": "assets"}


def write_settings(root, saida, legado, aliases=None, pastas=None):
    """Escreve os 3 YAMLs em `root` para isolar `settings.SETTINGS_ROOT` num teste."""
    import yaml
    root.mkdir(parents=True, exist_ok=True)
    (root / "paths.yaml").write_text(yaml.safe_dump({
        "schema": "clippia/paths/1",
        "roots": {"saida": Path(saida).as_posix(), "legado": Path(legado).as_posix()},
        "pastas": dict(PASTAS_PADRAO if pastas is None else pastas),
        "interno": ".clippia",
        "internas": {"runs": "runs", "avaliacao": "avaliacao", "cameras": "cameras",
                     "identidade": "identidade", "cache": "cache"},
    }), encoding="utf-8")
    (root / "naming.yaml").write_text(yaml.safe_dump({
        "schema": "clippia/naming/1",
        "fontes": {"download": "raw.mp4", "exportado": "edited.mp4"},
        "clipes": {"prefixo": "C", "metadados": "_fontes", "assets": "assets", "manifesto": "_manifest"},
        "documentos": {"regras": "REGRAS.md", "fontes": "fontes.yaml"},
    }), encoding="utf-8")
    (root / "campaigns.yaml").write_text(yaml.safe_dump({
        "schema": "clippia/campaigns/1",
        "aliases": aliases or {},
    }), encoding="utf-8")


@contextmanager
def settings_root(pasta):
    """Troca SETTINGS_ROOT e recarrega; restaura SEMPRE no finally."""
    from core import settings
    antigo = settings.SETTINGS_ROOT
    settings.SETTINGS_ROOT = Path(pasta)
    settings.reload()
    try:
        yield
    finally:
        settings.SETTINGS_ROOT = antigo
        settings.reload()


class LayoutResolve(unittest.TestCase):
    """(a) `<tipo>/<influenciador>/<campanha>` resolvido com e sem `campanhas/`."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.saida, self.legado = root / "Cortes", root / "content"
        write_settings(
            root / "settings", self.saida, self.legado,
            aliases={
                "nova": "podcast/show/campanha",              # layout novo
                "antiga-no-apelido": "podcast/show/campanhas/campanha",  # apelido com nível antigo
                "legado": "podcast/velho/campanhas/ep",       # campanha física no layout antigo
            },
        )
        self.nova = self.saida / "podcast/show/campanha"
        self.antiga = self.legado / "podcast/velho/campanhas/ep"
        (self.nova / "bruto").mkdir(parents=True)
        (self.antiga / "bruto").mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_resolve_layout_novo_por_apelido_e_caminho(self):
        from core.paths import Campaign
        with settings_root(Path(self._tmp.name) / "settings"):
            self.assertEqual(Campaign.find("nova").root, self.nova)
            self.assertEqual(Campaign.find("podcast/show/campanha").root, self.nova)

    def test_apelido_ou_caminho_com_campanhas_resolve_layout_novo(self):
        from core.paths import Campaign
        with settings_root(Path(self._tmp.name) / "settings"):
            # compatibilidade: o nível antigo no apelido/YAML aponta para a pasta nova
            self.assertEqual(Campaign.find("antiga-no-apelido").root, self.nova)
            self.assertEqual(Campaign.find("podcast/show/campanhas/campanha").root, self.nova)

    def test_campanha_fisica_no_layout_antigo_continua_achada(self):
        from core.paths import Campaign
        with settings_root(Path(self._tmp.name) / "settings"):
            self.assertEqual(Campaign.find("legado").root, self.antiga)
            self.assertEqual(Campaign.find("ep").root, self.antiga)

    def test_influenciador_ignora_nivel_campanhas(self):
        from core.paths import Campaign
        with settings_root(Path(self._tmp.name) / "settings"):
            self.assertEqual(Campaign.find("nova").influenciador, "show")
            self.assertEqual(Campaign.find("legado").influenciador, "velho")


class InitCampanha(unittest.TestCase):
    """(b) e (c): o que `campaign-init` cria e o que nunca sobrescreve."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.saida, self.legado = root / "Cortes", root / "content"
        self.cfg = root / "settings"
        write_settings(self.cfg, self.saida, self.legado, aliases={"nova": "podcast/show/campanha"})

    def tearDown(self):
        self._tmp.cleanup()

    def _init(self, campanha):
        from types import SimpleNamespace
        from factories.campaign.cli import cmd_init_campaign
        return cmd_init_campaign(SimpleNamespace(campaign=campanha))

    def test_assets_entra_mesmo_sem_a_chave_no_yaml(self):
        pastas = {k: v for k, v in PASTAS_PADRAO.items() if k != "assets"}
        write_settings(self.cfg, self.saida, self.legado, aliases={"nova": "podcast/show/campanha"},
                       pastas=pastas)
        with settings_root(self.cfg):
            self._init("nova")
        base = self.saida / "podcast/show/campanha"
        for nome in (*pastas.values(), "assets", "identidade", ".clippia"):
            self.assertTrue((base / nome).is_dir(), f"faltou {nome}/")
        self.assertTrue((base / ".clippia/campanha.json").is_file())

    def test_campanha_existente_sem_assets_recebe_pastas_faltantes(self):
        base = self.saida / "podcast/show/campanha"
        (base / "bruto").mkdir(parents=True)          # campanha já existe, incompleta
        with settings_root(self.cfg):
            r = self._init("nova")
        for nome in ("cortes", "transcricao", "documentos", "assets", "identidade"):
            self.assertTrue((base / nome).is_dir(), f"faltou {nome}/")
        self.assertIn(str(base / "bruto"), r["existentes"])

    def test_nao_sobrescreve_campanha_json_existente(self):
        base = self.saida / "podcast/show/campanha"
        cfg = base / ".clippia/campanha.json"
        original = {"nome": "apelido-da-marca", "marca": "marca-x", "custom": 1}
        write_json(cfg, original, indent=2)
        with settings_root(self.cfg):
            r = self._init("nova")
            r2 = self._init("nova")                    # idempotente
        self.assertEqual(read_json(cfg), original)
        self.assertIn(str(cfg), r["existentes"])
        self.assertNotIn(str(cfg), r["criadas"])
        self.assertEqual(r2["criadas"], [])

    def test_apelido_com_campanhas_cria_layout_novo(self):
        with settings_root(self.cfg):
            self._init("podcast/show/campanhas/outra")
        self.assertTrue((self.saida / "podcast/show/outra").is_dir())
        self.assertFalse((self.saida / "podcast/show/campanhas/outra").exists())

    def test_rejeita_caminho_absoluto_vazio_e_traversal(self):
        with settings_root(self.cfg):
            for ruim in (str(self.saida / "podcast/show/campanha"), "", "../fora",
                         "podcast/../show/campanha"):
                with self.assertRaises(SystemExit):
                    self._init(ruim)


if __name__ == "__main__":
    unittest.main()
