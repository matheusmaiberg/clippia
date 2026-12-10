# Plano de implementação — Contexto de campanha

**PRD:** `docs/prds/campaign-context/prd.md` · **Gates:** `docs/prds/campaign-context/gates.md`
**Regra de execução:** o Opus planeja e revisa (só leitura); o Sonnet executa. Uma fase = um commit (ou poucos), com testes verdes e gate aprovado antes da próxima. Depois de fase que toca código: `graphify update .`. Revisor Opus **independente** (sessão nova, sem o histórico do implementador) fecha cada fase com G-INDEP.
**Estimativa relativa:** P (≤ meia sessão), M (1 sessão), G (2+ sessões).
**Restrição transversal (usuário, 2026-12-09): tudo desacoplado.** Todo arquivo novo fica em `app/factories/context/` e importa só `core`, stdlib e `yaml`. Fora da factory, só mudam: `core/cliplayout.py` (F0), `app/tests/*` (novos + a lista do `test_cli_registry.py`), `.gitattributes` (F0) e, com OK, docs/skill (F8). Nenhuma fase edita `edit/`, `agents/`, `moments/`, `campaign/`, `status/`, `runs/`.
**Pré-requisito:** OK do usuário no PRD e respostas de Q1-Q3, Q9 e **Q10** (dono de `documentos/moments.md`, disputado com `swarm-simplificacao` RF8; decide o nome do arquivo na F4/F5). Q4-Q8 podem ficar com a recomendação. Se `swarm-simplificacao` entrar antes, a F1 ganha os adaptadores de `pool/1` e da nota e a etapa "seleção" sai do `etapas.yaml` por `aplica:` (sem código).

## Linha do tempo e dependências

| Ordem | Fase | Depende de | Pode correr junto com |
|---|---|---|---|
| 1 | F0 rede de proteção + `cortes` legado + LF | — | — |
| 2 | F1 portas de leitura (puras, sem escrita) | F0 | — |
| 3 | F2 momentos: dedup e identidade | F1 (porta `runs`) | — |
| 4 | F3 fatos + `etapas.yaml` + avaliador | F1 | F2 |
| 5 | F4 modelo `context/1` + renderers puros com goldens | F2, F3 | — |
| 6 | F5 comando `context`: CLI, escrita atômica, idempotência, `--check` | F4 | — |
| 7 | F6 `moment show` | F2, F5 | — |
| 8 | F7 validação nas campanhas reais (temporário) | F5, F6 | — |
| 9 | F8 docs, skill e AGENTS (texto com OK) | F7 + OK | — |

F2 e F3 só disputam `fatos.py` (F2 exporta registros; F3 consome). Para não haver conflito, F2 não toca `fatos.py`: entrega `momentos.py` com entrada = lista de registros da porta `runs`.

---

## F0 — Rede de proteção, `cortes` legado e LF · P · Sonnet [muda comportamento]
Entregáveis:
- `.gitattributes` com `app/tests/golden/** -text` (e `*.md text eol=lf` só para `app/factories/context/**`); renormalizar nada além disso.
- `core/cliplayout.py`: `scan_clips` e `iter_clip_folders` passam a usar a pasta de cortes **resolvida pela campanha** (o mesmo que `Campaign.cortes` faz: `cortes` ou legado `cuts`) em vez de `root / pastas["cortes"]` (P12). Assinatura não muda (`campaign_root: Path`); resolver dentro do core por `_existente`-equivalente.
- Teste: fixture legado com `cuts/C01` ⇒ `scan_clips` devolve 1 clipe; fixture novo inalterado.
- Snapshot de `clippia status --campaign <fixture>` antes/depois (só a linha de cortes pode mudar no legado).
Arquivos: `.gitattributes`, `app/core/cliplayout.py`, `app/tests/test_cliplayout.py`.
Rollback: `git revert`; nenhum dado do usuário é tocado.
Riscos: outras factories que chamam `scan_clips` passam a ver clipes legados (efeito desejado; listar chamadores com `graphify query "scan_clips callers"` antes).
Gate: G0.

## F1 — Portas de leitura · M · Sonnet
Entregáveis: `app/factories/context/__init__.py`, `leitores/{__init__,base,fontes,transcricao,runs,clipes,review,post,tracking,assets,rejeicoes,config}.py`.
- `base.py`: `Leitura[T]` (`ok`, `valor`, `schemas_vistos`, `avisos`) e `ler_json(path, schemas_aceitos)` que nunca levanta (JSON ilegível ⇒ aviso `json_ilegivel`).
- Cada porta: constante `SCHEMAS`, função `ler(campanha: core.paths.Campaign, ...) -> Leitura[...]`, dataclasses de saída congeladas (`frozen=True`), listas sempre ordenadas por chave explícita.
- `runs.py`: adaptadores por `(schema do envelope, schema de data)`; registro de momento §7.4.2; classificação §7.4.1; aprovação do portão por `data_sha1`; episódio do run por `run.json` → `source_sha1` do cache de units → campanha de 1 live.
- `transcricao.py`: `units_atual` = sha1 de `transcricao/<ep>.json`; `units_do_run` = `source_sha1` de `.clippia/cache/stages/units/<units_sha1[:16]>.json` (só leitura).
- `clipes.py`: via `core.cliplayout`; versão final §7.5; parser de `preflight.md`; segmentos (`clip.json` vigente ou `clip-ai-draft.json`).
- `review.py`, `tracking.py`, `post.py`: regras replicadas (PRD §7.3).
Testes: `app/tests/test_context_leitores.py` (por porta: bom, schema desconhecido, corrompido, ausente); `app/tests/test_context_contratos.py` (porta × dono na mesma fixture: `swarm.runner.approval`, `edit.review.gerar_revisoes`, `campaign.tracking.TrackingFile`). Fixtures sintéticas em `app/tests/fixtures/context/` (campanha nova com 2 lives; campanha legada `cuts/` + `runs/`; units v1×v2; 3 runs com sobreposição). Sem dados reais no repositório.
Registro antecipado (obrigatório): `test_factory_sem_cli_nem_json_so_se_for_biblioteca` (`test_arquitetura.py:71-75`) reprova pasta de factory sem `factory.json`, e o registry reprova `factory.json` sem `cli.py` ou com comandos diferentes dos registrados (`cli/registry.py:51-58`). Por isso a F1 já cria `factory.json` (`comandos: ["context", "moment"]`) e um `cli.py` cujo `register(sub)` cria os dois parsers com uma função que imprime "em construção (F5/F6)" e sai 2, e acrescenta `"context", "moment"` ao `COMANDOS_ANTIGOS` de `test_cli_registry.py`.
Rollback: apagar a pasta da factory e reverter a linha do `test_cli_registry.py`.
Riscos: o leitor `runs` é o mais frágil (8 schemas). Mitigação: tabela de adaptadores com 1 fixture por linha.
Gate: G1.

## F2 — Momentos: dedup e identidade · P · Sonnet
Entregáveis: `app/factories/context/momentos.py` (puro): `agrupar(registros, limiar=0.6) -> [Grupo]` com ordem cronológica (run, prioridade do estágio, id), ligação completa, sobreposição `|A∩B|/min` em segundos, só dentro do episódio; `ancora`, `apelido M##`; `ligar_clipes(grupos, clipes, minimo=0.5)`; `estado(grupo, rejeicoes, clipes)` §7.4.5.
Constantes (`LIMIAR_DEDUP = 0.6`, `LIMIAR_CLIPE = 0.5`) com comentário citando o PRD §7.4.3 e os números medidos.
Testes: casos G-DEDUP (contido, encadeado A~B~C sem A~C, borda 0,59/0,60, episódios diferentes, units diferentes com mesmos segundos), estabilidade por prefixo (remover o último run não muda grupos anteriores), determinismo com entrada embaralhada.
Rollback: arquivo novo.
Gate: G2.

## F3 — Fatos, `etapas.yaml` e avaliador · M · Sonnet
Entregáveis: `fatos.py` (Leituras → dict plano; exceção de porta capturada aqui ⇒ fatos `desconhecido` + aviso `leitor_falhou`), catálogo de fatos declarado (nome, tipo, porta); `etapas.yaml` (conteúdo = tabela §7.6 do PRD); `avaliador.py` (carrega e valida o yaml: `id` único, `nivel`, `fato` no catálogo, chaves conhecidas, vocabulário `existe/igual/em/min/todos/algum/nao`; avalia `aplica → ok → alerta`; expande `{c} {e} {n} {saida}`; escolhe o próximo).
Testes: tabela de 8 fixtures de estado → próximo comando esperado (G-FONTE.1); G-ETAPA (yaml temporário com etapa extra); G-R1 (toda etapa cujo `proximo` contém `clip-review`, `gatilhos-approve`, `swarm-approve`, `download-episode` tem `quem: usuario`); G-DEGRADA (porta que levanta).
Rollback: arquivos novos.
Riscos: o yaml crescer em lógica (R13). O revisor recusa condição fora do vocabulário.
Gate: G3.

## F4 — Modelo `context/1` e renderers puros · M · Sonnet
Entregáveis: `modelo.py` (monta o dict `context/1`; `dados_ate` = maior ISO lido nas entradas; `entradas_sha1` §7.8), `schemas/context-1.schema.json` (validado com `core.jsonschema_lite`, desconhecido = ERRO), `render.py` com `checklist(m)`, `moments(m)`, `clips(m)`, `assets(m)` → `str` (LF, sem relógio, ordem explícita, truncamentos §7.4.5/§7.11).
Testes: goldens em `app/tests/golden/context/*.md` a partir de um `context/1` fixo (JSON de fixture), comparados em **bytes**; G-TOKENS sobre os goldens (fixture "Benavidez sintético" com 15 clipes/19 momentos e fixture de 60 clipes); G-ARQ.3 (`render.py` não importa `leitores` nem `core.paths`).
Rollback: arquivos novos.
Gate: G4.

## F5 — Comando `context` · M · Sonnet
Entregáveis: `cli.py` (o stub da F1 vira o comando real) com `context --campaign [--episode] [--no-write] [--check]`; escrita: compara bytes, `core.atomicio.write_text` só nos diferentes; RF3 (fora de `roots.saida` ⇒ não escreve), RF4 (sem marcador ⇒ não sobrescreve); retorno `dados` = `context/1` para `--json`; resumo de stdout ≤ 1 500 tok. O grupo `moment` continua stub até a F6.
Testes: G-SEMESCRITA (árvore de fixture com hash de todo arquivo antes/depois; só `documentos/{4}.md` mudam), G-DETERMINISMO (2 execuções; 2ª escreve 0 bytes e mtime intacto), RF3/RF4, `--check` exit 1 com `.md` adulterado, `--json` validado contra o schema.
Rollback: voltar o `cli.py` ao stub da F1.
Gate: G5.

## F6 — `moment show` · P · Sonnet
Entregáveis: `clippia moment show <M##|run/id> --campaign C [--episode E]` (§7.13): `parts` em segundos com as unidades do run (porta `transcricao`, cache só leitura), clipes ligados, rejeições, comando seguro com `--segs`. Sem cache de units ⇒ mostra ids e AVISO.
Testes: fixture com run em units v1 e transcrição v2 ⇒ o comando sugerido usa os segundos do run, nunca `--moment`; id canônico e apelido resolvem para o mesmo grupo; id inexistente ⇒ exit 1 com a lista dos 5 mais próximos.
Rollback: arquivo novo.
Gate: G6.

## F7 — Validação nas campanhas reais · P · Opus (só leitura) [lê dados do usuário]
Entregáveis: script no scratchpad que chama as funções puras (F1-F4) contra `david-benavidez`, `shannon-briggs` (legado) e, se o usuário quiser, `Emiru/Fortnite`, e grava os 4 `.md` **num diretório temporário** (scratchpad), nunca em `Cortes\` sem o OK de Q9. Relatório: momentos únicos (alvo 19 e 27), próximo comando, avisos esperados (P3, P4, P5, P9, P11, P14), tempo, tokens, hash da árvore da campanha antes/depois (0 alteração).
Rollback: nada a desfazer (sem escrita).
Gate: G7.

## F8 — Docs, skill e AGENTS · P · Sonnet (texto) + OK do usuário
Entregáveis: `app/ARCHITECTURE.md` (factory `context`, portas, `etapas.yaml`); skill `/clippia` (1 linha no mapa, texto do PRD §7.2); `AGENTS.md` §0 (1 linha, **só com OK**); `docs/prds/prds.resumo.md` (status). Opcional com Q6: `status` imprime "use `clippia context`".
Rollback: `git revert`.
Gate: G8.

## F-ext (opcional, Q4) — `preflight.json` · P · Sonnet [muda comportamento, fora da factory]
O pré-voo grava `preflight.json` (achados) ao lado do `.md`; a porta `clipes` prefere o JSON e cai no parser do `.md`. Só com OK, porque mexe em `edit/`. Não bloqueia nenhuma fase acima.

---

## Resumo

| Fase | Tamanho | Executa | Toca dados do usuário? | Muda comportamento? | Gate |
|---|---|---|---|---|---|
| F0 | P | Sonnet | não | sim (`scan_clips` vê `cuts/`) | G0 |
| F1 | M | Sonnet | não | 2 comandos stub (exit 2) | G1 |
| F2 | P | Sonnet | não | não | G2 |
| F3 | M | Sonnet | não | não | G3 |
| F4 | M | Sonnet | não | não | G4 |
| F5 | M | Sonnet | não (fixtures) | comando novo | G5 |
| F6 | P | Sonnet | não | comando novo | G6 |
| F7 | P | Opus | só leitura | não | G7 |
| F8 | P | Sonnet + OK | não | docs | G8 |

Fora do plano, de propósito: consertar P3/P4/P8 (achados colaterais, PRD §1.3; cada um vira tarefa própria se o usuário aprovar Q8); migrar dados; cliente Postiz; cache persistente; ler `episode_map.stories` (Q7); trocar `status`/`runs` (Q6).
