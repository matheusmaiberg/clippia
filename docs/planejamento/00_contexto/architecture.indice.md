# Índice de `app/ARCHITECTURE.md` (74 KB, 545 linhas, ~19k tokens)

Não leia o original inteiro. Ache a seção aqui e use `Read app/ARCHITECTURE.md offset=<início> limit=<n>`.
Linhas regeneradas em 2026-12-10. Checagem: `python -I docs/planejamento/_tools/indice_check.py` (falha se as faixas não batem com os cabeçalhos e imprime as faixas atuais). Editou o original → rode o check no mesmo passo. Número de linha do original só existe aqui; os outros docs citam a seção pelo nome.

| Linhas | KB | Seção | Uma frase (copiada/condensada do original) |
|---|---|---|---|
| 1-6 | 0,4 | Abertura | `app/` é a casa de tudo; não existe `scripts/`. |
| 7-48 | 5,3 | Convenção de factory | Factory = `app/factories/<nome>/` com `factory.json` (`factory/1`, validado em `cli/factory_contract.py`) + `cli.py`; tabela factory → comandos → código. |
| 49-62 | 2,6 | IA passo 1: provedor, cliente e cache | NVIDIA direto por padrão (qualquer modelo NVIDIA); OpenRouter só `:free`; `core/llm_client.py` (1 reparo, cadeia de 2 modelos, timeout 120 s, breaker em memória). |
| 63-87 | 5,5 | Swarm v4: pool, lacunas, nota, `moments.md` | Grafo `episode_map → pool → nota → moments`; nada é removido; `swarm make --ids` em `simple-plus` com `broll.md`; comandos por clipe mantidos (`post`, `visual-plan`, `interludes`, `visual`, `make --recipes`). |
| 88-109 | 1,8 | Motor de áudio: gritos e reações | Detecção acústica em `moments/signals.py`, ligada ao `find` e à evidência do swarm. |
| 110-123 | 1,4 | Saúde da transcrição | `core/transcript_health.py`: lacunas ≥ 6 s (`fala_perdida` × `silencio`), repetições e capítulos; `swarm run` só avisa (`run.json.health`, sem bloqueio). |
| 124-137 | 1,2 | Reparo das lacunas | `transcribe --repair-gaps` re-transcreve janelas de `fala_perdida`; preview por padrão, `--apply` só com OK (backup e escrita atômica). |
| 138-150 | 1,3 | Princípios | Estágios só conversam por JSON versionado (`schema: "x/1"`); nenhum estágio importa outro. |
| 151-174 | 2,2 | Árvore do app (FINAL) | Árvore de pastas de `app/`. |
| 175-189 | 2,2 | Momentos MONTADOS (`moments/1` estendido) | Momento = peças montadas (cold open/setup/tensão/payoff), não recorte cru. |
| 190-204 | 2,1 | Pré-voo (`edit/preflight.py` + `/clip-preflight`) | Roteiro tocado lido como espectador frio antes do render (origem: C22). |
| 205-224 | 1,9 | Auditoria de erros (`factories/audit`) | `clippia clip-audit --campaign C --clip C## [--recipe] [--refresh-preflight]`. |
| 225-242 | 2,9 | Corte dentro da frase (`edit/seams.py`) | Whisper cola palavras (82% das fronteiras com intervalo zero), erra ~50-100 ms; guardas de emenda. |
| 243-264 | 3,1 | Fábrica de edição (`app/factories/edit`) | Receita = formato; clip.json = conteúdo. Saída em `<campanha>/cortes/C##/`. Mudar visual de todos = editar `recipe.json`. |
| 265-284 | 4,1 | Fluxo de edição assistida | Scorecard, cartões e guardas; provado no C14 (arquivos no legado `content/.../cuts/`). |
| 285-297 | 3,2 | Nível avançado `advanced-papel` | `layout.type = split-stage`, `overlay.engine = hyperframes`; provado no C23; LAB até a Reach (regra 11). |
| 298-323 | 2,6 | Receita `split-video` (= `split/video`) | Vídeo externo embaixo; oficializada a partir do split-c do C22. |
| 324-340 | 1,6 | Receita `gaming/split-uefn` v3 | 1080×1920, `layout.type = split-video`, `video_h = 858`. |
| 341-361 | 1,8 | Factory `vision` e webcam | Detecção de rosto local substitui a máscara de pele de `edit/camera.py`. |
| 362-368 | 0,5 | Logger centralizado | `core/log.py`, `Logger` por comando aberto por `cli.output.executar`. |
| 369-389 | 2,0 | Layout padrão da campanha (**LEGADO**) | Árvore antiga de `content/` (`raw/`, `cuts/`); o vigente é "Reorganização de pastas". |
| 390-402 | 0,7 | Dados fora do app (**LEGADO**) | Árvore antiga de `content/`. |
| 403-425 | 2,2 | Biblioteca de elementos (`content/assets/`) | Biblioteca global local/gitignored. |
| 426-452 | 3,5 | Reorganização de pastas (EXECUTADA 2026-12-04) | **Vigente:** raiz das saídas em `settings/*.yaml`, só `cortes/`, sem flag de CLI; o fim da seção é histórico. |
| 453-469 | 1,0 | Pipeline alvo | Tabela estágio × estado × origem. |
| 470-473 | 0,3 | Regra de entrada de método de descoberta | Experimento nasce como factory; vira padrão após ≥2 episódios sem editar código. |
| 474-480 | 0,5 | Riscos da rodada 1 | Gabarito fraco (14 cortes do `.llc` cobrem 78% de 0-434 s). |
| 481-495 | 5,1 | Interlúdios de motion (factory `motion`) | Animações ~2 s sobre fala contínua; contrato `interlude-template/1` (tipos gerados por IA como DADO). |
| 496-500 | 0,7 | Fases narrativas (`phases`) | `core/phases.py`: `hook → setup → tension → [twist] → payoff`. |
| 501-506 | 2,8 | IA SEO: `creator_v3` e `swarm post` | `titles` (3, ≤100), `caption_short` (≤150 + hashtags), `youtube_description`. |
| 507-511 | 1,2 | Face tracking (`track/1`) | `clippia track --clip C##`: nariz por frame (BlazeFace), suavização offline, RDP. Implementado (v0+v1; só `simple/plus` liga). |
| 512-516 | 1,0 | Presets e camadas | `edit/presets/{captions,tracking}.json`; receita escolhe `"captions": {"preset": ...}`. |
| 517-519 | 0,4 | Face tracking e cameras[] | Sem rosto ou 2+ rostos → `cx` da janela de `cameras[]`, senão `framing.default_cx`. |
| 520-535 | 1,4 | Receitas de podcast: 3 raízes + variantes | Tabela nome × mãe × nome antigo; aliases em `core/naming.py::RECIPE_ALIASES`. |
| 536-545 | 3,3 | Regras de receita e decisões fixas | Trava de B-roll, pré-voo, duração oficial 25-60 s, legado `content/`, atempo, LosslessCut/CapCut, regras comuns de receita (LUFS, Reach, foto, marca; vieram do `AGENTS.md` raiz). |

## Leitura por tarefa
- Renderizar/editar clipe: 190-204, 243-264, 520-545 (≈8 KB).
- Swarm: 49-87 + 501-506 (≈11 KB; leia só o que precisa).
- Receita nova: 7-48 (convenção), 243-264, 512-545.
- Extração/seleção: 63-123, 175-189, 225-242, 536-545 (duração).

## Ressalvas
- `cuts/C##/` só aparece em prova histórica (C14/C22/C23, que estão no legado `content/`) e nas seções marcadas LEGADO/Histórico; o vigente é `cortes/C##/`.
- Histórico fora do caminho de leitura: `docs/planejamento/_archive/nome-prd.md`, `docs/planejamento/_inventory/ICM-1A-inventory.md` e `ICM-1B-proposal.md`.
