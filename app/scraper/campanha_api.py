"""Coleta de UMA campanha do Content Rewards só via API autenticada.

Sem HTML/DOM/scraping: navega 1x para a página da campanha apenas para
aquecer sessão/origem do ``fetch``; todos os dados vêm de
``provider.fetch_json`` (sessão do navegador real via extensão browse,
cookies nunca lidos) — detalhe da campanha, envios por aba e pool do
usuário. O YAML ``campaign/1`` sai do parser/projeção oficiais
(``parse.campaign.parse_campaign`` + ``shelf.projecao_campanha``); com
``--completo``, uma seção extra ``_bruto_api`` (rótulo explícito de
payload bruto, fora do schema /1) guarda o que o schema descarta.

Local: módulo em ``app/scraper/`` (não há pasta ``scripts/`` na raiz do
repo) — vizinho do parser/provider reutilizados, invocável como
``python -X utf8 app/scraper/campanha_api.py <id|URL>``.

Destino padrão é sempre a pasta temporária do usuário
(``<TEMP>/opencode/campanha-<8 do id>.yaml``): nunca a prateleira nem a
pasta de campanha real, salvo ``--out`` explícito do chamador.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Mapping

# Permite rodar como arquivo solto (``python app/scraper/campanha_api.py``):
# a raiz ``app/`` entra no sys.path antes dos imports absolutos do pacote.
_RAIZ_APP = str(Path(__file__).resolve().parents[1])
if _RAIZ_APP not in sys.path:
    sys.path.insert(0, _RAIZ_APP)

from core.ids import extract_uuid  # noqa: E402

from scraper.parse.campaign import parse_campaign  # noqa: E402
from scraper.shelf import projecao_campanha  # noqa: E402
from scraper.sources.browser_browse import (  # noqa: E402
    BrowseProviderError,
    construir_provider_browse,
)
from scraper.sources.contentrewards import mensagem_alvo_whop, whop_campaign_id  # noqa: E402

BASE_URL = "https://contentrewards.com"
STATUS_ENVIO = ("pending", "approved", "rejected")


class CampanhaApiError(RuntimeError):
    """Falha nomeada da coleta por API; ``code`` é estável p/ log/testes."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


@dataclass
class ResultadoColeta:
    campaign_id: str
    path: Path
    bytes: int
    warnings: list[str] = field(default_factory=list)
    contagens: dict[str, int] = field(default_factory=dict)


def extrair_campaign_id(alvo: str) -> str:
    """UUID puro ou extraído da URL; Whop = recusa nomeada com o caminho certo; sem UUID = recusa nomeada."""
    if whop_campaign_id(str(alvo or "")):
        raise CampanhaApiError("alvo_whop", mensagem_alvo_whop(str(alvo or "")))
    campaign_id = extract_uuid(str(alvo or "").strip())
    if not campaign_id:
        raise CampanhaApiError(
            "campaign_id_invalido",
            f"alvo sem UUID de campanha (id puro ou URL CR): {alvo!r}")
    return campaign_id


def filtrar_envios(entries: Any, campaign_id: str) -> list[Any]:
    """Entries cruas da API filtradas por ``campaignId`` (dado bruto, sem reparse)."""
    if not isinstance(entries, list):
        return []
    return [
        e for e in entries
        if isinstance(e, Mapping)
        and str(e.get("campaignId") or e.get("campaign_id") or "") == campaign_id
    ]


def _codigo(exc: BaseException) -> str:
    return str(getattr(exc, "code", "") or type(exc).__name__)


def _navegar(provider: Any, url: str) -> None:
    navegar = getattr(provider, "navigate", None)
    if callable(navegar):
        navegar(url, timeout_ms=30_000)
    elif callable(getattr(provider, "navegar", None)):
        provider.navegar(url, timeout_s=30.0)


def _fechar(provider: Any) -> None:
    fechar = getattr(provider, "close", None) or getattr(provider, "fechar", None)
    if callable(fechar):
        try:
            fechar()
        except Exception:
            pass


def _dados(resposta: Any) -> Any:
    """``{success, data}`` -> data; senão a própria resposta."""
    if isinstance(resposta, Mapping) and isinstance(resposta.get("data"), (Mapping, list)):
        return resposta["data"]
    return resposta


def _escrever_atomico(path: Path, texto: str) -> int:
    dados = texto.encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(dados)
    os.replace(tmp, path)
    return len(dados)


def coletar_campanha(
    alvo: str,
    *,
    out: Path | str | None = None,
    envios: bool = True,
    pool: bool = True,
    completo: bool = False,
    provider: Any = None,
    provider_factory: Callable[[], Any] | None = None,
    clock: Callable[[], datetime] | None = None,
) -> ResultadoColeta:
    """Busca a campanha via API e grava o YAML ``campaign/1``.

    ``envios``/``pool`` default LIGADOS: são 4 GETs baratos na sessão já
    aberta (3 abas ``limit=100`` + ``pools/{id}/me``) e as contagens
    filtradas são parte do relatório. Falha de aba/pool vira warning
    nomeado (``envios_falhou:<aba>:<code>`` / ``pool_falhou:<code>``),
    nunca derruba o YAML da campanha; falha do detalhe derruba tudo.
    """
    campaign_id = extrair_campaign_id(alvo)
    url_campanha = f"{BASE_URL}/c/campaigns/{campaign_id}"
    destino = Path(out) if out is not None else (
        Path(tempfile.gettempdir()) / "opencode" / f"campanha-{campaign_id[:8]}.yaml")

    if provider is None:
        factory = provider_factory or construir_provider_browse
        try:
            provider = factory()
        except BrowseProviderError as exc:
            # Recusa nomeada preservada (ex.: provider_indisponivel); zero escrita.
            raise CampanhaApiError(exc.code, str(exc)) from exc

    try:
        _navegar(provider, url_campanha)

        # Detalhe (sempre): shape campaigns/detail dentro de data.
        try:
            resposta = provider.fetch_json(
                f"{BASE_URL}/api/campaign/campaigns/{campaign_id}")
        except Exception as exc:
            raise CampanhaApiError(
                f"detalhe_falhou:{_codigo(exc)}",
                f"GET /api/campaign/campaigns/{campaign_id} falhou ({_codigo(exc)})") from exc
        detalhe = _dados(resposta)
        if not isinstance(detalhe, Mapping) or not detalhe:
            raise CampanhaApiError(
                "detalhe_invalido",
                f"resposta do detalhe sem data/mapa para {campaign_id}")
        if "id" in detalhe and str(detalhe.get("id") or "") != campaign_id:
            raise CampanhaApiError(
                "detalhe_invalido",
                f"detalhe retornou id divergente para {campaign_id}")

        warnings: list[str] = []
        contagens: dict[str, int] = {}
        envios_brutos: dict[str, list[Any]] = {}
        if envios:
            for status in STATUS_ENVIO:
                url_envios = (
                    f"{BASE_URL}/api/submission/submissions?limit=100"
                    f"&creatorView=true&retainer=false&status={status}")
                try:
                    filtrados = filtrar_envios(
                        _dados(provider.fetch_json(url_envios)), campaign_id)
                except Exception as exc:
                    warnings.append(f"envios_falhou:{status}:{_codigo(exc)}")
                    continue
                envios_brutos[status] = filtrados
                contagens[status] = len(filtrados)

        pool_bruto: Any = None
        if pool:
            try:
                pool_bruto = _dados(provider.fetch_json(
                    f"{BASE_URL}/api/submission/pools/{campaign_id}/me"))
            except Exception as exc:
                warnings.append(f"pool_falhou:{_codigo(exc)}")
                pool_bruto = None

        momento = clock() if clock is not None else datetime.now().astimezone()
        if momento.tzinfo is None:
            momento = momento.astimezone()
        parsed = parse_campaign(
            {"campaigns/detail": [detalhe]},
            external_id=campaign_id,
            url=url_campanha,
            captured_at=momento.isoformat(timespec="seconds"),
            inner_text="",
            links=(),
        )
        texto = projecao_campanha(
            parsed.campaign,
            cpm_max_rate_cents=parsed.cpm_max_rate_cents,
            budget_progress_bps=parsed.budget_progress_bps,
        )
        if completo:
            import yaml

            cabecalho, _, _corpo = texto.partition("\n")
            dados_yaml = yaml.safe_load(texto)
            dados_yaml["_bruto_api"] = {
                "detail": detalhe,
                "envios": envios_brutos,
                "pool": pool_bruto,
            }
            corpo = yaml.safe_dump(dados_yaml, sort_keys=False, allow_unicode=True)
            texto = f"{cabecalho}\n{corpo}"

        n_bytes = _escrever_atomico(destino, texto)
        return ResultadoColeta(
            campaign_id=campaign_id,
            path=destino,
            bytes=n_bytes,
            warnings=list(parsed.campaign.warnings) + warnings,
            contagens=contagens,
        )
    finally:
        _fechar(provider)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Coleta UMA campanha do Content Rewards via API autenticada "
                    "(browse logado) e grava o YAML campaign/1. Sem HTML/DOM.")
    parser.add_argument("alvo", help="campaignId (UUID) ou URL da campanha no CR")
    parser.add_argument("--out", help="YAML de destino (default: <TEMP>/opencode/campanha-<8id>.yaml)")
    parser.add_argument("--envios/--sem-envios", dest="envios", default=True,
                        action=argparse.BooleanOptionalAction,
                        help="busca envios pending/approved/rejected (default: ligado)")
    parser.add_argument("--pool/--sem-pool", dest="pool", default=True,
                        action=argparse.BooleanOptionalAction,
                        help="busca pool do usuário pools/{id}/me (default: ligado)")
    parser.add_argument("--completo/--sem-completo", dest="completo", default=False,
                        action=argparse.BooleanOptionalAction,
                        help="anexa _bruto_api (detail/envios/pool crus) ao mesmo YAML")
    args = parser.parse_args(argv)
    try:
        res = coletar_campanha(
            args.alvo, out=args.out, envios=args.envios,
            pool=args.pool, completo=args.completo)
    except CampanhaApiError as exc:
        print(f"erro {exc.code}: {exc}", file=sys.stderr)
        return 1
    print(f"arquivo: {res.path}")
    print(f"bytes: {res.bytes}")
    print(f"warnings: {','.join(res.warnings) if res.warnings else '(nenhum)'}")
    if res.contagens:
        print("envios: " + " ".join(
            f"{status}={res.contagens.get(status, 0)}" for status in STATUS_ENVIO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
