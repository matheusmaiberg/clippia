"""I/O fino do arquivo único de postagem (`_fontes/post.yaml`, contrato `post/1`).

O contrato puro mora em `post.py` (`seed`/`validate`/`stale`/`render_md`); aqui só
filesystem: caminho canônico, leitura/escrita YAML estrita, versão vigente, semente
(`ensure`), recálculo de base (`refresh_base`) e o `post.md` derivado (`write_md`).
Um arquivo por clipe (nível `_fontes/`); o `post.md` (raiz do clipe) é derivado e
nunca é fonte — `.md` manual (sem cabeçalho válido) nunca é tocado sem `force`.
"""
from __future__ import annotations

import copy
from datetime import datetime
from pathlib import Path

from core import yamlstrict
from core.cliplayout import promoted_clip, read_spec, sole_version_spec
from core.hashing import sha1_file
from core.settings import load as _settings

from . import post as post_contract


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _metadados() -> str:
    return _settings().naming.clipes["metadados"]


def post_path(clip_folder: Path) -> Path:
    """`clip_folder/<metadados>/post.yaml` (nível `_fontes/`, um por clipe)."""
    return Path(clip_folder) / _metadados() / "post.yaml"


def load_post(clip_folder: Path) -> dict | None:
    """Post gravado, ou None se ainda não existe. YAML quebrado vira `SystemExit` nomeado (padrão de `read_spec`)."""
    path = post_path(clip_folder)
    if not path.is_file():
        return None
    try:
        data = yamlstrict.load_file(path)
    except yamlstrict.StrictYamlError as e:
        raise SystemExit(str(e)) from e
    if not isinstance(data, dict):
        raise SystemExit(f"{path}: $: post precisa ser um objeto, veio {type(data).__name__}")
    return data


def save_post(clip_folder: Path, post: dict) -> Path:
    """Grava o post em YAML canônico (atômico via `yamlstrict.write_canonical`); devolve o caminho."""
    path = post_path(clip_folder)
    yamlstrict.write_canonical(path, post)
    return path


def vigente(clip_folder: Path) -> tuple[str, Path] | None:
    """`(versao, spec_path)` vigente: promovida, versão única sem `saida.json`, ou legado direto em `_fontes/`; senão None."""
    clip_folder = Path(clip_folder)
    promovido = promoted_clip(clip_folder)
    if promovido is not None:
        sp = promovido[0]
        return (sp.parent.name, sp)
    unica = sole_version_spec(clip_folder)
    if unica is not None:
        return (unica.parent.name, unica)
    fontes = clip_folder / _metadados()
    for nome in ("clip.yaml", "clip.json"):
        legado = fontes / nome
        if legado.is_file():
            return ("", legado)
    return None


def _recipe_for(spec: dict) -> dict:
    """Receita resolvida do spec (`recipe.load`), como no render; `{}` se não resolver.

    A semente usa `recipe.post.base_tags` só como fallback (sem `hashtags_base` da
    política nem `hashtags` do spec), então `{}` é aceitável: perde só esse fallback.
    """
    nome = spec.get("recipe") if isinstance(spec, dict) else None
    if not isinstance(nome, str) or not nome.strip():
        return {}
    try:
        from . import recipe as recipe_mod

        return recipe_mod.load(nome, spec.get("overrides"))
    except Exception:
        return {}


def ensure(c, clip_folder: Path, spec: dict, versao: str, spec_path: Path, policy, words, creditos) -> tuple[dict | None, bool, list[dict]]:
    """`(post, criado, achados)` sem nunca levantar por post inválido/stale.

    Não existe: semeia do spec vigente (`gerado_por="render"`); com ERRO no
    `validate`, devolve `(None, False, achados)` sem gravar; sem ERRO grava e
    devolve `(post, True, achados)` (só AVISOs podem vir nesse caso).
    Existe: devolve como está com os achados de `stale` (edição manual é
    detectada pelo chamador via `conteudo_sha1`; `c` é o Campaign do chamador,
    mantido na assinatura por compatibilidade com o render).
    """
    clip_folder = Path(clip_folder)
    spec_path = Path(spec_path)
    if post_path(clip_folder).is_file():
        existente = load_post(clip_folder)
        try:
            achados = post_contract.stale(existente, spec)
        except (KeyError, TypeError, AttributeError) as e:
            # YAML válido mas post/1 estruturalmente inválido (ex.: sem `base`): vira achado, nunca levanta.
            achados = [{"nivel": "ERRO", "codigo": "post_invalido", "caminho": "$.base",
                        "msg": f"post existente inválido para comparar com o spec vigente: {type(e).__name__}: {e}"}]
        return existente, False, achados
    base = {"versao": versao, "clip_json": spec_path.name, "clip_json_sha1": sha1_file(spec_path)}
    semeado = post_contract.seed(spec, policy, words=list(words or []), creditos=list(creditos or []),
                                 base=base, agora=_agora(), recipe=_recipe_for(spec), gerado_por="render")
    achados = post_contract.validate(semeado, policy)
    if any(f["nivel"] == "ERRO" for f in achados):
        return None, False, achados
    save_post(clip_folder, semeado)
    return semeado, True, achados


def refresh_base(post: dict, spec: dict, versao: str, spec_path: Path) -> dict:
    """Cópia do post com `base` recalculada da versão vigente e origem marcada como edição do usuário.

    Caminho de edição manual: conteúdo (`titulo`, legendas, ...) é preservado;
    só `base` (versão/spec/sha1/texto/trechos) e `origem` (`gerado_por="usuario"`,
    `em`=agora, `conteudo_sha1` recalculado) mudam. Não muta a entrada.
    """
    spec_path = Path(spec_path)
    out = copy.deepcopy(post)
    out["base"] = {"versao": versao, "clip_json": spec_path.name, "clip_json_sha1": sha1_file(spec_path),
                   "texto_sha1": post_contract.texto_sha1(spec), "campos_sha1": post_contract.campos_sha1(spec),
                   "trechos": post_contract.trechos(spec)}
    origem = out.setdefault("origem", {})
    origem["gerado_por"] = "usuario"
    origem["em"] = _agora()
    origem["conteudo_sha1"] = post_contract.conteudo_sha1(out)
    return out


def apply_authoral(post: dict, *, titulo: str | None = None, visibilidade: str | None = None,
                   legenda_curta: str | None = None, spec: dict | None = None,
                   versao: str | None = None, spec_path: Path | None = None) -> dict:
    """Cópia com ajuste autoral explícito (via `post-build --titulo/--visibilidade/--legenda-curta`).

    Atualiza só os campos pedidos (e o override da plataforma quando ele existe, pois ele
    venceria `efetivo()`), recalcula `base` quando há spec vigente e recomputa
    `origem.conteudo_sha1`. A `origem` é PRESERVADA (`gerado_por`/modelo/prompt/em intactos):
    é o caminho oficial de 1 comando para corrigir um título da IA sem `--regen` (que
    regeneraria o texto inteiro). Sem spec (MP4 manual do Concat) a `base` fica como está.
    """
    out = copy.deepcopy(post)
    plataformas = out.setdefault("plataformas", {})
    yt = plataformas.setdefault("youtube", {})
    if titulo is not None:
        out["titulo"] = titulo
        if yt.get("titulo"):
            yt["titulo"] = titulo
    if legenda_curta is not None:
        out["legenda_curta"] = legenda_curta
        for pl, campo in (("instagram", "legenda"), ("tiktok", "legenda"), ("x", "texto")):
            bloco = plataformas.get(pl)
            if isinstance(bloco, dict) and bloco.get(campo):
                bloco[campo] = legenda_curta
    if visibilidade is not None:
        yt["visibilidade"] = visibilidade
    if spec is not None and spec_path is not None:
        spec_path = Path(spec_path)
        out["base"] = {"versao": versao or "", "clip_json": spec_path.name,
                       "clip_json_sha1": sha1_file(spec_path),
                       "texto_sha1": post_contract.texto_sha1(spec),
                       "campos_sha1": post_contract.campos_sha1(spec),
                       "trechos": post_contract.trechos(spec)}
    origem = out.setdefault("origem", {})
    origem["conteudo_sha1"] = post_contract.conteudo_sha1(out)
    return out


def write_md(clip_folder: Path, post: dict, *, force: bool = False) -> dict:
    """`post.md` derivado na raiz do clipe: `{"escrito": bool, "motivo": "ok" | "post_md_manual"}`.

    `.md` existente sem cabeçalho válido (incl. CRLF/BOM, via decode tolerante dos
    bytes só para `cabecalho_ok`) e diferente do renderizado é manual: não toca,
    salvo `force`. Ausente ou gerado-desatualizado: escreve (atômico).
    """
    from core.atomicio import write_text

    md_path = Path(clip_folder) / "post.md"
    renderizado = post_contract.render_md(post)
    if md_path.is_file() and not force:
        existentes = md_path.read_bytes()
        if existentes != renderizado.encode("utf-8"):
            texto = existentes.decode("utf-8", errors="replace")
            if not post_contract.cabecalho_ok(texto):
                return {"escrito": False, "motivo": "post_md_manual"}
    write_text(md_path, renderizado)
    return {"escrito": True, "motivo": "ok"}

def check_post(clip_folder: Path, policy) -> list[dict]:
    """Confere post.yaml + post.md derivado contra politica/spec vigente. So leitura.
    Retorna lista de achados (dicts com nivel/codigo/caminho/msg), no mesmo formato de post.validate/stale."""
    clip_folder = Path(clip_folder)
    achados = []
    ppath = post_path(clip_folder)
    if not ppath.is_file():
        achados.append({"nivel": "ERRO", "codigo": "post_ausente", "caminho": "$",
                        "msg": f"{ppath}: post.yaml ausente; gere com post-build"})
        return achados
    try:
        existente = load_post(clip_folder)
    except SystemExit as e:
        achados.append({"nivel": "ERRO", "codigo": "post_invalido", "caminho": "$", "msg": str(e)})
        return achados
    if existente is None:
        achados.append({"nivel": "ERRO", "codigo": "post_ausente", "caminho": "$",
                        "msg": f"{ppath}: post.yaml ausente; gere com post-build"})
        return achados
    try:
        achados += list(post_contract.validate(existente, policy))
    except Exception as e:
        achados.append({"nivel": "ERRO", "codigo": "post_invalido", "caminho": "$",
                        "msg": f"post_invalido: {type(e).__name__}: {e}"})
    vig = vigente(clip_folder)
    if vig is None:
        # MP4 manual do Concat nasce sem spec da factory: post autoral é válido sem
        # stale (o `validate` completo acima já rodou); sem spec vigente é AVISO, não ERRO.
        achados.append({"nivel": "AVISO", "codigo": "sem_versao_vigente", "caminho": "$",
                        "msg": "sem spec vigente (nenhum clip.yaml/clip.json promovido ou unico em _fontes/): "
                               "post autoral/manual (ex.: MP4 do Concat) validado so contra a politica; stale nao se aplica"})
    else:
        spec = read_spec(vig[1])
        try:
            achados += list(post_contract.stale(existente, spec))
        except Exception as e:
            achados.append({"nivel": "ERRO", "codigo": "post_invalido", "caminho": "$.base",
                            "msg": f"post_invalido: {type(e).__name__}: {e}"})
    try:
        esperado = post_contract.render_md(existente).encode("utf-8")
    except Exception as e:
        achados.append({"nivel": "ERRO", "codigo": "post_invalido", "caminho": "$",
                        "msg": f"post_invalido: {type(e).__name__}: {e}"})
    else:
        md_path = clip_folder / "post.md"
        atual = md_path.read_bytes() if md_path.is_file() else None
        if atual != esperado:
            if (existente.get("origem") or {}).get("gerado_por", "") == "ia":
                msg_md = ("post.md divergente de _fontes/post.yaml; para `post.yaml` de origem ia, "
                          "rode `swarm post` (sem `--regen` re-deriva so o `.md`) ou "
                          "`post-build --titulo/--visibilidade/--legenda-curta` para ajuste autoral "
                          "(recomputa conteudo_sha1 e re-deriva o .md, sem regenerar o texto)")
            else:
                msg_md = "post.md divergente de _fontes/post.yaml; regenere com post-build"
            achados.append({"nivel": "ERRO", "codigo": "post_md_divergente", "caminho": "$", "msg": msg_md})
    origem = existente.get("origem") or {}
    if post_contract.conteudo_sha1(existente) != origem.get("conteudo_sha1"):
        achados.append({"nivel": "AVISO", "codigo": "post_json_editado", "caminho": "$.origem.conteudo_sha1",
                        "msg": "conteudo_sha1 divergente do registrado (edicao manual do post)"})
    return achados
