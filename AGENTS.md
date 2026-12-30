# AGENTS.md — Clippia (roteador + regras duras)

Português (Brasil), direto, sem suavizar. Carregado em toda sessão: só segurança e ponteiros. Detalhe operacional: ICM, em especial o manual `arquitetura/23-manual-operacional-agente.md`.

## 0. Entrada
- Fluxo completo: `clippia workflow status` (próximo passo exato) e `clippia workflow run`; comando avulso: `clippia <comando>` (skill `/clippia`; `--compact`/`--json`), nunca `py -3.12 ... app/run.py`. `workflow` para nas fases manuais e nunca roda `clip-review`, `gatilhos-approve` nem render sem `--render`.
- Fluxo novo de postagem (marcas browse): `clippia post-job --campaign <c> --clip C## --platform <p>` publica fase a fase e grava `submit_at` (~20min, atraso só em disco) → `clippia submit-queue --campaign <c> --submit` só após o `submit_at`. Spec: `docs/superpowers/specs/2026-12-30-next-command-helper-design.md`; detalhe operacional no manual §2.
- `download-episode`, `transcribe`, `units`, `align`, `clip`, `render` não aparecem na `--help` (cobertos por `workflow`), mas funcionam: `clippia <comando> --help`.
- Tarefa -> arquivo: `docs/planejamento/AGENTS.md` (roteador). Arquivo > 40 KB tem `.resumo.md`/índice: leia antes.
- Com `graphify-out/graph.json`: `graphify query "<pergunta>"` antes de buscar em arquivos.
- `documentos/REGRAS.md` e `documentos/fontes.yaml` da campanha mandam; campanhas independentes: `shannon-briggs`, `financial-audit`, `puffco`. Comuns: sem vídeo/imagem/voz gerados por IA, sem imagem negativa do convidado, texto de tela em inglês.

## 1. Onde as coisas moram
- `app/` é todo o código; nunca código em `bruto/`. Receitas, factories e legado `content/` (somente leitura): lar canônico em `docs/planejamento/arquitetura/README.md` (docs NN por tema; mapa em `docs/planejamento/00_contexto/mapa-arquitetura.md`; o monolito `docs/planejamento/_legacy/ARCHITECTURE.md` guarda só ponteiros (move físico feito na F7)).
- Nome de artefato tem um dono: wrapper de fase = `<id>.phase.json`; documento de domínio = nome do schema (`moments.json`). O swarm importa de `edit` só por `factories/edit/api.py`. Fontes de config: tabela em `docs/planejamento/arquitetura/06-principios-e-portas.md`.
- Saídas (fonte única `settings/*.yaml`): `C:\Users\mathe\Videos\Cortes\<tipo>\<influenciador>\<campanha>\` com `bruto/`, `cortes/C##/<receita>.mp4`, `transcricao/`, `documentos/`; o resto em `.clippia/`.

## 2. Regras duras
- `bruto/` (e legado `raw/`) e `.llc`: somente leitura. Não escrever, mover ou apagar nada sem confirmação (inclui cache e pastas vazias). `.clippia/` é estado interno: não editar à mão; apagar só com confirmação.
- **Nenhuma flag de CLI muda diretório de output.** Caminhos travados em `settings/*.yaml`: para mudar, editar o YAML, nunca `--out`/`--dir`. `--campaign` é apelido ou sufixo dentro das raízes; caminho absoluto e `..` dão `SystemExit`; ambiguidade é erro.
- **Duas lives na campanha = `--episode` obrigatório** (`documentos/fontes.yaml`); sem seleção o comando para e lista os ids.
- Processos longos: background, progresso, escrita atômica (`.tmp` + rename).
- Segredos: nunca imprimir env vars ou chaves.
- **A IA nunca roda `clip-review` nem `gatilhos-approve`: só o usuário** (`docs/prds/effects-library/plano-implementacao.md` R1).
- IA: provedor NVIDIA direto, qualquer modelo NVIDIA (decisão do usuário, 2026-12-10); chave no `.env` (nunca ler/imprimir). Rascunho da IA exige pré-voo e OK do usuário antes de renderizar.
- Reportar sempre: o que foi feito, o que falhou, o que foi pulado, risco/pendente.

## 3. Clipes
- Antes de renderizar ou entregar clipe novo/alterado (e reentregar o criticado): skill `/clip-preflight`; ERRO do pré-voo bloqueia, `--ignore-preflight` só com decisão explícita; leia o `preflight.md`, não o exit code.
- Sem receita padrão obrigatória: a receita vem da campanha/decisão do usuário (`simple-plus` para os momentos do swarm). Sem marca escrita na tela, sem IA, sem japonês no texto. Detalhe: `arquitetura/23` §§3-4 e `arquitetura/19-receitas-podcast-e-regras.md`.
- B-roll só via `clippia download-asset` (grava URL/trecho no manifesto `assets/<ep>/_manifest/` e alimenta o catálogo da biblioteca); proibido baixar com yt-dlp direto para `assets/` — o link se perde. O `assets-catalog build` varre órfãos como rede de segurança, mas sem URL.
- Dúvida de escopo: plano curto e esperar OK. Corte final com recodificação. Fechar com caminhos e pendências.

Histórico (não ativo): `docs/planejamento/_archive/`.
