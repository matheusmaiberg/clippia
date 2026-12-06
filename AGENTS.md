# AGENTS.md — Clippia (projeto de clipping)

Português (Brasil), direto, sem suavizar. Se o processo estiver ruim, dizer por quê.
Este arquivo é carregado em toda sessão (`CLAUDE.md` o inclui): enxuto de propósito. Detalhes em `app/ARCHITECTURE.md` e `docs/planejamento/`.

## 0. Antes de qualquer comando — skill `/clippia`
Use `.claude/skills/clippia/SKILL.md`. Todo comando da ferramenta é `clippia <comando>` (já no PATH), nunca `py -3.12 ... app/run.py ...`. Use `--compact`/`--json` para saída curta. Se escreveu `py -3.12` numa chamada, pare e reescreva.

## 1. Antes de agir
- `documentos/REGRAS.md` e `documentos/fontes.yaml` da campanha em foco mandam sobre tudo (`campanha.json`/`exclusoes.json` ficam em `.clippia/`); cada campanha é independente (hashtags, marcas, logo, câmeras, falantes). Campanhas: `shannon-briggs`, `financial-audit`, `puffco`. Regras comuns: sem vídeo/imagem/voz gerados por IA, sem imagem negativa do convidado, texto de tela em inglês.
- Roteador de docs: `docs/planejamento/AGENTS.md` (tarefa → `CONTEXT.md`). Arquivo > 40 KB (incl. `app/ARCHITECTURE.md`) tem `.resumo.md`/índice: leia-o antes e abra o original só com offset/limit.
- Se `graphify-out/graph.json` existe, rodar `graphify query "<pergunta>"` antes de buscar em arquivos.

## 2. Onde as coisas moram
- `app/` é todo o código (`cli -> factories -> core`). Ferramenta nova = factory com `factory.json` + `cli.py`, descoberta automática, comando `clippia`, teste em `app/tests/`. Nunca código em `bruto/` (nem no legado `raw/`).
- **Saídas (fonte única: `settings/*.yaml`):** `C:\Users\mathe\Videos\Cortes\<influenciador>\<campanha>\` com `bruto/` (fontes, só leitura), `cortes/C##/` (únicos clipes gerados), `transcricao/` e `documentos/REGRAS.md` + `documentos/fontes.yaml`. Todo o resto — `runs/`, `avaliacao/`, `cameras/`, `identidade/`, `cache/`, `campanha.json`, `exclusoes.json` — fica escondido em `.clippia/`. Cada receita gera `cortes/C##/<receita>.mp4` + `.md`, metadados em `cortes/C##/_fontes/`. `C##` é o id do julgamento cego. Não existe `cuts/` nem `clips/`.
- `content/` é **legado**, LOCAL e gitignored: **somente leitura**, mantido para não quebrar trabalho existente; `Campaign.find` ainda varre essa raiz por sufixo. Não escrever nada lá. `assets/` e `referencias/` continuam no projeto.
- `settings/paths.yaml` (raízes/pastas), `settings/naming.yaml` (nomes de fontes/clipes/documentos), `settings/campaigns.yaml` (apelidos de `--campaign`); `docs/planejamento/` = planos; `app/ARCHITECTURE.md` = contratos e receitas.

## 3. Regras duras
- `bruto/` (e o legado `raw/`) e `.llc`: somente leitura. Não escrever, mover ou apagar nada sem confirmação do usuário (inclui cache e pastas vazias). `.clippia/` é estado interno gravado pelo sistema (runs, cache, config) — não editar à mão; apagar só com confirmação.
- **Nenhuma flag de CLI muda diretório de output.** Caminhos travados em `settings/*.yaml`: para mudar, editar o YAML, nunca passar `--out`/`--dir`. `--campaign` é apelido ou sufixo dentro das raízes — caminho absoluto e `..` dão `SystemExit`, e ambiguidade também é erro (nunca escolha silenciosa).
- **Duas lives na campanha = `--episode` obrigatório** (declaradas em `documentos/fontes.yaml`): sem seleção o comando para e lista os ids. `raw.mp4` = download, `edited.mp4` = exportado; offsets vêm do YAML.
- Processos longos: background, progresso, escrita atômica (`.tmp` + rename).
- Segredos: nunca imprimir env vars ou chaves (`~/.claude/CLAUDE.md`).
- Reportar sempre: o que foi feito, o que falhou, o que foi pulado e o que ficou de risco/pendente.

## 4. Skills obrigatórias
- `/clippia`: antes de qualquer comando (item 0).
- `/clip-preflight`: antes de renderizar ou entregar clipe novo/alterado, e antes de reentregar o que o usuário criticou. Rode `clippia ... --preflight-only`, leia `cortes/C##/_fontes/preflight.md` como espectador frio e responda as 7 perguntas da skill. ERRO bloqueia; `--ignore-preflight` só com decisão explícita. A crítica do usuário costuma ser de compreensão, não estética.
- IA: só modelos `:free` (OpenRouter); chave no `.env`, nunca ler/imprimir; prompts em `app/prompts/`. Swarm: `swarm-run`, `swarm-status`, `swarm-approve`, `swarm-make`, `swarm-post`, `swarm-visual*`; fases e contratos em `app/ARCHITECTURE.md`. Rascunho da IA ainda exige pré-voo e OK do usuário antes de renderizar.

## 5. Receitas — padrões que valem
- Único destino de clipe é `cortes/C##/` (nomes e pastas vêm de `settings/*.yaml`); fontes vêm de `documentos/fontes.yaml`, nunca da raiz. Nada é escrito em `bruto/`.
- Padrão: `split`; `standard` só se o pré-voo permitir. `clip-score` depois do render. Todas as receitas normalizam para -14 LUFS.
- Sem marca escrita na tela (`docs/estilo/marcas_bloqueadas.json`), sem IA e sem japonês no texto. Famoso nomeado pela primeira vez ganha foto na tela.
- **Receitas de podcast: 3 raízes (`simple`, `interlude`, `split`) + variantes de 1 nível** (`simple/title`, `simple/plus`, `interlude/cards`, `interlude/plain`, `split/cards`, `split/video`, `split/papel`). Variante = mãe + o que declara (dicionário mescla, lista substitui; `remove` tira chaves). Receita com `broll.enabled` (ex.: `simple/plus`) tem **trava de B-roll** no pré-voo: 0 B-roll no clip.json = ERRO `broll_obrigatorio`; menos de 1 a cada 15 s = AVISO `broll_densidade`; arquivos em `cortes/C##/assets/`. `clippia recipe` lista; `clippia recipe <nome>` mostra a receita resolvida. Nomes antigos (`simple-title`, `standard-interludes`, `standard`, `advanced-papel`...) continuam valendo (`core/naming.py::RECIPE_ALIASES`). Receitas especiais, catálogo de interlúdios e regras de anúncio do patrocinador: `app/ARCHITECTURE.md` e `docs/planejamento/05_interludios/catalogo.md`. Lab não postar sem avaliação da Reach.
- Corte estendido (≥4 trechos e ≥40 s) sem `phases` dá ERRO `fases_obrigatorias`; `sem_janela_camera` é AVISO. `--preflight-only` ainda sai com exit 0 mesmo havendo ERRO: leia o arquivo, não o código de saída.

## 6. Como trabalhar
1. Verificar estado real com comandos de leitura antes de agir.
2. Dúvida de escopo: propor plano curto e esperar OK; não pesquisar e executar no mesmo passo.
3. Seguir `01-extracao-cuts.md`: transcrever com palavras e hotwords, coletar sinais, o LLM avalia só o top ~30 e devolve **IDs** (nunca segundos), snap/padding no código, clipes de 20–60 s, revisão do usuário no LosslessCut. Com 2+ lives em `fontes.yaml`, exigir `--episode` desde o início.
4. Corte final com recodificação (sem recodificar é só prévia). Saída sempre em `cortes/C##/`; mudança de caminho só em `settings/*.yaml`, nunca por flag.
5. Fechar com caminhos dos arquivos (`cortes/C##/<receita>.mp4`, `.md`, `_fontes/`) e pendências.

## 7. Decisões fixas e papéis
- Sem atempo **na transcrição** (uma passada a 1,0x com palavras); no render, acelerar é escolha da receita (`speed`, `setpts`+`atempo` no fim do grafo); pivô é JSON próprio (EDL/CSV não são); LosslessCut é o primeiro editor, CapCut só por último e com versão congelada.
- Principal conversa/executa/escreve em `app/`; revisor (Opus, só leitura) valida estratégia antes de mudanças grandes; subagentes de exploração só leem (incluir a regra do graphify no prompt).

Pendências históricas (não são instruções ativas): `docs/planejamento/_archive/pendencias-historicas.md`.
