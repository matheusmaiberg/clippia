<!-- GERADO por clippia context (context/1) — entradas=8c756dd51dc4 — dados_ate=2026-02-04T00:00:00 — NÃO EDITE: rode `clippia context --campaign N1` -->

# Checklist — N1
Próximo: `clippia clip --campaign N1 --episode ep1 --segs <a-b> --name <titulo> --recipe <receita> --preflight-only`
Quem: [ia]
Motivo: etapa spec pendente

## Avisos (5)
- AVISO clipe_sem_post_json: clipe renderizado sem post.json (alvo: 002 Clip Dois)
- AVISO clipe_sem_post_json: clipe renderizado sem post.json (alvo: 003 Clip Tres)
- AVISO final_por_mtime: sem saida.json: versão final escolhida pelo MP4 mais novo (alvo: cortes/003 Clip Tres)
- AVISO review_desatualizado: review desatualizado (sha1 do MP4 mudou) (alvo: 002 Clip Dois)
- AVISO run_vazio: 1 runs sem momento (so_mapa). (alvo: 1/3)

## Episódio ep1

| Etapa | Estado | Próximo |
|---|---|---|
| fontes | ok |  |
| download | ok |  |
| transcricao | ok |  |
| saude | ok |  |
| alinhamento | ok |  |
| sinais | falta | `clippia signals --campaign N1 --episode ep1` |
| momentos | ok |  |
| selecao | ok |  |

Runs: 3 (aprovado: 1, so_finder: 1, so_mapa: 1)

## Clipes (4)
| Clipe | Momento | Estado | Review | Post | Postado | Próximo |
|---|---|---|---|---|---|---|
| 001 Clip Um | M01 | aprovado | aprovado | ok | não | `/clip-preflight --campaign N1 --clip 001` [ia] |
| 002 Clip Dois | — | desatualizado | desatualizado | ausente | não | `clippia clip-review --campaign N1 --clip 002 --saida r2 --estado aprovado|rejeitado` [usuário] |
| 003 Clip Tres | — | renderizado | — | ausente | sim | `clippia clip --campaign N1 --episode ep1 --segs <a-b> --name <titulo> --recipe <receita> --preflight-only` [ia] |
| 004 Clip Quatro | M02 | rascunho_ia | — | ausente | não | `clippia clip --campaign N1 --episode ep1 --segs <a-b> --name <titulo> --recipe <receita> --preflight-only` [ia] |

## Momentos (2 únicos de 2 registros, 0 livres)
