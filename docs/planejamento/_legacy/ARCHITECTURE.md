# app — arquitetura

> **LEGADO EM USO (2026-12-14):** este monolito está sendo quebrado em documentos por tema em `docs/planejamento/arquitetura/` (Trilha B do PRD `scraper-campanhas`). Use-o enquanto a quebra não fecha; fato novo nasce no lar novo e aqui fica só o ponteiro. Mapa: `docs/planejamento/00_contexto/mapa-arquitetura.md`.

> Movido para o ICM: `docs/planejamento/arquitetura/01-factory-e-comandos.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Convenção de factory (desacoplagem em 3 passos: TODOS FEITOS)
> Movido para o ICM: `docs/planejamento/arquitetura/01-factory-e-comandos.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## IA - passo 1: provedor, cliente e cache (provedor padrão NVIDIA direto; 2026-12-10)
> Movido para o ICM: `docs/planejamento/arquitetura/02-ia-provedor-e-cliente.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Swarm v4: pool por código, lacunas, nota e `documentos/moments.md` (2026-12-10; rev. 8 em 2026-12-12; PRD `docs/prds/swarm-simplificacao/`)
> Movido para o ICM: `docs/planejamento/arquitetura/03-swarm.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Motor de áudio: gritos e reações (`moments/signals.py`, 2026-12-03)
> Movido para o ICM: `docs/planejamento/arquitetura/04-sinais-de-audio.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Saúde da transcrição (`core/transcript_health.py`, 2026-12-07)
> Movido para o ICM: `docs/planejamento/arquitetura/05-transcricao-saude-e-reparo.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Reparo das lacunas (`transcribe --repair-gaps`, 2026-12-07)
> Movido para o ICM: `docs/planejamento/arquitetura/05-transcricao-saude-e-reparo.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Princípios (valem para tudo que entrar aqui)
> Movido para o ICM: `docs/planejamento/arquitetura/06-principios-e-portas.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Árvore do app (FINAL)
> Movido para o ICM: `docs/planejamento/arquitetura/07-arvore-do-app.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Pensar como clipper: momentos MONTADOS (contrato `moments/1` estendido)
> Movido para o ICM: `docs/planejamento/arquitetura/08-momentos-e-prevoo.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Pré-voo do clipe (`factories/edit/preflight.py` + skill `/clip-preflight`)
> Movido para o ICM: `docs/planejamento/arquitetura/08-momentos-e-prevoo.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Auditoria de erros e feedback da seleção (`factories/audit`, `moments/heuristic.py` v2)
> Movido para o ICM: `docs/planejamento/arquitetura/08-momentos-e-prevoo.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Corte dentro da frase: emendas e guardas de sentido (`factories/edit/seams.py`, `factories/edit/preflight.py`)
> Movido para o ICM: `docs/planejamento/arquitetura/09-emendas-e-fabrica-de-edicao.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Fábrica de edição (`app/factories/edit`)
> Movido para o ICM: `docs/planejamento/arquitetura/09-emendas-e-fabrica-de-edicao.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Fluxo de edição assistida: scorecard, cartões e guardas (elicitação de 2026-11-30)
> Movido para o ICM: `docs/planejamento/arquitetura/10-fluxo-edicao-assistida.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Nível avançado: `advanced-papel` (HyperFrames + ffmpeg; implementado em 2026-11-30 a partir de `docs/planejamento/07_avancado/plano-avancado-clipe.md`)
> Movido para o ICM: `docs/planejamento/arquitetura/11-nivel-avancado-e-receitas-de-video.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Receita `split-video` (vídeo externo embaixo; oficializada em 2026-11-30 a partir do split-c do C22)
> Movido para o ICM: `docs/planejamento/arquitetura/11-nivel-avancado-e-receitas-de-video.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Receita `gaming/split-uefn` v3 (Fortnite Creative/UEFN, 2026-12-03)
> Movido para o ICM: `docs/planejamento/arquitetura/11-nivel-avancado-e-receitas-de-video.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Factory `vision` e rastreamento de webcam (2026-12-04)
> Movido para o ICM: `docs/planejamento/arquitetura/12-vision-face-tracking.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Logger centralizado (2026-12-03)
> Movido para o ICM: `docs/planejamento/arquitetura/13-logger.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Layout padrão da campanha (padronizado em 2026-11-30)
> Movido para o ICM (**LEGADO**): `docs/planejamento/arquitetura/15-layout-legado.md` (2026-12-14). Seção LEGADO — fora do caminho de leitura; fato novo mora no lar novo. Este arquivo é legado em uso durante a quebra em documentos por tema.

## Dados fora do app
> Movido para o ICM (**LEGADO**): `docs/planejamento/arquitetura/15-layout-legado.md` (2026-12-14). Seção LEGADO — fora do caminho de leitura; fato novo mora no lar novo. Este arquivo é legado em uso durante a quebra em documentos por tema.

## Biblioteca de elementos (`content/assets/` global legada, só leitura + catálogo em `C:/Users/mathe/Videos/biblioteca/_catalogo/`)
> Movido para o ICM: `docs/planejamento/arquitetura/16-biblioteca-de-elementos.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Reorganização de pastas das campanhas (EXECUTADA em 2026-12-04 — nova raiz configurável em vigor; legado intacto)
> Movido para o ICM: `docs/planejamento/arquitetura/14-layout-de-campanhas-vigente.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Pipeline alvo (o que existe × o que vem)
> Movido para o ICM: `docs/planejamento/arquitetura/17-pipeline-alvo-e-entrada-de-metodos.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Regra de entrada de método de descoberta
> Movido para o ICM: `docs/planejamento/arquitetura/17-pipeline-alvo-e-entrada-de-metodos.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Riscos conhecidos da rodada 1
> Movido para o ICM: `docs/planejamento/arquitetura/17-pipeline-alvo-e-entrada-de-metodos.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Interlúdios de motion: factory `motion` (receita `standard-interludes`; 2026-11-30, plano em `docs/planejamento/05_interludios/plano-interludios-motion-c14.md`)
> Movido para o ICM: `docs/planejamento/arquitetura/18-interludios-e-phases.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Fases narrativas (`phases`)
> Movido para o ICM: `docs/planejamento/arquitetura/18-interludios-e-phases.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## IA - SEO da postagem: `creator_v3` e `swarm post` (2026-12-01)
> Movido para o ICM: `docs/planejamento/arquitetura/21-seo-postagem.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Face tracking (`track/1`)
> Movido para o ICM: `docs/planejamento/arquitetura/12-vision-face-tracking.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Presets e camadas (captions, tracking)
> Movido para o ICM: `docs/planejamento/arquitetura/20-presets-e-camadas.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Face tracking e cameras[]
> Movido para o ICM: `docs/planejamento/arquitetura/12-vision-face-tracking.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Receitas de podcast: 3 raízes + variantes (reorganizado em 2026-12-06)
> Movido para o ICM: `docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md` (2026-12-14). Este arquivo é legado em uso durante a quebra em documentos por tema; fato novo mora no lar novo.

## Regras de receita e decisões fixas (detalhe movido do `AGENTS.md` raiz em 2026-12-06)
> Movido para o ICM: `docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md` (2026-12-14).

## Content Rewards: cadastro em até 30 min após o envio (seção portada da main no merge do PR #24)
- **Regra do usuário:** sempre até 30 min após postar, o clipe precisa estar cadastrado no Content Rewards. `clippia post-send --confirm` é seguido obrigatoriamente pelo coletor de links + submissão; detalhe operacional na skill `clippia`, seção "Content Rewards".
- `clippia contentrewards-links --campaign <c> --clip C## [--wait <s>] [--interval <s>] [--tiktok-url <url>]` (`factories/campaign/postsend.py`, somente leitura): polling curto sobre `postiz posts:list` casado pelo `postId`, fallback `posts:missing`; deadline = `posts[].data` + 30 min (`deadline_utc`/`deadline_local` em `dados` `contentrewards/1`); exit ≠0 se restar pendente (links parciais preservados em `dados`).
- Submissão automática (`--submit`, sem IA no loop) via página logada (`factories/campaign/crsubmit.py`, perfil Edge persistente dedicado, CDP local): `POST /api/submission/submissions`; dedupe por `candidate-videos` + ledger `contentrewards_submissoes`; `--dry-run` imprime os POSTs; login manual único (`--login`), sem sessão sai ≠0 `login_necessario`. Fallback manual no navegador logado dentro do deadline.
