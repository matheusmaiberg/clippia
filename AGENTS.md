# AGENTS.md — Clippia (projeto de clipping)

Português (Brasil), direto, sem suavizar. Se o processo estiver ruim, dizer por quê.
Carregado em toda sessão: só regras duras e ponteiros.

## 0. Antes de qualquer comando — skill `/clippia`
Todo comando é `clippia <comando>` (no PATH), nunca `py -3.12 ... app/run.py ...`; `--compact`/`--json` para saída curta. Escreveu `py -3.12`? Pare e reescreva.

## 1. Antes de agir
- `documentos/REGRAS.md` e `documentos/fontes.yaml` da campanha em foco mandam sobre tudo (`campanha.json`/`exclusoes.json` ficam em `.clippia/`); cada campanha é independente (hashtags, marcas, logo, câmeras, falantes). Campanhas: `shannon-briggs`, `financial-audit`, `puffco`. Regras comuns: sem vídeo/imagem/voz gerados por IA, sem imagem negativa do convidado, texto de tela em inglês.
- Roteador: `docs/planejamento/AGENTS.md` (tarefa → `CONTEXT.md`). Arquivo > 40 KB (ex.: `app/ARCHITECTURE.md`) tem `.resumo.md`/índice: leia antes; original só com offset/limit.
- Com `graphify-out/graph.json`: `graphify query "<pergunta>"` antes de buscar em arquivos.

## 2. Onde as coisas moram
- `app/` é todo o código (`cli -> factories -> core`). Ferramenta nova = factory (`factory.json` + `cli.py`) + teste em `app/tests/`. Nunca código em `bruto/` (nem no legado `raw/`).
- **Saídas (fonte única: `settings/*.yaml`):** `C:\Users\mathe\Videos\Cortes\<influenciador>\<campanha>\` com `bruto/` (fontes, só leitura), `cortes/C##/` (únicos clipes gerados), `transcricao/`, `documentos/`; o resto fica em `.clippia/`. Receita gera `cortes/C##/<receita>.mp4` + `.md`, metadados em `_fontes/`; `C##` = id do julgamento cego. Não existe `cuts/` nem `clips/`.
- `content/` é **legado, somente leitura**: não escrever lá. Config: `settings/{paths,naming,campaigns}.yaml`.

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

## 5. Receitas (detalhe: `app/ARCHITECTURE.md`, "Receitas de podcast" e "Regras de receita")
- Fontes vêm de `documentos/fontes.yaml`, nunca da raiz; nada é escrito em `bruto/` (única exceção: `clippia download-episode`, por pedido explícito do usuário).
- Padrão `split`; `standard` só se o pré-voo permitir. `clip-score` depois do render. Todas normalizam para -14 LUFS. Lab não posta sem avaliação da Reach.
- Sem marca escrita na tela (`docs/planejamento/03_estilo/marcas_bloqueadas.json`), sem IA e sem japonês no texto. Famoso nomeado pela primeira vez ganha foto na tela.
- Podcast: 3 raízes (`simple`, `interlude`, `split`) + variantes; nomes antigos são apelidos; `clippia recipe [nome]`.
- Pré-voo: ERRO (`fases_obrigatorias`, `broll_obrigatorio`/`broll_lacuna`: B-roll com a trava de 15 s e teto de 2 s; baixar com `clippia download-asset`...) bloqueia; `--preflight-only` sai com exit 0 mesmo com ERRO: leia o arquivo, não o código de saída.

## 6. Como trabalhar
1. Verificar estado real com comandos de leitura antes de agir.
2. Dúvida de escopo: propor plano curto e esperar OK; não pesquisar e executar no mesmo passo.
3. Extração (`01-extracao-cuts.md`): transcrever com palavras, sinais, LLM avalia o top ~30 e devolve **IDs** (nunca segundos), snap no código, clipes 25–60 s (`core/contracts.py`), revisão no LosslessCut.
4. Corte final com recodificação (sem recodificar é só prévia).
5. Fechar com caminhos (`cortes/C##/<receita>.mp4`, `.md`, `_fontes/`) e pendências.

## 7. Papéis
- Principal executa e escreve em `app/`; revisor (Opus, só leitura) valida estratégia antes de mudança grande; subagentes de exploração só leem (com a regra do graphify no prompt). Decisões fixas (atempo, pivô JSON, LosslessCut/CapCut): `app/ARCHITECTURE.md`.

Histórico (não são instruções ativas): `docs/planejamento/_archive/`.
