# Resumo — `plano-openrouter-multifase.md` (96 KB, 804 linhas, ~24k tokens)

**Propósito:** plano (Opus → Sonnet, 2026-11-30) do swarm de factories de ANÁLISE com modelos `:free` do OpenRouter. É PLANO HISTÓRICO: a implementação real está descrita em `app/ARCHITECTURE.md` l.49-109 e 491-496 (ver `../00_contexto/architecture.indice.md`). Onde divergir, vale o ARCHITECTURE/código (ex.: o plano previa `app/factories/llm/`; o código usa `core/llm_client.py`, `core/llm_catalog.py`, `factories/agents/swarm/`).

## Fatos-chave (copiados do §0)
1. LLM só analisa e planeja; nada gerado por modelo vira imagem/vídeo/voz/música (regra 11). Modelos com saída de áudio/imagem são banidos pelo roteador.
2. Swarm = 17 factories em 5 camadas (análise, criação, revisão, aprendizado, infra); 4 são só código.
3. Prompts num lugar só: `app/prompts/` + `_fragments/` + `_schemas/` + `index.json`; teste reprova prompt inline (>280 chars).
4. Roteamento por capacidade, nunca id fixo: `llm-models-refresh` + `routing.json` + benchmark.
5. Fases: F0 ingest → F1 mapa → F2 descoberta ensemble + fusão + juiz de gosto → F3 crítico frio → **G1 humano** → F4 criação → F5 revisão → **G2 humano** → F6 render → F7 QA → **G3 publicar** → F8 aprendizado.
6. Toda saída de LLM: JSON schema → validador da factory → só então artefato; ERRO = próximo modelo ou reparo.
7. Cache em disco por sha1(prompt renderizado + modelo + params + esquema); retomável.
8. Limite `:free`: 20 req/min; 50 req/dia (<US$10 comprados) ou 1000/dia (≥US$10). Episódio ~17 chamadas, clipe ~8-11, benchmark 33.
9. Cliente stdlib (`urllib`), transporte injetável, chave nunca impressa; redator bloqueia envio de chave/caminho/e-mail.
10. Portões humanos G1/G2/G3 nunca automatizados. Medidas (cortes, loudness, clip-score) continuam código.

## Mapa de seções (para `Read offset/limit`)
| Linhas | Seção |
|---|---|
| 29-45 | §0 Resumo em 15 linhas |
| 48-99 | §1 Fatos verificados + §2 modelos free de 2026-11-30 (desatualiza rápido; use `clippia llm-models-refresh`) |
| 100-114 | §3 Princípios e restrições |
| 115-281 | §4 Arquitetura: pastas, contrato `factory/1` (l.142), 17 factories (l.179), grafo de fases (l.204), debate/votação (l.256), portões (l.275) |
| 282-354 | §5 Prompts centralizados: formato, `prompt_store`, índice, cache, `prompts-check`, teste anti-inline, migração |
| 355-422 | §6 Roteador `routing/1`, política de chamada (l.381), benchmark 33 chamadas (l.388), gabarito do crítico (l.409) |
| 423-533 | §7 Cliente OpenRouter: `.env` (l.425), transporte/cache/ledger (l.437), CLI (l.498), testes mockados (l.513) |
| 534-570 | §8 Orquestrador: pasta de run (l.536), retomada (l.552), orçamento por agente (l.563) |
| 571-599 | §9 Orçamento de chamadas por fase |
| 600-756 | §10 Texto completo dos prompts e esquemas (10.1 fragmentos … 10.17 ping) |
| 757-779 | §11 Fatias de implementação (12) |
| 780-804 | §12 Riscos (l.782) e perguntas ao usuário (l.798; P1 = comprar US$10) |

## Leia o original só se...
- for mexer em prompt específico → só a subseção de §10 correspondente (compare com `app/prompts/`, que manda);
- for alterar orçamento/limites → §6.3 e §9;
- precisar da justificativa de uma decisão do swarm que o ARCHITECTURE não explica.
Para RODAR o swarm, não precisa deste arquivo: `06_swarm/CONTEXT.md` + skill `/clippia`.
