# Gates — Referências permanentes: top clips no moments.md

**Arquivo:** `docs/prds/topclips-moments/gates.md`
**PRD:** `prd.md` · **Plano:** `plano-implementacao.md`

---

## G0 — Preservador (Task 1)

| Gate | Verificação | Evidência |
|---|---|---|
| G0.1 Bloco sobrevive | `moments.md` fictício com bloco `TOPCLIPS` → `regerar()` → bloco byte a byte no arquivo final | `test_moments_topclips_preserve` |
| G0.2 Sem bloco = sem seção | arquivo sem marcadores regenera sem bloco (sem inventar) | teste unitário dos helpers |
| G0.3 Recusa preservada | arquivo sem cabeçalho swarm segue recusado (comportamento atual intacto) | teste existente do `regerar` |

## G1 — Seção escrita (Task 2)

| Gate | Verificação | Evidência |
|---|---|---|
| G1.1 Fidelidade | tabela vs YAML: rank/views/user/post/title idênticos, 7/7 linhas | diff mecânico no relatório |
| G1.2 Frescor declarado | data citada = `captured_at` do YAML; warning 7≠10 presente; disclaimer presente | leitura da seção |
| G1.3 Hook honesto | toda célula `mm:ss (auto-sub)` com origem ou `— (não medido)`; **zero `0:00` assumido** (calibração: hook falado em 0:04 da legenda = célula `0:04 (auto-sub)`) | leitura das células |
| G1.4 Scratch limpo | nenhuma legenda gravada em `documentos/` ou `transcricao/`; scratch apagado | listagem dos dirs |

## G2 — Sobrevivência ponta a ponta (Task 2, passo 5)

| Gate | Verificação | Evidência |
|---|---|---|
| G2.1 Regeneração real | comando oficial de regeneração do `moments.md` roda 1×; seção + hooks intactos no arquivo | diff antes/depois |

## G3 — Refresh (Task 3)

| Gate | Verificação | Evidência |
|---|---|---|
| G3.1 Porte por URL | YAML v2 simulado: item que fica mantém hook; item novo entra `—`; item que sai some | teste em tmp |
| G3.2 Procedimento escrito | dono/arquivo/comando exatos registrados | leitura do doc |

## Não-regressão

- `python -m unittest discover -s app/tests -p "test_moments_*.py"` + `test_cli_registry.py` verdes.
- Nenhum arquivo fora do escopo tocado (`moments_md.py`, teste novo, `moments.md` da campanha, docs do PRD).
