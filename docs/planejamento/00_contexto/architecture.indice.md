# Índice de `app/ARCHITECTURE.md` (84 KB, 536 linhas, ~21k tokens)

Não leia o original inteiro. Ache a seção aqui e use `Read app/ARCHITECTURE.md offset=<início> limit=<n>`.
Linhas regeneradas em 2026-12-06. Checagem: `python -I docs/planejamento/_tools/indice_check.py` (falha se as faixas não batem com os cabeçalhos e imprime as faixas atuais). Editou o original → rode o check no mesmo passo. Número de linha do original só existe aqui; os outros docs citam a seção pelo nome.

| Linhas | KB | Seção | Uma frase (copiada/condensada do original) |
|---|---|---|---|
| 1-6 | 0,4 | Abertura | `app/` é a casa de tudo; não existe `scripts/`. |
| 7-48 | 5,1 | Convenção de factory + Comandos por factory (l.34) | Factory = `app/factories/<nome>/` com `factory.json` (`factory/1`, validado em `cli/factory_contract.py`) + `cli.py`; tabela factory → comandos → código. |
| 49-60 | 2,0 | IA passo 1 (OpenRouter só free) | Camadas `core/llm_client.py` (urllib, retry 429/5xx, `mask` da chave) e `core/llm_catalog.py` (regra "gratuito"). |
| 61-72 | 2,4 | IA passo 2: orquestrador do swarm | Runner `factories/agents/swarm/runner.py`, grafo `swarm.json` (`swarm/1`): fase → agente → capacidade do roteador → `gate`. |
| 73-82 | 3,3 | IA passo 2b: swarm v2 | Duração única em `core/contracts.DUR_MIN/DUR_MAX` (25-60 s), `HOOK_MAX_S` 3,5 s; `prompt_store` injeta `{DUR_RULE}`. |
| 83-92 | 4,9 | IA passo 3: criação, revisão, visão, benchmark | Grafo `episode_map → moment_finder → critic → [PORTÃO] → moments` e `critic → fit → creator → rules_reviewer → visual_check`. |
| 93-99 | 3,4 | IA passo 4: `visual_planner` e `swarm-make` | Capacidade `visual_plan` do `routing.json`; criativo do nível avançado sai do Claude para modelos free. |
| 100-109 | 4,5 | IA seleção v3 | Seleção NÃO filtra por risco: `imagem_negativa` etc. são anotações no `critic.gate.md`; usuário decide. |
| 110-129 | 1,7 | Motor de áudio: gritos e reações | Detecção acústica em `moments/signals.py`, ligada ao `find` e à evidência do swarm. |
| 130-142 | 1,3 | Princípios | Estágios só conversam por JSON versionado (`schema: "x/1"`); nenhum estágio importa outro. |
| 143-166 | 2,2 | Árvore do app (FINAL) | Árvore de pastas de `app/`. |
| 167-181 | 2,2 | Momentos MONTADOS (`moments/1` estendido) | Momento = peças montadas (cold open/setup/tensão/payoff), não recorte cru. |
| 182-196 | 2,1 | Pré-voo (`edit/preflight.py` + `/clip-preflight`) | Roteiro tocado lido como espectador frio antes do render (origem: C22). |
| 197-216 | 1,9 | Auditoria de erros (`factories/audit`) | `clippia clip-audit --campaign C --clip C## [--recipe] [--refresh-preflight]`. |
| 217-234 | 2,9 | Corte dentro da frase (`edit/seams.py`) | Whisper cola palavras (82% das fronteiras com intervalo zero), erra ±50-100 ms; guardas de emenda. |
| 235-256 | 3,1 | Fábrica de edição (`app/factories/edit`) | Receita = formato; clip.json = conteúdo. Saída em `<campanha>/cortes/C##/`. Mudar visual de todos = editar `recipe.json`. |
| 257-276 | 4,1 | Fluxo de edição assistida | Scorecard, cartões e guardas; provado no C14 (arquivos no legado `content/.../cuts/`). |
| 277-289 | 3,2 | Nível avançado `advanced-papel` (= `split/papel`) | `layout.type = split-stage`, `overlay.engine = hyperframes`; provado no C23; LAB até a Reach (regra 11). |
| 290-315 | 2,6 | Receita `split-video` (= `split/video`) | Vídeo externo embaixo; oficializada a partir do split-c do C22. |
| 316-332 | 1,6 | Receita `gaming/split-uefn` v3 | 1080×1920, `layout.type = split-video`, `video_h = 858`. |
| 333-353 | 1,8 | Factory `vision` e webcam | Detecção de rosto local substitui a máscara de pele de `edit/camera.py`. |
| 354-360 | 0,5 | Logger centralizado | `core/log.py`, `Logger` por comando aberto por `cli.output.executar`. |
| 361-381 | 2,0 | Layout padrão da campanha (**LEGADO**) | Árvore antiga de `content/` (`raw/`, `cuts/`); o vigente é "Reorganização de pastas". |
| 382-394 | 0,7 | Dados fora do app (**LEGADO**) | Árvore antiga de `content/`. |
| 395-417 | 2,2 | Biblioteca de elementos (`content/assets/`) | Biblioteca global local/gitignored. |
| 418-444 | 3,5 | Reorganização de pastas (EXECUTADA 2026-12-04) | **Vigente:** raiz das saídas em `settings/*.yaml`, só `cortes/`, sem flag de CLI; l.431+ é histórico. |
| 445-461 | 1,0 | Pipeline alvo | Tabela estágio × estado × origem. |
| 462-465 | 0,3 | Regra de entrada de método de descoberta | Experimento nasce como factory; vira padrão após ≥2 episódios sem editar código. |
| 466-472 | 0,5 | Riscos da rodada 1 | Gabarito fraco (14 cortes do `.llc` cobrem 78% de 0-434 s). |
| 473-487 | 5,1 | Interlúdios de motion (factory `motion`) | Animações ~2 s sobre fala contínua; l.485 contrato `interlude-template/1` (tipos gerados por IA como DADO). |
| 488-492 | 0,7 | Fases narrativas (`phases`) | `core/phases.py`: `hook → setup → tension → [twist] → payoff`. |
| 493-498 | 2,8 | IA SEO: `creator_v2` e `swarm-post` | `titles` (3, ≤100), `caption_short` (≤150 + hashtags), `youtube_description`. |
| 499-503 | 1,2 | Face tracking (`track/1`) | `clippia track --clip C##`: nariz por frame (BlazeFace), suavização offline, RDP. Implementado (v0+v1; só `simple/plus` liga). |
| 504-508 | 1,0 | Presets e camadas | `edit/presets/{captions,tracking}.json`; receita escolhe `"captions": {"preset": ...}`. |
| 509-511 | 0,4 | Face tracking e cameras[] | Sem rosto ou 2+ rostos → `cx` da janela de `cameras[]`, senão `framing.default_cx`. |
| 512-527 | 1,4 | Receitas de podcast: 3 raízes + variantes | Tabela nome × mãe × nome antigo; aliases em `core/naming.py::RECIPE_ALIASES`. |
| 528-536 | 1,8 | Regras de receita e decisões fixas | Trava de B-roll, pré-voo, duração oficial 25-60 s, legado `content/`, atempo, LosslessCut/CapCut (vindo do `AGENTS.md` raiz). |

## Leitura por tarefa
- Renderizar/editar clipe: 182-196, 235-256, 512-536 (≈8 KB).
- Swarm: 61-109 + 493-498 (≈23 KB; leia só o passo que precisa).
- Receita nova: 7-48 (convenção), 235-256, 504-536.
- Extração/seleção: 100-129, 167-181, 217-234, 528-536 (duração).

## Ressalvas
- `cuts/C##/` só aparece em prova histórica (C14/C22/C23, que estão no legado `content/`) e nas seções marcadas LEGADO/Histórico; o vigente é `cortes/C##/`.
- Histórico fora do caminho de leitura: `docs/planejamento/_archive/nome-prd.md`, `docs/planejamento/_inventory/ICM-1A-inventory.md` e `ICM-1B-proposal.md`.
