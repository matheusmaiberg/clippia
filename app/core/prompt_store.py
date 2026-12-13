"""Carregador ÚNICO de prompts (app/prompts/<id>_v<N>.md). Nenhum prompt longo mora em código fora de app/prompts/.

Metadados (id, version, task, inputs, output_schema): frontmatter simples `---` ... `---` no topo do arquivo; para os prompts
antigos que não podem mudar um byte (moments_v1.md) valem os de `app/prompts/index.json`. O sha1 é do TEXTO devolvido (corpo sem frontmatter).
"""
from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .hashing import sha1_bytes

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"
APP_DIR = PROMPTS_DIR.parent
FILE_RE = re.compile(r"^([a-z0-9_]+)_v(\d+)\.md$")
META_FIELDS = ("id", "version", "task", "output_schema")
PLACEHOLDER = re.compile(r"\{([A-Z][A-Z0-9_]*)\}")
GLOBAL_NAMES = ("DUR_MIN", "DUR_MAX", "HOOK_MAX", "DUR_RULE")     # variáveis GLOBAIS: valem em todo prompt sem constar em `inputs` (fonte única: core/contracts + dur_rule_v1.md)


def _fmt(x: float) -> str:
    return f"{x:g}"


def _banda(c) -> tuple[float, float, float]:
    """Banda de duração: a da CAMPANHA (`campaign_cfg.banda_dur`, fonte única) ou o contrato global."""
    if c is None:
        from .contracts import DUR_MAX, DUR_MIN
        return (DUR_MIN, DUR_MAX, DUR_MAX)
    from .campaign_cfg import banda_dur
    return banda_dur(c)


def global_vars(c=None, _depth: int = 0) -> dict[str, str]:
    """Janela de duração e limite de gancho, SEMPRE de core/contracts + da banda da CAMPANHA (nunca hardcode
    nos .md); DUR_RULE = parágrafo único de dur_rule_v2.md. Sem campanha (`c=None`) vale o contrato global."""
    from .contracts import HOOK_MAX_S
    lo, hi, _alvo = _banda(c)
    nums = {"DUR_MIN": _fmt(lo), "DUR_MAX": _fmt(hi), "HOOK_MAX": _fmt(HOOK_MAX_S)}
    if _depth == 0:
        nums["DUR_RULE"] = load("dur_rule").render(c=c)
    return nums


def globals_fingerprint(c=None) -> dict:
    """Entra no fingerprint das fases: mudou a janela (banda da campanha) ou o texto da regra de duração, as fases que usam prompt rodam de novo."""
    g = global_vars(c)
    return {"vars": g, "dur_rule_sha1": load("dur_rule").sha1}


@dataclass(frozen=True)
class Prompt:
    id: str
    version: int
    task: str
    inputs: list
    output_schema: str
    text: str
    sha1: str
    path: Path

    def render(self, c=None, **vars) -> str:
        """Renderiza o prompt. `c` = campanha: a banda de duração dela entra em DUR_MIN/DUR_MAX/DUR_RULE
        (sem campanha, vale o contrato global)."""
        out = self.text
        for k, v in vars.items():
            out = out.replace("{" + k + "}", str(v))
        g = global_vars(c, 1 if self.id == "dur_rule" else 0)       # dur_rule não referencia DUR_RULE (sem recursão)
        for k in ("DUR_RULE", "DUR_MIN", "DUR_MAX", "HOOK_MAX"):   # DUR_RULE primeiro: já vem com os números renderizados
            if k in g:
                out = out.replace("{" + k + "}", g[k])
        return out


def _parse_front(raw: bytes) -> tuple[dict | None, bytes]:
    if not (raw.startswith(b"---\n") or raw.startswith(b"---\r\n")):
        return None, raw
    txt = raw.decode("utf-8")
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", txt, re.S)
    if not m:
        return None, raw
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, txt[m.end():].encode("utf-8")


def _index() -> dict:
    p = PROMPTS_DIR / "index.json"
    return json.loads(p.read_text(encoding="utf-8")).get("prompts", {}) if p.exists() else {}


def _norm_meta(meta: dict) -> dict:
    meta = dict(meta)
    if isinstance(meta.get("inputs"), str):
        meta["inputs"] = [x.strip() for x in meta["inputs"].split(",") if x.strip()]
    return meta


def problems(path: Path) -> list[str]:
    """Erros de um arquivo de prompt (vazio = válido)."""
    m = FILE_RE.match(path.name)
    if not m:
        return [f"{path.name}: nome fora do padrão <id>_v<N>.md"]
    meta, body = _parse_front(path.read_bytes())
    if meta is None:
        meta = _index().get(path.stem)
        if meta is None:
            return [f"{path.name}: sem frontmatter e sem entrada em index.json"]
    meta = _norm_meta(meta)
    errs = [f"{path.name}: metadado ausente: {f}" for f in META_FIELDS if meta.get(f) in (None, "")]
    if not isinstance(meta.get("inputs"), list):
        errs.append(f"{path.name}: inputs ausente ou não é lista")
    if meta.get("id") and meta["id"] != m.group(1):
        errs.append(f"{path.name}: id {meta['id']!r} difere do nome do arquivo")
    if meta.get("version") and str(meta["version"]) != m.group(2):
        errs.append(f"{path.name}: version {meta['version']!r} difere do nome do arquivo")
    if not body.strip():
        errs.append(f"{path.name}: corpo vazio")
    extra = set(PLACEHOLDER.findall(body.decode("utf-8", "replace"))) - set(meta.get("inputs") or []) - set(GLOBAL_NAMES)
    if extra:
        errs.append(f"{path.name}: placeholders fora de inputs: {sorted(extra)}")
    return errs


def load(prompt_id: str, version: int | None = None) -> Prompt:
    """Carrega `<id>_v<N>.md` (N = a maior versão se omitida)."""
    if version is None:
        vs = []
        for p in PROMPTS_DIR.glob(f"{prompt_id}_v*.md"):
            m = FILE_RE.match(p.name)
            if m and m.group(1) == prompt_id:
                vs.append(int(m.group(2)))
        if not vs:
            raise FileNotFoundError(f"prompt {prompt_id!r} não existe em {PROMPTS_DIR}")
        version = max(vs)
    path = PROMPTS_DIR / f"{prompt_id}_v{version}.md"
    errs = problems(path) if path.exists() else [f"{path.name}: não existe"]
    if errs:
        raise ValueError("; ".join(errs))
    meta, body = _parse_front(path.read_bytes())
    meta = _norm_meta(meta if meta is not None else _index()[path.stem])
    return Prompt(prompt_id, int(version), meta["task"], meta["inputs"], meta["output_schema"], body.decode("utf-8"), sha1_bytes(body), path)


def all_files() -> list[Path]:
    return sorted(p for p in PROMPTS_DIR.glob("*.md") if p.name.lower() != "readme.md")


def inline_prompt_suspects(app_dir: Path = APP_DIR, min_chars: int = 500, min_words: int = 60) -> list[str]:
    """Heurística: literal de string (fora de docstring e de tests/) longo, de várias linhas e com cara de instrução = prompt embutido."""
    out = []
    for p in sorted(app_dir.rglob("*.py")):
        if {"__pycache__", "tests", "golden"} & set(p.parts):
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
                and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and len(n.value) >= min_chars \
                    and n.value.count("\n") >= 3 and len(n.value.split()) >= min_words:
                out.append(f"{p.relative_to(app_dir).as_posix()}:{n.lineno} ({len(n.value)} chars)")
    return out
