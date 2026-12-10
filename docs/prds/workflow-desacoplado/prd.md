# PRD — Workflow desacoplado: contrato por fase, nome único de artefato, fronteira swarm ↔ edit

**Arquivo:** `docs/prds/workflow-desacoplado/prd.md`
**Status:** aprovado pelo usuário em 2026-12-10 (Q1-Q5 respondidas, §9); em execução por subagentes Sonnet orquestrados
**Documentos irmãos:** `plano-implementacao.md` (fases F0-F8) · `gates.md` · `elicitacao-log.md`.
**Relação:** consolida o que `swarm-simplificacao` (rev. 7), `post-json` e `campaign-context` tocam separadamente. Não substitui nenhum. Não altera os 5 comandos congelados.
Legenda: **[V]** verificado (arquivo:linha ou comando) · **[H]** hipótese, não lida/medida · **[E]** estimativa.
Análise só de leitura: 0 LLM, 0 render, 0 `.env`, `bruto/` e `.clippia/` intocados.

## 1. Problema

O pipeline já tem a regra certa escrita (`app/ARCHITECTURE.md`, "Princípios": estágios só conversam por JSON versionado, nenhum importa outro). O código a cumpre **nas fases de dados** (`stages`, swarm `episode_map → pool → medidas → nota → moments`) e a quebra **nas bordas**, onde nasceram os bugs recentes: nome de arquivo duplicado, aviso que mente, import por dentro de outra factory. O guarda automático (`test_arquitetura.py:122-131`) só olha import de `cli.py` de outra factory, por isso passa.

### 1.1 Mapa do fluxo real (corrige a lista do pedido)

Ao ler `swarm.json` e os `factory.json`: o grafo do swarm tem **5** fases (`episode_map`, `pool`, `medidas`, `nota`, `moments`); existe uma fase `units/align` (`factories/stages`) entre transcrição e `episode_map` que a lista omitia; e **`swarm make --ids` não é uma fase, são cinco fundidas** (clip.json, plano de B-roll, pré-voo, render, clip-score) numa função (`make.py:473-560`, passos injetáveis). `post.json` (`post/1`) está parcial no código (`edit/post.py`, `edit/validar.py`, `swarm/postpack.py`) e `clippia context` **não existe** (nenhuma factory `context`).

| # | Fase | Comando (roda sozinha?) | Entrada | Saída (schema) | Escreve → lê | Estado oculto | Entrada falta | Status |
|---|---|---|---|---|---|---|---|---|
| 1 | download do episódio | `download-episode` (sim) | URL; `documentos/fontes.yaml` | `bruto/<ep>.*` | download → transcribe, render | yt-dlp, `settings/paths.yaml` | erro | [H] |
| 2 | transcrição + saúde | `transcribe` (sim) | `bruto/` | `transcricao/<nome>.json` `{duration, segments}` (`transcribe.py:95`), `*.progress.json` | transcribe → units, saúde | cache `blk_*.json` | erro; a saúde só **avisa** (`run.json.health`) | [V] saída, [H] resto |
| 3 | units/align | `units`, `align` (sim) | transcrição | índice de unidades (`core/units_index.py`) | stages → todos | cache em `.clippia` [H] | `units_for` gera sozinho (`montar.py:18`) | [V] parcial |
| 4 | episode_map | `swarm run --until episode_map` | units, `swarm.json.params.dimensionamento` | `episode_map.json` (`episode_map/3`, `episode_map.py:368`) | fase → pool, nota | cache LLM sha1, orçamento | falha total do mapa = erro | [V] |
| 5 | pool | `--until pool` | episode_map, units, palavras | `pool.json` | fase → medidas, nota, moments | idem | lacuna: conserta por código ou anota risco | [V] |
| 6 | medidas (loop) | `--until medidas` | pool | `medidas.json` por id | fase → nota, moments | `dimensionamento.medidas` | sem a fase, saída idêntica (teste) | [V] |
| 7 | nota | `--until nota` | episode_map, pool, medidas | `nota.json` | fase → moments | LLM, lotes | erro claro | [V] |
| 8 | moments | `swarm run` (fim) | pool, nota, medidas | `moments.json` (**moments/1**) + `documentos/moments.md` | fase → `make`, `clip`, `eval` | wrapper `moments_fase.json` | `moments.md` só se o cabeçalho for do swarm | [V] |
| 9 | clip.json | `swarm make --ids` ou `clip` | momento, receita, palavras | `cortes/<NNN>/_fontes/<v>/clip.json` | `montar_spec` → render | `cameras.json`, `settings/naming.yaml` | "sem cameras.json" vira aviso | [V] |
| 10 | assets/B-roll | `download-asset`, `assets-*`; plano dentro do `make` | `broll.md`, biblioteca | `broll.md`, sidecar `video-meta/1`, `manifesto.json` | `make`/download → pré-voo, render | `gatilhos.yaml`, índice de reuso | linha `pendente` trava o pré-voo | [V] |
| 11 | pré-voo | `clip --preflight-only`, `make` | clip.json, recipe, palavras, política | `preflight.md` (ERRO/AVISO) | edit → usuário, render | `cameras.json`, `exclusoes`, `gatilhos` | checagens somem em silêncio (A2) | [V] |
| 12 | render | `render`, `make --render` | clip.json, recipe | `cortes/C##/<receita>.mp4` | edit → score, post | ffmpeg, HyperFrames | ERRO do pré-voo bloqueia | [V] |
| 13 | clip-score | `clip-score` (sim) | mp4 | relatório de score | edit → post | — | — | [H] |
| 14 | post | `swarm post`, `post-seo` | clip, `post.json` (`post/1`) | `post.json`/`post.md` | edit/swarm → usuário | LLM | — | [H] (PRD `post-json`) |
| 15 | tracking | `campaign-tracking` | clipes postados | `documentos/tracking.md` | campaign → usuário | — | — | [H] |
| 16 | campaign-context | não existe | — | — | — | — | — | PRD à parte |

### 1.2 Acoplamentos pedidos, verificados

| # | Acoplamento | Veredito | Evidência |
|---|---|---|---|
| A1 | Colisão `moments.json` (fase × doc `moments/1`) | **[V] remendada, causa ativa.** Não há regra geral: `ARQUIVO_FASE` é um `dict` de 2 entradas; a próxima colisão só aparece em execução (`RuntimeError`). | `runner.py:155,159,402-403` |
| A2 | `cameras.json` manual e avisos | **[V]** (a) `camera.plan` avisa "sem cameras.json" sempre que não há `webcam_roi`, e `simple-plus` não tem `webcam_roi` (só `tracking.enabled` e `framing.default_cx`): aviso falso. (b) sem o arquivo, `names`, `logo_findings` e `camera_findings` ficam mudos sem dizer que não rodaram. | `camera.py:208-210`; `recipe.json` de simple/plus; `helpers.py:63,96,106`; `preflight.py:385-390` |
| A3 | `swarm make` ↔ `edit` | **[V]** swarm importa **por dentro** de edit: `montar`, `recipe`, `render`, `resolve`, `broll_plan`, `broll_reuse`, `broll_slots`, `people`, `timeline`, `preflight`, `camera`, `advanced`, `scorecard`, `post` (14 módulos, 7 arquivos). `edit` não importa swarm (grep = 0): dependência de mão única. `montar.py:30-35` (edit) lê `runs/*/moments.json`, isto é, edit conhece o layout de run do swarm. | `make.py:431,432,474,476,505`; `nota.py`; `pregate.py`; `speakers.py`; `visual_planner.py`; `postpack.py` |
| A4 | Formatos de B-roll | **[V] 5 formatos, cada um com um dono:** `broll.md` (plano + estado manual), `clip.json.broll[]` `{file,start,end,src_start}`, sidecar `video-meta/1`, `manifesto.json` por episódio, índice de reuso em memória (`RU.build_index`). O render lê `broll.md` quando o clip.json não traz `broll`. Quebra não observada; falta teste que ligue plano → `carregar` → render. | `download/asset.py:158-189`; `render.py:605-636`; `make.py:429-470` |
| A5 | Pré-voo × texto de tela | **[V]** `preflight.findings` aceita `moment_referents` e **nenhum chamador o passa**: o desambiguador por episode_map nunca roda; o swarm não tem como alimentar o pré-voo. | `preflight.py:62,102-110`; `helpers.py` (chamada sem o argumento) |
| A6 | Config espalhada | **[V]** 34 referências a `naming.yaml/routing.json/swarm.json/paths.yaml/campaigns.yaml`; fontes: `settings/*.yaml` (caminhos, nomes), `swarm.json` (dimensionamento), `routing.json` (modelos), `recipe.json`, `.env`. **[H]** nenhuma flag muda caminho (conferir na F0). | grep |
| A7 | Replay fora do runner | **[V] corrigido para as fases** (`test_swarm_e2e.py:53` usa `run_graph` real). **Resta:** `make_ids` só é testado com `preflight_fn/render_fn/score_fn/spec_fn` injetados; o `montar_spec` real, o `broll.md` e o `carregar` do render nunca andam juntos. | `test_swarm_e2e.py:68`; `make.py:473-479` |
| A8 | Orçamento/rate limit | **[V] mora no `core`** (`llm_budget.py`, `rate_limiter.py`, `llm_client.py`); o swarm lê `client.budget` (`make.py`). **[H]** nada garante que uma fase nova conte requisição; sem teste. | `core/llm_*.py` |
| A9 | Regras duras × escrita | **[V]** `moments.md` é a única escrita do swarm em `documentos/`, com trava de cabeçalho. **[H]** que nenhum código chame `clip-review`/`gatilhos-approve` (grep na F0). | `moments_md.py:23` |

### 1.3 Causa comum

Cada fase "possui" um nome de arquivo ou uma regra por convenção, e **nada falha cedo quando duas disputam**. A colisão (A1), o aviso que contradiz a receita (A2), o parâmetro morto (A5) e o import por dentro (A3) são o mesmo defeito: contrato implícito.

## 2. Objetivos (medíveis)

| ID | Objetivo | Medida |
|---|---|---|
| O1 | Nome de artefato único por construção | 0 `dict` de exceção; teste falha se dois escritores resolvem ao mesmo caminho |
| O2 | Nenhum aviso falso nem checagem muda | `simple-plus` sem `cameras.json` não emite "sem cameras.json"; checagem pulada aparece no `preflight.md` |
| O3 | Fronteira swarm → edit por 1 porta | `swarm/` importa de `factories.edit` só `api` (hoje 14 módulos) |
| O4 | "Momento por id" com 1 regra | 1 função; hoje 3 (`montar.py:30-35`, `make.py:332-356`, `runner.py:118-123`) |
| O5 | `make --ids` testado com o `montar_spec` real | 1 teste ponta a ponta sem rede e sem ffmpeg |
| O6 | Código não cresce | saldo de linhas ≤ 0 em `app/` (exceto testes); **não fecha**, ver §6 |

## 3. Não-objetivos (YAGNI)

- Nenhum framework de fases, registro de plugins, barramento de eventos, classes base, Pydantic.
- Não unificar as fontes de config nem os formatos de B-roll (A4/A6): sem defeito observado.
- Não dividir `make.py` (697 linhas) nem criar `context`. Não mexer nos 5 comandos congelados.
- Não corrigir texto de tela por IA; não chamar `clip-review`/`gatilhos-approve`.

## 4. Princípios (cada um com seu teste)

| # | Princípio | Verificação |
|---|---|---|
| P1 | Uma fase lê e escreve só arquivos com `schema`, em lugar previsível (`runs/<run>/`, `documentos/`, `cortes/`). | e2e no runner real (existe) |
| P2 | **Nome de artefato tem um dono.** Wrapper de fase = `<id>.phase.json`; documento de domínio = nome do schema (`moments.json`). Nunca coincidem. | teste: nenhum `_files` termina em `.phase.json`; escritor duplicado falha |
| P3 | Uma factory importa de outra só a **porta pública** (`api.py`), nunca `cli.py` nem módulo interno. | `test_arquitetura` ampliado (F4) |
| P4 | **Degradar com aviso, nunca em silêncio**: checagem pulada vira linha "Não verificado" no relatório. | teste de pré-voo sem `cameras.json` (F2) |
| P5 | Aviso só existe se a receita depende do que falta. | teste com `simple-plus` |
| P6 | Fase roda sozinha com fixture: entrada = pasta de arquivos, saída = pasta de arquivos. | `--until <fase>` + golden (existe para 4-8) |

## 5. Contratos propostos (só o que muda)

1. **Wrapper de fase:** `runs/<run>/<id>.phase.json` (hoje `<id>.json`, com a exceção `moments_fase.json`/`medidas_fase.json`). Leitura tenta `.phase.json` e cai no nome antigo (runs existentes; ~8 linhas). Remove `ARQUIVO_FASE`.
2. **Momento por id:** `core/moments_doc.py::resolver(c, id, run=None) -> (run, momento)`, regra única ("run indicado, senão o mais recente que contém o id"), usada por `edit/montar.py`, `swarm/make.py` e `swarm/runner.py` (~25 linhas, remove ~45).
3. **Porta do edit:** `factories/edit/api.py`, só `import`/`__all__`: `montar_spec`, `recipe.load`, `resolve.load_words`, `montar_plano_broll`, as checagens de texto do pré-voo que `nota`/`pregate` usam, `Timeline`. ≤ 40 linhas.
4. **Plano de B-roll mora no edit:** `montar_plano_broll` (`make.py:429-470`, ~45 linhas) só usa módulos do edit; vai para `edit/broll_plan.py` com a chamada de IA **injetada** (`textos_fn`). O swarm passa `ctx.ask`.
5. **Câmera:** sem `cameras.json` e sem `webcam_roi`, `montar_spec` não depende do arquivo (janela = rosto detectado ou `default_cx`; nomes do roteiro = pessoas do `episode_map` quando o momento as tem). `camera.plan` só avisa se a receita não tem `tracking.enabled` nem `webcam_roi`; o `preflight.md` ganha seção final `Não verificado:` com cada checagem pulada e o motivo (`logo`, `narrador`, `janelas de câmera`).
6. **Referentes:** `make` grava `referents` (ids de pessoa da ficha, do `episode_map`) no clip.json; `helpers.findings` passa `moment_referents`. O ERRO continua bloqueando; muda só a precisão.

7. **Orquestrador `clippia workflow` (decisão Q6).** Factory `factories/workflow/` com `factory.json`, `cli.py` (~120 linhas [E]) e `fases.json` (**dado**, não código): por fase, `comando` (argv do `clippia` existente), `precisa` (artefatos), `gera` (artefatos), `manual` (bool + motivo). Subcomandos: `workflow status` (o que está pronto, o que falta, o que espera o usuário, próximo comando exato), `workflow run [--until FASE]` (executa em ordem as fases não prontas e não manuais, parando na primeira manual ou falha), `workflow phase <nome>` (roda uma fase), `workflow make --ids ...` (chama `swarm make`). Regras: (a) chama os comandos **por subprocesso `clippia <cmd>`**, nunca importa outra factory (P3); (b) "pronta" = artefato existe e é mais novo que a entrada, decidido pelo `status` já existente quando possível; (c) fases `manual` (`clip-review`, `gatilhos-approve`, escolha de ids, OK de rascunho de IA, postagem) só imprimem o comando; (d) nenhum caminho novo, nenhuma flag de caminho; (e) os comandos antigos continuam registrados e funcionando; somem do `--help` via `help=argparse.SUPPRESS` (`cli/main.py` já usa isso no nível superior); (f) `--episode` obrigatório com 2+ lives (regra existente); (g) log único do `workflow` com o comando executado e o resultado. Não é motor de fases genérico: é uma tabela e um laço.

## 6. Remover ou fundir ([E])

| Item | Linhas |
|---|---|
| `ARQUIVO_FASE` e o caso especial (`runner.py:155,159,402-403`) | −4, +8 (fallback de leitura) |
| 3 resoluções de momento → 1 | −45, +25 |
| `montar_plano_broll` sai do swarm (move) | 0 |
| 14 imports internos → 1 `api.py` | −14, +35 |
| aviso falso de câmera | −1, +6 |
| `moment_referents` conectado | +6 |
| `factories/workflow/` (cli + `fases.json`) e ocultar comandos antigos | +130 (cli ~120, ocultar ~10) |
| **Saldo** | **≈ +150 linhas de código; ≈ +200 de teste** |

Franqueza: este PRD **não** reduz código (O6 não fecha); reduz risco. O orquestrador (F9) é a maior parcela; o ganho dele é menos comandos na ajuda e um único ponto de entrada.

## 7. Compatibilidade

- Comandos congelados (`swarm post`, `visual-plan`, `visual`, `make --recipes`): intocados; `test_swarm_contrato_comandos.py` roda em toda fase.
- Runs antigos: leitura com fallback; nada é renomeado nem apagado (`.clippia/` é somente leitura para a IA). Só runs **novos** gravam `.phase.json`.
- Clipes entregues e `clip.json` existentes: `referents` é opcional; spec sem ele se comporta como hoje.
- Schemas `moments/1`, `broll.md`, `clip.json`, `post/1`: **sem mudança**.

## 8. Riscos

| Risco | Mitigação |
|---|---|
| Leitor externo de `<fase>.json` quebra | grep na F0; fallback de leitura; só runs novos |
| `edit/api.py` vira depósito | teste limita a 40 linhas e proíbe lógica |
| Silenciar o aviso de câmera esconde problema real | seção `Não verificado:` mantém a informação, tira só o falso |
| Fingerprint de fase muda com o nome do arquivo | F1 mede: re-rodar com cache LLM = 0 requisição |

## 9. Decisões do usuário (2026-12-10)

| # | Pergunta | Resposta |
|---|---|---|
| Q1 | Wrapper de fase muda de nome só em runs novos? | **Sim**, só runs novos; antigos continuam lidos. |
| Q2 | `pronome_sem_referente` e o swarm | **Só passar os referentes** ao pré-voo; o ERRO continua; nada reescreve texto. |
| Q3 | `make.py` continua fundido? | Sim (padrão assumido: não dividir agora). |
| Q4 | Escopo | **Tudo, F0-F8.** O saldo de código não fecha em zero (§6); aceito. |
| Q6 | Orquestrador `clippia workflow` | **Sim.** Comandos antigos **escondidos da ajuda, não apagados**. Vai sozinho até `documentos/moments.md`; daí em diante só com `workflow make --ids` (montar + B-roll + pré-voo; render só com `--render`). Passos humanos (`clip-review`, `gatilhos-approve`, OK de rascunho de IA, escolha de ids, postagem): o `workflow` **para e avisa** o comando que falta, nunca contorna. Ver §5.7 e F9. |
| Q5 | Gerador de `cameras.json` | **Sem comando novo.** Integrar no fluxo existente: na geração do clipe (`montar_spec`, onde a detecção de rosto já roda), a janela de câmera sai do rosto/`default_cx` e vai para `clip.json.cameras[]`; nomes de falantes do roteiro vêm do `episode_map` quando não há `cameras.json`. O arquivo fica opcional (só logos/anúncios). Sem IA. Ver F2. |

## 10. Não verificado

Fases 1, 13, 14, 15 só por `factory.json` e cabeçalho de arquivo; schema de `clip-score`/`post.json` não lido; grep de chamadas a `clip-review`/`gatilhos-approve` e de flags que mudam caminho fica na F0; as 34 referências de config não foram classificadas uma a uma; `clippia test` não foi rodado.
