"""Atomicio write_bytes + vault alias + core.ids (fatoração mecânica)."""
import re
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.atomicio import write_bytes  # noqa: E402
from core.ids import UUID_RE, external_id_from_url, extract_uuid, new_run_id  # noqa: E402

UUID = "0c325871-d6b5-48e5-a19b-1f8f75a4839c"


class WriteBytesTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_replace_padrao_e_sem_residuo(self):
        p = self.dir / "a.bin"
        write_bytes(p, b"um")
        write_bytes(p, b"dois!")
        self.assertEqual(p.read_bytes(), b"dois!")
        self.assertEqual(list(self.dir.glob("*.tmp")), [])

    def test_nao_sobrescrevente_preserva_e_limpa_tmp(self):
        p = self.dir / "a.bin"
        write_bytes(p, b"original", replace=False)
        with self.assertRaises(FileExistsError):
            write_bytes(p, b"novo", replace=False, unique=True, fsync=True)
        self.assertEqual(p.read_bytes(), b"original")
        self.assertEqual(list(self.dir.glob("*.tmp")), [])

    def test_unique_e_fsync(self):
        p = self.dir / "sub" / "a.bin"
        write_bytes(p, b"x", unique=True, fsync=True)
        self.assertEqual(p.read_bytes(), b"x")
        self.assertEqual(list(p.parent.glob("*.tmp")), [])

    def test_falha_no_replace_limpa_tmp(self):
        p = self.dir / "a.bin"
        write_bytes(p, b"antes")
        with mock.patch("core.atomicio.os.replace", side_effect=OSError("plantada")):
            with self.assertRaises(OSError):
                write_bytes(p, b"depois", unique=True)
        self.assertEqual(p.read_bytes(), b"antes")
        self.assertEqual(list(self.dir.glob("*.tmp")), [])

    def test_vault_alias_seam_os_replace_legado(self):
        """O patch antigo (`scraper.vault.os.replace`) continua valendo: é o
        mesmo módulo `os` de core.atomicio."""
        from scraper.vault import _atomic_write
        p = self.dir / "v.json"
        _atomic_write(p, b"{}", replace=True)
        with mock.patch("scraper.vault.os.replace", side_effect=OSError("plantada")):
            with self.assertRaises(OSError):
                _atomic_write(p, b'{"x":1}', replace=True)
        self.assertEqual(p.read_bytes(), b"{}")
        self.assertEqual(list(self.dir.glob("*.tmp")), [])

    def test_transcribe_write_atomic_delega(self):
        from factories.transcribe.transcribe import write_atomic
        p = self.dir / "t.txt"
        write_atomic(p, "olá\nmundo")
        self.assertEqual(p.read_text(encoding="utf-8"), "olá\nmundo")
        self.assertEqual(list(self.dir.glob("*.tmp")), [])


class IdsTests(unittest.TestCase):
    def test_uuid_re_e_extract(self):
        self.assertEqual(UUID_RE.search(f"ver {UUID} fim").group(0), UUID)
        self.assertEqual(extract_uuid(f"x{UUID}y"), UUID)
        self.assertEqual(extract_uuid(UUID, full=True), UUID)
        self.assertIsNone(extract_uuid(f"x{UUID}y", full=True))
        self.assertIsNone(extract_uuid(""))
        self.assertIsNone(extract_uuid(None))
        self.assertIsNone(extract_uuid(123))

    def test_external_id_from_url_unico(self):
        url = f"https://contentrewards.com/c/campaigns/{UUID}?match=abc"
        self.assertEqual(external_id_from_url(url), UUID)
        self.assertIsNone(external_id_from_url("https://exemplo.com/sem-id"))
        # Os dois módulos históricos expõem a MESMA função do core.
        from core.ids import external_id_from_url as core_fn
        from scraper.sources.contentrewards import external_id_from_url as cr_fn
        from scraper.sources.discover import external_id_from_url as disc_fn
        self.assertIs(cr_fn, core_fn)
        self.assertIs(disc_fn, core_fn)

    def test_new_run_id_formato_scraper(self):
        agora = datetime(2026, 12, 15, 12, 30, 45)
        rid = new_run_id(agora)
        self.assertRegex(rid, r"^20261215T123045-[0-9a-f]{8}$")
        self.assertRegex(new_run_id(), r"^\d{8}T\d{6}-[0-9a-f]{8}$")
        self.assertNotEqual(new_run_id(agora), rid)


class TextTokensTests(unittest.TestCase):
    def test_regra_fiel_people(self):
        from core.texttokens import tok as core_tok
        self.assertEqual(core_tok("FOREMAN'S blew, MAN!"), ["foreman", "blew", "man"])
        self.assertEqual(core_tok(""), [])
        self.assertEqual(core_tok("  don't  CAN'T "), ["don't", "can't"])

    def test_people_e_triggers_importam_do_core(self):
        from core.texttokens import tok as core_tok
        from factories.edit.people import tok as people_tok
        from factories.effects.core.triggers import _tok as triggers_tok
        self.assertIs(people_tok, core_tok)
        self.assertIs(triggers_tok, core_tok)


class NormUnicoTests(unittest.TestCase):
    def test_fit_norm_e_contracts(self):
        from core.contracts import norm
        from factories.agents.swarm.agentes.fit import _norm
        self.assertIs(_norm, norm)
        self.assertEqual(norm("Hello,  WORLD's!"), "hello world's")

    def test_eval_apostrofo_correcao_nomeada(self):
        """CORRECÇÃO: eval removia o apóstrofo ('ali's'->'ali s'); agora delega
        a core.contracts.norm, que o preserva."""
        from core.contracts import norm
        from factories.effects.core.eval import _normalizar_texto, _tokens_texto
        self.assertIs(_normalizar_texto, norm)
        self.assertEqual(_normalizar_texto("Ali's cat, NOW!"), "ali's cat now")
        self.assertNotIn("ali", _tokens_texto("Ali's cat"))
        self.assertIn("ali's", _tokens_texto("Ali's cat"))


if __name__ == "__main__":
    unittest.main()
