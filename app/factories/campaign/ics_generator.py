"""Generate ICS (iCalendar) from TrackingData — valida com icalendar."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import Optional
from icalendar import Calendar, Event
from core.timeparse import parse_iso
from .models import TrackingData, ClipEntry, PlatformPost, GlobalConfig


def generate_ics(data: TrackingData, campaign_name: str) -> str:
    """Gera ICS string válido (RFC 5545)."""
    cal = Calendar()
    cal.add('prodid', '-//Clippia//Campaign Tracking//EN')
    cal.add('version', '2.0')
    cal.add('calscale', 'GREGORIAN')
    cal.add('method', 'PUBLISH')
    cal.add('x-wr-calname', f'{campaign_name} - Publicações')
    cal.add('x-wr-timezone', data.global_config.timezone_default)
    
    # Evento "Campanha Iniciada" - primeiro post de qualquer plataforma
    first_post = _find_first_post(data)
    if first_post:
        ev = _make_campaign_started_event(first_post, data.global_config.timezone_default, campaign_name)
        cal.add_component(ev)
    
    # Eventos por publicação
    for clip in data.clips:
        for pub in clip.publicacoes:
            if pub.status not in ('posted', 'scheduled'):
                continue
            if not pub.datetime_post:
                continue
            ev = _make_publication_event(clip, pub, data.global_config)
            cal.add_component(ev)
    
    # Validar com icalendar
    ics_bytes = cal.to_ical()
    # Re-parse para validar
    Calendar.from_ical(ics_bytes)
    ics_str = ics_bytes.decode('utf-8')
    
    # Validar estrutura RFC 5545 adicional
    _validate_ics_structure(ics_str)
    
    return ics_str


def _validate_ics_structure(ics_str: str) -> None:
    """Valida estrutura adicional do ICS (RFC 5545 + boas práticas)."""
    from icalendar import Calendar
    cal = Calendar.from_ical(ics_str)
    
    # Verificar se tem pelo menos um VEVENT
    events = [c for c in cal.subcomponents if c.name == "VEVENT"]
    if not events:
        raise ValueError("ICS deve conter pelo menos um VEVENT")
    
    for ev in events:
        # UID obrigatório
        if not ev.get('uid'):
            raise ValueError("VEVENT deve ter UID")
        
        # DTSTART obrigatório
        if not ev.get('dtstart'):
            raise ValueError("VEVENT deve ter DTSTART")
        
        # DTEND deve existir e ser > DTSTART
        dtstart = ev.get('dtstart').dt
        dtend = ev.get('dtend')
        if dtend:
            dtend_dt = dtend.dt
            if dtend_dt <= dtstart:
                raise ValueError("DTEND deve ser posterior a DTSTART")
        
        # TRANSPARENT para eventos instantâneos
        if ev.get('transp') and str(ev.get('transp')).upper() != 'TRANSPARENT':
            pass  # warning only
        
        # SEQUENCE se presente deve ser int >= 0
        seq = ev.get('sequence')
        if seq is not None:
            try:
                seq_int = int(seq)
                if seq_int < 0:
                    raise ValueError("SEQUENCE deve ser >= 0")
            except (ValueError, TypeError):
                raise ValueError("SEQUENCE deve ser inteiro >= 0")


def validate_ics_file(ics_path) -> list[str]:
    """Valida arquivo ICS; retorna lista de erros (vazio = ok)."""
    try:
        content = ics_path.read_text(encoding='utf-8')
        _validate_ics_structure(content)
        return []
    except Exception as e:
        return [str(e)]


def _find_first_post(data: TrackingData) -> Optional[tuple[ClipEntry, PlatformPost]]:
    """Encontra o primeiro post cronologicamente."""
    first = None
    first_dt = None
    for clip in data.clips:
        for pub in clip.publicacoes:
            if pub.status in ('posted', 'scheduled') and pub.datetime_post:
                dt = parse_iso(pub.datetime_post, naive="local")
                if dt is None:
                    continue
                if first_dt is None or dt < first_dt:
                    first_dt = dt
                    first = (clip, pub)
    return first


def _make_campaign_started_event(first: tuple[ClipEntry, PlatformPost], tz_default: str, campaign_name: str) -> Event:
    clip, pub = first
    dt = parse_iso(pub.datetime_post, naive="local")
    if dt is None:
        raise ValueError(f"datetime_post inválido: {pub.datetime_post!r}")
    # Converter para UTC para evitar TZID inválido (icalendar serializa timezone local como TZID não-IANA)
    dt_utc = dt.astimezone(timezone.utc)
    ev = Event()
    ev.add('uid', f'campaign-started-{campaign_name.lower().replace(" ", "-")}@clippia')
    ev.add('dtstamp', datetime.now(timezone.utc))
    ev.add('dtstart', dt_utc)
    ev.add('summary', f'🎬 Campanha Iniciada: {clip.titulo}')
    ev.add('description', f'Primeiro post: {pub.plataforma}\nClipe: {clip.clip_id}')
    ev.add('status', 'CONFIRMED')
    return ev


def _make_publication_event(clip: ClipEntry, pub: PlatformPost, gc: GlobalConfig) -> Event:
    """Cria VEVENT para uma publicação."""
    dt_local = parse_iso(pub.datetime_post, naive="local")
    if dt_local is None:
        raise ValueError(f"datetime_post inválido: {pub.datetime_post!r}")
    dt_utc = dt_local.astimezone(timezone.utc)
    dt_end = dt_utc + timedelta(minutes=15)
    
    ev = Event()
    # UID: C{clip}-{platform}-{date}-{seq}@clippia
    date_str = dt_local.strftime('%Y%m%d')
    ev.add('uid', f'{clip.clip_id}-{pub.plataforma}-{date_str}-{pub.seq}@clippia')
    ev.add('dtstamp', datetime.now(timezone.utc))
    ev.add('dtstart', dt_utc)
    ev.add('dtend', dt_end)
    ev.add('transp', 'TRANSPARENT')
    ev.add('sequence', pub.seq - 1)  # 0 = primeiro post
    ev.add('summary', f'[{clip.clip_id}] {pub.plataforma.title()} — {pub.views:,} views — ${pub.earnings:.2f}')
    ev.add('url', pub.url_post)
    ev.add('categories', pub.plataforma.upper())
    ev.add('status', 'CONFIRMED' if pub.status in ('posted', 'scheduled') else 'TENTATIVE')
    
    desc_lines = [
        f'Clipe: {clip.clip_id} ({clip.titulo})',
        f'Momento: {clip.momento}',
        f'Plataforma: {pub.plataforma}',
        f'Views: {pub.views:,}',
        f'Earnings: ${pub.earnings:.2f}',
        f'RPM: ${gc.rpm_defaults.get(pub.plataforma, 2.0):.2f}/1K',
    ]
    if pub.cloud_url:
        desc_lines.append(f'Cloud URL: {pub.cloud_url}')
    desc_lines.append(f'Post: {pub.url_post}')
    ev.add('description', '\n'.join(desc_lines))
    return ev