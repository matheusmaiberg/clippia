# Referências permanentes (top clips no moments.md) — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publicar a seção `TOPCLIPS` permanentes no `documentos/moments.md` da campanha guillaume-dulude, blindada contra regeneração, com hook honesto via auto-legenda.

**Architecture:** Seção Markdown entre marcadores no fim do `moments.md`, alimentada só por `top_clips` da prateleira do scraper. Um preservador mínimo em `moments_md.regerar()` extrai/reinsere o bloco. Sonda de hook reutiliza o padrão `yt-dlp --write-auto-subs` já existente, em scratch.

**Tech Stack:** Python (factory swarm/agentes), yt-dlp (legendas), Markdown.

**Spec:** `docs/prds/topclips-moments/prd.md`

## Global Constraints

- Caminhos só via `settings/*.yaml` / `core.paths`; nenhuma flag de CLI muda diretório de saída.
- `bruto/` somente leitura; scratch de legendas **fora** de `documentos/` e `transcricao/`.
- Sem download de vídeo, sem Whisper, sem `video_cdn`.
- **Encode longo nunca bloqueia a rodada:** qualquer encode >2 min roda em background/checkpoints por arquivo (ex.: 513s levou ~11 min em preset slow); arquivo pendente é declarado no relatório, nunca pendurado silenciosamente. Em refresh futuro, re-compressão só de arquivos novos/alterados (hash por nome+tamanho), nunca da pasta inteira — lição do lote Dulude (30 arquivos).
- Outputs em `C:\Users\mathe\Videos\Cortes\<tipo>\<influenciador>\<campanha>\`.

## Review Focus

- Regeneração do swarm apaga a seção (P1/R1) — maior risco; teste byte a byte é o gate.
- Célula de hook sem fonte tratada como medida (P5/R4) — `0:00` assumido é falha de spec.
- Diff da tabela vs YAML divergindo em rank/views/user/post/title (fidelidade).
- Contagem 7≠10 não declarada na seção (P3) — warning obrigatório no cabeçalho.
- Refresh que perde hooks já medidos de URLs que permanecem no top (perda silenciosa).

---

### Task 1: Preservador do bloco TOPCLIPS no gerador do moments.md

**Files:**
- Modify: `app/factories/agents/swarm/agentes/moments_md.py` (`regerar()`, ~325-340; helpers novos ao lado de `_gravar`)
- Test: `app/tests/test_moments_topclips_preserve.py` (novo)

**Interfaces:**
- Consumes: `core.atomicio` (existente), `_gravar(p, texto)` atual.
- Produces: `extrair_bloco(texto: str) -> str` (bloco entre `<!-- TOPCLIPS:BEGIN -->` e `<!-- TOPCLIPS:END -->` inclusive, ou `""`) e `anexar_bloco(corpo: str, bloco: str) -> str` — assinaturas finais são do implementador, desde que `regerar()` as use.

- [ ] **Step 1: Write the failing test**

```python
def test_regerar_preserva_bloco_topclips(tmp_path):
    # moments.md com bloco TOPCLIPS fictício; chama regerar() e relê o arquivo:
    # o bloco sobrevive byte a byte; arquivo sem bloco continua sem bloco.
    ...
def test_extrair_bloco_ausente_e_cru():
    # sem marcadores -> ""; marcadores sem fecho -> "" (nunca meio-bloco)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_moments_topclips_preserve -v` (em `app/`)
Expected: FAIL (bloco some na regeneração; helpers inexistentes)

- [ ] **Step 3: Implement preservation in `regerar()`**

Extrair o bloco do arquivo atual antes de `render()`; anexar ao corpo renderizado antes de `_gravar`. Arquivo sem cabeçalho swarm continua recusado como hoje.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_moments_topclips_preserve tests.suite_moments_relacionada -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/factories/agents/swarm/agentes/moments_md.py app/tests/test_moments_topclips_preserve.py
git commit -m "feat(moments): preserva seção TOPCLIPS na regeneração"
```

### Task 2: Escrever a seção TOPCLIPS no moments.md vivo (dados + sonda de hook)

**Files:**
- Modify: `C:\Users\mathe\Videos\Cortes\podcast\guillaume-dulude\dr-guillaume-dulude\documentos\moments.md` (anexo no fim, após a última linha)
- Scratch (Temp, apagado ao fim): legendas auto por URL

**Interfaces:**
- Consumes: `top_clips` de `data/campaigns/43c7d7af…/campanha.yaml` (7 itens); padrão `captions.py:165-167`.
- Produces: seção completa (descrição + data + warning + disclaimer + tabela 7 linhas), pronta p/ o preservador da Task 1.

- [ ] **Step 1: Congelar a fonte**

Ler os 7 itens; conferir `post` não-vazio em todos.

- [ ] **Step 2: Sonda de hook por URL (scratch)**

Para cada `post` (só YouTube): `yt-dlp --skip-download --write-auto-subs --sub-format json3 -o <scratch>/%(id)s <url>`; `mm:ss` = início do 1º segmento cujo texto casa o gancho do título (heurística documentada no relatório); duração = fim do último segmento. Falha ⇒ `—`.

Exemplo de calibração (Short real, legenda auto): o hook de tela “It was the last pandemic” aparece em `captions` em **0:04** — esse é o formato esperado da célula: `0:04 (auto-sub)`. Se a 1ª fala for setup/música anterior ao gancho, o `mm:ss` é o do segmento-gancho, nunca `0:00`.

- [ ] **Step 3: Escrever a seção**

Formato travado no PRD §7.1. Células: `mm:ss (auto-sub)` ou `— (não medido)`; duração ou `—`.

- [ ] **Step 4: Verificar fidelidade**

Diff mecânico tabela vs YAML (rank/views/user/post/title idênticos); data citada = `captured_at`; zero célula com tempo sem fonte.

- [ ] **Step 5: Regenerar e reconciliar**

Rodar o comando oficial que regenera o `moments.md` (confira `--help` do swarm/metrics) e provar que a seção sobrevive (Task 1) com os hooks sonda intactos. Isso encerra a implementação; commit só do código — o `moments.md` editado fica no diretório da campanha (fora do repo; declarar no relatório).

### Task 3: Refresh sob demanda documentado + teste de varredura

**Files:**
- Modify: `docs/prds/topclips-moments/prd.md` §7.4 (seção de refresh) — ou o manual operacional se o revisor preferir o dono canônico
- Test: estender `test_moments_topclips_preserve.py`

**Interfaces:**
- Consumes: seção da Task 2 + preservador da Task 1.
- Produces: procedimento escrito (tick → reler YAML → regravar seção portando hooks por URL) reutilizável em qualquer campanha.

- [ ] **Step 1: Escrever o procedimento**

Onde mora (perto do PRD), comando exato, regra de porte de hooks por `post` URL, contagem conferida.

- [ ] **Step 2: Teste de ida-e-volta do refresh (simulação em tmp)**

YAML fictício v2 (1 item entra, 1 sai, hooks portados por URL) → seção regravada mantém o hook do item que ficou; novo entra `—`.

- [ ] **Step 3: Rodar suíte do subconjunto**

Run: `python -m unittest discover -s app/tests -p "test_moments_*.py"` + `test_cli_registry.py`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add docs/prds/topclips-moments/prd.md app/tests/test_moments_topclips_preserve.py
git commit -m "docs(moments): procedimento de refresh da seção TOPCLIPS"
```
