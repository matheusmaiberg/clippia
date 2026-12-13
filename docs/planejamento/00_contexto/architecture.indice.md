# Índice de `app/ARCHITECTURE.md` (89,3 KB, 588 linhas, ~22k tokens)

Não leia o original inteiro. Ache a seção aqui e use `Read app/ARCHITECTURE.md offset=<início> limit=<n>`.
Linhas regeneradas em 2026-12-12. Checagem: `python -I docs/planejamento/_tools/indice_check.py` (falha se as faixas não batem com os cabeçalhos e imprime as faixas atuais). Editou o original → rode o check no mesmo passo. Número de linha do original só existe aqui; os outros docs citam a seção pelo nome.

| Linhas | KB | Seção | Uma frase (copiada/condensada do original) |
|---|---|---|---|
| 1-6 | 0,4 | Abertura | `app/` é a casa de tudo; não existe `scripts/`. |
| 7-48 | 5,5 | Convenção de factory | Factory = `app/factories/<nome>/` com `factory.json` (`factory/1`, validado em `cli/factory_contract.py`) + `cli.py`; tabela factory → comandos → código. |
| 49-62 | 2,6 | IA passo 1: provedor, cliente e cache | NVIDIA direto por padrão (qualquer modelo NVIDIA); OpenRouter só `:free`; `core/llm_client.py` (1 reparo, cadeia de 2 modelos, timeout 120 s, breaker em memória). |
| 63-99 | 12,8 | Swarm v4: pool, lacunas, nota, `moments.md` | Grafo `episode_map → pool → medidas → nota → moments`; nada é removido; riscos por momento e G11 medem/avisam (fala perdida tem três estados: medida ok, medida ruim, **não medida**); **banda de duração por campanha** (25-60 s por padrão, fonte única `campaign_cfg.banda_dur`, vale no `fit`, no `pregate`, no prompt e na estimativa); `swarm make --ids` em `simple-plus` com `broll.md`; comandos por clipe mantidos (`post`, `visual-plan`, `interludes`, `visual`, `make --recipes`). |
| 100-121 | 1,8 | Motor de áudio: gritos e reações | Detecção acústica em `moments/signals.py`, ligada ao `find` e à evidência do swarm. |
| 122-135 | 1,4 | Saúde da transcrição | `core/transcript_health.py`: lacunas ≥ 6 s (`fala_perdida` × `silencio`), repetições e capítulos; `swarm run` só avisa (`run.json.health`, sem bloqueio). |
| 136-149 | 1,2 | Reparo das lacunas | `transcribe --repair-gaps` re-transcreve janelas de `fala_perdida`; preview por padrão, `--apply` só com OK (backup e escrita atômica). |
| 150-180 | 4,1 | Princípios | Estágios só conversam por JSON versionado (`schema: "x/1"`); nenhum estágio importa outro. Também: P2 nome de artefato tem um dono (`<id>.phase.json`), porta `edit/api.py`, orquestrador `clippia workflow` e tabela "Fontes de config". |
| 181-204 | 2,3 | Árvore do app (FINAL) | Árvore de pastas de `app/`. |
| 205-219 | 2,4 | Momentos MONTADOS (`moments/1` estendido) | Momento = peças montadas (cold open/setup/tensão/payoff), não recorte cru. |
| 220-234 | 2,1 | Pré-voo (`edit/preflight.py` + `/clip-preflight`) | Roteiro tocado lido como espectador frio antes do render (origem: C22). |
| 235-254 | 1,9 | Auditoria de erros (`factories/audit`) | `clippia clip-audit --campaign C --clip C## --recipe` sem renderizar. |
| 255-272 | 2,9 | Corte dentro da frase (`edit/seams.py`) | Whisper cola palavras (82% das fronteiras com intervalo zero), erra ±50–100 ms; guarda de emenda. |
| 273-294 | 3,1 | Fábrica de edição (`app/factories/edit`) | Receita = formato; clip.json = conteúdo. Saída em `<campanha>/cortes/C##/`. |
| 295-314 | 4,1 | Fluxo de edição assistida | Scorecard, cartões e guardas; provado no C14 (arquivos no legado `content/.../cuts/`). |
| 315-327 | 3,2 | Nível avançado `advanced-papel` | `layout.type = split-stage`, `overlay.engine = hyperframes`; provado no C23; LAB até a Reach (regra 11). |
| 328-353 | 2,6 | Receita `split-video` (= `split/video`) | Vídeo externo embaixo; oficializada a partir do split-c do C22. |
| 354-370 | 1,6 | Receita `gaming/split-uefn` v3 | 1080×1920, `layout.type = split-video`, `baked_pip` e `broll` em `cortes/<NNN>/_fontes/`. |
| 371-391 | 1,8 | Factory `vision` e rastreamento de webcam | Rastreamento de rosto local substitui a máscara de pele de `edit/camera.py`. |
| 392-400 | 1,0 | Logger centralizado | `core/log.py`, `Logger` por comando aberto por `cli.output.executar`. |
| 401-421 | 2,0 | Layout padrão da campanha (**LEGADO**) | Árvore antiga de `content/` (`raw/`, `cuts/`); o vigente é "Reorganização de pastas". |
| 422-434 | 0,7 | Dados fora do app (**LEGADO**) | Árvore antiga de `content/`. |
| 435-467 | 5,0 | Biblioteca de elementos (`content/assets/`) | Biblioteca global local/gitignored, só leitura + catálogo por sha1 (`assets-catalog`, domínios por campanha). |
| 468-495 | 3,8 | Reorganização de pastas das campanhas (EXECUTADA 2026-12-04) | **Vigente:** raiz das saídas em `settings/*.yaml`, só `cortes/`, sem flag de CLI; o fim da seção é histórico. |
| 496-512 | 1,0 | Pipeline alvo | Tabela estágio × estado × origem. |
| 513-516 | 0,3 | Regra de entrada de método de descoberta | Experimento nasce como factory; vira padrão após ≥2 episódios sem editar código. |
| 517-523 | 0,5 | Riscos da rodada 1 | Gabarito fraco (14 cortes do `.llc` cobrem 78% de 0-434 s). |
| 524-538 | 5,1 | Interlúdios de motion (factory `motion`) | Animações ~2 s sobre fala contínua; contrato `interlude-template/1` (tipos gerados por IA como DADO). |
| 539-543 | 0,7 | Fases narrativas (`phases`) | `core/phases.py`: `hook → setup → tension → [twist] → payoff`. |
| 544-549 | 2,8 | IA SEO: `creator_v3` e `swarm post` | `titles` (3, ≤100), `caption_short` (≤150 + hashtags), `youtube_description`. |
| 550-554 | 1,2 | Face tracking (`track/1`) | `nose` → `bboxes` → `face` → `faceboxes/1`; smoothing offline, RPC-free. |
| 555-559 | 1,0 | Presets e camadas | `edit/presets/{captions,tracking}.json`; preset é uma camada, não um special-case. |
| 560-562 | 0,4 | Face tracking e cameras[] | `faceboxes` da câmera + `frame.source` para conservar bbox. |
| 563-578 | 1,4 | Receitas de podcast: 3 raízes + variantes | Tabela nome × mãe × nome antigo; aliases em `core/naming.py::RECIPE_ALIASES`. |
| 579-588 | 3,8 | Regras de receita e decisões fixas | Trava de B-roll, pré-voo, duração oficial 25-60 s (banda por campanha em `core/campaign_cfg.banda_dur`), legado `content/`, atempo, LosslessCut/CutClip, regras comuns de receita (LUFS, Reach, foto, marca; vieram do `AGENTS.md` raiz). |

## Leitura por tarefa
- Renderizar/editar clipe: 220-234, 273-294, 563-578 (≈8 KB).
- Swarm: 49-99 + 544-549 (≈15 KB; leia só o que precisa).
- Extração: 63-135, 205-219, 255-272, 563-578 (duração).
- Receita nova: 7-48 (convenção), 273-294, 555-578.

## Ressalvas
- `cuts/C##/` só aparece em prova histórica (C14/C22/C23, que estão no legado `content/`) e nas seções marcadas LEGADO/Histórico; o vigente é `cortes/C##/`.
- Histórico fora do caminho de leitura: `docs/planejamento/_archive/nome-prd.md`, `docs/planejamento/_inventory/ICM-1A-inventory.md` e `ICM-1B-proposal.md`.
