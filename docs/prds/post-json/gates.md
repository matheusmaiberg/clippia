# Gates — Post como dado (`post.json` → `post.md`)

**PRD:** `docs/prds/post-json/prd.md` · **Plano:** `docs/prds/post-json/plano-implementacao.md`
Cada gate é objetivo: comando ou contagem, com critério de passa/falha. Uma fase só fecha com todos os itens em PASSA. Comandos: `clippia <comando>`.

## GG — globais (todas as fases)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` | 0 falhas e 0 erros além do baseline (F0: 778 testes OK em 2026-12-09; única falha de ambiente tolerada: `test_assets_migrate::test_check_asset_in_other_campaigns`) |
| GG2 | Nada escrito fora do lugar | listagem + sha1 de `bruto/`, `content/`, `.env` antes/depois | 0 alteração |
| GG3 | Grafo atualizado | `graphify update .` | exit 0 |
| GG4 | Nenhuma flag muda diretório | revisão de `edit/cli.py` (argumentos novos) | só `--clip/--all/--refresh/--base/--spec/--apply/--confirm/--rollback`; nenhum `--out/--dir` |
| GG5 | Camadas | `test_arquitetura.py` | `core` não importa `factories` |

## Portões nomeados (pedidos pelo usuário)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G-GOLDEN | mesmo `post.json` ⇒ `post.md` byte-idêntico | `test_post_json.py`: `render_md(json.load(golden))` vs `golden.md` por `read_bytes`; 2 chamadas seguidas; ordem de chaves do JSON embaralhada | igual nos 3 casos, sem `\r`, sem BOM |
| G-SEMREDUNDANTE | render não cria `.md` além de `post.md`; código antigo não volta | (a) render mockado num clipe fictício: `sorted(p.name for p in raiz.glob("*.md"))`; (b) `post.make_md` monkeypatched para levantar; (c) sentinela F8: `hasattr(post, "make_md")`, `hasattr(seo, "render_md")` e `grep -rn "make_md(\|seo\.md\"\|{rn}-{version}.md" app --include=*.py` fora de `tests/` | (a) `["post.md"]`; (b) render termina; (c) falso, falso, 0 linhas |
| G-FONTE | `post.md` nunca difere do render do `post.json` | teste: depois de render, `post-build`, `swarm post` (replay) e `post-migrate --apply` na fixture, `post.md.read_bytes() == render_md(load(post.json)).encode()`; `post-check` na fixture | igual em 4/4; `post-check` sem `post_md_divergente` |
| G-STALE | clip.json alterado ⇒ `post-check` acusa | fixture: mudar `title` do clip.json vigente; depois só `segments` +0.3 s (e +0.1 s: ruído); depois só `recipe`; depois só o texto do post (créditos, título da IA) | `title` ⇒ ERRO `post_stale` (exit 1) citando `title`; `segments` +0.3 s ⇒ só AVISO `post_stale_trechos` (tolerância 0,25 s: +0.1 s ⇒ nada); `recipe` ⇒ nada; texto do post divergente do clip ⇒ nada (stale compara o clip com `base.campos_sha1`/`base.trechos`) |
| G-COMPLIANCE | validador reprova o que a campanha proíbe | `post.validate` com `policy.hashtags_base=("DoubleCoverage",)`, `marcas_bloqueadas=("Nike",)`: casos (1) `#DoubleCoverage` fora do X, (2) fora de `hashtags`, (3) "Nike" na descrição, (4) "AI generated" no título, (5) japonês na legenda, (6) crédito fora da descrição, (7) tags > 500, (8) X > 280, (9) cta sem `?`; e um caso válido | 9 ERROs com o código certo; caso válido com 0 ERRO; mesma suíte com `hashtags_base=()` não exige `#DoubleCoverage` |
| G-LIMPO | suíte completa em checkout limpo | `git stash -u` (ou clone novo) + `clippia test` | sem falha nova em relação ao baseline do F0 |
| G-MIGRACAO | migração segura | ver G7 | G7.1-G7.8 PASSA |
| G-INDEP | revisor independente aprovou | relatório do revisor Opus (não o planejador) por fase, com comando rodado e saída | um relatório por fase com veredito "aprovado" e evidência (comando + resultado) |
| G-SCHEMAIA | IA não escreve markdown livre | replay offline `app/tests/golden/swarm_benavidez` (0 requisição) ⇒ `validar.validate_post(post.json)`; resposta crua adulterada (campo `markdown`, título 140 chars) | replay: 0 ERRO; adulterada: 1 reparo, depois sem gravar e exit ≠ 0; `requisicoes` ≤ 2 |

## G0 — Rede de proteção

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G0.1 | Baseline registrado | saída de `clippia test` no PR | total e falhas anotados |
| G0.2 | Fixture sem dado do usuário | `grep -n "C:\\\\Users" app/tests/fixtures/post` | 0 linhas |

## G1 — Contrato puro

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G1.1 | `maxLength`/`minLength` | testes do `jsonschema_lite` | string 101 com `maxLength:100` ⇒ ERRO; 100 ⇒ ok |
| G1.2 | Exemplo do PRD válido | `validate_post(exemplo §7.3)` | 0 ERRO |
| G1.3 | Campo desconhecido = ERRO | `{"...", "extra": 1}` | 1 ERRO `schema_campo_desconhecido` |
| G1.4 | Funções puras | `render_md`, `validate`, `seed`, `efetivo` não abrem arquivo nem leem relógio (`seed` recebe `agora`) | teste com `builtins.open` monkeypatched levantando ⇒ passa |
| G1.5 | Nada chama o código novo ainda | `grep -rn "render_md\|post.seed" app --include=*.py` fora de `tests/` e `post.py` | 0 |

## G2 — `cliplayout`

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G2.1 | `post.json` no nível do clipe | `artifact(folder, "C01", "c", "post.json")` | `folder/_fontes/post.json` para qualquer versão e no legado |
| G2.2 | `.md` de versão fora da raiz | `artifact(folder, "C01", "a", "simple-a.md")` | `_fontes/a/simple-a.md`; `post.md` continua na raiz |
| G2.3 | `next_version` não reusa pasta | clipe com `_fontes/a/`, `_fontes/b/` e raiz com `x-c.mp4` | devolve `d` |
| G2.4 | Clipe antigo com `.md` na raiz | raiz com `simple-a.md` só | devolve `b` |

## G3 — Render

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G3.1 | Cria `post.json` uma vez | 2 renders (receitas diferentes) na fixture | `post.json` criado no 1º; sha1 igual depois do 2º |
| G3.2 | Não sobrescreve `post.md` manual | `post.md` sem cabeçalho antes do render | bytes iguais depois; `warnings` contém `[post_md_manual]` |
| G3.3 | Créditos de B-roll | fixture com `spec.broll` e sidecar com `credito` | `creditos[0] == {"tipo": "broll", "texto": <credito>, ...}` e texto na descrição |
| G3.4 | Sem `creditos.txt` | layout legado na fixture | `_fontes/*.creditos.txt` inexistente |

## G3b — Sufixo de MP4 (se Q7)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G3b.1 | Nome simples | render mockado `--version d` | `simple-plus-d.mp4` na raiz; nenhum `*-d-d.*` |
| G3b.2 | `swarm make` acha o MP4 | `make.render` com `app_cmd` mockado | `ok=True` |
| G3b.3 | Nada antigo renomeado | sha1 + nome dos arquivos da fixture pré-existentes | iguais |

## G4 — CLI

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G4.1 | `--clip` aceita formatos | `post-check --clip C08`, `8`, `"008 Clipe-008"` na fixture | mesmo alvo nos 3 |
| G4.2 | `post-check` só lê | sha1 da árvore antes/depois | idêntico |
| G4.3 | `--refresh` respeita origem | origem `ia` + `--refresh` | recusa, exit ≠ 0, 0 escrita |
| G4.4 | `post-seo` não grava `seo.md` | `post-seo --clip C08` na fixture | sem `seo.md`; aviso de deprecado; `post.json` existe |
| G4.5 | Registro | `test_cli_registry.py` | verde com `post-build`, `post-check` |

## G5 — Swarm

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G5.1 | Sem sidecar antigo | replay; `glob("_fontes/*.post.json")` | 0 arquivos novos |
| G5.2 | Draft intocado | sha1 do `clip-ai-draft.json` antes/depois do replay | igual |
| G5.3 | Cache | 2º `swarm post` sem `--regen` | 0 requisição |
| G5.4 | Respeita usuário | `post.json` com `conteudo_sha1` divergente, sem `--regen` | recusa, 0 requisição |
| G5.5 | Só `:free` | `origem.modelo` | casa `:free$` |

## G6 — Leitores

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G6.1 | Auditoria lê o JSON | `clip-audit` na fixture sem `#DoubleCoverage` no X | ERRO `hashtags_no_post` |
| G6.2 | `clip-review` sem `.md` | aprovar versão na fixture | MP4 promovido; nenhuma exceção; nenhum `.md` movido |

## G7 — `post-migrate` [dados do usuário]

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G7.1 | Dry-run não escreve | sha1 de toda a pasta `cortes/` da fixture antes/depois | idênticos (o plano vai para `.clippia/migracoes/<ts>/`) |
| G7.2 | Dry-run idempotente | 2 execuções | mesmo `sha8` |
| G7.3 | Aplicação exige o plano lido | `--apply` sem `--confirm` e com sha errado | recusa, 0 escrita |
| G7.4 | Nenhum arquivo perdido | contagem + sha1 de todos os `.md` antes/depois | mesmos sha1 (em `_fontes/_legado-md/`); 0 apagado |
| G7.5 | Reversível | `--rollback <ts>` e reaplicar | árvore idêntica à original; mesmo plano |
| G7.6 | Falha no meio | `PermissionError` simulado no 2º arquivo | para; diário consistente; retomada sem duplicar |
| G7.7 | Sem base = pulado | caso 002 (sem `saida.json`) | listado como `sem_base`, 0 escrita nele |
| G7.8 | Sem parse de markdown | `post.json` migrado do caso 008 | igual a `post.seed(clip.json de e)` com origem `migracao` |
| G7.9 | Execução real | dry-run nas campanhas reais entregue ao usuário | executor **não** roda `--apply` em `Cortes\` |

## G8 — Limpeza

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G8.1 | Sentinela | `test_post_json.py::SemCodigoMorto` | verde |
| G8.2 | Docs coerentes | `grep -rn "<receita>.md\|<receita>-<v>.md\|seo\.md\|\.post\.md" app/ARCHITECTURE.md settings docs/planejamento .claude/skills/clippia` | 0 linhas (exceto `_archive/`) |
| G8.3 | Skill | `.claude/skills/clippia/SKILL.md` | cita `post-build` e `post-check` |
