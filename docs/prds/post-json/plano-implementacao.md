# Plano de implementação — Post como dado (`post.json` → `post.md`)

**PRD:** `docs/prds/post-json/prd.md` · **Gates:** `docs/prds/post-json/gates.md`
**Regra de execução:** o Opus planeja e revisa (só leitura); o Sonnet executa. Uma fase = um commit (ou poucos), com testes verdes e gate aprovado antes da próxima. Cada fase tem **revisor Opus independente** (não o que planejou), que lê o diff e roda o gate. Depois de fase que toca código: `graphify update .`.
**Estimativa relativa:** P (≤ meia sessão), M (1 sessão), G (2+ sessões).
**Pré-condição:** OK do usuário nas perguntas Q1-Q9 do PRD (§11). F3b só se Q7 = sim.

## Linha do tempo e dependências

| Ordem | Fase | Depende de | Pode correr junto com |
|---|---|---|---|
| 1 | F0 rede de proteção | — | — |
| 2 | F1 contrato puro (schema, validador, renderer) | F0 | — |
| 3 | F2 `cliplayout` (`artifact`, `next_version`) | F1 | — |
| 4 | F3 render grava `post.json`/`post.md`, para de gravar `.md` por versão | F2 | — |
| 5 | F3b sufixo duplo do MP4 (se Q7) | F3 | F4 |
| 6 | F4 CLI `post-build`/`post-check` (+ `post-seo` deprecado) | F3 | F3b |
| 7 | F5 swarm `post`/`make` emitem `post.json` | F4 | — |
| 8 | F6 leitores: auditoria, `clip-review`, `campaign-tracking` | F4 | F5 |
| 9 | F7 `post-migrate` [dados do usuário] | F4, F6 | — |
| 10 | F8 remoção de código morto + docs/skills | F5, F6, F7 | — |

Sequencial porque F2-F5 tocam os mesmos arquivos (`render.py`, `cliplayout.py`, `post.py`). F3b e F6 tocam arquivos disjuntos de F4/F5.

---

## F0 — Rede de proteção · P · Sonnet
Entregáveis:
- Rodar `clippia test` no checkout limpo e anotar o total (baseline do planejador em 2026-12-09: **778 testes, OK**; `test_assets_migrate::test_check_asset_in_other_campaigns` não falhou aqui).
- Teste de caracterização `app/tests/test_post_json.py::Baseline`: monta clipe fictício no layout novo (padrão de `test_cliplayout_write.py:13-40`, `Campaign(tmp)`), chama o trecho de promoção de `render.render` com ffmpeg mockado **ou**, se o mock for caro, registra só a lista atual de nomes que `artifact()` manda para a raiz. Serve de "antes" para G-SEMREDUNDANTE.
- Fixture `app/tests/fixtures/post/clip_c08.json` (clip.json real do `008/_fontes/e/` copiado, só leitura na origem; sem caminhos absolutos do usuário: trocar `source` por `bruto/x.mp4`).
Arquivos: `app/tests/test_post_json.py` (novo), `app/tests/fixtures/post/`.
Rollback: apagar os arquivos novos.
Gate: G0.

## F1 — Contrato puro · M · Sonnet
Entregáveis:
- `app/core/jsonschema_lite.py`: `minLength`/`maxLength` (ERRO `schema_valor`), docstring do subconjunto atualizada.
- `app/factories/edit/schemas/post-1.schema.json` = PRD §7.2.
- `app/factories/edit/validar.py`: `validate_post(post) -> findings` com `unknown_level="ERRO"`.
- `app/core/compliance.py`: `english_findings(name, txt)` (CJK = ERRO `japones`; letra não ASCII fora de emoji = AVISO `nao_ingles`), reaproveitando `JAPANESE` e a regra de `CAPTION_OK` do swarm (mover a regex para `core`, `agentes/seo.py` passa a importar).
- `app/factories/edit/post.py` ganha, **sem remover** `make_md` ainda (callers vivos):
  - `LIMITES` (tabela única dos limites §7.2/§7.7),
  - `TEXTO_KEYS`, `texto_sha1(spec)` (sem `segments`), `campos_sha1(spec)` e `trechos(spec)` (`base.campos_sha1`/`base.trechos`), `conteudo_sha1(post)`, `x_peso`, `tags_len`,
  - `seed(spec, policy, *, words, creditos, base, agora, recipe) -> dict` (§7.6; usa `seo.compose` para o que faltar; hashtags sem o filtro de `doublecoverage`),
  - `efetivo(post, plataforma) -> dict`,
  - `render_md(post) -> str` (§7.4) e `cabecalho_ok(md_text) -> bool` (confere `corpo_sha1`),
  - `validate(post, policy) -> findings` (schema + §7.7, sem stale e sem md),
  - `stale(post, spec_vigente) -> findings`.
- Goldens: `app/tests/golden/post/{completo,minimo}.post.json` e `.md` esperados.
Arquivos: os acima + `app/tests/test_post_json.py`, `app/tests/test_jsonschema_lite.py` (ou o teste de schema existente: `grep -l jsonschema_lite app/tests`).
Testes: golden byte a byte (`Path.read_bytes`), idempotência (`render_md` 2x), cada código de §7.7 com caso que passa e que falha, `#DoubleCoverage` ausente só no X reprova, crédito fora da descrição reprova, `modelo` sem `:free` reprova, campo extra reprova.
Rollback: `git revert` (nada chama as funções novas ainda).
Riscos: golden acoplado a contagem de caracteres com emoji (`len()` em Python conta code points; documentar no teste).
Gate: G1, G-GOLDEN, G-COMPLIANCE.

## F2 — `cliplayout` · P · Sonnet [muda comportamento]
Entregáveis:
- `artifact()` (`app/core/cliplayout.py:171-216`): `"post.json"` → `<clipe>/<metadados>/post.json` (nível do clipe, os dois layouts); `.md` deixa de ir para a raiz exceto `post.md` (regex de l.206 só `.mp4`; remover a lista `simple.md/interlude.md/split.md`); docstring l.172-180.
- `next_version()` (`cliplayout.py:219-241`): conta letras de (a) `*.mp4` da raiz, (b) diretórios em `<metadados>/` que casam `^([a-z]|v\d+)$`, (c) `*-<letra>.md` da raiz só como leitura tolerante (clipes antigos). Fallback `v<n>` olha os mesmos três.
- `settings/naming.yaml:21-24` (comentário de nomes fixos): tirar `<receita>.md`, pôr `_fontes/post.json`.
Arquivos: `app/core/cliplayout.py`, `settings/naming.yaml`, `app/tests/test_cliplayout_write.py` (l.91-103: `simple-a.md` passa a ir para `_fontes/a/`; novo caso `post.json`; l.108-120: caso com `_fontes/a/` existente e raiz vazia ⇒ `b`).
Chamadores a conferir (`grep -n "artifact(" app`): `swarm/make.py:133,135,478`, `postpack.py:143`, `effects/cli.py:765`. Só `make.py:135` pede `.md` (fica `None` sempre; removido na F5).
Rollback: `git revert`.
Riscos: R2, R3.
Gate: G2.

## F3 — Render · M · Sonnet [muda comportamento]
Entregáveis:
- `app/factories/edit/post_io.py` (novo, I/O fino): `post_path(clip_folder)`, `vigente(clip_folder) -> (versao, clip_json_path) | None` (§7.5), `load(clip_folder)`, `ensure(c, clip_folder, spec, versao, clip_json_path, policy, words, creditos) -> (post, criado: bool)`, `write_md(clip_folder, post) -> {"escrito": bool, "motivo": str}` (respeita RF4).
- `render.py`:
  - apagar l.923-925 (`<rn>-<v>.md`), l.927-933 e l.959-961 (`post.md` condicional), l.962-963 (`creditos.txt`), l.910-913 (mover `.md` anterior) e l.914-916 (variável morta `post_md`);
  - depois do `saida.json` (layout novo) e no ramo legado: `creditos = creditos_for(spec, pops, photos, vsrc)` → `post_io.ensure(...)` → `post_io.write_md(...)`; stale e "md não escrito" viram `warnings` (`[post_stale]`, `[post_md_manual]`);
  - `credits_for` vira `creditos_for(...) -> list[dict]` (`texto`, `tipo`, `asset`, `licenca`) e passa a incluir `spec["broll"]` lendo `credito` do sidecar (`factories/assets/meta.load` + `_manifest/` do episódio) e `defaults.licenca`;
  - docstrings l.10 e l.652.
Arquivos: `app/factories/edit/render.py`, `app/factories/edit/post_io.py`, `app/tests/test_post_json.py`, testes de render existentes que olham a raiz (`grep -ln "post.md\|\.md\"" app/tests`).
Testes: fixture de render com ffmpeg mockado (monkeypatch de `subprocess.call` em `render.py:879` escrevendo um MP4 falso; conferir antes se `test_render_snapshots.py` já tem esse molde) ⇒ raiz tem `{post.md, <rn>-<v>.mp4}`; 2º render com outra receita não muda `post.json` (sha1 igual) e `post.md` byte-idêntico; `post.md` sem cabeçalho não é tocado; clip com B-roll ⇒ `creditos[0].tipo == "broll"`; monkeypatch `post.make_md` para levantar erro ⇒ render passa (prova que não é chamado).
Rollback: `git revert`. Clipes renderizados no intervalo ficam com `post.json` a mais (inofensivo; F7 trata).
Riscos: R1, R4.
Gate: G3, G-SEMREDUNDANTE (parte render), G-FONTE.

## F3b — Sufixo duplo de MP4 novo · P · Sonnet [muda comportamento] (só se Q7 = sim)
Entregáveis: `render.py:672/901-920` — `rn` = `output_stem(receita, versao)` calculado **depois** de decidir a versão; MP4 promovido = `<rn>.mp4` (sem somar a versão de novo); busca da versão anterior por `saida.json` (`recipe` igual sem a letra), não por regex sobre `rn`. Nada renomeia arquivo existente.
Arquivos: `app/factories/edit/render.py`, `app/factories/agents/swarm/make.py:132-135` (passa a achar o MP4), teste novo.
Testes: render com `--version d` ⇒ `simple-plus-d.mp4`; sem `--version` ⇒ próxima letra; `make.render` devolve `ok=True` com mock.
Rollback: `git revert`.
Gate: G3b.

## F4 — CLI `post-build` / `post-check` · M · Sonnet
Entregáveis:
- `app/factories/edit/cli.py`: `cmd_post_build`, `cmd_post_check` (§7.8), alvo por `parse_clip_ref`/`scan_clips` (corrige P7); `--json`/`--compact` pelo mecanismo comum; `post-check` sai 1 com ERRO.
- `post-seo`: `cmd_post_seo` vira alias que imprime "DEPRECADO: use post-build" e chama `cmd_post_build`; não grava `seo.md` (Q1).
- `app/factories/edit/factory.json`: `descricao`, `saidas` (`cuts/C##/<receita>[-<v>].mp4`, `cuts/C##/post.md`, `cuts/C##/_fontes/post.json`), `comandos` + `post-build`, `post-check`.
- `app/tests/test_cli_registry.py:16-27`: acrescentar `post-build`, `post-check` (e `post-migrate` na F7).
Testes: `post-build` cria/regera; `--refresh` recusa origem `ia`; `post-check` acusa stale (G-STALE), md divergente, JSON editado; `post-seo` não cria `seo.md`.
Rollback: `git revert`.
Gate: G4, G-STALE, G-FONTE (parte CLI).

## F5 — Swarm emite `post.json` · M · Sonnet
Entregáveis:
- `app/factories/agents/swarm/postpack.py`:
  - pacote limpo (`clean`) → `to_post(pk, spec, policy, creditos, base, origem)`; `post.validate` antes de gravar; ERRO de schema/regra entra no `retry` existente (l.116-125), 1 reparo, depois `SystemExit` sem gravar;
  - cache: `post.json` com origem `ia` e sem `--regen` ⇒ 0 requisição, só `write_md`;
  - origem `usuario` (ou `conteudo_sha1` que não bate) sem `--regen` ⇒ recusa;
  - descartes/avisos da IA vão para `<run>/post-<cid>.json` (pasta do run, `.clippia/runs/`), não mais `_fontes/<spec>.post.json` (l.102, 128);
  - remove a reescrita do `clip-ai-draft.json` (l.129-131) (Q6);
  - remove `make_md` (l.132-137), `_mp4_stem` (l.78-89, só servia ao cabeçalho do md);
  - docstring l.1-7.
- `swarm/make.py:470-489`: pula se `post.json` existe com origem `ia`/`usuario`; `make.py:135` perde a chave `md`; docstrings l.381 e `swarm/cli.py:416`.
- `swarm/cli.py:722-723,727`: ajuda (`--post` "gera _fontes/post.json + post.md se não houver texto da IA"; `post` "-> _fontes/post.json + post.md").
Testes: replay offline (`app/tests/golden/swarm_benavidez`, 0 requisição) ⇒ `post.json` válido no schema (G-SCHEMAIA); resposta crua com campo extra/markdown ⇒ reparo e depois falha sem gravar; nenhum `*.post.json` novo em `_fontes/`.
Rollback: `git revert`; `_fontes/<spec>.post.json` antigos continuam no disco, não lidos.
Riscos: R7.
Gate: G5, G-SCHEMAIA.

## F6 — Outros leitores · P · Sonnet
Entregáveis:
- `app/factories/audit/cli.py:120-121` e `audit.py:119-124`: texto = concatenação dos textos efetivos de `post.json` (`post.efetivo`); sem `post.json`, cai no `post.md` com AVISO `post_json_ausente`; mensagens "post.md sem ..." → "post sem ...".
- `app/factories/edit/review.py:322, 344-346`: tirar o movimento de `<saida>.md`.
- `app/factories/campaign/cli.py:129-134`: título inferido = `post.json.titulo` se existir; senão o `.mp4` (não mais o primeiro `.md`, que hoje pode ser `post`).
Testes: `app/tests/test_audit.py` (caso com `post.json`), `test_clip_review.py` (aprovação sem `.md`), teste de `campaign-tracking` para título.
Rollback: `git revert`.
Gate: G6.

## F7 — `post-migrate` · G · Sonnet [dados do usuário]
Entregáveis:
- `app/factories/edit/post_migrate.py`: `plan(c, clip=None, base=None, spec=None) -> Plano` (sem escrita), `apply(plano, confirm)`, `rollback(c, ts)`; reaproveita `migrate.py` (`file_sha1`, `atomic_rename_with_retry`, `write_diary_entry`, `_diary_path`) sem duplicar.
- `cmd_post_migrate` em `edit/cli.py`; registry + `factory.json`.
- Origem do `post.json`: clip.json da versão vigente (§7.5) passado ao `post.seed`; **nenhum parse de markdown**. Dry-run mostra o `diff --stat` entre `post.md` antigo e o novo.
- Movidos (só com `--apply --confirm`): `post.md`, `post.original.md`, `seo.md`, `*-<v>.md` e `*.post.md` da raiz ⇒ `_fontes/_legado-md/`. Colisão de nome em `_legado-md/` ⇒ sufixo `.1`, `.2` no diário.
- `migrate.py:323-335, 374-383` (migração C## → NNN) fica como está: ela continua levando `.md` de receita e `post.md` para a raiz, e o `post-migrate` roda depois dela. Mexer num código de migração já provado só para pular um passo não compensa o risco. `test_cortes_migrate.py:38, 372` intocados.
Execução real nas campanhas: **só o usuário** dá o `--confirm`. O executor roda apenas o dry-run e entrega o plano.
Testes: árvore fictícia com os casos do 001 (`post.original.md`, `-s-s.md`), 002 (sem `saida.json`), 008 (3 versões, `-d-d.md`); hashes antes/depois; rollback; falha no meio (arquivo aberto/`PermissionError` simulado).
Rollback: `clippia post-migrate --campaign C --rollback <ts>`.
Riscos: R6, R9.
Gate: G7, G-MIGRACAO.

## F8 — Código morto e docs · P · Sonnet
Entregáveis:
- `app/factories/edit/post.py`: apagar `make_md`, `seo_block`, `_fence`, `hashtags`, `title_from` (se sem chamador: `grep -rn "title_from\|post.hashtags" app`).
- `app/factories/edit/seo.py`: apagar `render_md` (l.133-144) e docstring de `seo.md` (l.3).
- Testes: `test_campaign_policy.py:31-37, 124-130` reescritos sobre `post.seed`/`render_md` (mesmas garantias: hashtags da política, sem vazar outra campanha, checklist da política); `test_post_seo.py:52-57` removido.
- Teste-sentinela `test_post_json.py::SemCodigoMorto`: falha se `hasattr(post, "make_md")`, se `seo.render_md` existir, ou se `grep` em `app/` (exceto testes e `_archive`) achar `make_md(`, `seo.md"`, `f"{rn}-{version}.md"`.
- Docs: `app/ARCHITECTURE.md:235, 272-274, 531-532`; `app/factories/edit/factory.json`; `docs/planejamento/00_contexto/CONTEXT.md:27`; `docs/planejamento/04_edicao/CONTEXT.md:27`; `.claude/skills/clippia/SKILL.md:51` (+ linha `post-build`/`post-check`); nota de "superado por `post-json`" em `docs/prds/effects-library/prd.md:136` e `gates.md:60` (sem reescrever aquele PRD); `edit/cli.py:50, 694, 707` (ajudas que citam `.md`).
Rollback: `git revert`.
Gate: G8, G-SEMREDUNDANTE (sentinela), G-LIMPO, G-INDEP.

---

## Resumo

| Fase | Tamanho | Executa | Toca dados do usuário? | Muda comportamento? | Gate |
|---|---|---|---|---|---|
| F0 | P | Sonnet | não | não | G0 |
| F1 | M | Sonnet | não | não | G1, G-GOLDEN, G-COMPLIANCE |
| F2 | P | Sonnet | não | sim (`artifact`, `next_version`) | G2 |
| F3 | M | Sonnet | só em renders novos | sim | G3, G-FONTE, G-SEMREDUNDANTE |
| F3b | P | Sonnet | só em renders novos | sim (nome do MP4) | G3b |
| F4 | M | Sonnet | não | sim (`post-seo`) | G4, G-STALE |
| F5 | M | Sonnet | só em `swarm post` novo | sim | G5, G-SCHEMAIA |
| F6 | P | Sonnet | não | sim (auditoria) | G6 |
| F7 | G | Sonnet (dry-run) + usuário (`--confirm`) | **sim** | — | G7, G-MIGRACAO |
| F8 | P | Sonnet | não | não | G8, G-LIMPO, G-INDEP |

Fora do plano, de propósito: cliente do Postiz; mudar prompt do creator; renomear MP4s antigos; tirar campos SEO do `clip/1`; reescrever a migração de layout C## → NNN; varrer `content/` (legado, só leitura).
