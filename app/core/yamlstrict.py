"""Loader estrito de YAML/JSON autoral (receitas e specs) + dump canônico.

PRD receitas-yaml-camadas §7.2: chave duplicada, âncora/alias/merge key e
coerção silenciosa de campo de texto são ERRO nomeado (`arquivo:$.caminho`),
nunca coerção. O sha de auditoria é sobre `canonical_bytes` (ordenado/LF/UTF-8),
jamais sobre o texto digitado.
"""
from __future__ import annotations

import datetime
import hashlib
import io
import json
from pathlib import Path
from typing import Any

import yaml
from yaml import events as _ev

# Campos de texto escalar: valor presente precisa ser string (None só onde o schema permite;
# aqui None passa e o schema decide `string|null`).
TEXT_SCALAR_KEYS = {"title", "cta_question", "descricao", "caption_short", "description_yt",
                    "nome", "says", "guest", "topic", "termo", "consulta", "episode", "campaign"}
# Listas de strings: cada item precisa ser string.
TEXT_LIST_KEYS = {"tags", "hashtags", "keywords", "titles_alt"}
# `hook`: no spec é lista de linhas (strings); na receita é bloco (dict). Escalar = erro.
HOOK_KEY = "hook"


class StrictYamlError(ValueError):
    """Erro nomeado de carga: `arquivo:linha: $.caminho: detalhe (correção)`."""


def _err(source: str, path: str, msg: str, line: int | None = None) -> StrictYamlError:
    loc = f"{source}:{line}" if line else str(source)
    return StrictYamlError(f"{loc}: {path}: {msg}")


def _scan_events(text: str, source: str) -> None:
    """Rejeita âncoras, aliases e merge keys via eventos (o SafeLoader resolveria em silêncio)."""
    try:
        # Pilha de frames [kind, nome, expect_key, seen]: mapping alterna chave/valor; sequence não tem chave.
        frames: list[list[Any]] = [["root", "$", True, set()]]
        path: list[str] = ["$"]

        def here() -> str:
            return path[-1] if len(path) > 1 else "$"
        for ev in yaml.parse(text):
            line = getattr(ev.start_mark, "line", None)
            line = line + 1 if isinstance(line, int) else None
            if isinstance(ev, _ev.AliasEvent):
                raise _err(source, here(), "alias YAML proibido em receita/spec; copie o valor", line)
            anchor = getattr(ev, "anchor", None)
            if anchor:
                raise _err(source, here(), f"âncora YAML '&{anchor}' proibida em receita/spec; copie o valor", line)
            frame = frames[-1]
            is_key = frame[0] == "map" and frame[2]
            if isinstance(ev, _ev.ScalarEvent):
                if ev.tag == "tag:yaml.org,2002:merge" or ev.value == "<<":
                    raise _err(source, here(), "merge key '<<' proibida em receita/spec; copie as chaves", line)
                if is_key:
                    if ev.value in frame[3]:
                        raise _err(source, f"{here()}.{ev.value}", f"chave duplicada {ev.value!r} (correção: remova a repetição)", line)
                    frame[3].add(ev.value)
                    frame[1] = ev.value
                    frame[2] = False
                else:
                    if frame[0] == "map":
                        frame[2] = True
            elif isinstance(ev, (_ev.MappingStartEvent, _ev.SequenceStartEvent)):
                label = f"{here()}.{frame[1]}" if frame[0] == "map" and not frame[2] else here()
                path.append(label)
                frames.append(["map" if isinstance(ev, _ev.MappingStartEvent) else "seq", "?", True, set()])
            elif isinstance(ev, (_ev.MappingEndEvent, _ev.SequenceEndEvent)):
                frames.pop()
                if len(path) > 1:
                    path.pop()
                if frames and frames[-1][0] == "map":
                    frames[-1][2] = True
            elif isinstance(ev, _ev.StreamEndEvent):
                break
    except StrictYamlError:
        raise
    except yaml.YAMLError as e:
        raise _err(source, "$", f"YAML inválido: {e}") from e


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader que rejeita chave duplicada no mesmo nível (com linha)."""

    def construct_mapping(self, node, deep=False):
        seen: dict[Any, Any] = {}
        for key_node, _val in node.value:
            key = key_node.value
            if key in seen:
                line = key_node.start_mark.line + 1
                raise _err(getattr(self, "_source", "?"), "$", f"chave duplicada {key!r} (correção: remova a repetição)", line)
            seen[key] = key_node
        return super().construct_mapping(node, deep=deep)


def _check_text_fields(node: Any, source: str, path: str = "$") -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            sub = f"{path}.{k}"
            if k == "campos_sha1":
                # Mapa {campo: hash12} do post/1 (metadado de máquina): chaves como
                # `hashtags` colidem com TEXT_*_KEYS por desenho; validado pelo schema post/1.
                continue
            if k in TEXT_SCALAR_KEYS:
                if v is not None and not isinstance(v, str):
                    raise _err(source, sub, f"campo de texto veio {v!r} ({type(v).__name__}); ponha entre aspas")
            elif k in TEXT_LIST_KEYS:
                if isinstance(v, list):
                    for i, item in enumerate(v):
                        if not isinstance(item, str):
                            raise _err(source, f"{sub}[{i}]", f"item de texto veio {item!r}; ponha entre aspas")
                elif v is not None:
                    raise _err(source, sub, f"esperava lista de textos, veio {v!r}")
            elif k == HOOK_KEY:
                if isinstance(v, list):
                    for i, item in enumerate(v):
                        if not isinstance(item, str):
                            raise _err(source, f"{sub}[{i}]", f"linha de hook veio {item!r}; ponha entre aspas")
                elif not isinstance(v, dict) and v is not None:
                    raise _err(source, sub, f"campo de texto veio {v!r}; ponha entre aspas (ou liste as linhas)")
            _check_text_fields(v, source, sub)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _check_text_fields(v, source, f"{path}[{i}]")


def loads(text: str, source: str = "<yaml>") -> Any:
    """Parse YAML estrito (dup/âncora/alias/merge/texto). Erro = StrictYamlError nomeado."""
    _scan_events(text, source)
    loader = _StrictLoader(text)
    loader._source = source  # type: ignore[attr-defined]
    try:
        data = loader.get_single_data()
    except StrictYamlError:
        raise
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        line = mark.line + 1 if mark is not None else None
        raise _err(source, "$", f"YAML inválido: {e}", line) from e
    finally:
        loader.dispose()
    _check_text_fields(data, source)
    return data


def loads_json(text: str, source: str = "<json>") -> Any:
    """Parse JSON estrito (chave duplicada + campos de texto), mesma régua do YAML."""
    def hook(pairs):
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise _err(source, f"$.{k}", f"chave duplicada {k!r} (correção: remova a repetição)")
            out[k] = v
        return out
    try:
        data = json.loads(text, object_pairs_hook=hook)
    except StrictYamlError:
        raise
    except json.JSONDecodeError as e:
        raise _err(source, "$", f"JSON inválido: {e}") from e
    _check_text_fields(data, source)
    return data


def load_file(path: Path) -> Any:
    """Lê `.yaml`/`.yml` (estrito) ou `.json` (dup/texto estritos) conforme a extensão."""
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() in (".yaml", ".yml"):
        return loads(text, source=str(path))
    return loads_json(text, source=str(path))


def _plain(node: Any, source: str = "$") -> Any:
    """Converte tipos do YAML (date etc.) para formas JSON (dump canônico determinístico)."""
    if isinstance(node, dict):
        return {str(k): _plain(v, f"{source}.{k}") for k, v in node.items()}
    if isinstance(node, (list, tuple)):
        return [_plain(v, source) for v in node]
    if isinstance(node, (datetime.date, datetime.datetime)):
        return node.isoformat()
    if isinstance(node, bytes):
        return node.decode("utf-8", "replace")
    return node


class _CanonicalDumper(yaml.SafeDumper):
    def ignore_aliases(self, data):  # nunca emitir âncora/alias no dump canônico
        return True


def canonical_dumps(obj: Any) -> str:
    """Dump canônico: chaves ordenadas, indentação fixa, LF, UTF-8, sem âncoras."""
    plain = _plain(obj)
    buf = io.StringIO()
    yaml.dump(plain, buf, Dumper=_CanonicalDumper, sort_keys=True, allow_unicode=True,
              default_flow_style=False, indent=2, width=10 ** 9)
    return buf.getvalue().replace("\r\n", "\n").replace("\r", "\n")


def canonical_bytes(obj: Any) -> bytes:
    return canonical_dumps(obj).encode("utf-8")


def canonical_sha1(obj: Any) -> str:
    return hashlib.sha1(canonical_bytes(obj)).hexdigest()


def write_canonical(path: Path, obj: Any) -> None:
    """Escrita atômica do dump canônico (`core/atomicio.write_text`)."""
    from core.atomicio import write_text
    write_text(Path(path), canonical_dumps(obj))
