# Arquitetura — documentos por tema (destino do monolito)

Lar canônico da arquitetura do `app/`, um documento por tema (~22). Cada documento nasce aqui; a seção correspondente no monolito legado (`docs/planejamento/_legacy/ARCHITECTURE.md`, movido na F7) é ponteiro com o mesmo título. Mapa de migração e status: [`../00_contexto/mapa-arquitetura.md`](../00_contexto/mapa-arquitetura.md) · índice de linhas do monolito: [`../00_contexto/architecture.indice.md`](../00_contexto/architecture.indice.md) · PRD da Trilha B: [`../../prds/scraper-campanhas/prd.md`](../../prds/scraper-campanhas/prd.md) §7.11.

## Como usar / quando atualizar

- **Antes de explorar/mudar:** comece por este índice → abra o doc NN do tema. Para tarefa de planejamento/fluxo, veja [`../AGENTS.md`](../AGENTS.md). Para operação ponta a ponta, [`23-manual-operacional-agente.md`](23-manual-operacional-agente.md).
- **Quando atualizar (no mesmo passo da mudança):** mudou comportamento, contrato (`x/1`), comando/flag, caminho, regra de pré-voo/render/post ou decisão reproduzível de campanha → edite o doc NN dono. Mudança só de código sem efeito externo observável não exige ICM.
- **Como atualizar:** factual, curto, sem inventar; registre o que mudou, onde (arquivo/função/comando) e a evidência/data quando relevante. Se o tema não tem dono claro, estenda o NN mais próximo e atualize esta tabela + [`../00_contexto/mapa-arquitetura.md`](../00_contexto/mapa-arquitetura.md).
- **Saúde:** `python docs/planejamento/_tools/links.py --graph` e `python -I docs/planejamento/_tools/indice_check.py` (quando mexer no legado/índice). `_legacy/ARCHITECTURE.md` é só ponteiro — nunca colocar fato novo lá.

| # | Documento | Conteúdo (seções do índice atual) | Status |
|---|---|---|---|
| 01 | `01-factory-e-comandos.md` | Abertura + Convenção de factory | **movido (2026-12-14)** |
| 02 | `02-ia-provedor-e-cliente.md` | IA passo 1: provedor, cliente e cache | **movido (2026-12-14)** |
| 03 | `03-swarm.md` | Swarm v4: pool, lacunas, nota, `moments.md` | **movido (2026-12-14)** |
| 04 | `04-sinais-de-audio.md` | Motor de áudio: gritos e reações | **movido (2026-12-14)** |
| 05 | `05-transcricao-saude-e-reparo.md` | Saúde da transcrição + Reparo das lacunas + Capítulos/legenda do YouTube (2026-12-19) | **movido (2026-12-14)** |
| 06 | `06-principios-e-portas.md` | Princípios (JSON versionado, nome de artefato, `edit/api.py`, orquestrador, fontes de config) | **movido (2026-12-14)** |
| 07 | `07-arvore-do-app.md` | Árvore do app (FINAL) | **movido (2026-12-14)** |
| 08 | `08-momentos-e-prevoo.md` | Momentos MONTADOS + Pré-voo + Auditoria de erros | **movido (2026-12-14)** |
| 09 | `09-emendas-e-fabrica-de-edicao.md` | Corte dentro da frase + Fábrica de edição | **movido (2026-12-14)** |
| 10 | `10-fluxo-edicao-assistida.md` | Fluxo de edição assistida | **movido (2026-12-14)** |
| 11 | `11-nivel-avancado-e-receitas-de-video.md` | `advanced-papel` + `split-video` + `gaming/split-uefn` | **movido (2026-12-14)** |
| 12 | `12-vision-face-tracking.md` | Factory `vision` + Face tracking `track/1` + cameras[] | **movido (2026-12-14)** |
| 13 | `13-logger.md` | Logger centralizado | **movido (2026-12-14)** |
| 14 | `14-layout-de-campanhas-vigente.md` | Reorganização de pastas (EXECUTADA) | **movido (2026-12-14)** |
| 15 | `15-layout-legado.md` | Layout padrão da campanha (LEGADO) + Dados fora do app (LEGADO) | **movido (2026-12-14)** |
| 16 | `16-biblioteca-de-elementos.md` | Biblioteca de elementos (`content/assets/`) | **movido (2026-12-14)** |
| 17 | `17-pipeline-alvo-e-entrada-de-metodos.md` | Pipeline alvo + Regra de entrada de método + Riscos da rodada 1 | **movido (2026-12-14)** |
| 18 | `18-interludios-e-phases.md` | Interlúdios de motion + Fases narrativas | **movido (2026-12-14)** |
| 19 | `19-receitas-podcast-e-regras.md` | Receitas de podcast + Regras de receita e decisões fixas | **movido (2026-12-14)** |
| 20 | `20-presets-e-camadas.md` | Presets e camadas (captions, tracking) | **movido (2026-12-14)** |
| 21 | `21-seo-postagem.md` | IA SEO: `creator_v3` e `swarm post` | **movido (2026-12-14)** |
| 22 | `22-scraper-e-descoberta-de-campanha.md` | Bootstrap/scrape de campanha (novo — PRD `scraper-campanhas`) | **ponteiro** |
| 23 | `23-manual-operacional-agente.md` | Manual operacional do agente novo canal/campanha: boot, coleta→projeção→transcribe→swarm, clip (guest×host, pré-voo, frames, TP), Postiz/TikTok, submit CR, armadilhas, gates do usuário, tempos medidos | **criado (2026-12-15)** |
| 24 | `24-contas-da-marca-aquecimento-e-projeto-concat.md` | Contas da marca do zero (perfil browse dedicado, FB/YT/X/IG/Google), aquecimento legítimo, conexão no Content Rewards sem conta errada, estado kazlic e projeto Concat com assets | **criado (2026-12-29)** |
| 25 | `25-bot-discord-e-servidor-consulta.md` | Bot Discord de consulta a clipes: coleta intocada no Windows, publicação read-only da prateleira em servidor (Coolify/Docker 1 container, SQLite WAL), pagamento cripto manual aprovado pelo operador (PRD `bot-discord`) | **proposto (2026-12-29)** |

Regras para quem mover uma fatia: texto íntegro para o doc novo; no monolito fica o título + ponteiro de 1 linha; regenerar `architecture.indice.md` e rodar `indice_check.py` + `links.py --graph` no mesmo passo; atualizar o status aqui e no mapa.
