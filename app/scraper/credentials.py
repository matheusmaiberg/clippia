"""Credenciais Bitwarden via CLI `bw` (F8, RF13/§7.9/D7): segredo só em memória.

Porta real em ``ports.CredentialProvider``: ``get(item_id) -> Mapping[str, str]``
(chaves ``username``/``password``) e ``get_totp(item_id) -> str``. Este módulo
implementa a porta com o subprocesso ``bw`` injetável (``bw get item|totp <id>``,
argv list, nunca shell) e o fallback ``HandoffProvider``.

Regras duras do desenho (PRD §7.9):
- a sessão vem SOMENTE de ``BW_SESSION`` herdada do ambiente do processo —
  nunca ``bw unlock``/``bw login``, nunca a senha-mestra neste processo;
  sem sessão = ``CredentialUnavailable(code="vault_locked")`` com ZERO
  chamadas ao runner (handoff sinalizado, 0 tentativas de login);
- mensagens de exceção carregam só código (+rc quando genérica): nunca
  stderr/stdout/segredo, e o encadeamento (``from None``) não vaza o erro
  original do subprocesso em traceback;
- este provider não escreve arquivo algum; quem chama guarda em memória.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import yaml

__all__ = [
    "BitwardenCliProvider",
    "Credential",
    "CredentialUnavailable",
    "HandoffProvider",
    "item_id_for",
    "load_credential_config",
    "mascarar_item_id",
]

# Item id do Bitwarden é UUID; regex estrita antes de montar argv (defesa em
# profundidade além do argv list sem shell).
ITEM_ID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_CHAVES_SEGREDO = ("password", "senha", "totp", "secret", "token")
# stderr/stdout do `bw` com estes trechos (case-insensitive) = vault travado.
_TOKENS_TRAVADO = ("locked", "not logged in", "not-logged-in", "token expired")
_TIMEOUT_S = 30


class CredentialUnavailable(RuntimeError):
    """Falha nomeada de credencial; ``code`` é estável p/ handoff/CLI/testes.

    Códigos: ``vault_locked`` | ``handoff`` | ``item_id_invalido`` |
    ``bw_ausente`` | ``bw_timeout`` | ``bw_falhou`` | ``bw_falhou_<rc>`` |
    ``bw_saida_invalida`` | ``nao_configurado`` | ``segredo_em_config`` |
    ``config_invalida``. A mensagem nunca embute stdout/stderr/segredo.
    """

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def _mascarar_username(username: str) -> str:
    return f"{username[:1]}***" if username else "***"


def mascarar_item_id(item_id: str) -> str:
    """Saída segura p/ relatório: ``***`` + últimos 4 do id (nunca o id todo)."""
    return f"***{item_id[-4:]}" if len(item_id) >= 4 else "***"


@dataclass(frozen=True)
class Credential(Mapping):
    """``username``/``password`` de um item, como ``Mapping[str, str]`` da porta.

    ``repr``/``str`` redigidos: username só parcial (inicial + ``***``),
    password sempre ``***`` — logar um ``Credential`` nunca vaza segredo.
    """

    username: str = ""
    password: str = ""

    def __repr__(self) -> str:
        return f"Credential(username={_mascarar_username(self.username)!r}, password='***')"

    __str__ = __repr__

    def __getitem__(self, key: str) -> str:
        if key == "username":
            return self.username
        if key == "password":
            return self.password
        raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        return iter(("username", "password"))

    def __len__(self) -> int:
        return 2


def _validar_item_id(item_id: object) -> str:
    if not isinstance(item_id, str) or not ITEM_ID_RE.fullmatch(item_id):
        raise CredentialUnavailable(
            "item_id_invalido", "item_id fora do formato UUID esperado"
        )
    return item_id


def _texto(valor: object) -> str:
    if valor is None:
        return ""
    return valor if isinstance(valor, str) else str(valor)


class BitwardenCliProvider:
    """``CredentialProvider`` real: subprocesso ``bw`` injetável (fake nos testes).

    ``env`` é o ambiente-fonte da sessão (default: ``os.environ`` vivo, lido a
    cada chamada); a cópia repassada ao runner carrega ``BW_SESSION`` herdada
    sem nunca criá-la. Runner estilo ``subprocess.run``.
    """

    def __init__(
        self,
        runner: Callable[..., Any] | None = None,
        *,
        env: Mapping[str, str] | None = None,
        exe: str = "bw",
        timeout_s: int = _TIMEOUT_S,
    ):
        self._runner: Callable[..., Any] = runner or subprocess.run
        self._env = env
        self._exe = exe
        self._timeout_s = timeout_s

    def _env_com_sessao(self) -> dict[str, str]:
        fonte: Mapping[str, str] = self._env if self._env is not None else os.environ
        sessao = fonte.get("BW_SESSION") or ""
        if not str(sessao).strip():
            raise CredentialUnavailable(
                "vault_locked",
                "vault travado ou BW_SESSION ausente (handoff: usuário desbloqueia o vault)",
            )
        return dict(fonte)

    def _executar(self, argv: list[str], env: dict[str, str]) -> str:
        # Shim Windows do npm (bw.CMD -> node bw.js): só o caminho completo
        # executa sem shell; "bw" cru daria FileNotFoundError falso. Resolução
        # aqui (não no construtor): PATH pode mudar e testes injetam o which.
        argv[0] = shutil.which(self._exe) or self._exe
        try:
            proc = self._runner(
                argv,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self._timeout_s,
                env=env,
            )
        except FileNotFoundError:
            raise CredentialUnavailable(
                "bw_ausente", "executável bw não encontrado no PATH"
            ) from None
        except subprocess.TimeoutExpired:
            raise CredentialUnavailable(
                "bw_timeout", f"bw excedeu o timeout de {self._timeout_s}s"
            ) from None
        except OSError:
            raise CredentialUnavailable(
                "bw_falhou", "bw não executou (falha de subprocesso)"
            ) from None
        stdout = getattr(proc, "stdout", "") or ""
        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", errors="replace")
        stderr = getattr(proc, "stderr", "") or ""
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace")
        rc = int(getattr(proc, "returncode", 1) or 0)
        if rc != 0:
            texto = f"{stderr}\n{stdout}".lower()
            if any(token in texto for token in _TOKENS_TRAVADO):
                raise CredentialUnavailable(
                    "vault_locked",
                    "vault travado ou sessão inválida (handoff: usuário desbloqueia o vault)",
                )
            raise CredentialUnavailable(f"bw_falhou_{rc}", f"bw falhou (rc={rc})")
        return str(stdout)

    def get(self, item_id: str) -> Credential:
        """Porta: ``bw get item <id>`` → ``Credential`` (Mapping username/password)."""
        item_id = _validar_item_id(item_id)
        env = self._env_com_sessao()
        saida = self._executar([self._exe, "get", "item", item_id], env)
        try:
            dados = json.loads(saida)
        except ValueError:
            raise CredentialUnavailable(
                "bw_saida_invalida", "bw get item não devolveu JSON"
            ) from None
        login = dados.get("login") if isinstance(dados, dict) else None
        if not isinstance(login, dict):
            raise CredentialUnavailable(
                "bw_saida_invalida", "bw get item sem login{username,password}"
            )
        return Credential(
            username=_texto(login.get("username")),
            password=_texto(login.get("password")),
        )

    def get_totp(self, item_id: str) -> str:
        """Porta: ``bw get totp <id>`` → código em memória, nunca logado aqui."""
        item_id = _validar_item_id(item_id)
        env = self._env_com_sessao()
        codigo = self._executar([self._exe, "get", "totp", item_id], env).strip()
        if not codigo:
            raise CredentialUnavailable("bw_saida_invalida", "bw get totp vazio")
        return codigo


class HandoffProvider:
    """Fallback sem vault: sinaliza handoff ao usuário, sem dado algum.

    Mesmo ``CredentialUnavailable`` da porta, ``code="handoff"`` — a mensagem
    não carrega item_id nem contexto (quem chama decide a UX do handoff).
    """

    def get(self, item_id: str) -> Mapping[str, str]:
        raise CredentialUnavailable(
            "handoff", "credencial manual do usuário (handoff): login na aba/sessão do usuário"
        )

    def get_totp(self, item_id: str) -> str:
        raise CredentialUnavailable(
            "handoff", "credencial manual do usuário (handoff): login na aba/sessão do usuário"
        )


def _caminho_padrao() -> Path:
    # app/scraper/credentials.py -> raiz do repo (sem importar core.settings:
    # o pacote scraper não conhece `core`, ver README/D1).
    return Path(__file__).resolve().parents[2] / "settings" / "credentials.yaml"


def _recusar_chaves_segredo(node: object) -> None:
    """Qualquer chave com password/senha/totp/secret/token (recursivo) recusa.

    A recusa nomeia só a chave — o valor jamais entra na mensagem.
    """
    if isinstance(node, dict):
        for chave, valor in node.items():
            nome = str(chave)
            if any(token in nome.lower() for token in _CHAVES_SEGREDO):
                raise CredentialUnavailable(
                    "segredo_em_config",
                    f"config recusada: chave {nome!r} é de segredo (só item_id é permitido)",
                )
            _recusar_chaves_segredo(valor)
    elif isinstance(node, (list, tuple)):
        for valor in node:
            _recusar_chaves_segredo(valor)


def load_credential_config(caminho: object = None) -> dict[str, str]:
    """Lê ``{servico: {item_id}}`` → ``{servico: item_id}`` (só ids, sem valores).

    Default: ``settings/credentials.yaml`` da raiz. Arquivo ausente =
    ``nao_configurado``; chave de segredo presente = ``segredo_em_config``
    (sem ecoar o valor); estrutura fora do mapa = ``config_invalida``.
    Id vazio é placeholder legítimo aqui — quem resolve um serviço usa
    ``item_id_for`` (vazio/ausente = ``nao_configurado``).
    """
    p = Path(caminho) if caminho is not None else _caminho_padrao()  # type: ignore[arg-type]
    if not p.is_file():
        raise CredentialUnavailable(
            "nao_configurado", f"config de credenciais ausente ({p.name})"
        )
    try:
        dados = yaml.safe_load(p.read_text(encoding="utf-8-sig"))
    except yaml.YAMLError:
        raise CredentialUnavailable(
            "config_invalida", f"{p.name} ilegível como YAML"
        ) from None
    except OSError:
        raise CredentialUnavailable(
            "config_invalida", f"{p.name} ilegível no disco"
        ) from None
    if dados is None:
        return {}
    if not isinstance(dados, dict):
        raise CredentialUnavailable(
            "config_invalida", f"{p.name}: esperado mapa no topo"
        )
    _recusar_chaves_segredo(dados)
    out: dict[str, str] = {}
    for servico, bloco in dados.items():
        nome = str(servico).strip()
        if not nome:
            continue
        if not isinstance(bloco, dict):
            raise CredentialUnavailable(
                "config_invalida", f"serviço {nome!r} deve ser mapa com item_id"
            )
        item_id = bloco.get("item_id", "")
        if item_id is None:
            item_id = ""
        if not isinstance(item_id, str):
            raise CredentialUnavailable(
                "config_invalida", f"serviço {nome!r}: item_id deve ser texto"
            )
        out[nome] = item_id.strip()
    return out


def item_id_for(config: Mapping[str, str], servico: str) -> str:
    """Resolve o id do serviço; ausente/vazio = ``nao_configurado`` nomeado."""
    item_id = str(config.get(servico, "") or "").strip()
    if not item_id:
        raise CredentialUnavailable(
            "nao_configurado", f"serviço {servico!r} sem item_id configurado"
        )
    return item_id
