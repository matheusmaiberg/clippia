"""`clippia post-send`: agenda um clipe no Postiz via CLI `postiz`. Sem --confirm é DRY-RUN (nada de upload nem posts:create).
Nunca lê nem imprime env vars do Postiz (o binário as lê sozinho). Subprocesso e espera são trocáveis (RUN/SLEEP) para teste."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

RUN = subprocess.run
SLEEP = time.sleep
PLATAFORMAS = ("instagram", "youtube")


def _comando(exe: str) -> list[str]:
    """No Windows o `postiz` é um shim `.cmd` (pnpm) que o cmd.exe usa para quebrar aspas e espaços do `--settings` JSON: chama o `node` direto no `index.js` que o shim aponta."""
    if exe.lower().endswith(".cmd") and Path(exe).is_file() and shutil.which("node"):
        m = re.search(r'"%~dp0[\\/]([^"]+index\.js)"', Path(exe).read_text(encoding="utf-8", errors="replace"))
        if m and (Path(exe).parent / m.group(1)).is_file():
            return [shutil.which("node"), str(Path(exe).parent / m.group(1))]
    return [exe]


def _postiz(*args: str):
    exe = shutil.which("postiz") or "postiz"
    return RUN([*_comando(exe), *args], capture_output=True, text=True, encoding="utf-8", timeout=600)


def _json(txt: str):
    """Saída do postiz: cabeçalho emoji + JSON. Pega do primeiro { ou [."""
    i = min([k for k in (txt.find("{"), txt.find("[")) if k >= 0], default=-1)
    if i < 0:
        raise SystemExit("postiz não devolveu JSON")
    return json.loads(txt[i:])


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _quando(raw: str) -> str:
    m = re.fullmatch(r"\+(\d+)([mh])", raw or "+12m")
    if m:
        d = datetime.now(timezone.utc) + timedelta(**{"minutes" if m[2] == "m" else "hours": int(m[1])})
    else:
        d = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _upload(mp4: Path) -> str:
    for n in (1, 2, 3):
        p = _postiz("upload", str(mp4))
        try:
            r = _json(p.stdout or "") if p.returncode == 0 else {}
        except (SystemExit, ValueError):
            r = {}
        if r.get("path") and r.get("status", "ready") == "ready":
            return r["path"]
        if n < 3:
            SLEEP(5 * n)
    raise SystemExit("upload falhou 3x (sem path/status ready)")


def _textos(c, folder: Path):
    """-> (textos por plataforma, pergunta, erros). post/1 (`post.json`) usa efetivo+validate; senão o pacote do swarm (`*.post.json`)."""
    from factories.edit import post as P
    from core.policy import FilePolicy
    pol = FilePolicy().load(c)
    fx = folder / "_fontes"
    p1 = next(iter(sorted(fx.rglob("post.json"))), None) if fx.is_dir() else None
    if p1:
        d = json.loads(p1.read_text(encoding="utf-8"))
        erros = [f["msg"] for f in P.validate(d, pol) if f["nivel"] == "ERRO"]
        yt = P.efetivo(d, "youtube")
        return {"instagram": {"texto": P.efetivo(d, "instagram")["legenda"]}, "youtube": {"texto": yt["descricao"], "titulo": yt["titulo"]}}, d["cta"]["pergunta"], erros
    pk = next(iter(sorted(fx.rglob("*.post.json"), key=lambda f: f.stat().st_mtime, reverse=True)), None) if fx.is_dir() else None
    if not pk:
        raise SystemExit(f"sem post.json nem *.post.json em {fx} (rode `clippia swarm post`)")
    d = json.loads(pk.read_text(encoding="utf-8"))
    t = {"instagram": {"texto": d["caption_short"]}, "youtube": {"texto": d["youtube_description"], "titulo": d["titles"][0], "tags": [k if isinstance(k, str) else k.get("kw", "") for k in d.get("keywords", [])]}}
    erros = [f"falta #{h} em {pl}" for h in pol.hashtags_base for pl, v in t.items()
             if not re.search(r"(?<![\w/#])#" + re.escape(h) + r"(?!\w)", v["texto"], re.I)]
    return t, d.get("cta_question", ""), erros


def _canais(a, c, plats):
    lista = _json(_postiz("integrations:list").stdout or "")
    marca = _norm(c.root.parent.name)
    ids = [i for i in (a.integration or "").split(",") if i]
    if ids:
        sel = [i for i in lista if i["id"] in ids]
        if len(sel) != len(ids):
            raise SystemExit("--integration: id não encontrado em integrations:list")
        return {i["id"]: i["identifier"] for i in sel}
    out = {}
    for pl in plats:
        cand = [i for i in lista if not i.get("disabled") and i["identifier"] == pl and _norm((i.get("customer") or {}).get("name", "")) == marca]
        if len(cand) != 1:
            raise SystemExit(f"{pl}: {len(cand)} canais para a marca '{c.root.parent.name}'; use --integration <id>")
        out[cand[0]["id"]] = pl
    return out


def cmd_post_send(a, campanha=None) -> None:
    from core import atomicio
    from core.cliplayout import parse_clip_ref
    if campanha is None:
        from core.paths import Campaign
        campanha = Campaign.find(a.campaign)
    c = campanha
    plats = [p for p in a.platforms.split(",") if p]
    if not set(plats) <= set(PLATAFORMAS):
        raise SystemExit(f"--platforms aceita {PLATAFORMAS}")
    folder = parse_clip_ref(c.root, a.clip).folder
    mp4s = sorted(folder.glob("*.mp4"), key=lambda m: m.stat().st_mtime)
    if not mp4s:
        raise SystemExit(f"sem mp4 em {folder}")
    pf = next(iter(sorted(folder.rglob("preflight.md"), key=lambda f: f.stat().st_mtime, reverse=True)), None)
    if pf and re.search(r"^- \*\*ERRO\*\*", pf.read_text(encoding="utf-8"), re.M):
        raise SystemExit(f"pré-voo com ERRO em {pf}: corrija antes de postar")
    textos, pergunta, erros = _textos(c, folder)
    if erros:
        raise SystemExit("texto reprovado: " + "; ".join(erros[:5]))
    canais, data = _canais(a, c, plats), _quando(a.when)
    reg_p = c.interno / "postiz" / f"{a.clip.upper()}.json"
    reg = json.loads(reg_p.read_text(encoding="utf-8")) if reg_p.exists() else {"clip": a.clip.upper(), "posts": []}
    ja = {p["integracao"] for p in reg["posts"]}
    if ja & set(canais) and not a.again:
        raise SystemExit(f"já postado em {sorted(ja & set(canais))}; use --again para repostar")
    vis = "private" if a.private else "public"      # decisão do usuário 2026-12-10: tudo público; `--private` só por pedido
    mp4 = mp4s[-1]
    for iid, pl in canais.items():
        t = textos[pl]
        extra = f" título={t['titulo'][:100]!r} visibilidade={vis}" if pl == "youtube" else ""
        print(f"[{'POSTAR' if a.confirm else 'DRY-RUN'}] {pl} id={iid} data={data}{extra}\n  arquivo: {mp4}\n  texto: {t['texto']}\n  comentário fixado: {pergunta}")
    if not a.confirm:
        print("DRY-RUN: nada enviado. Use --confirm para postar.")
        return
    url = _upload(mp4)
    for iid, pl in canais.items():
        t = textos[pl]
        st = {"title": t["titulo"][:100], "type": vis, "selfDeclaredMadeForKids": "no", "tags": [{"value": k, "label": k} for k in t.get("tags", []) if k]} if pl == "youtube" else {"post_type": "post"}
        cmd = ["posts:create", "-c", t["texto"], "-m", url] + (["-c", pergunta] if pergunta else []) + ["-i", iid, "-s", data, "-t", "schedule", "--settings", json.dumps(st)]
        p = _postiz(*cmd)
        if p.returncode != 0:
            raise SystemExit(f"posts:create falhou em {pl}: {(p.stderr or p.stdout or '')[-300:]}")
        try:
            resp = _json(p.stdout or "")
        except (SystemExit, ValueError):
            resp = {}
        reg["posts"].append({"integracao": iid, "plataforma": pl, "data": data, "midia": url, "visibilidade": vis if pl == "youtube" else "", "resposta": resp})
        atomicio.write_json(reg_p, reg, indent=2)
        print(f"agendado {pl} -> {reg_p}")


def add_parser(sub) -> None:
    p = sub.add_parser("post-send", help="agenda o clipe no Postiz (DRY-RUN sem --confirm)")
    p.add_argument("--campaign", required=True)
    p.add_argument("--clip", required=True)
    p.add_argument("--episode", default="")
    p.add_argument("--platforms", default="instagram,youtube")
    p.add_argument("--integration", default="")
    p.add_argument("--when", default="+12m")
    p.add_argument("--public", action="store_true", help="(padrão desde 2026-12-10; mantido por compatibilidade)")
    p.add_argument("--private", action="store_true", help="YouTube privado")
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--again", action="store_true")
    p.set_defaults(fn=cmd_post_send)
