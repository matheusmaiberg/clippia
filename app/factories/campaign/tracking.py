"""TrackingFile: load/save/add/update/validate tracking.md (schema tracking/1)."""
from __future__ import annotations
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from markdown_it import MarkdownIt
from markdown_it import presets

from core import atomicio
from core import paths as core_paths
from core.cliplayout import is_valid_clip_ref
from core.timeparse import parse_iso
from .models import GlobalConfig, PlatformPost, ClipEntry, TrackingData


class TrackingFile:
    """Manipula tracking.md com parse/render via markdown-it-py + atomic write."""

    PLATAFORMAS_VALIDAS = ("tiktok", "instagram", "youtube", "x", "facebook")
    # draft = rascunho criado no Postiz (post-send --draft): NÃO conta como postado
    # (summary/missing/ics só olham posted+scheduled) e não exige URL pública.
    STATUS_VALIDOS = ("posted", "scheduled", "planned", "draft")

    @classmethod
    def create(cls, campaign: core_paths.Campaign) -> "TrackingFile":
        """TrackingFile pronto p/ escrita: carrega o tracking.md existente ou o
        inicializa com os MESMOS defaults do `campaign-tracking init`
        (fonte única — cmd_init e o post-send reusam daqui, sem duplicar).
        Ponto de integração Content Rewards (futuro, fora de escopo aqui): depois
        que o Postiz publica, o vínculo p/ submeter o link é
        tracking (clip+plataforma, status posted) -> postiz_id -> releaseURL do
        servidor; um submitter de CR leria `url_post`/`postiz_id` deste arquivo
        pós-publicação (releaseURL entra em url_post via update)."""
        tf = cls(campaign)
        if tf.path.exists():
            tf.load()
            return tf
        tf.path.parent.mkdir(parents=True, exist_ok=True)
        gc = GlobalConfig(
            campanha=campaign.name,
            influenciador=getattr(campaign, "influenciador", "") or "unknown",
            criado_em=datetime.now().date().isoformat(),
            atualizado_em=datetime.now().isoformat(timespec="seconds"),
            pasta_base=str(campaign.root),
        )
        tf.data = TrackingData(global_config=gc, clips=[])
        tf.save()
        return tf

    def __init__(self, campaign: core_paths.Campaign):
        self.campaign = campaign
        self.path = campaign.tracking_path
        # Use gfm_like preset with linkify disabled for proper table parsing
        config = presets.gfm_like().make()
        config['options']['linkify'] = False
        self._md = MarkdownIt(config)
        self.data: Optional[TrackingData] = None
    
    def load(self) -> TrackingData:
        """Carrega e parseia tracking.md"""
        if not self.path.exists():
            raise FileNotFoundError(f"tracking.md não existe: {self.path}")
        content = self.path.read_text(encoding="utf-8")
        self.data = self._parse(content)
        return self.data
    
    def save(self, data: Optional[TrackingData] = None) -> None:
        """Salva tracking.md com atomic write (.tmp + rename)"""
        data = data or self.data
        if data is None:
            raise ValueError("Nenhum dado para salvar")
        data.global_config.atualizado_em = datetime.now().isoformat(timespec="seconds")
        content = self._render(data)
        atomicio.write_text(self.path, content)  # atomic write via core.atomicio

    def _parse(self, content: str) -> TrackingData:
        """Parseia markdown + YAML front-matter + tabelas"""
        # 1. Extrai front-matter YAML
        fm_match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
        if not fm_match:
            raise ValueError("Front-matter YAML obrigatório no tracking.md")
        import yaml
        fm = yaml.safe_load(fm_match.group(1))
        global_config = GlobalConfig(**fm)

        # 2. Parseia seções C## via markdown-it
        tokens = self._md.parse(content[fm_match.end():])
        clips = []
        current_clip: Optional[ClipEntry] = None
        in_table = False
        in_thead = False
        in_tbody = False
        table_headers = []
        current_row = []
        table_rows = []

        for i, token in enumerate(tokens):
            # Table parsing - track state by token types (must come before generic inline check)
            if token.type == "table_open":
                in_table = True
                table_headers = []
                table_rows = []
                continue

            if token.type == "table_close":
                in_table = False
                # Processar tabela
                if current_clip and table_headers and table_rows:
                    for row in table_rows:
                        pub = self._parse_table_row(table_headers, row)
                        if pub:
                            current_clip.publicacoes.append(pub)
                continue

            if in_table and token.type == "thead_open":
                in_thead = True
                continue

            if in_table and token.type == "thead_close":
                in_thead = False
                continue

            if in_table and token.type == "tbody_open":
                in_tbody = True
                continue

            if in_table and token.type == "tbody_close":
                in_tbody = False
                continue

            if in_table and in_thead and token.type == "th_open":
                continue

            if in_table and in_thead and token.type == "th_close":
                continue

            if in_table and in_thead and token.type == "inline":
                table_headers.append(token.content)
                continue

            if in_table and in_tbody and token.type == "td_open":
                continue

            if in_table and in_tbody and token.type == "td_close":
                continue

            if in_table and in_tbody and token.type == "inline":
                current_row.append(token.content)
                continue

            if in_table and in_tbody and token.type == "tr_close":
                if current_row:
                    table_rows.append(current_row)
                    current_row = []
                continue

            if token.type == "heading_open" and token.tag == "h2":
                # Nova seção C##
                if current_clip:
                    clips.append(current_clip)
                # Próximo token inline tem o texto
                if i + 1 < len(tokens) and tokens[i + 1].type == "inline":
                    heading_text = tokens[i + 1].content
                    # Formato: "C14 — Título"
                    match = re.match(r"^(C\d+)\s*—\s*(.+)$", heading_text)
                    if match:
                        clip_id, titulo = match.groups()
                    else:
                        # Fallback: apenas o ID
                        clip_match = re.match(r"^(C\d+)", heading_text)
                        clip_id = clip_match.group(1) if clip_match else heading_text
                        titulo = heading_text
                    current_clip = ClipEntry(clip_id=clip_id, titulo=titulo)
                continue

            if token.type == "paragraph_open":
                # Pode conter "Momento:", "Descrição:", "Arquivos:"
                continue

            if token.type == "inline" and current_clip:
                text = token.content
                if text.startswith("**Momento:**"):
                    current_clip.momento = text.replace("**Momento:**", "").strip()
                elif text.startswith("**Descrição:**"):
                    current_clip.descricao = text.replace("**Descrição:**", "").strip()
                elif text.startswith("- "):
                    # Arquivos: "- MP4: `cortes/C14/split-cards-a.mp4`"
                    match = re.match(r"-\s*(\w+):\s*`([^`]+)`", text)
                    if match:
                        key, value = match.groups()
                        current_clip.arquivos[key] = value
                continue

        if current_clip:
            clips.append(current_clip)

        return TrackingData(global_config=global_config, clips=clips)

    def _parse_table_row(self, headers: list[str], cells: list[str]) -> Optional[PlatformPost]:
        """Converte linha da tabela em PlatformPost"""
        if len(cells) < len(headers):
            # Preencher células faltantes
            cells = cells + [""] * (len(headers) - len(cells))
        row_dict = dict(zip(headers, cells))

        # Mapear cabeçalhos esperados
        plataforma = row_dict.get("Plataforma", "").strip().lower()
        if not plataforma:
            return None

        status = row_dict.get("Status", "").strip().lower()
        # Coluna Postiz ID: ausente em arquivos antigos -> "" (retrocompatibilidade).
        postiz_id = row_dict.get("Postiz ID", "").strip()
        url_post = row_dict.get("URL Post", "").strip()
        datetime_post = row_dict.get("Data/Hora Post (ISO 8601)", "").strip()
        views_str = row_dict.get("Views", "0").strip()
        earnings_str = row_dict.get("Earnings (USD)", "0").strip()
        seq_str = row_dict.get("Seq", "0").strip()
        cloud_url = row_dict.get("Cloud URL", "").strip()
        obs = row_dict.get("Obs", "").strip()

        try:
            views = int(views_str) if views_str else 0
        except ValueError:
            views = 0
        try:
            earnings = float(earnings_str) if earnings_str else 0.0
        except ValueError:
            earnings = 0.0
        try:
            seq = int(seq_str) if seq_str else 0
        except ValueError:
            seq = 0

        return PlatformPost(
            plataforma=plataforma,
            status=status,
            postiz_id=postiz_id,
            url_post=url_post,
            datetime_post=datetime_post,
            views=views,
            earnings=earnings,
            seq=seq,
            cloud_url=cloud_url,
            obs=obs,
        )

    def _render(self, data: TrackingData) -> str:
        """Renderiza TrackingData para markdown"""
        import yaml
        lines = ["---", yaml.dump(data.global_config.__dict__, allow_unicode=True, sort_keys=False).rstrip(), "---", ""]

        for clip in data.clips:
            lines.append(f"## {clip.clip_id} — {clip.titulo}")
            lines.append("")
            if clip.momento:
                lines.append(f"**Momento:** {clip.momento}")
            if clip.descricao:
                lines.append(f"**Descrição:** {clip.descricao}")
            if clip.arquivos:
                lines.append("**Arquivos:**")
                for k, v in clip.arquivos.items():
                    lines.append(f"- {k}: `{v}`")
            lines.append("")
            lines.append("**Publicações:**")
            lines.append("")
            # Tabela markdown
            lines.append("| Plataforma | Status | URL Post | Data/Hora Post (ISO 8601) | Views | Earnings (USD) | Seq | Postiz ID | Cloud URL | Obs |")
            lines.append("|---|---|---|---|---|---|---|---|---|---|")
            for pub in clip.publicacoes:
                lines.append(f"| {pub.plataforma} | {pub.status} | {pub.url_post} | {pub.datetime_post} | {pub.views} | {pub.earnings:.2f} | {pub.seq} | {pub.postiz_id} | {pub.cloud_url} | {pub.obs} |")
            lines.append("")
            if clip.metricas_agregadas:
                lines.append("**Métricas Agregadas:**")
                for k, v in clip.metricas_agregadas.items():
                    lines.append(f"- {k}: {v}")
                lines.append("")

        return "\n".join(lines)

    def add_publicacao(self, clip_id: str, pub: PlatformPost) -> None:
        """Adiciona/atualiza publicação no clipe (auto-incrementa seq se repost)"""
        if self.data is None:
            self.load()
        # Buscar clip
        clip = next((c for c in self.data.clips if c.clip_id == clip_id), None)
        if clip is None:
            raise ValueError(f"Clipe {clip_id} não encontrado no tracking")
        # Validar
        if pub.plataforma not in self.PLATAFORMAS_VALIDAS:
            raise ValueError(f"Plataforma inválida: {pub.plataforma}")
        if pub.status not in self.STATUS_VALIDOS:
            raise ValueError(f"Status inválido: {pub.status}")
        if pub.status in ("posted", "scheduled") and not pub.datetime_post:
            raise ValueError(f"datetime_post obrigatório para status {pub.status}")
        same_platform = [p for p in clip.publicacoes if p.plataforma == pub.plataforma]
        if pub.postiz_id:
            # Postiz: a mesma postiz_id já registrada = re-run idempotente (não duplica).
            if any(p.postiz_id == pub.postiz_id for p in clip.publicacoes):
                return
            # Post novo no servidor (--again): entrada NOVA com seq seguinte,
            # preservando a anterior (histórico draft -> scheduled/posted/repost).
            pub.seq = (max(p.seq for p in same_platform) + 1) if same_platform else 1
            clip.publicacoes.append(pub)
            self.save()
            return
        # Sem postiz_id (CLI manual legado): uma linha por plataforma, substitui a anterior.
        existing = same_platform[0] if same_platform else None
        if existing:
            # Update: incrementa seq se posted/scheduled
            if pub.status in ("posted", "scheduled"):
                pub.seq = existing.seq + 1
            else:
                pub.seq = existing.seq
            # Substitui a primeira linha da plataforma
            idx = clip.publicacoes.index(existing)
            clip.publicacoes[idx] = pub
        else:
            # Novo: seq = 1 se posted/scheduled, 0 se planned/draft sem vínculo Postiz
            pub.seq = 1 if pub.status in ("posted", "scheduled") else 0
            clip.publicacoes.append(pub)
        self.save()

    def update_metricas(self, clip_id: str, plataforma: str, views: int = None, earnings: float = None,
                        postiz_id: str = None, url_post: str = None, status: str = None,
                        datetime_post: str = None) -> None:
        """Atualiza uma publicação existente (métricas e, opcionalmente, o vínculo
        Postiz: postiz_id/url_post/status — é por aqui que a releaseURL entra em
        url_post quando o Postiz publica um draft, p/ o futuro submitter de CR)."""
        if self.data is None:
            self.load()
        clip = next((c for c in self.data.clips if c.clip_id == clip_id), None)
        if clip is None:
            raise ValueError(f"Clipe {clip_id} não encontrado")
        candidates = [p for p in clip.publicacoes if p.plataforma == plataforma]
        if not candidates:
            raise ValueError(f"Publicação {plataforma} não encontrada no clipe {clip_id}")
        pub = None
        if postiz_id:
            pub = next((p for p in candidates if p.postiz_id == postiz_id), None)
        if pub is None:  # sem vínculo (ou id ainda não gravado): a mais recente da plataforma
            pub = candidates[-1]
        if views is not None:
            pub.views = views
        if earnings is not None:
            pub.earnings = earnings
        if postiz_id is not None:
            pub.postiz_id = postiz_id
        if url_post is not None:
            pub.url_post = url_post
        if status is not None:
            if status not in self.STATUS_VALIDOS:
                raise ValueError(f"Status inválido: {status}")
            pub.status = status
        if datetime_post is not None:
            pub.datetime_post = datetime_post
        self.save()

    def validate(self) -> list[str]:
        """Valida tracking.md completo; retorna lista de erros (vazio = ok)"""
        errors = []
        if self.data is None:
            self.load()
        # Front-matter
        gc = self.data.global_config
        if not gc.campanha:
            errors.append("global_config.campanha obrigatório")
        if not gc.influenciador:
            errors.append("global_config.influenciador obrigatório")
        # Clips
        for clip in self.data.clips:
            if not is_valid_clip_ref(clip.clip_id):
                errors.append(f"clip_id inválido: {clip.clip_id} (esperado C01, 1, 001, '001 Título', etc.)")
            for pub in clip.publicacoes:
                if pub.plataforma not in self.PLATAFORMAS_VALIDAS:
                    errors.append(f"Clipe {clip.clip_id}: plataforma inválida {pub.plataforma}")
                if pub.status not in self.STATUS_VALIDOS:
                    errors.append(f"Clipe {clip.clip_id}: status inválido {pub.status}")
                # URL pública só existe depois de publicado: posted exige; scheduled
                # (agendado no Postiz, releaseURL null até publicar) e draft/planned não.
                if pub.status == "posted" and not pub.url_post:
                    errors.append(f"Clipe {clip.clip_id} {pub.plataforma}: URL obrigatória para {pub.status}")
                if pub.status in ("posted", "scheduled") and not pub.datetime_post:
                    errors.append(f"Clipe {clip.clip_id} {pub.plataforma}: datetime_post obrigatório para {pub.status}")
                # Validar ISO 8601 com offset (naive tolerado, como antes: só o formato importa)
                if pub.datetime_post:
                    if parse_iso(pub.datetime_post, naive="utc") is None:
                        errors.append(f"Clipe {clip.clip_id} {pub.plataforma}: datetime_post formato inválido (esperado ISO 8601 com offset)")
                if pub.views < 0:
                    errors.append(f"Clipe {clip.clip_id} {pub.plataforma}: views não pode ser negativo")
                if pub.earnings < 0:
                    errors.append(f"Clipe {clip.clip_id} {pub.plataforma}: earnings não pode ser negativo")
        return errors