# Fechar Receitas YAML em Camadas na Main Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fechar o PRD `receitas-yaml-camadas` (nº 3) com evidência na `main`: gates marcados só com prova, suíte verde em checkout limpo, grafo atualizado e workspaces residuais fechadas com segurança.

**Architecture:** O sistema já está implementado e mergeado (PR #24, 2026-12-15): loader estrito dual-read, 16 `recipe.yaml` com `layers:`, escrita `clip.yaml`+snapshot via resolver único e presets por família com alias. Este plano não recoda o sistema — verifica-o em checkout limpo da `main`, registra a evidência em `gates.md`, documenta o limite atual de troca de camadas e só então fecha workspaces.

**Tech Stack:** Python (factory `edit`, `core/yamlstrict.py`), PyYAML, `clippia test`, git worktrees, graphify.

**Spec:** `docs/prds/receitas-yaml-camadas/prd.md` (+ `plano-implementacao.md`, `gates.md` na mesma pasta)

## Global Constraints

- Todo comando do projeto via `clippia <comando>` (nunca `py -3.12 ... app/run.py`); suíte = `clippia test`.
- Nunca tocar `bruto/`, `.llc`, `.clippia/` à mão, nem clipes entregues em `Cortes/`.
- Arquivo nunca commitado não se apaga sem decisão explícita do usuário sobre aquele arquivo (sem `rm`/`git clean`/`git stash`/`worktree remove --force`).
- Gate só fecha com evidência executada nesta sessão (teste verde nomeado); checkbox sem prova fica desmarcado com motivo.
- Árvore atual `clipping/` está dirty (24 arquivos, áreas scraper/campaign não relacionadas) — nada dela entra neste fechamento; validação roda em checkout limpo.
- Commits semânticos por tarefa, pathspec explícito, nunca `git add -A`.

## Review Focus

- Suíte verde sobre a árvore dirty atual mascarando regressão da `main` → por isso a prova é em checkout limpo de `origin/main` (Task 2).
- Reordenar o array `layers:` à mão parecendo "troca fácil", quando hoje é ERRO de validação e o `graph.py` nem lê `layers` → documentar o limite e o caminho de troca real (Task 4); teste de fora-de-ordem já existe em `test_layers_receitas.py`.
- Apagar o arquivo divergente do `doc19` perdendo conteúdo que só existe lá (17+/29− vs versão da `main`) → decisão humana registrada antes de qualquer remoção (Task 1, gate).
- Rewrite inteiro de `graphify-out/graph.json` escondendo edição manual → `git diff --stat` conferido antes do commit (Task 5).
- Remover worktree da `janela-elegante` sobre arquivo dirty antigo → reverificar merged+limpo na hora, sem `--force` (Task 6).

---

### Task 1: Decidir o arquivo divergente do `doc19` (gate humano)

**Files:**
- Read: `C:/Users/mathe/Videos/clipping/.claude/worktrees/doc19/docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md` (untracked, nunca commitado)
- Read: `docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md` (versão da `main`/branch atual)

**Interfaces:**
- Consumes: diff já medido — 17 inserções, 29 deleções (doc19 → atual).
- Produces: decisão registrada do usuário — (a) descartar a cópia do doc19 (versão da `main` vence), (b) mover a cópia para fora do worktree, ou (c) manter o worktree `doc19` aberto. A Task 6 só age conforme esta decisão.

- [ ] **Step 1: Gerar e apresentar o diff resumido ao usuário**

Run: `git diff --no-index --stat -- docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md "C:/Users/mathe/Videos/clipping/.claude/worktrees/doc19/docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md"`
Expected: `1 file changed, 17 insertions(+), 29 deletions(-)` (reconfirmar na hora).

- [ ] **Step 2: STOP — obter a decisão sobre este arquivo específico**

Perguntar (a)/(b)/(c) acima, mostrando do que tratam as 29 linhas exclusivas. Sem resposta = (c) manter, e a Task 6 pula o `doc19`.

### Task 2: Suíte verde em checkout limpo da `main`

**Files:**
- Create: worktree nativo `fechar-receitas-yaml` a partir de `origin/main` (ferramenta nativa de worktree do harness; fallback `git worktree add` só se indisponível)

**Interfaces:**
- Consumes: `origin/main` atual (HEAD `453b57a`, PR #24 mergeado; `fix/broll-fit-janela` 0 ahead / 13 behind).
- Produces: resultado da suíte completa em árvore limpa — a evidência-mãe das Tasks 3 e 5.

- [ ] **Step 1: Criar o worktree e verificar a base**

Native `worktree_create` com nome `fechar-receitas-yaml`; no worktree novo, `git rev-parse HEAD` == `git rev-parse origin/main` (se atrás, `git merge --ff-only origin/main`; se divergir, parar e reportar).

- [ ] **Step 2: Rodar a suíte inteira**

Run: `clippia test` (processo longo → background, sem polling)
Expected: PASS com contagem de testes. Se falhar: parar, classificar cada falha (pré-existente na `main` limpa vs. relacionada ao nº 3) e reportar — nenhum gate do nº 3 é marcado sobre suíte vermelha.

- [ ] **Step 3: Rodar os testes nomeados dos gates (evidência por gate)**

Run (via suíte ou runner que o `clippia test` expuser): `test_yamlstrict_receitas.py` (G0), `test_layers_receitas.py` + snapshots `test_render_snapshots.py` (G1), `test_spec_yaml_snapshot.py` + `test_audit_resolve.py` (G2), `test_recipe_families.py` (G3).
Expected: todos PASS; anotar contagem por arquivo para a Task 3.

### Task 3: Registrar evidência nos gates e corrigir o status do PRD

**Files:**
- Modify: `docs/prds/receitas-yaml-camadas/gates.md`
- Modify: `docs/prds/receitas-yaml-camadas/prd.md` (linha de status: trocar "em `fix/broll-fit-janela`" por "mergeado na `main` via PR #24 (2026-12-15)")

**Interfaces:**
- Consumes: resultado da Task 2 (suíte + testes nomeados).
- Produces: `gates.md` com cada checkbox marcado somente onde a evidência da Task 2 cobre o critério; o que não tiver prova fica desmarcado com a linha do motivo.

- [ ] **Step 1: Marcar G0–G3 e transversais com a evidência ao lado**

Para cada item: `- [x]` + sufixo com teste/comando e contagem (ex.: "— `test_yamlstrict_receitas.py` PASS na suíte limpa, 2026-12-15"). Item sem prova (ex.: "um clipe novo monta até `--preflight-only`" se não coberto) permanece `- [ ]` com "(sem evidência executada nesta sessão)".

- [ ] **Step 2: Commit**

```bash
git add docs/prds/receitas-yaml-camadas/gates.md docs/prds/receitas-yaml-camadas/prd.md
git commit -m "docs(prds): registra evidência dos gates do YAML em camadas na main"
```

### Task 4: Documentar como trocar camadas hoje (e o limite do array)

**Files:**
- Modify: `docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md`
- Modify: `docs/prds/receitas-yaml-camadas/plano-implementacao.md` (acrescentar nota datada; não reescrever rulings)

**Interfaces:**
- Consumes: `app/factories/edit/recipe.py:85` (`LAYER_ORDER`), `:88` (`derive_layers`), `:121` (`validate_layers`); ausência de `layers` em `app/factories/edit/graph.py` (0 ocorrências).
- Produces: registro de que trocar uma camada hoje = alternar o bloco espelhado no YAML (ex.: `broll.enabled`, presença de `color_grade`) e deixar `params` igual ao derivado; reordenar/duplicar o array é ERRO nomeado (`recipe.py:135-141`) e não muda o render. Futuro (se um dia o array mandar no grafo, como no antigo PRD render-declarativo F3): PRD próprio, fora deste fechamento.

- [ ] **Step 1: Escrever a nota nos dois arquivos**

Texto curto (≤ 12 linhas por arquivo) com os três fatos acima e os ponteiros `arquivo:linha`. Nenhuma mudança de comportamento de código nesta tarefa.

- [ ] **Step 2: Commit**

```bash
git add docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md docs/prds/receitas-yaml-camadas/plano-implementacao.md
git commit -m "docs(planejamento): registra como trocar camadas hoje no YAML"
```

### Task 5: Atualizar o grafo e conferir o diff

**Files:**
- Modify: `graphify-out/graph.json` (regerado; diff grande é esperado)

**Interfaces:**
- Consumes: Tasks 3–4 commitadas no worktree limpo.
- Produces: grafo atual ao estado pós-fechamento.

- [ ] **Step 1: Rodar a atualização**

Run: `graphify update .` (só AST, sem custo de API)
Expected: exit 0; `git status --short` mostra o grafo modificado e nada mais inesperado.

- [ ] **Step 2: Conferir e commitar**

Run: `git diff --stat` — confirmar que só `graphify-out/` mudou além do esperado.
Commit: `chore(graphify): atualiza grafo após fechamento do PRD receitas-yaml-camadas` apenas com `graphify-out/`.

### Task 6: Fechar workspaces residuais seguras

**Files:**
- Remover (só se merged+limpo na hora): `C:/Users/mathe/AppData/Local/Temp/opencode/wt-janela-elegante` (`fix/janela-elegante-hook`, merged no PR #24; status estava limpo na revisão)
- Remover (só conforme Task 1): `C:/Users/mathe/Videos/clipping/.claude/worktrees/doc19`

**Interfaces:**
- Consumes: decisão da Task 1; `git branch --merged origin/main`; `git status --porcelain` limpo por worktree.
- Produces: `git worktree list` final só com `clipping/` (atual, dirty — não tocar) e `campaign-context` (não merged — fora de escopo deste plano).

- [ ] **Step 1: Reverificar cada alvo na hora da remoção**

Para cada worktree: `git -C <path> status --porcelain -uall` vazio **e** `git merge-base --is-ancestor HEAD origin/main` exit 0. Qualquer um falhando = pular aquele alvo e reportar (sem `--force`).

- [ ] **Step 2: Remover e podar**

```bash
git worktree remove <path-alvo>
git worktree prune
git worktree list
```

- [ ] **Step 3: Report final**

Listar: commits criados, resultado da suíte limpa (contagem), gates marcados vs. pendentes com motivo, decisão do `doc19`, worktrees restantes e o que ficou intocado (árvore atual dirty, `campaign-context`, PR #20).
