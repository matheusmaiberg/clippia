# Catálogo/resumo dos PRDs (`docs/prds/`, ~375 KB no total)

PRD novo: copie `docs/prds/_template/` (ver o `README.md` de lá, inclusive como atualizar este resumo).

Leia esta tabela antes de abrir qualquer PRD. Status = o que está escrito no cabeçalho do arquivo (pode estar defasado em relação ao código; ver coluna "Obs.").

| Arquivo | KB | Status no arquivo | Objetivo (do cabeçalho) | Obs. |
|---|---|---|---|---|
| `effects-library/prd.md` (+ `plano-implementacao.md`, `gates.md`, `elicitacao-log.md`, `prd.resumo.md`) | 93 | proposto — aguardando OK (rev. 3, 2026-12-07) | Efeitos em pastas com contrato `effect/1` + slots + macros + camada de intenção; gatilhos por campanha; assets por episódio; `clip-review/1`; layout de clipe `NNN Título/_fontes/<v>/` com migração reversível | Leia `prd.resumo.md` primeiro (>40 KB). Substitui o item `recipe.layers` do render-declarativo. Fases F0 → P1 → P2 → (P3/P4 em paralelo com F1-F8) → R1 → F9 → F10 → P5; perguntas em §17 |
| `post-json/prd.md` (+ plano, gates) | 31 | proposto, aguardando OK (2026-12-09) | Texto de postagem vira dado: `cortes/<NNN Título>/_fontes/post.json` (`post/1`) por clipe; `post.md` derivado puro; fim de `<receita>-<v>.md`, `seo.md` e da escrita condicional; `swarm post` entrega JSON validado | Fases F0 → F1 → F2 → F3 (→ F3b) → F4 → F5/F6 → F7 (migração, dados do usuário) → F8; perguntas Q1-Q9 em §11. Substitui o "`<receita>.md` na raiz" do RF17/§13 do effects-library |
| `icm-economia-tokens-prd.md` | 10 | em execução (2026-12-06) | ICM p/ economia de tokens: entrada enxuta, um lar por fato, check do índice de linhas | Riscos de código achados em §9 (caminhos `docs/estilo/`, `DUR_MIN` 22 × 25) |
| `render-declarativo-camadas-prd.md` | 41 | proposto — aguardando OK | Manter o motor `clip.json` + `recipe.json` → `graph.py` → ffmpeg e corrigir: loudnorm 2 passadas nunca rodou; validação de JSON só confere etiqueta; ordem de camadas; câmera × tracking | Fases F0-F4 em l.291-306; perguntas P1-P6 em l.308-315 |
| `qualidade-clipes-algoritmo-prd.md` | 30 | proposto — nada implementado | Por que clipes com ~80% de retenção param em ~1.000 views no Shorts; backlog + experimentos | Hipóteses H1-H8 em l.14-33 |
| `face-tracking-prd.md` | 30 | v0+v1 implementados; v2 pendente | Recorte 9:16 segue o nariz do falante, sem tremer; entra em `simple-plus` (hoje `simple/plus`) | `track/1` em `vision/track.py`; só `simple/plus` liga `tracking`. Estado: seções "Face tracking" em `../planejamento/00_contexto/architecture.indice.md` |
| `unified-reformulation-prd.md` | 22 | proposto — aguarda aprovação | Reformulação ICM + multi-campanha + skills + branch control Cópia única (a duplicata em `00_contexto/` foi removida em 2026-12-06, hash idêntico) |
| `campaign-tracking-prd.md` | 14 | aprovado — pronto p/ implementação | Rastrear por campanha onde cada clipe foi postado, métricas e visão geral (ICS) | Código em `app/factories/campaign/` |
| `campaign-tracking-ics-avaliacao.md` | 14 | parecer 2026-12-06 | "O ICS do campaign tracking está funcionando bem?" | Avalia o PRD acima |
| `_archive/timeline-remotion-*.md` | 42 | arquivado | Timeline Remotion | Descartado: ver não-objetivos do render-declarativo (l.43) |
| `../planejamento/_archive/nome-prd.md` | 38 | histórico (superado) | PRD de reparo da arquitetura F0-F6 | Superado por `unified-reformulation-prd.md`; não ler para tarefa corrente |

## Mapas de seção (para `Read offset/limit`)
- **effects-library (`prd.md`):** Mudanças l.11 · §1 Problema l.26 · §2 Objetivos l.73 · §3 Não-objetivos l.90 · §5 Requisitos l.114 · §6 Alternativas l.153 · §7 Arquitetura/contrato l.169 · §8 Composição l.493 · §9 Intenção l.679 · §10 Gatilhos por campanha l.739 · §11 Assets por episódio l.783 · §12 Aprovação l.827 · §13 Layout de clipe l.892 · §14 Métricas l.1023 · §15 Riscos l.1046 · §16 Decisões l.1080 · §17 Perguntas l.1106. Índice também em `effects-library/prd.resumo.md`.
- **post-json (`prd.md`):** §1 Problema l.13 (defeitos P1-P9 l.35) · §2 Objetivos l.49 · §3 Não-objetivos l.61 · §5 Requisitos l.79 · §6 Alternativas l.103 · §7 Solução l.115 (schema `post/1` l.131, exemplo l.200, md derivado l.223, stale l.261, quem escreve l.268, validação l.280, comandos l.302, migração l.313) · §8 Métricas l.321 · §9 Riscos l.330 · §10 Decisões l.346 · §11 Perguntas l.361.
- **render-declarativo:** §1 Problema l.11 · §2 Objetivos/não-objetivos l.32 · §3 Estado atual l.50 · §4 Requisitos por item l.69-236 (maior parte) · §5 Testes l.237 · §6 Riscos l.274 · §7 Fases l.291 · §8 Perguntas l.308.
  Objetivos O1-O5: -14 LUFS ±0,3 com TP ≤ -1 dBTP; validação de `clip.json`/`recipe.json`/`overrides` antes do render (AVISO → ERRO na F4); ordem visual via `recipe.layers` com `z` (sem `layers` = filtro byte-idêntico); `origem=rosto` segue trajetória, `camera`/`padrao` usam `cx`; AGENTS/código/testes coerentes. Não-objetivos: Remotion, tempo único, várias camadas ASS, Pydantic.
- **qualidade-clipes:** §1 Resumo l.14 · §2 Achados com fontes l.34 · §3 Diagnóstico l.58 · §4 Ética/descartado l.92 · §5 Backlog l.105 · §6 Mapa causal l.132 · §7 Experimentos 2 semanas l.147 · §8 Riscos l.167 · §9 Perguntas l.176.
  H1 (média-alta): canal lido como agregador/re-upload (política YouTube 2026-10-01). `simple-plus` sozinha provavelmente não resolve H1.
- **face-tracking:** §1 l.11 · §2 Requisitos l.39 · §3 Algoritmo de trajetória l.69 · §4 Integração no render l.153 · §5 Arquivos l.224 · §6 Testes l.245 · §7 Riscos l.282 · §8 Fases v0/v1/v2 l.306 · §9 Perguntas l.318.

## Leia o PRD inteiro só se...
for implementar uma fase dele. Para entender o estado atual, prefira `../planejamento/00_contexto/architecture.indice.md`.
