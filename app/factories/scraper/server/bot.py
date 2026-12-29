"""Bot Discord de consulta a clipes (PRD bot-discord, T3).

Uso:
  python -m factories.scraper.server.bot --check   # sem Discord: shelf+ledger+payload
  DISCORD_TOKEN=... python -m factories.scraper.server.bot --run

Config por ambiente (nunca no repo): DISCORD_TOKEN, BOT_DB, SHELF_ROOT,
BUY_CHANNEL_ID, LOG_CHANNEL_ID, OPERATOR_IDS (csv), WALLET_ADDRESS,
WALLET_NETWORK, APPROVAL_SLA_TEXT, POST_PANEL_ON_START=1.
Sem discord.py instalado o modulo importa e --check funciona (helpers puros);
as views so sao definidas quando a lib esta presente.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

try:  # discord.py e extra opcional (pyproject [bot]); --check nao precisa dele
    import discord
    from discord import ui
except Exception:  # pragma: no cover - exercitado em env sem a lib
    discord = None  # type: ignore[assignment]
    ui = None  # type: ignore[assignment]

from .db import FREE_TOTAL, Ledger
from .shelf import CampaignEntry, load_shelf

PACKS: tuple[tuple[int, int], ...] = ((5, 5), (10, 12), (30, 45))  # (US$, creditos)
PLATFORM_OPTIONS: tuple[tuple[str, str], ...] = (
    ("all", "Todas"),
    ("x", "X/Twitter"),
    ("tiktok", "TikTok"),
    ("youtube", "YouTube"),
    ("instagram", "Instagram"),
)
CLIP_PAGE_SIZE = 5
SELECT_PAGE_SIZE = 25
_HEARTBEAT_MAX_HOURS = 3


# ---------------------------------------------------------------------------
# Helpers puros (testaveis sem Discord)
# ---------------------------------------------------------------------------
def total_pages(total: int, size: int) -> int:
    return max(1, -(-total // max(1, size)))


def paginate(items, page: int, size: int):
    page = max(0, page)
    start = page * size
    return list(items[start : start + size]), page


def humanize_warnings(warnings) -> list[str]:
    out: list[str] = []
    for w in warnings or ():
        if w == "locale_ptbr":
            continue
        if w == "episodes_missing":
            out.append("Episódios não informados pela campanha (aviso do CR)")
        elif w == "hashtags_missing":
            out.append("Hashtags não informadas pela campanha (aviso do CR)")
        elif w.startswith("top_clips_payload_so_traz_"):
            m = re.search(r"traz_(\d+)_itens", w)
            n = m.group(1) if m else "?"
            out.append(f"O CR entregou só {n} clips (top 10 indisponível no payload)")
        else:
            out.append(w)
    return out


def age_label(captured_at: str, now: datetime | None = None) -> str:
    texto = (captured_at or "").strip()
    if not texto:
        return "data de captura desconhecida"
    try:
        dt = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return "data de captura desconhecida"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    agora = now or datetime.now(timezone.utc)
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=timezone.utc)
    horas = (agora - dt).total_seconds() / 3600
    if horas < 1:
        return "capturada agora há pouco"
    if horas < 48:
        return f"atualizada há {int(horas)}h"
    return f"atualizada há {int(horas // 24)}d"


def build_result_payload(
    entry: CampaignEntry,
    *,
    page: int = 0,
    per_page: int = CLIP_PAGE_SIZE,
    platform: str = "all",
    balance_label: str = "",
    now: datetime | None = None,
) -> dict:
    clips = entry.clips_by_platform(platform)
    fatia, pagina = paginate(clips, page, per_page)
    linhas: list[str] = []
    for i, clip in enumerate(fatia, start=pagina * per_page + 1):
        titulo = (clip.title or "").replace("\n", " ")[:90]
        cab = f"**#{clip.rank or i}** @{clip.user}" if clip.user else f"**#{clip.rank or i}**"
        if clip.views:
            cab += f" · {clip.views} views"
        linhas.append("\n".join(x for x in (cab, titulo, clip.post) if x))
    return {
        "title": (entry.title or entry.slug)[:120],
        "slug": entry.slug,
        "body": "\n\n".join(linhas) if linhas else "Nenhum clip nesta página.",
        "page": pagina,
        "pages": total_pages(len(clips), per_page),
        "total": len(clips),
        "platform": platform,
        "warnings": humanize_warnings(entry.warnings),
        "captured_label": age_label(entry.captured_at, now),
        "source_url": entry.url,
        "balance_label": balance_label,
    }


def free_eligible(*, account_age_days: float, has_required_role: bool, min_days: int, required_role_id: int | None) -> bool:
    """Trava anti-farm SO das gratis (PRD RF7): idade minima e cargo opcional. Pago nunca passa por aqui."""
    if account_age_days < min_days:
        return False
    return required_role_id is None or has_required_role


def campaign_options(entries, page: int = 0) -> list[dict]:
    fatia, _ = paginate(entries, page, SELECT_PAGE_SIZE)
    return [
        {
            "label": (e.title or e.slug)[:100],
            "value": e.slug,
            "description": f"{e.clips_count} clips",
        }
        for e in fatia
    ]


def read_heartbeat(shelf_root: Path | str) -> dict | None:
    base = Path(shelf_root)
    for cand in (base / "heartbeat.json", base.parent / "heartbeat.json"):
        try:
            data = json.loads(cand.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            return data
    return None


def heartbeat_stale(shelf_root: Path | str, now: datetime | None = None) -> bool:
    hb = read_heartbeat(shelf_root)
    if hb is None:
        return True
    if hb.get("browser_ok") is False:
        return True
    return _horas_decorrida(str(hb.get("ts", "")), now) > _HEARTBEAT_MAX_HOURS


def _horas_decorrida(ts: str, now: datetime | None = None) -> float:
    try:
        dt = datetime.fromisoformat((ts or "").replace("Z", "+00:00"))
    except ValueError:
        return 9999.0
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    agora = now or datetime.now(timezone.utc)
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=timezone.utc)
    return (agora - dt).total_seconds() / 3600


# ---------------------------------------------------------------------------
# Runtime/config
# ---------------------------------------------------------------------------
@dataclass
class BotConfig:
    token: str = ""
    buy_channel_id: int | None = None
    log_channel_id: int | None = None
    operator_ids: set[int] = field(default_factory=set)
    wallet_address: str = ""
    wallet_network: str = ""
    approval_sla_text: str = "Aprovação manual em até 24h (horário de operação)."
    post_panel_on_start: bool = False
    free_min_account_days: int = 15
    free_required_role_id: int | None = None

    @classmethod
    def from_env(cls) -> "BotConfig":
        def _int(nome: str) -> int | None:
            v = os.environ.get(nome, "").strip()
            return int(v) if v.isdigit() else None

        ops = set()
        for parte in os.environ.get("OPERATOR_IDS", "").split(","):
            parte = parte.strip()
            if parte.isdigit():
                ops.add(int(parte))
        return cls(
            token=os.environ.get("DISCORD_TOKEN", "").strip(),
            buy_channel_id=_int("BUY_CHANNEL_ID"),
            log_channel_id=_int("LOG_CHANNEL_ID"),
            operator_ids=ops,
            wallet_address=os.environ.get("WALLET_ADDRESS", "").strip(),
            wallet_network=os.environ.get("WALLET_NETWORK", "").strip(),
            approval_sla_text=os.environ.get("APPROVAL_SLA_TEXT", "").strip()
            or "Aprovação manual em até 24h (horário de operação).",
            post_panel_on_start=os.environ.get("POST_PANEL_ON_START", "") == "1",
            free_min_account_days=int(os.environ["FREE_MIN_ACCOUNT_DAYS"])
            if os.environ.get("FREE_MIN_ACCOUNT_DAYS", "").isdigit()
            else 15,
            free_required_role_id=_int("FREE_REQUIRED_ROLE_ID"),
        )


@dataclass
class BotRuntime:
    ledger: Ledger
    shelf_root: Path
    config: BotConfig

    def shelf(self):
        return load_shelf(self.shelf_root)

    def balance_label(self, discord_id: int) -> str:
        return (
            f"Saldo: {self.ledger.credits(discord_id)} créditos"
            f" · Grátis restantes: {self.ledger.free_remaining(discord_id)}/{FREE_TOTAL}"
        )

    def is_operator(self, user_id: int) -> bool:
        return not self.config.operator_ids or user_id in self.config.operator_ids

    def panel_text(self) -> str:
        base = (
            "Consulte os melhores clipes das campanhas (Content Rewards):\n"
            "• Buscar campanha — escolha na lista (entrega completa, com links)\n"
            "• Comprar — pacotes em cripto (aprovação manual)\n"
            f"{FREE_TOTAL} consultas grátis por usuário novo."
        )
        if heartbeat_stale(self.shelf_root):
            base += "\n\n⚠️ Coleta pausada no momento — dados podem estar desatualizados."
        return base


# ---------------------------------------------------------------------------
# Views (so com discord.py presente)
# ---------------------------------------------------------------------------
if discord is not None:

    def _embed_from_payload(payload: dict) -> discord.Embed:
        emb = discord.Embed(
            title=payload["title"][:256],
            description=payload["body"][:4000],
            url=payload["source_url"] or None,
        )
        if payload["warnings"]:
            emb.add_field(name="Avisos", value="\n".join(f"• {w}" for w in payload["warnings"])[:1024], inline=False)
        rodape = f"{payload['captured_label']} · página {payload['page'] + 1}/{payload['pages']}"
        if payload.get("balance_label"):
            rodape += f" · {payload['balance_label']}"
        emb.set_footer(text=rodape[:2048])
        return emb

    async def _ensure_thread(runtime: BotRuntime, interaction) -> object | None:
        uid = interaction.user.id
        client = interaction.client
        tid = runtime.ledger.thread_id(uid)
        if tid:
            canal = client.get_channel(tid)
            if canal is not None:
                try:
                    if getattr(canal, "archived", False):
                        await canal.unarchive()
                except Exception:
                    pass
                return canal
        channel = interaction.channel
        if channel is None or interaction.guild is None:
            return None
        try:
            thread = await channel.create_thread(
                name=f"consulta-{interaction.user.name}"[:95],
                type=discord.ThreadType.private,
                auto_archive_duration=2880,
                reason="Bot de consulta de clipes",
            )
        except Exception:
            return None
        runtime.ledger.set_thread_id(uid, thread.id)
        return thread

    class ResultView(ui.View):
        def __init__(self, runtime: BotRuntime, slug: str, owner_id: int, page: int = 0, platform: str = "all"):
            super().__init__(timeout=None)
            self.runtime = runtime
            self.slug = slug
            self.owner_id = owner_id
            self.page = page
            self.platform = platform
            sel = ui.Select(
                custom_id=f"pf:{slug}:{owner_id}",
                placeholder="Plataforma",
                options=[discord.SelectOption(label=rot, value=val) for val, rot in PLATFORM_OPTIONS],
            )
            sel.callback = self._on_platform  # type: ignore[method-assign]
            self.add_item(sel)
            prev_b = ui.Button(label="◀ Anterior", custom_id=f"pg:{slug}:{page}:{owner_id}", style=discord.ButtonStyle.secondary)
            prev_b.callback = self._on_prev  # type: ignore[method-assign]
            next_b = ui.Button(label="Próximo ▶", custom_id=f"pg:{slug}:{page}:{owner_id}", style=discord.ButtonStyle.secondary)
            next_b.callback = self._on_next  # type: ignore[method-assign]
            self.add_item(prev_b)
            self.add_item(next_b)

        def _payload(self, page: int, platform: str) -> dict | None:
            entry = self.runtime.shelf().get(self.slug)
            if entry is None:
                return None
            return build_result_payload(
                entry, page=page, platform=platform, balance_label=self.runtime.balance_label(self.owner_id)
            )

        async def _render(self, interaction, page: int, platform: str) -> None:
            payload = self._payload(page, platform)
            if payload is None:
                await interaction.response.send_message("Campanha não está mais na prateleira.", ephemeral=True)
                return
            view = ResultView(self.runtime, self.slug, self.owner_id, payload["page"], platform)
            await interaction.response.edit_message(embed=_embed_from_payload(payload), view=view)

        async def _guard(self, interaction) -> bool:
            if interaction.user.id != self.owner_id:
                await interaction.response.send_message("Este painel é de outra consulta.", ephemeral=True)
                return False
            return True

        async def _on_platform(self, interaction) -> None:
            if await self._guard(interaction):
                await self._render(interaction, 0, interaction.data["values"][0])

        async def _on_prev(self, interaction) -> None:
            if await self._guard(interaction):
                await self._render(interaction, max(0, self.page - 1), self.platform)

        async def _on_next(self, interaction) -> None:
            if await self._guard(interaction):
                await self._render(interaction, self.page + 1, self.platform)

    class CampaignSelectView(ui.View):
        def __init__(self, runtime: BotRuntime, page: int = 0):
            super().__init__(timeout=None)
            self.runtime = runtime
            self.page = page
            entries = runtime.shelf().available()
            opts = campaign_options(entries, page)
            sel = ui.Select(
                custom_id=f"camp:{page}",
                placeholder="Escolha a campanha",
                options=[
                    discord.SelectOption(label=o["label"], value=o["value"], description=o["description"])
                    for o in opts
                ]
                or [discord.SelectOption(label="Sem campanhas com clips no momento", value="__none__")],
            )
            sel.callback = self._on_select  # type: ignore[method-assign]
            self.add_item(sel)
            if opts:
                paginas = total_pages(len(entries), SELECT_PAGE_SIZE)
                if paginas > 1:
                    b = ui.Button(
                        label=f"Página {page + 1}/{paginas} — ver mais",
                        custom_id=f"campnext:{page}",
                        style=discord.ButtonStyle.secondary,
                    )
                    b.callback = self._on_next_page  # type: ignore[method-assign]
                    self.add_item(b)

        async def _on_next_page(self, interaction) -> None:
            await interaction.response.send_message(
                "Escolha outra página pelo painel [Buscar campanha].", ephemeral=True
            )

        async def _on_select(self, interaction) -> None:
            slug = interaction.data["values"][0]
            uid = interaction.user.id
            entry = self.runtime.shelf().get(slug)
            if entry is None or entry.clips_count < 1:
                await interaction.response.send_message(
                    "Esta campanha está sem clips no momento — nada foi debitado.", ephemeral=True
                )
                return
            if self.runtime.ledger.credits(uid) == 0:
                cfg = self.runtime.config
                criado = getattr(interaction.user, "created_at", None)
                idade = (
                    (datetime.now(timezone.utc) - criado).total_seconds() / 86400
                    if criado is not None
                    else 0.0
                )
                role_ids = [getattr(r, "id", None) for r in getattr(interaction.user, "roles", [])]
                if not free_eligible(
                    account_age_days=idade,
                    has_required_role=cfg.free_required_role_id in role_ids,
                    min_days=cfg.free_min_account_days,
                    required_role_id=cfg.free_required_role_id,
                ):
                    await interaction.response.send_message(
                        f"As {FREE_TOTAL} grátis exigem conta com ≥{cfg.free_min_account_days} dias"
                        + ("/cargo de verificação" if cfg.free_required_role_id else "")
                        + ". Comprar continua liberado no painel.",
                        ephemeral=True,
                    )
                    return
            kind = self.runtime.ledger.consume(uid)
            if kind is None:
                await interaction.response.send_message(
                    "Sem créditos e grátis esgotadas. Use [Comprar] no painel #comprar.", ephemeral=True
                )
                return
            self.runtime.ledger.record_query(uid, slug, True)
            await interaction.response.defer(ephemeral=True)
            payload = build_result_payload(
                entry, balance_label=self.runtime.balance_label(uid)
            )
            view = ResultView(self.runtime, slug, uid, 0, "all")
            thread = await _ensure_thread(self.runtime, interaction)
            destino = thread if thread is not None else interaction.channel
            msg = await destino.send(embed=_embed_from_payload(payload), view=view)  # type: ignore[union-attr]
            await interaction.followup.send(
                f"Consulta entregue ({'grátis' if kind == 'free' else 'paga com crédito'}): {msg.jump_url}",
                ephemeral=True,
            )

    class ApproveView(ui.View):
        def __init__(self, runtime: BotRuntime, tx_hash: str):
            super().__init__(timeout=None)
            self.runtime = runtime
            self.tx_hash = tx_hash
            b = ui.Button(
                label="Aprovar créditos",
                custom_id=f"approve:{tx_hash}"[:100],
                style=discord.ButtonStyle.success,
            )
            b.callback = self._on_approve  # type: ignore[method-assign]
            self.add_item(b)
            self.button = b

        async def _on_approve(self, interaction) -> None:
            if not self.runtime.is_operator(interaction.user.id):
                await interaction.response.send_message("Só o operador aprova pagamentos.", ephemeral=True)
                return
            ok = self.runtime.ledger.approve_payment(self.tx_hash)
            self.button.disabled = True
            texto = "✅ Pagamento aprovado e crédito lançado." if ok else "Já estava aprovado (nada lançado de novo)."
            try:
                await interaction.response.edit_message(content=texto, view=self)
            except Exception:
                await interaction.response.send_message(texto, ephemeral=True)

    class PaymentModal(ui.Modal, title="Já paguei — informar tx hash"):
        def __init__(self, runtime: BotRuntime, price: int, credits: int):
            super().__init__(timeout=None)
            self.runtime = runtime
            self.price = price
            self.credits = credits
            self.tx = ui.TextInput(
                label="Tx hash",
                placeholder="Cole o tx hash (obrigatório)",
                required=True,
                max_length=200,
            )
            self.add_item(self.tx)

        async def on_submit(self, interaction) -> None:
            uid = interaction.user.id
            tx = str(self.tx.value).strip()
            if not self.runtime.ledger.register_payment(tx, uid, self.price, self.credits):
                await interaction.response.send_message(
                    "Este tx hash já foi registrado (duplicado ignorado).", ephemeral=True
                )
                return
            cfg = self.runtime.config
            if cfg.log_channel_id:
                canal = interaction.client.get_channel(cfg.log_channel_id)
                if canal is not None:
                    emb = discord.Embed(
                        title="💸 Pagamento pendente de aprovação",
                        description=(
                            f"Usuário: <@{uid}>\nPacote: US$ {self.price} → {self.credits} créditos\n"
                            f"Tx: `{tx}`"
                        ),
                    )
                    await canal.send(embed=emb, view=ApproveView(self.runtime, tx))
            await interaction.response.send_message(
                f"Pagamento registrado como pendente. {cfg.approval_sla_text}", ephemeral=True
            )

    class PaidView(ui.View):
        def __init__(self, runtime: BotRuntime, price: int, credits: int):
            super().__init__(timeout=900)
            self.runtime = runtime
            self.price = price
            self.credits = credits
            b = ui.Button(label="Já paguei", custom_id=f"pay:{price}", style=discord.ButtonStyle.success)
            b.callback = self._on_paid  # type: ignore[method-assign]
            self.add_item(b)

        async def _on_paid(self, interaction) -> None:
            await interaction.response.send_modal(PaymentModal(self.runtime, self.price, self.credits))

    class PackSelectView(ui.View):
        def __init__(self, runtime: BotRuntime):
            super().__init__(timeout=None)
            self.runtime = runtime
            sel = ui.Select(
                custom_id="pack:0",
                placeholder="Escolha o pacote",
                options=[
                    discord.SelectOption(label=f"US$ {p} — {c} consultas", value=str(p))
                    for p, c in PACKS
                ],
            )
            sel.callback = self._on_pack  # type: ignore[method-assign]
            self.add_item(sel)

        async def _on_pack(self, interaction) -> None:
            price = int(interaction.data["values"][0])
            credits = dict(PACKS)[price]
            cfg = self.runtime.config
            emb = discord.Embed(
                title=f"Pacote US$ {price} — {credits} consultas",
                description=(
                    f"Rede: {cfg.wallet_network or '(configure WALLET_NETWORK)'}\n"
                    f"Endereço: `{cfg.wallet_address or '(configure WALLET_ADDRESS)'}`\n"
                    f"Envie exatamente US$ {price} e depois toque em Já paguei com o tx hash.\n"
                    f"{cfg.approval_sla_text}"
                ),
            )
            await interaction.response.send_message(embed=emb, view=PaidView(self.runtime, price, credits), ephemeral=True)

    class BuyPanelView(ui.View):
        def __init__(self, runtime: BotRuntime):
            super().__init__(timeout=None)
            self.runtime = runtime
            b1 = ui.Button(label="Ver pacotes", custom_id="bot:packs", style=discord.ButtonStyle.secondary)
            b1.callback = self._on_packs  # type: ignore[method-assign]
            b2 = ui.Button(label="Comprar", custom_id="bot:buy", style=discord.ButtonStyle.success)
            b2.callback = self._on_buy  # type: ignore[method-assign]
            b3 = ui.Button(label="Buscar campanha", custom_id="bot:search", style=discord.ButtonStyle.primary)
            b3.callback = self._on_search  # type: ignore[method-assign]
            for b in (b1, b2, b3):
                self.add_item(b)

        async def _on_packs(self, interaction) -> None:
            linhas = "\n".join(f"• US$ {p} → {c} consultas" for p, c in PACKS)
            await interaction.response.send_message(
                f"Pacotes:\n{linhas}\n• Grátis: {FREE_TOTAL} consultas completas (com links) por usuário.",
                ephemeral=True,
            )

        async def _on_buy(self, interaction) -> None:
            await interaction.response.send_message("Escolha o pacote:", view=PackSelectView(self.runtime), ephemeral=True)

        async def _on_search(self, interaction) -> None:
            await interaction.response.send_message(
                "Escolha a campanha (só as que têm clips agora):",
                view=CampaignSelectView(self.runtime, 0),
                ephemeral=True,
            )

    def panel_embed(runtime: BotRuntime) -> discord.Embed:
        return discord.Embed(title="🔎 Clipes das campanhas", description=runtime.panel_text())

    class ConsultaBot(discord.Client):
        def __init__(self, runtime: BotRuntime):
            intents = discord.Intents.default()  # sem Message Content (privilegiado)
            super().__init__(intents=intents)
            self.runtime = runtime
            self.tree = discord.app_commands.CommandTree(self)  # reservado; slash nao e a UX

        async def setup_hook(self) -> None:
            self.add_view(BuyPanelView(self.runtime))
            self.add_view(PackSelectView(self.runtime))
            total = len(self.runtime.shelf().available())
            for page in range(total_pages(total, SELECT_PAGE_SIZE)):
                self.add_view(CampaignSelectView(self.runtime, page))
            for pay in self.runtime.ledger.pending_payments():
                self.add_view(ApproveView(self.runtime, pay["tx_hash"]))

        async def on_ready(self) -> None:
            print(f"bot logado como {self.user} (guilds={len(self.guilds)})")
            cfg = self.runtime.config
            if cfg.post_panel_on_start and cfg.buy_channel_id:
                canal = self.get_channel(cfg.buy_channel_id)
                if canal is not None:
                    await canal.send(embed=panel_embed(self.runtime), view=BuyPanelView(self.runtime))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _check(shelf_root: Path, db_path: Path) -> dict:
    shelf = load_shelf(shelf_root)
    ledger = Ledger(db_path)
    avail = shelf.available()
    exemplo = build_result_payload(avail[0]) if avail else None
    return {
        "shelf_root": str(shelf_root),
        "campanhas_total": len(shelf),
        "campanhas_com_clips": len(avail),
        "erros_leitura": list(shelf.errors),
        "heartbeat": read_heartbeat(shelf_root),
        "heartbeat_stale": heartbeat_stale(shelf_root),
        "discord_lib": discord is not None,
        "exemplo_payload": exemplo,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Bot Discord de consulta (PRD bot-discord)")
    ap.add_argument("--check", action="store_true", help="valida shelf+ledger+payload sem Discord")
    ap.add_argument("--run", action="store_true", help="conecta no Discord (exige DISCORD_TOKEN)")
    ap.add_argument("--shelf", default=os.environ.get("SHELF_ROOT", "data/campaigns"))
    ap.add_argument("--db", default=os.environ.get("BOT_DB", "bot.db"))
    args = ap.parse_args(argv)

    cfg = BotConfig.from_env()
    runtime = BotRuntime(ledger=Ledger(args.db), shelf_root=Path(args.shelf), config=cfg)
    if args.check or not args.run:
        print(json.dumps(_check(runtime.shelf_root, Path(args.db)), ensure_ascii=False, indent=2))
        return 0
    if discord is None:
        raise SystemExit("discord.py ausente: instale com `pip install -e .[bot]`")
    if not cfg.token:
        raise SystemExit("DISCORD_TOKEN ausente no ambiente (nunca cole token no chat/repo)")
    try:
        ConsultaBot(runtime).run(cfg.token)  # type: ignore[name-defined]
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
