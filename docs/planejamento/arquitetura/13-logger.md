> Fonte original: `app/ARCHITECTURE.md` (seções "Logger centralizado (2026-12-03)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Logger centralizado (2026-12-03)

`core/log.py`: `ContextVar` com `Logger` por comando, aberto por `cli.output.executar`. Todo comando grava
`.cache/clippia/<cmd>-<ts>.jsonl` com `STEP/INFO/WARN/ERROR/ARQUIVO/METRICA/FIM` (tempo decorrido, contexto e caminhos;
chaves/textos de segredo mascarados). Factories chamam `from core import log as logevt; logevt.step(...)` sem passar logger.
`--json` devolve `log_jsonl`; `--compact` mostra `-> log: ... · eventos: ...jsonl`. Nenhum contrato de comando mudou.
O stdout capturado (modo compacto/json) vai para um único log legível rolante, `.cache/clippia/ultimas-1000.log`
(UTF-8 com BOM, append + trim atômico para no máximo as últimas 1000 linhas entre comandos; o campo `log` aponta
para ele). Os `.jsonl` por comando continuam como artefato de máquina.

Chamadas LLM (rev. 7): `LLMClient.complete` emite UM evento `llm_call` por chamada (`model`, `prompt_id`, `prompt_tokens`/`completion_tokens`/`total_tokens`, `latency_s`, `cache_hit`, `tentativa` na cadeia de modelos, `fase`; na falha `ERROR` com `erro`/`timeout`). O `ContextVar` não passa para threads sozinho: submissões paralelas usam `core.log.submit(ex, fn, ...)` e o runner marca a fase com `log.fase(pid)`. O `FIM` traz totais (`llm_chamadas`, `llm_total_tokens`...) e há um `INFO llm resumo <fase> / <modelo>` por par fase/modelo.
