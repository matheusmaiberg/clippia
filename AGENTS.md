# AGENTS.md — Clippia (projeto de clipping)

Português (Brasil), direto, sem suavizar. Se o processo estiver ruim, dizer por quê.
Este arquivo é carregado em toda sessão (`CLAUDE.md` o inclui): enxuto de propósito. Detalhes em `app/ARCHITECTURE.md` e `docs/planejamento/`.

## 0. Antes de qualquer comando — skill `/clippia`
Use `.claude/skills/clippia/SKILL.md`. Todo comando da ferramenta é `clippia <comando>` (já no PATH), nunca `py -3.12 ... app/run.py ...`. Use `--compact`/`--json` para saída curta. Se escreveu `py -3.12` numa chamada, pare e reescreva.

## 1. Antes de agir
- `REGRAS.md` e `campanha.json` da campanha em foco mandam sobre tudo; cada campanha é independente (hashtags, marcas, logo, câmeras, falantes). Campanhas: `shannon-briggs`, `financial-audit`, `puffco`. Regras comuns: sem vídeo/imagem/voz gerados por IA, sem imagem negativa do convidado, texto de tela em inglês.
- Fonte do fluxo: `docs/planejamento/automacoes/01-extracao-cuts.md` (e `02-exportacao-editores.md`).
- Se `graphify-out/graph.json` existe, rodar `graphify query "<pergunta>"` antes de buscar em arquivos.

## 2. Onde as coisas moram
- `app/` é todo o código (`cli -> factories -> core`). Ferramenta nova = factory com `factory.json` + `cli.py`, descoberta automática, comando `clippia`, teste em `app/tests/`. Nunca código em `raw/`.
- `content/` é LOCAL e gitignored: `<tipo>/<campanha>/` (`raw/` só leitura, `transcricao/`, `runs/`, `avaliacao/`, `identidade/`, `cameras/`, `cuts/C##/`), mais `assets/` e `referencias/`. Saídas em `transcricao/` e `cuts/C##/<receita>.mp4` (+ `.md`, `_fontes/`). `C##` é o id do julgamento cego.
- `docs/planejamento/` = planos; `app/ARCHITECTURE.md` = contratos e receitas.

## 3. Regras duras
- `raw/` e `.llc`: somente leitura. Não escrever, mover ou apagar nada sem confirmação do usuário (inclui cache e pastas vazias).
- Processos longos: background, progresso, escrita atômica (`.tmp` + rename).
- Segredos: nunca imprimir env vars ou chaves (`~/.claude/CLAUDE.md`).
- Reportar sempre: o que foi feito, o que falhou, o que foi pulado e o que ficou de risco/pendente.

## 4. Skills obrigatórias
- `/clippia`: antes de qualquer comando (item 0).
- `/clip-preflight`: antes de renderizar ou entregar clipe novo/alterado, e antes de reentregar o que o usuário criticou. Rode `clippia ... --preflight-only`, leia `cuts/C##/_fontes/preflight.md` como espectador frio e responda as 7 perguntas da skill. ERRO bloqueia; `--ignore-preflight` só com decisão explícita. A crítica do usuário costuma ser de compreensão, não estética.
- IA: só modelos `:free` (OpenRouter); chave no `.env`, nunca ler/imprimir; prompts em `app/prompts/`. Swarm: `swarm-run`, `swarm-status`, `swarm-approve`, `swarm-make`, `swarm-post`, `swarm-visual*`; fases e contratos em `app/ARCHITECTURE.md`. Rascunho da IA ainda exige pré-voo e OK do usuário antes de renderizar.

## 5. Receitas — padrões que valem
- Padrão: `split`; `standard` só se o pré-voo permitir. `clip-score` depois do render. Todas as receitas normalizam para -14 LUFS.
- Sem marca escrita na tela (`docs/estilo/marcas_bloqueadas.json`), sem IA e sem japonês no texto. Famoso nomeado pela primeira vez ganha foto na tela.
- Receitas especiais (`advanced-papel`, `standard-interludes`, `standard-cards`, `split-cards`, `split-video`), catálogo de interlúdios e regras de anúncio do patrocinador: `app/ARCHITECTURE.md` e `docs/planejamento/catalogo-interludios-v2.md`. Lab não postar sem avaliação da Reach.
- Corte estendido (≥4 trechos e ≥40 s) sem `phases` dá ERRO `fases_obrigatorias`; `sem_janela_camera` é AVISO. `--preflight-only` ainda sai com exit 0 mesmo havendo ERRO: leia o arquivo, não o código de saída.

## 6. Como trabalhar
1. Verificar estado real com comandos de leitura antes de agir.
2. Dúvida de escopo: propor plano curto e esperar OK; não pesquisar e executar no mesmo passo.
3. Seguir `01-extracao-cuts.md`: transcrever com palavras e hotwords, coletar sinais, o LLM avalia só o top ~30 e devolve **IDs** (nunca segundos), snap/padding no código, clipes de 20–60 s, revisão do usuário no LosslessCut.
4. Corte final com recodificação (sem recodificar é só prévia).
5. Fechar com caminhos dos arquivos e pendências.

## 7. Decisões fixas e papéis
- Sem atempo; uma passada de transcrição com palavras; pivô é JSON próprio (EDL/CSV não são); LosslessCut é o primeiro editor, CapCut só por último e com versão congelada.
- Principal conversa/executa/escreve em `app/`; revisor (Opus, só leitura) valida estratégia antes de mudanças grandes; subagentes de exploração só leem (incluir a regra do graphify no prompt).

Pendências históricas (não são instruções ativas): `docs/planejamento/pendencias-historicas.md`.
