"""Pipeline de postagem em fases via comando (clippia post-job).

Fases: discover -> upload -> details -> checks -> publish -> verify -> submit.
Cada fase lê/grava o estado em .clippia/post/<CLIP>/job.json (escrita atômica),
é retomável (pula o que já tem prova) e falha nomeada, nunca silenciosa.
O driving fino de upload/publicação roda no agente MCP browse (browser
explícito); este módulo é a máquina de estados + CLI que o agente chama.

Confiabilidade máxima:
- discover casa rascunhos/publicados por título (e janela de tempo) no Studio
  antes de qualquer upload: nunca reenvia o que já existe.
- upload bloqueia arquivos >5MiB (limite da ponte browse) com erro nomeado.
- submit no CR só roda com URL verificada (verify) e dentro de 30min.
- --dry-run não escreve estado nem chama a ponte.
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

PHASES = ["discover", "upload", "details", "checks", "publish", "verify", "submit"]
JOB_SCHEMA = "post-job/1"
UPLOAD_LIMIT_BYTES = 5 * 1024 * 1024
SUBMIT_WINDOW_SECONDS = 30 * 60

# --- relógio injetável (testes controlam o tempo) ----------------------------

def _now_ts() -> float:
    return time.time()


def _now_iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or _now_ts(), tz=timezone.utc).isoformat(timespec="seconds")


def _parse_iso(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# --- estado (atômico, um JSON por clipe) --------------------------------------

def job_path(state_dir: Path, clip: str) -> Path:
    return state_dir / clip.upper().replace("/", "_") / "job.json"


def load_job(state_dir: Path, clip: str) -> dict:
    p = job_path(state_dir, clip)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {
        "schema": JOB_SCHEMA,
        "clip": clip,
        "created_at": _now_iso(),
        "platforms": {},
    }


def save_job(state_dir: Path, job: dict) -> Path:
    p = job_path(state_dir, job["clip"])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)
    return p


def _platform(job: dict, platform: str) -> dict:
    return job.setdefault("platforms", {}).setdefault(platform, {"phases": {}})


def phase_done(job: dict, platform: str, phase: str) -> bool:
    return _platform(job, platform)["phases"].get(phase, {}).get("state") == "done"


def mark_phase(job: dict, platform: str, phase: str, state: str = "done", note: str = "") -> dict:
    _platform(job, platform)["phases"][phase] = {
        "state": state, "at": _now_iso(), "note": note[:500],
    }
    return job


def set_platform_field(job: dict, platform: str, key: str, value) -> dict:
    _platform(job, platform)[key] = value
    return job


# --- núcleo puro (testável sem ponte) -----------------------------------------

def discover_match(videos: list[dict], expected_title: str, *,
                   handle: str | None = None, now_ts: float | None = None,
                   window_seconds: int = 48 * 3600) -> dict | None:
    """Casa um vídeo existente (rascunho ou publicado) pelo título.

    Compara normalizado (minúsculas, espaços) e exige título igual; se vários,
    prefere o mais recente dentro da janela. Retorna o match ou None.
    """
    def norm(s: str) -> str:
        return re.sub(r"\s+", " ", (s or "").strip().lower())

    want = norm(expected_title)
    if not want:
        return None
    now = now_ts or _now_ts()
    matches = []
    for v in videos:
        if norm(v.get("title", "")) != want:
            continue
        uploaded = _parse_iso(v.get("uploaded_at"))
        if uploaded is not None and now - uploaded > window_seconds:
            continue
        matches.append(v)
    if not matches:
        return None
    matches.sort(key=lambda v: _parse_iso(v.get("uploaded_at")) or 0, reverse=True)
    return matches[0]


def upload_blocker(mp4: Path) -> str | None:
    """Bloqueio nomeado antes de tentar o upload (sem tocar na ponte)."""
    if not mp4.exists():
        return f"mp4 ausente: {mp4}"
    size = mp4.stat().st_size
    if size > UPLOAD_LIMIT_BYTES:
        return (
            f"arquivo {size / (1024 * 1024):.1f}MiB excede o limite da ponte browse "
            f"({UPLOAD_LIMIT_BYTES // (1024 * 1024)}MiB): publicar via Postiz ou reduzir "
            f"o arquivo; nenhum upload tentado"
        )
    return None


def submit_gate(job: dict, platform: str, *, now_ts: float | None = None) -> str | None:
    """None = liberado; senão o motivo do bloqueio do submit no CR."""
    p = _platform(job, platform)
    if not phase_done(job, platform, "verify"):
        return "verify não concluído: URL viva ainda não conferida"
    if not p.get("url"):
        return "url viva ausente no estado"
    published = _parse_iso(p.get("published_at"))
    now = now_ts or _now_ts()
    if published is not None and now - published > SUBMIT_WINDOW_SECONDS:
        return (
            f"janela de 30min do CR expirada ({int(now - published)}s desde a "
            f"publicação); submeter manualmente com aceite registrado"
        )
    return None


def next_phase(job: dict, platform: str) -> str | None:
    for phase in PHASES:
        if not phase_done(job, platform, phase):
            return phase
    return None


# --- CLI -----------------------------------------------------------------------

def _clip_id(raw: str) -> str:
    m = re.search(r"(\d+)", raw)
    return f"C{int(m.group(1)):03d}" if m else raw.upper()


def _fmt_job(job: dict) -> str:
    lines = [f"job {job['clip']} ({job.get('schema')}) criado em {job.get('created_at')}"]
    for platform, p in sorted(job.get("platforms", {}).items()):
        done = [ph for ph in PHASES if p.get("phases", {}).get(ph, {}).get("state") == "done"]
        pend = [ph for ph in PHASES if ph not in done]
        lines.append(
            f"{platform}: url={p.get('url', '-')} video_id={p.get('video_id', '-')} "
            f"feito={','.join(done) or '-'} pendente={','.join(pend) or '-'}"
        )
        for ph in PHASES:
            st = p.get("phases", {}).get(ph)
            if st and st.get("state") != "done":
                lines.append(f"  {ph}: {st['state']} ({st.get('note', '')[:120]})")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    import argparse

    from core import settings as _settings
    from core.paths import Campaign

    ap = argparse.ArgumentParser(prog="clippia post-job", description=__doc__)
    ap.add_argument("--campaign", default="kazlic")
    ap.add_argument("--clip", required=True)
    ap.add_argument("--phase", choices=PHASES + ["status"], default="status")
    ap.add_argument("--platform", default="youtube")
    ap.add_argument("--dry-run", action="store_true", help="não escreve estado nem chama a ponte")
    ap.add_argument("--url", default="", help="URL viva (verify/submit)")
    ap.add_argument("--video-id", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--state-dir", default="", help="override de testes (default: .clippia/post da campanha)")
    args = ap.parse_args(argv)

    clip = _clip_id(args.clip)
    if args.state_dir:
        state_dir = Path(args.state_dir)
    else:
        root = Campaign.find(args.campaign).root
        state_dir = root / ".clippia" / "post"
    job = load_job(state_dir, clip)

    if args.phase == "status":
        print(_fmt_job(job))
        return 0

    if args.phase == "submit":
        if args.dry_run:
            print(f"[dry-run] submit {args.platform}: gate={submit_gate(job, args.platform) or 'liberado'}")
            return 0
        gate = submit_gate(job, args.platform)
        if gate:
            print(f"BLOQUEADO submit {args.platform}: {gate}")
            return 1
        print("submit: use `clippia post --campaign ... --mark-submitted` (perfil CR) "
              "ou o executor browse; este comando só valida o gate.")
        return 0

    profiles = _settings.load().campaigns.posting_profiles.get(args.campaign, {})
    handles = profiles.get("handles", {})

    if args.phase == "discover":
        print("[discover] o driving fino (listar o canal) roda no agente MCP browse; "
              "passe --video-id/--url do match para registrar:")
        print("  clippia post-job --phase discover --video-id <id> --url <url>")
        if args.dry_run:
            print(f"[dry-run] discover {args.platform}: nenhuma escrita")
            return 0
        if args.video_id:
            set_platform_field(job, args.platform, "video_id", args.video_id)
        if args.url:
            set_platform_field(job, args.platform, "url", args.url)
        if args.video_id or args.url:
            mark_phase(job, args.platform, "discover", note="match registrado pelo agente")
            save_job(state_dir, job)
        print(_fmt_job(job))
        return 0

    if args.phase == "upload":
        mp4s = sorted((Campaign.find(args.campaign).root / "cortes").glob(f"{clip[1:]}/{clip[1:]}.mp4")) \
            or sorted((Campaign.find(args.campaign).root / "cortes").glob(f"*/{clip[1:]}.mp4"))
        mp4 = mp4s[0] if mp4s else None
        blocker = upload_blocker(mp4) if mp4 else f"mp4 de {clip} não encontrado em cortes/"
        print(f"[upload] {args.platform} handle={handles.get(args.platform, '?')} mp4={mp4}")
        if blocker:
            print(f"BLOQUEADO upload: {blocker}")
            if not args.dry_run:
                mark_phase(job, args.platform, "upload", state="blocked", note=blocker)
                save_job(state_dir, job)
            return 1
        print("[upload] driving fino no agente MCP browse (browser explícito + files.upload); "
              "após concluir, registre com --video-id/--url na fase discover/verify.")
        if args.dry_run:
            print("[dry-run] nenhuma escrita")
            return 0
        return 0

    # details/checks/publish/verify: registro de prova pelo agente executor
    if args.dry_run:
        print(f"[dry-run] {args.phase} {args.platform}: nenhuma escrita")
        return 0
    if args.url:
        set_platform_field(job, args.platform, "url", args.url)
    if args.video_id:
        set_platform_field(job, args.platform, "video_id", args.video_id)
    if args.phase == "publish":
        set_platform_field(job, args.platform, "published_at", _now_iso())
    mark_phase(job, args.platform, args.phase, note=args.title or "registrado pelo agente")
    save_job(state_dir, job)
    print(_fmt_job(job))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
