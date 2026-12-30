# Plano de implementação — Aquecimento de contas (motor do scraper)

**PRD:** `docs/prds/aquecimento-contas/prd.md` · **Gates:** `docs/prds/aquecimento-contas/gates.md`
**Regra de execução:** uma fase = um commit (ou poucos), testes verdes e gate aprovado antes da próxima. Depois de fase que toca código: `graphify update .`.
**Estimativa relativa:** P (≤ meia sessão), M (1 sessão), G (2+ sessões).

## Linha do tempo e dependências

| Ordem | Fase | Depende de | Pode correr junto com |
|---|---|---|---|
| 1 | F0 — Rede de proteção | — | — |
| 2 | F1 — Config + planejador + estado + `plan`/`status` | F0 | — |
| 3 | F2 — Executor via browse (`run`) | F1; trava de conta própria por plataforma (não exige `accounts-routing` implementado, mas consome o resolver se ele existir) | — |
| 4 | F2b — Comentários aprovados (condicional) | F2 com ≥3 sessões limpas + OK do usuário | — |
| 5 | F3 — Cadência/ajuste (condicional) | F2/F2b conforme o gate | — |

F1 antes do executor de propósito: uma semana de planos dry-run conferidos de graça (o sorteio e os tetos se provam no papel) antes de qualquer clique real — mesmo espírito do `--dry-run` do tick.

---

## F0 — Rede de proteção · P
Entregáveis: testes existentes do scraper verdes como baseline (`config`, `tick`, `cli`); nenhum teste novo de warmup ainda.
Arquivos: (nenhum) — só rodada de baseline.
Rollbacks: n/a.
Gate: G0.

## F1 — Config, planejador, estado, `plan`/`status` · M
Entregáveis:
- Bloco `warmup:` em `settings/scraper.yaml` + campos validados em `ScraperConfig` (faixas inteiras, tetos, contas com `browser`/`username_esperado`/allowlist; erro nomeado por campo, molde `ScraperConfigError`).
- `app/scraper/warmup/models.py` (`warmup-plan/1`, JSON canônico, sha1), `planner.py` puro (RF2–RF4, RF13: 80/20, restrições, cooldowns, dia de descanso, janela sugerida), `state.py` (`warmup-state/1` atômico sob `data/warmup/<conta>/`).
- CLI `clippia scraper warmup plan --account <id>` (imprime plano+sha1, zero escrita, zero sessão) e `... status --account <id>` (RF12).
- Testes novos: config, planner (seed determinística varia tempos), state (§9 do PRD).
Arquivos: `settings/scraper.yaml`, `app/scraper/config.py`, `app/scraper/warmup/{__init__,models,planner,state}.py`, `app/factories/scraper/cli.py`, `app/tests/test_warmup_{planner,state}.py` (+ config em `test_scraper_config.py`).
Rollback: reverter o commit; `data/warmup/` é descartável (estado recriável do zero, sem ação real ter rodado).
Gate: G1.

## F2 — Executor via browse (`run` com trava de conta) · M
Entregáveis:
- `app/factories/campaign/warmup.py`: executor sobre `BrowseSessao(browser_id=...)` — trava RF7 (browser + identidade por plataforma, retries molde `_checar_conta`), execução do plano na ordem com sleeps sorteados, conferência pré/pós-ativa (RF8), parada nomeada (RF9), cadeado por conta.
- CLI `clippia scraper warmup run --account <id> --confirm <plan_sha1>` (RF6): re-planeja, compara sha1, recusa plano vencido/divergente sem abrir aba social.
- Log `warmup-run/1` append-only por run (RF11) e atualização do estado só com ação conferida.
- Testes novos: executor com fake de sessão (§9 do PRD) — conta errada/não exposta = 0 cliques, anti-reclique, parada no meio grava parcial.
Arquivos: `app/factories/campaign/warmup.py`, `app/factories/scraper/cli.py`, `app/tests/test_warmup_executor.py`.
Rollback: reverter o commit e `warmup.enabled: false` na config (kill switch RF14 desliga na hora, sem deploy).
Gate: G2.

## F2b — Comentários aprovados · M (só com OK após a F2)
Entregáveis:
- Captura somente-leitura do contexto do alvo (`warmup-comment-context/1`, RF15) e registro de rascunho (`warmup-comment-draft/1`, RF16) via loader validador; fila local sob `data/warmup/<conta>/comentarios/`.
- CLI `clippia scraper warmup comments approve|reject <draft_id>` (só marca estado; aprovar nunca posta, RF17).
- Planner/executor: ação `comment` só com rascunho aprovado dentro da validade (`draft_id`+`texto_sha1` no plano), tetos 1/sessão e 1/dia, reply só criador/pinado, dwell de leitura, envio único com confirmação e `confirmacao_duvidosa` sem reenvio (RF18). `comentarios.enabled` nasce `false` na config.
- Testes novos: contexto saneado, rascunho sem aprovação nunca entra no plano, hash divergente nunca digita, tetos/cooldown de comentário, reply restrito.
Arquivos: `app/scraper/warmup/{context,comments}.py` (novos), `app/scraper/warmup/planner.py`, `app/factories/campaign/warmup.py`, `app/factories/scraper/cli.py`, `settings/scraper.yaml`, `app/tests/test_warmup_comments.py` (novo).
Rollback: `comentarios.enabled: false` (imediato) + reverter o commit; fila local descartável, nenhum texto volta a postar.
Gate: G2b.

## F3 — Cadência e ajuste de defaults (condicional) · P
Entregáveis: relatório no `status` (sessões/ativos/pulos da semana), revisão das faixas/tetos de §7.2 com a distribuição real dos dwells dos logs; **só com OK explícito**, avaliar registro manual de tarefa agendada (`schtasks` como o tick — o código nunca se auto-registra [V molde `app/scraper/README.md:280-288`]).
Arquivos: `app/scraper/warmup/` (relatório), `settings/scraper.yaml` (defaults), docs do runbook (§3 do doc 24 ganha ponteiro pra este PRD).
Rollback: defaults de volta ao commit da F2; tarefa agendada removida com `schtasks /Delete`.
Gate: G3.

---

## Resumo

| Fase | Tamanho | Toca dados do usuário? | Muda comportamento? | Gate |
|---|---|---|---|---|
| F0 baseline | P | não | não | G0 |
| F1 plano/dry-run | M | não (estado novo sob `data/warmup/`, gitignored) | não (comando novo, tick intacto) | G1 |
| F2 executor | M | ação real em conta social, com `--confirm` | ação real só via `warmup run` confirmado | G2 |
| F2b comentários | M | texto público em conta social, só com rascunho aprovado | só com `comentarios.enabled` + OK do usuário | G2b |
| F3 cadência | P | idem F2 | só com OK; defaults sobem | G3 |

Fora do plano, de propósito: comentário sem aprovação (só F2b, desligada por default), DM/postagem, agendamento automático antes da F3, qualquer mudança no tick de descoberta do CR.
