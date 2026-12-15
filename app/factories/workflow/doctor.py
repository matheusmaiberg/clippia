"""Doctor barato do workflow (só `core` + disco, sem ffmpeg/rede e sem importar factories —
a grade G94/G97 do workflow manda): refs de câmera existentes, receita do swarm resolvível
no disco e episódio presente. Roda no `workflow status`, antes de alocar id/pasta."""
from __future__ import annotations

import json
from pathlib import Path


def _refs_faltantes(c) -> list[str]:
    cam_dir = getattr(c, "cameras", None)
    if cam_dir is None:
        return []
    cfg_path = cam_dir / "cameras.json"
    if not cfg_path.exists():
        return []
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return ["cameras.json (ilegível)"]
    if not isinstance(cfg, dict):
        return ["cameras.json (ilegível)"]
    return [str(v.get("ref") or f"{k}.ref") for k, v in cfg.items()
            if not isinstance(v, dict) or not v.get("ref") or not (cam_dir / str(v["ref"])).exists()]


def verificar(c, ep: str) -> list[dict]:
    out: list[dict] = []
    try:
        falt = _refs_faltantes(c)
    except Exception as e:                                   # doctor nunca derruba o status
        falt = []
        out.append({"codigo": "camera_check_falhou", "erro": f"{type(e).__name__}: {str(e)[:160]}"})
    if falt:
        out.append({"codigo": "camera_refs_faltantes", "arquivos": falt,
                    "acao": f"forneça os refs em {getattr(c, 'cameras', '?')} ou monte com --no-camera (`clippia swarm make ... --no-camera`); sem isso o render fica bloqueado"})
    receita = Path(__file__).parent.parent / "edit" / "recipes" / "podcasts" / "simple" / "plus" / "recipe.json"
    if not receita.exists():
        out.append({"codigo": "receita_irresoluvel", "receita": "podcasts/cheio/limpa",
                    "acao": f"corrija a receita (esperado em {receita}) antes de `workflow make`"})
    if not ep:
        out.append({"codigo": "episodio_vazio", "acao": "informe --episode <id>"})
    return out
