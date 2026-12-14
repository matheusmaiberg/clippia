"""F8 do scraper: credenciais Bitwarden (RF13/§7.9/D7) — gates G8.1/G8.2/GG5.

Nenhum `bw` real roda aqui: o runner é um fake em memória que devolve JSON
sintético com segredo sentinela único por teste. O sentinela nunca pode
aparecer em repr/str de Credential, em mensagens de exceção, no stdout do
`credentials check` nem em arquivo algum (o provider não escreve arquivo).
"""
import io
import json
import sys
import tempfile
import unittest
import uuid
from argparse import Namespace
from collections.abc import Mapping
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scraper.credentials import (  # noqa: E402
    BitwardenCliProvider,
    Credential,
    CredentialUnavailable,
    HandoffProvider,
    item_id_for,
    load_credential_config,
)

ITEM_ID = "12345678-1234-4234-8234-123456789abc"


def sentinela(rotulo: str) -> str:
    """Segredo fake único por teste — vazamento é detectável por grep/simples."""
    return f"SENTINELA-{rotulo}-{uuid.uuid4().hex[:12]}"


def proc(rc=0, stdout="", stderr=""):
    return SimpleNamespace(returncode=rc, stdout=stdout, stderr=stderr)


class FakeRunner:
    """Substitui `subprocess.run`: grava argv/kwargs e despacha por comando `bw`."""

    def __init__(self, *, username="", password="", totp="", rc=0, stderr="", stdout_item=None):
        self.calls = []
        self.username = username
        self.password = password
        self.totp = totp
        self.rc = rc
        self.stderr = stderr
        self.stdout_item = stdout_item

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), dict(kwargs)))
        if self.rc != 0:
            return proc(rc=self.rc, stdout="", stderr=self.stderr)
        if argv[1:3] == ["get", "item"]:
            if self.stdout_item is not None:
                return proc(stdout=self.stdout_item)
            corpo = {
                "id": argv[3],
                "login": {"username": self.username, "password": self.password},
            }
            return proc(stdout=json.dumps(corpo))
        if argv[1:3] == ["get", "totp"]:
            return proc(stdout=self.totp + "\n")
        raise AssertionError(f"argv inesperado: {argv!r}")


def provedor(runner, **extra):
    env = extra.pop("env", {"BW_SESSION": sentinela("sessao"), "PATH": "C:/fake"})
    return BitwardenCliProvider(runner, env=env, **extra)


class CredentialTests(unittest.TestCase):
    def test_repr_e_str_redigidos_e_mapping_pela_porta(self):
        senha = sentinela("senha")
        usuario = "alguem.sentinela@exemplo.com"
        cred = Credential(username=usuario, password=senha)
        self.assertIsInstance(cred, Mapping)
        self.assertEqual(cred["username"], usuario)
        self.assertEqual(cred["password"], senha)
        self.assertEqual(dict(cred), {"username": usuario, "password": senha})
        for texto in (repr(cred), str(cred)):
            self.assertNotIn(senha, texto)
            self.assertNotIn(usuario, texto)  # só parcial pode aparecer
            self.assertIn("a***", texto)
            self.assertIn("password='***'", texto)


class BitwardenCliProviderTests(unittest.TestCase):
    def test_g81_happy_item_e_totp_sem_shell_env_repassado_e_zero_arquivos(self):
        senha, totp = sentinela("senha-item"), sentinela("totp")
        usuario = f"user.sentinela.{uuid.uuid4().hex[:8]}@exemplo.com"
        sessao = sentinela("sessao-bw")
        runner = FakeRunner(username=usuario, password=senha, totp=totp)
        prov = provedor(runner, env={"BW_SESSION": sessao, "PATH": "C:/fake"})
        caminho_bw = sentinela("caminho-bw") + ".CMD"  # shim Windows resolvido
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path.cwd()
            try:
                import os

                os.chdir(tmp)
                with mock.patch("shutil.which", return_value=caminho_bw):
                    cred = prov.get(ITEM_ID)
                    codigo = prov.get_totp(ITEM_ID)
                self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), [])
            finally:
                os.chdir(cwd)
        self.assertEqual(cred["username"], usuario)
        self.assertEqual(cred["password"], senha)
        self.assertEqual(codigo, totp)
        self.assertEqual(len(runner.calls), 2)
        argv_item, kw_item = runner.calls[0]
        argv_totp, kw_totp = runner.calls[1]
        self.assertEqual(argv_item, [caminho_bw, "get", "item", ITEM_ID])
        self.assertEqual(argv_totp, [caminho_bw, "get", "totp", ITEM_ID])
        for argv, kw in runner.calls:
            self.assertIsInstance(argv, list)  # argv list, nunca shell
            self.assertFalse(kw.get("shell"), "shell=True proibido")
            self.assertTrue(kw.get("capture_output"))
            self.assertEqual(kw["env"]["BW_SESSION"], sessao)
            self.assertEqual(kw["env"]["PATH"], "C:/fake")
        # env entregue ao runner é cópia: mutar não polui a fonte do provider
        kw_item["env"]["BW_SESSION"] = "adulterado"
        self.assertEqual(runner.calls[1][1]["env"]["BW_SESSION"], sessao)
        # GG5: sentinelas fora de repr/str de tudo que o provider expõe
        for texto in (repr(cred), str(cred), repr(prov)):
            self.assertNotIn(senha, texto)
            self.assertNotIn(totp, texto)
            self.assertNotIn(usuario, texto)
            self.assertNotIn(sessao, texto)

    def test_which_cmd_vira_argv0_e_none_cai_para_exe(self):
        runner = FakeRunner(username="u", password="p", totp="123456")
        prov = provedor(runner)
        caminho_cmd = "C:/sentinela-bw/bw.CMD"
        with mock.patch("shutil.which", return_value=caminho_cmd) as which:
            prov.get(ITEM_ID)
        which.assert_called_once_with("bw")
        self.assertEqual(runner.calls[-1][0][0], caminho_cmd)

        runner2 = FakeRunner(username="u", password="p")
        prov2 = provedor(runner2)
        with mock.patch("shutil.which", return_value=None):
            prov2.get(ITEM_ID)
        self.assertEqual(runner2.calls[-1][0][0], "bw")  # fallback p/ self._exe

        class RunnerSumiu:
            def __call__(self, argv, **kwargs):
                raise FileNotFoundError(argv[0])

        prov3 = BitwardenCliProvider(
            RunnerSumiu(), env={"BW_SESSION": sentinela("sessao-sumiu")}
        )
        with mock.patch("shutil.which", return_value=None):
            with self.assertRaises(CredentialUnavailable) as cm:
                prov3.get(ITEM_ID)
        self.assertEqual(cm.exception.code, "bw_ausente")

    def test_sem_sessao_nao_resolve_exe_nem_chama_runner(self):
        runner = FakeRunner()
        prov = BitwardenCliProvider(runner, env={})
        with mock.patch(
            "shutil.which", side_effect=AssertionError("which chamado sem sessão")
        ):
            with self.assertRaises(CredentialUnavailable) as cm:
                prov.get(ITEM_ID)
            self.assertEqual(cm.exception.code, "vault_locked")
            with self.assertRaises(CredentialUnavailable) as cm:
                prov.get_totp(ITEM_ID)
            self.assertEqual(cm.exception.code, "vault_locked")
        self.assertEqual(runner.calls, [])

    def test_g82_vault_travado_sem_env_zero_chamadas(self):
        runner = FakeRunner()
        for env in ({}, {"BW_SESSION": "   "}, {"PATH": "x"}):
            prov = BitwardenCliProvider(runner, env=env)
            with self.assertRaises(CredentialUnavailable) as cm:
                prov.get(ITEM_ID)
            self.assertEqual(cm.exception.code, "vault_locked")
            with self.assertRaises(CredentialUnavailable) as cm:
                prov.get_totp(ITEM_ID)
            self.assertEqual(cm.exception.code, "vault_locked")
        self.assertEqual(runner.calls, [])  # 0 tentativas: nem `bw unlock`/login

    def test_rc_nao_zero_com_sentinel_no_stderr_nao_vaza_na_excecao(self):
        vazamento = sentinela("stderr")
        runner = FakeRunner(rc=1, stderr=f"Vault is locked. detalhe={vazamento}")
        prov = provedor(runner)
        with self.assertRaises(CredentialUnavailable) as cm:
            prov.get(ITEM_ID)
        self.assertEqual(cm.exception.code, "vault_locked")
        self.assertNotIn(vazamento, str(cm.exception))
        self.assertNotIn(vazamento, repr(cm.exception))

        runner2 = FakeRunner(rc=3, stderr=f"boom {vazamento}")
        prov2 = provedor(runner2)
        with self.assertRaises(CredentialUnavailable) as cm:
            prov2.get_totp(ITEM_ID)
        self.assertEqual(cm.exception.code, "bw_falhou_3")  # só rc, sem stderr
        self.assertNotIn(vazamento, str(cm.exception))
        self.assertNotIn(vazamento, repr(cm.exception))

    def test_not_logged_in_no_stderr_vira_vault_locked(self):
        runner = FakeRunner(rc=1, stderr="You are not logged in.")
        prov = provedor(runner)
        with self.assertRaises(CredentialUnavailable) as cm:
            prov.get(ITEM_ID)
        self.assertEqual(cm.exception.code, "vault_locked")

    def test_item_id_invalido_recusado_pre_runner(self):
        runner = FakeRunner()
        prov = provedor(runner)
        for invalido in ("", "1234", "../item", "a;b", "bw unlock", ITEM_ID + " ", " " + ITEM_ID, "xyz"):
            with self.assertRaises(CredentialUnavailable) as cm:
                prov.get(invalido)
            self.assertEqual(cm.exception.code, "item_id_invalido", invalido)
            with self.assertRaises(CredentialUnavailable) as cm:
                prov.get_totp(invalido)
            self.assertEqual(cm.exception.code, "item_id_invalido", invalido)
        self.assertEqual(runner.calls, [])

    def test_saida_invalida_do_bw_vira_erro_nomeado_sem_ecoar(self):
        lixo = sentinela("stdout-lixo")
        runner = FakeRunner(stdout_item=f"não é json {lixo}")
        prov = provedor(runner)
        with self.assertRaises(CredentialUnavailable) as cm:
            prov.get(ITEM_ID)
        self.assertEqual(cm.exception.code, "bw_saida_invalida")
        self.assertNotIn(lixo, str(cm.exception))

        runner2 = FakeRunner(stdout_item=json.dumps({"login": None}))
        with self.assertRaises(CredentialUnavailable) as cm:
            provedor(runner2).get(ITEM_ID)
        self.assertEqual(cm.exception.code, "bw_saida_invalida")

    def test_handoff_provider_sinaliza_sem_dado_algum(self):
        prov = HandoffProvider()
        for operacao in (lambda: prov.get(ITEM_ID), lambda: prov.get_totp(ITEM_ID)):
            with self.assertRaises(CredentialUnavailable) as cm:
                operacao()
            self.assertEqual(cm.exception.code, "handoff")
            self.assertNotIn(ITEM_ID, str(cm.exception))


class LoadCredentialConfigTests(unittest.TestCase):
    def _escrever(self, texto):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = Path(tmp.name) / "credentials.yaml"
        p.write_text(texto, encoding="utf-8")
        return p

    def test_loader_devolve_ids_por_servico(self):
        outro = "87654321-4321-4321-8321-cba987654321"
        p = self._escrever(
            f"contentrewards:\n  item_id: \"{ITEM_ID}\"\ngoogle:\n  item_id: {outro}\n"
        )
        cfg = load_credential_config(p)
        self.assertEqual(cfg, {"contentrewards": ITEM_ID, "google": outro})
        self.assertEqual(item_id_for(cfg, "google"), outro)

    def test_config_ausente_e_id_vazio_sao_nao_configurado(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(CredentialUnavailable) as cm:
                load_credential_config(Path(tmp) / "sumiu.yaml")
            self.assertEqual(cm.exception.code, "nao_configurado")
        p = self._escrever("google:\n  item_id: \"\"\ncontentrewards:\n  item_id: \"\"\n")
        cfg = load_credential_config(p)
        self.assertEqual(cfg["google"], "")
        with self.assertRaises(CredentialUnavailable) as cm:
            item_id_for(cfg, "google")
        self.assertEqual(cm.exception.code, "nao_configurado")
        with self.assertRaises(CredentialUnavailable) as cm:
            item_id_for(cfg, "servico-que-nao-existe")
        self.assertEqual(cm.exception.code, "nao_configurado")

    def test_chave_de_segredo_na_config_recusada_sem_ecoar_valor(self):
        for chave in ("password", "senha", "totp", "secret", "token"):
            valor = sentinela(f"config-{chave}")
            p = self._escrever(
                f"google:\n  item_id: \"{ITEM_ID}\"\n  {chave}: \"{valor}\"\n"
            )
            with self.assertRaises(CredentialUnavailable) as cm:
                load_credential_config(p)
            self.assertEqual(cm.exception.code, "segredo_em_config", chave)
            self.assertNotIn(valor, str(cm.exception))
            self.assertNotIn(valor, repr(cm.exception))


class CmdCredentialsCheckTests(unittest.TestCase):
    def _config(self, texto):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = Path(tmp.name) / "credentials.yaml"
        p.write_text(texto, encoding="utf-8")
        return p

    def _rodar(self, a, **kw):
        from factories.scraper.cli import cmd_credentials_check

        buf = io.StringIO()
        with redirect_stdout(buf):
            retorno = cmd_credentials_check(a, **kw)
        return retorno, buf.getvalue()

    def test_check_ok_imprime_so_status_com_sufixo_mascarado(self):
        senha = sentinela("cli-senha")
        usuario = f"usercli.{uuid.uuid4().hex[:8]}@exemplo.com"
        cfg = self._config(f'google:\n  item_id: "{ITEM_ID}"\n')

        class FakeProv:
            def get(self, item_id):
                self.item_id = item_id
                return Credential(username=usuario, password=senha)

        fake = FakeProv()
        retorno, saida = self._rodar(Namespace(service="google"), provider=fake, config_path=cfg)
        self.assertEqual(fake.item_id, ITEM_ID)
        self.assertEqual(retorno["status"], "ok")
        self.assertIn("ok", saida)
        self.assertIn("***9abc", saida)  # sufixo mascarado do item, nunca o id inteiro
        self.assertNotIn(ITEM_ID, saida)
        self.assertNotIn(usuario, saida)
        self.assertNotIn(senha, saida)

    def test_check_vault_locked_e_nao_configurado_imprimem_o_codigo(self):
        from scraper.credentials import CredentialUnavailable as CU

        cfg = self._config(f'google:\n  item_id: "{ITEM_ID}"\ncontentrewards:\n  item_id: ""\n')

        class Travado:
            def get(self, item_id):
                raise CU("vault_locked", "vault travado")

        retorno, saida = self._rodar(Namespace(service="google"), provider=Travado(), config_path=cfg)
        self.assertEqual(retorno["status"], "vault_locked")
        self.assertIn("vault_locked", saida)

        retorno, saida = self._rodar(
            Namespace(service="contentrewards"), provider=Travado(), config_path=cfg
        )
        self.assertEqual(retorno["status"], "nao_configurado")
        self.assertIn("nao_configurado", saida)

        with tempfile.TemporaryDirectory() as tmp:
            retorno, saida = self._rodar(
                Namespace(service="google"),
                provider=Travado(),
                config_path=Path(tmp) / "sumiu.yaml",
            )
            self.assertEqual(retorno["status"], "nao_configurado")
            self.assertIn("nao_configurado", saida)


if __name__ == "__main__":
    unittest.main()
