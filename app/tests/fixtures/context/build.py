"""Constrói campanhas sintéticas para os testes da factory `context`.

Nenhum dado real: tudo é gerado num diretório temporário. As árvores seguem o
layout descrito em `gates.md` (N1, N2, L1, V).
"""
from __future__ import annotations

import json
from pathlib import Path

from core.hashing import sha1_file


def _write(p: Path, texto: str) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8", newline="\n")
    return p


def _json(p: Path, obj) -> Path:
    return _write(p, json.dumps(obj, ensure_ascii=False, indent=1) + "\n")


def _units(root: Path, source_sha1: str) -> Path:
    chave = source_sha1
    p = root / ".clippia" / "cache" / "stages" / "units" / f"{chave[:16]}.json"
    return _json(
        p,
        {
            "schema": "units/1",
            "source_sha1": source_sha1,
            "params": {},
            "duration": 100.0,
            "units": [],
            "_stage": {"name": "units", "version": "1", "key": chave},
        },
    )


def _preflight(p: Path, erros: list[str], avisos: list[str]) -> Path:
    linhas = ["# Pré-voo", "", "## Achados determinísticos", ""]
    linhas += [f"- **ERRO** `{c}`: achado sintético" for c in erros]
    linhas += [f"- **AVISO** `{c}`: achado sintético" for c in avisos]
    return _write(p, "\n".join(linhas) + "\n")


def campanha_nova(root: Path) -> Path:
    """N1: 1 live, 3 runs sobrepostos, 3 clipes em estados diferentes."""
    root.mkdir(parents=True, exist_ok=True)
    _write(
        root / "documentos" / "fontes.yaml",
        "fontes:\n  ep1:\n    arquivo: raw.mp4\n    offset_s: 0\n    tipo: download\n",
    )
    _write(root / "bruto" / "raw.mp4", "")
    transcricao = root / "transcricao" / "ep1.json"
    _write(transcricao, '{"segments": []}\n')
    _write(root / "transcricao" / "audio" / "ep1.wav", "")
    _write(root / "transcricao" / "ep1.aligned.json", "{}\n")
    fonte_sha = sha1_file(transcricao)
    _units(root, fonte_sha)

    _json(root / ".clippia" / "campanha.json", {"sinais": {"ativado": True}, "hashtags_base": ["#tag"]})
    _json(
        root / ".clippia" / "exclusoes.json",
        {"schema": "exclusoes/1", "ranges": [{"start": 30.0, "end": 40.0, "motivo": "promo"}]},
    )
    _json(
        root / ".clippia" / "transcript_health" / "ep1.json",
        {"schema": "transcript_health/1", "status": "ok", "duration": 100.0},
    )

    candidato = {
        "id": "k001",
        "votes": 2,
        "moment": {
            "id": "m001",
            "start": 100.0,
            "end": 160.0,
            "u_start": "u0001",
            "u_end": "u0005",
            "parts": [{"role": "hook", "u_start": "u0001", "u_end": "u0002"}],
            "title": "Momento A",
            "hook": "gancho a",
            "category": "historia",
        },
        "retention": {"score": 0.8},
    }
    run1 = root / ".clippia" / "runs" / "20260101-000001_swarm"
    _json(run1 / "run.json", {"schema": "swarm_run/1", "campaign": "N1", "episode": "ep1", "units_sha1": fonte_sha, "health": "ok", "params": {}})
    _json(run1 / "critic.json", {"schema": "swarm_phase/1", "phase": "critic", "data_sha1": "d1", "data": {"candidates": [candidato]}})
    _json(run1 / "critic.approved.json", {"schema": "swarm_approval/1", "phase": "critic", "data_sha1": "d1", "ids": None, "at": "2026-01-01T00:00:05"})

    run2 = root / ".clippia" / "runs" / "20260102-000002_swarm"
    _json(
        run2 / "fit.json",
        {
            "schema": "swarm_phase/1",
            "phase": "fit",
            "data_sha1": "d2",
            "data": {"candidates": [{"id": "k002", "votes": 1, "moment": {"id": "m002", "start": 170.0, "end": 230.0, "u_start": "u0010", "u_end": "u0020", "title": "Momento B", "hook": "gancho b"}}]},
        },
    )
    run3 = root / ".clippia" / "runs" / "20260103-000003_swarm"
    _json(run3 / "episode_map.json", {"schema": "swarm_phase/1", "phase": "episode_map", "data_sha1": "d3", "data": {}})

    clip1 = root / "cortes" / "001 Clip Um"
    _json(clip1 / "_fontes" / "b" / "clip.json", {"schema": "clip/1", "segments": [[100.0, 160.0]], "assets": ["asset:0123456789ab"]})
    mp4_1 = _write(clip1 / "r.mp4", "mp4-um")
    _json(
        clip1 / "_fontes" / "b" / "saida.json",
        {
            "schema": "saida/1",
            "version": "b",
            "recipe": "r",
            "mp4_sha1": sha1_file(mp4_1),
            "clip_json_sha1": sha1_file(clip1 / "_fontes" / "b" / "clip.json"),
            "promoted_at": "2026-02-01T00:00:00",
            "layout": "novo",
        },
    )
    _json(
        clip1 / "_fontes" / "b" / "review.json",
        {
            "schema": "clip-review/1",
            "clip": "C01",
            "saida": "r",
            "versao": "b",
            "mp4_sha1": sha1_file(mp4_1),
            "clip_json_sha1": sha1_file(clip1 / "_fontes" / "b" / "clip.json"),
            "atual": {"estado": "aprovado", "em": "2026-02-02T00:00:00"},
        },
    )
    _json(
        clip1 / "_fontes" / "b" / "post.json",
        {
            "schema": "post/1",
            "base": {"clip_json_sha1": sha1_file(clip1 / "_fontes" / "b" / "clip.json")},
        },
    )
    _preflight(clip1 / "_fontes" / "b" / "preflight.md", ["pronome_sem_dono"], ["fala_cortada"])

    clip2 = root / "cortes" / "002 Clip Dois"
    _json(clip2 / "_fontes" / "c" / "clip.json", {"schema": "clip/1", "segments": [[10.0, 50.0]]})
    mp4_2 = _write(clip2 / "r2.mp4", "mp4-dois")
    _json(
        clip2 / "_fontes" / "c" / "saida.json",
        {
            "schema": "saida/1",
            "version": "c",
            "recipe": "r2",
            "mp4_sha1": sha1_file(mp4_2),
            "clip_json_sha1": sha1_file(clip2 / "_fontes" / "c" / "clip.json"),
            "promoted_at": "2026-02-03T00:00:00",
            "layout": "novo",
        },
    )
    _json(
        clip2 / "_fontes" / "c" / "review.json",
        {
            "schema": "clip-review/1",
            "clip": "C02",
            "saida": "r2",
            "versao": "c",
            "mp4_sha1": "0" * 40,
            "clip_json_sha1": sha1_file(clip2 / "_fontes" / "c" / "clip.json"),
            "atual": {"estado": "aprovado", "em": "2026-02-04T00:00:00"},
        },
    )
    _preflight(clip2 / "_fontes" / "c" / "preflight.md", [], [])

    clip3 = root / "cortes" / "003 Clip Tres"
    _write(clip3 / "r3.mp4", "mp4-tres")
    # Legado: só post.md (não gera `clipe_sem_post_json`).
    _write(clip3 / "post.md", "# post legado\n")

    clip4 = root / "cortes" / "004 Clip Quatro"
    _json(clip4 / "clip-ai-draft.json", {"schema": "clip-ai-draft/1", "segments": [[200.0, 220.0]]})

    sha12 = "0123456789ab"
    _json(
        root / "assets" / "ep1" / "_manifest" / "manifesto.json",
        {
            "schema": "episode-assets/1",
            "episode": "ep1",
            "itens": {
                "0123456789abcdef0123456789abcdef01234567": {
                    "arquivo": "v.mp4",
                    "sha1": "0123456789abcdef0123456789abcdef01234567",
                    "slug": "v",
                    "usado_em": ["001 Clip Um"],
                }
            },
        },
    )
    _json(
        root / "assets" / "ep1" / "_manifest" / "v.mp4.meta.json",
        {"schema": "video-meta/1", "visual": {"acao": "acao", "logos": ["logo"]}, "defaults": {"ia_gerado": False}},
    )

    _write(root / ".clippia" / "avaliacao" / "rotulos.jsonl", json.dumps({"clip": "C03", "nota": 0, "inicio": 10.0, "fim": 50.0}) + "\n")
    _write(root / ".clippia" / "runs" / "erros.jsonl", json.dumps({"inicio": 30.0, "fim": 40.0, "motivo": "x"}) + "\n")
    _write(
        root / "documentos" / "tracking.md",
        "---\n"
        "campanha: N1\n"
        "influenciador: teste\n"
        "criado_em: '2026-02-05'\n"
        "atualizado_em: '2026-02-05T00:00:00'\n"
        "versao: 1\n"
        "---\n\n"
        "## C03 — Clipe Três\n\n"
        "**Publicações:**\n\n"
        "| Plataforma | Status | URL Post | Data/Hora Post (ISO 8601) | Views | Earnings (USD) | Seq | Cloud URL | Obs |\n"
        "|---|---|---|---|---|---|---|---|---|\n"
        "| tiktok | posted | https://exemplo/1 | 2026-02-05T10:00-03:00 | 0 | 0.00 | 1 |  |  |\n",
    )
    return root


def campanha_duas_lives(root: Path) -> Path:
    """N2: duas lives declaradas em fontes.yaml."""
    root.mkdir(parents=True, exist_ok=True)
    _write(
        root / "documentos" / "fontes.yaml",
        "fontes:\n  epa:\n    arquivo: raw.mp4\n    offset_s: 0\n    tipo: download\n  epb:\n    arquivo: edited.mp4\n    offset_s: 0\n    tipo: exportado\n",
    )
    _write(root / "bruto" / "raw.mp4", "")
    _write(root / "bruto" / "edited.mp4", "")

    # Dois runs com o MESMO span em episódios diferentes (G2.5): não podem fundir.
    for nome, ep in (("20260101-000001_swarm", "epa"), ("20260102-000002_swarm", "epb")):
        run = root / ".clippia" / "runs" / nome
        _json(run / "run.json", {"schema": "swarm_run/1", "episode": ep, "units_sha1": "u"})
        _json(
            run / "critic.json",
            {
                "schema": "swarm_phase/1",
                "phase": "critic",
                "data_sha1": "d",
                "data": {
                    "candidates": [
                        {
                            "id": "k001",
                            "votes": 1,
                            "moment": {"id": "m001", "start": 100.0, "end": 160.0, "u_start": "u1", "u_end": "u2", "title": f"Momento {ep}"},
                        }
                    ]
                },
            },
        )
    return root


def campanha_legada(root: Path) -> Path:
    """L1: cuts/C01, runs/ na raiz, moments/1, rotulos.jsonl e publicados.csv."""
    root.mkdir(parents=True, exist_ok=True)
    _write(root / "bruto" / "raw.mp4", "")
    _json(root / "campanha.json", {"fontes": {"ep1": "bruto/raw.mp4"}})

    clip = root / "cuts" / "C01"
    _json(clip / "_fontes" / "clip.json", {"schema": "clip/1", "segments": [[10.0, 50.0]]})
    mp4 = _write(clip / "r.mp4", "mp4-legado")
    _json(
        clip / "_fontes" / "r.review.json",
        {
            "schema": "clip-review/1",
            "clip": "C01",
            "saida": "r",
            "versao": "a",
            "mp4_sha1": sha1_file(mp4),
            "clip_json_sha1": sha1_file(clip / "_fontes" / "clip.json"),
            "atual": {"estado": "aprovado", "em": "2026-01-10T00:00:00"},
        },
    )
    _write(clip / "post.md", "# C01 legado\n")

    run = root / "runs" / "20261130-010356_legacy"
    _json(
        run / "moments.json",
        {
            "schema": "moments/1",
            "episode": "episodio",
            "units_sha1": "unidades-antigas",
            "method": {"name": "legacy", "version": "1"},
            "created": "2026-01-01T00:00:00",
            "moments": [{"id": "m001", "start": 10.0, "end": 50.0, "u_start": "u0001", "u_end": "u0005", "hook": "h", "reason": "r", "score": 1.0}],
        },
    )
    _write(root / "avaliacao" / "rotulos.jsonl", json.dumps({"clip": "C01", "nota": 0}) + "\n")
    _write(root / "avaliacao" / "publicados.csv", "clip_id,plataforma,data_post\nC01,tiktok,2026-01-05\n")
    _write(
        root / "documentos" / "tracking.md",
        "---\n"
        "campanha: L1\n"
        "influenciador: teste\n"
        "criado_em: '2026-01-01'\n"
        "atualizado_em: '2026-01-05T00:00:00'\n"
        "versao: 1\n"
        "---\n\n"
        "## C01 — Clipe Legado\n\n"
        "**Publicações:**\n\n"
        "| Plataforma | Status | URL Post | Data/Hora Post (ISO 8601) | Views | Earnings (USD) | Seq | Cloud URL | Obs |\n"
        "|---|---|---|---|---|---|---|---|---|\n"
        "| tiktok | posted |  | 2026-01-05 | 0 | 0.00 | 1 |  |  |\n",
    )
    return root


def campanha_units(root: Path) -> Path:
    """V: transcrição atual v2, run preso a units v1 e run com cache desconhecido."""
    root.mkdir(parents=True, exist_ok=True)
    _write(root / "documentos" / "fontes.yaml", "fontes:\n  ep1:\n    arquivo: raw.mp4\n")
    _write(root / "bruto" / "raw.mp4", "")
    _write(root / "transcricao" / "ep1.json", '{"versao": "atual"}\n')
    atual = sha1_file(root / "transcricao" / "ep1.json")
    antiga = "a" * 40
    _units(root, atual)
    _units(root, antiga)

    run1 = root / ".clippia" / "runs" / "20260101-000001_swarm"
    _json(run1 / "run.json", {"schema": "swarm_run/1", "episode": "ep1", "units_sha1": antiga})
    run2 = root / ".clippia" / "runs" / "20260102-000002_swarm"
    _json(run2 / "run.json", {"schema": "swarm_run/1", "episode": "ep1", "units_sha1": "sem-cache"})
    # Mesmos segundos, units diferentes (G2.6): a dedup é em segundos, não em units.
    for run, mid in ((run1, "k001"), (run2, "k002")):
        _json(
            run / "critic.json",
            {
                "schema": "swarm_phase/1",
                "phase": "critic",
                "data_sha1": "d",
                "data": {
                    "candidates": [
                        {"id": mid, "moment": {"id": "m", "start": 100.0, "end": 160.0, "u_start": "u1", "u_end": "u2"}}
                    ]
                },
            },
        )
    return root


def campanha_60(root: Path) -> Path:
    """60 clipes (orçamento de tokens do `checklist.md`)."""
    root.mkdir(parents=True, exist_ok=True)
    _write(root / "documentos" / "fontes.yaml", "fontes:\n  ep1:\n    arquivo: raw.mp4\n")
    _write(root / "bruto" / "raw.mp4", "")
    transcricao = root / "transcricao" / "ep1.json"
    _write(transcricao, '{"segments": []}\n')
    _write(root / "transcricao" / "audio" / "ep1.wav", "")
    _write(root / "transcricao" / "ep1.aligned.json", "{}\n")
    fonte_sha = sha1_file(transcricao)
    _units(root, fonte_sha)
    _json(root / ".clippia" / "campanha.json", {"sinais": {"ativado": False}})
    _json(
        root / ".clippia" / "transcript_health" / "ep1.json",
        {"schema": "transcript_health/1", "status": "ok"},
    )
    run = root / ".clippia" / "runs" / "20260101-000001_swarm"
    _json(run / "run.json", {"schema": "swarm_run/1", "episode": "ep1", "units_sha1": fonte_sha})
    for n in range(1, 61):
        clip = root / "cortes" / f"{n:03d} Clipe-{n:03d}"
        spec = clip / "_fontes" / "a" / "clip.json"
        _json(spec, {"schema": "clip/1", "segments": [[float(n * 10), float(n * 10 + 30)]]})
        mp4 = _write(clip / "r.mp4", f"mp4-{n}")
        _json(
            clip / "_fontes" / "a" / "saida.json",
            {
                "schema": "saida/1",
                "version": "a",
                "recipe": "r",
                "mp4_sha1": sha1_file(mp4),
                "clip_json_sha1": sha1_file(spec),
                "promoted_at": f"2026-03-{n:02d}T00:00:00",
                "layout": "novo",
            },
        )
    return root


def campanha_b15(root: Path) -> Path:
    """B15: 15 clipes, 13 runs nas classes medidas, 49 registros -> 19 momentos.

    13 dos 19 momentos usados (11 com 1 clipe + 2 pares), 6 livres.
    """
    root.mkdir(parents=True, exist_ok=True)
    _write(root / "documentos" / "fontes.yaml", "fontes:\n  ep1:\n    arquivo: raw.mp4\n")
    _write(root / "bruto" / "raw.mp4", "")
    transcricao = root / "transcricao" / "ep1.json"
    _write(transcricao, '{"segments": []}\n')
    fonte_sha = sha1_file(transcricao)
    _units(root, fonte_sha)

    spans = [(1000.0 + 120.0 * i, 1000.0 + 120.0 * i + 60.0) for i in range(19)]

    def candidato(mid: str, i: int, votos: int = 1) -> dict:
        inicio, fim = spans[i]
        return {
            "id": mid,
            "votes": votos,
            "moment": {
                "id": f"m{i + 1:03d}",
                "start": inicio,
                "end": fim,
                "u_start": f"u{i:04d}",
                "u_end": f"u{i + 5:04d}",
                "title": f"Momento {i + 1:02d}",
                "hook": f"gancho {i + 1:02d}",
                "category": "historia",
            },
            "retention": {"score": round(0.5 + i / 100, 2)},
        }

    def run(nome: str) -> Path:
        p = root / ".clippia" / "runs" / nome
        _json(p / "run.json", {"schema": "swarm_run/1", "episode": "ep1", "units_sha1": fonte_sha, "params": {}})
        return p

    def fase(p: Path, nome_arq: str, fase_id: str, itens: list[dict], sha: str) -> None:
        chave = "clusters" if nome_arq == "moment_finder.json" else "candidates"
        _json(
            p / nome_arq,
            {"schema": "swarm_phase/1", "phase": fase_id, "data_sha1": sha, "data": {chave: itens}},
        )

    # 2 vazios
    for nome in ("20261201-000001_swarm", "20261202-000002_swarm"):
        (root / ".clippia" / "runs" / nome).mkdir(parents=True)
    # 5 só mapa
    for i in range(3, 8):
        p = run(f"202612{i:02d}-0000{i:02d}_swarm")
        fase(p, "episode_map.json", "episode_map", [], f"d{i}")
    # 2 sem candidatos
    for i in (8, 9):
        p = run(f"202612{i:02d}-0000{i:02d}_swarm")
        fase(p, "candidate_pool.json", "candidate_pool", [], f"d{i}")

    # 1 no portão: 12 registros (momentos 1..12)
    p10 = run("20261210-000010_swarm")
    fase(p10, "critic.json", "critic", [candidato(f"k{i + 1:03d}", i, votos=2) for i in range(12)], "d10")
    # 1 aprovado: os 19 momentos (ancora dos 7 que ainda não existiam)
    p11 = run("20261211-000011_swarm")
    fase(p11, "critic.json", "critic", [candidato(f"a{i + 1:03d}", i, votos=3) for i in range(19)], "d11")
    _json(
        p11 / "critic.approved.json",
        {"schema": "swarm_approval/1", "phase": "critic", "data_sha1": "d11", "ids": None, "at": "2026-12-11T00:00:10"},
    )
    # 1 com make: 10 registros duplicados
    p12 = run("20261212-000012_swarm")
    fase(p12, "critic.json", "critic", [candidato(f"b{i + 1:03d}", i) for i in range(10)], "d12")
    _json(p12 / "resultado.json", {"schema": "swarm_make/1", "items": []})
    # 1 só finder: 8 registros duplicados
    p13 = run("20261213-000013_swarm")
    fase(p13, "moment_finder.json", "moment_finder", [candidato(f"c{i + 1:03d}", i) for i in range(8)], "d13")

    # 15 clipes: momentos 1..13 com 1 clipe cada; clipes 14 e 15 repetem os
    # momentos 4 e 11 (os 2 pares plantados de `momento_em_2_clipes`).
    indices = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 3, 10]
    for n, indice in enumerate(indices, start=1):
        inicio, fim = spans[indice]
        clip = root / "cortes" / f"{n:03d} Clipe-{n:03d}"
        _json(clip / "_fontes" / "a" / "clip.json", {"schema": "clip/1", "segments": [[inicio, fim]]})

    # G5.7: citado no manifesto e em nenhum clip.json -> `usado_em_divergente`.
    _json(
        root / "assets" / "ep1" / "_manifest" / "manifesto.json",
        {
            "schema": "episode-assets/1",
            "episode": "ep1",
            "itens": {
                "f" * 40: {
                    "arquivo": "w.mp4",
                    "sha1": "f" * 40,
                    "usado_em": ["001 Clipe-001"],
                }
            },
        },
    )
    _json(
        root / "assets" / "ep1" / "_manifest" / "w.mp4.meta.json",
        {"schema": "video-meta/1", "visual": {"acao": "acao", "logos": []}, "defaults": {"ia_gerado": False}},
    )
    return root
