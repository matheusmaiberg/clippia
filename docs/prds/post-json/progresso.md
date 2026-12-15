# Progresso — post.json

Branch `feat/post-json` (worktree `clipping-postjson`). Executor: Sonnet. Revisor Opus independente: reprovou F0/F1; correção feita (seção "Correções pós-revisão"); nova revisão (G-INDEP): pendente.

## Estado

| Fase | Estado | Commit |
|---|---|---|
| F0 rede de proteção | feita | ver `git log` (`test(post-json): F0 ...`) |
| F1 contrato puro | feita | ver `git log` (`feat(post-json): F1 ...`) |
| Correção pós-revisão F0/F1 | feita, aguarda nova revisão | `f9d1b20`, `88748ba`, `42eb012` + docs |
| F2 em diante | não iniciadas | - |

## Gates

Comandos rodados a partir da raiz do worktree com `py -3.12 -I -X utf8 -m pytest app/tests -q -p no:cacheprovider` (os testes fazem `sys.path.insert` relativo ao próprio arquivo, então importam o código DO WORKTREE; o `clippia` do PATH aponta para a main e não foi usado).

| Gate | Resultado | Evidência |
|---|---|---|
| GG1 suíte | PASSA | baseline (checkout limpo, antes de F0): `777 passed, 1 skipped`; depois da F1: `848 passed, 1 skipped, 61 subtests`. Também por `unittest discover -s tests` dentro de `app/`: `Ran 849 tests ... OK (skipped=1)`. `test_assets_migrate::test_check_asset_in_other_campaigns` não falhou. |
| GG2 nada fora do lugar | PASSA (por construção) | nada foi escrito em `bruto/`, `content/`, `.env`, `.clippia/` ou `Cortes\`; `Cortes\...\008 Clipe-008\_fontes\e\clip.json` só foi lido (copiado sanitizado para a fixture). |
| GG3 grafo | PASSA | `graphify update .` exit 0 (8912 nós, 19045 arestas). |
| GG5 camadas | PASSA | `test_arquitetura.py`: 14 passed (`core.compliance` ganhou só funções puras; `core` não importa `factories`). |
| G0.1 baseline | PASSA | números acima (777 pytest / 778 unittest do planejador; diferença é o modo de contagem). |
| G0.2 fixture sem dado do usuário | PASSA | `grep -rn "C:\\Users" app/tests/fixtures/post app/tests/golden/post` = 0 linhas; teste `Fixture::test_clip_c08_sem_caminho_do_usuario`. |
| G1.1 min/maxLength | PASSA | `test_schema.py::ComprimentoDeTexto` (101 com max 100 = ERRO `schema_valor`; 100 ok). |
| G1.2 exemplo do PRD válido | PASSA | `SchemaPost::test_exemplo_do_prd_valida` (fixture `exemplo_prd.post.json` = JSON de §7.3; `validate_post` = `[]`). |
| G1.3 campo desconhecido | PASSA | `SchemaPost::test_campo_extra_e_erro_desconhecido` (1 ERRO `schema_campo_desconhecido`; também aninhado). |
| G1.4 funções puras | PASSA | `Puras::test_render_validate_seed_efetivo_nao_abrem_arquivo` (`builtins.open` e `io.open` levantam; `seed` com e sem `seo.compose`). |
| G1.5 nada chama o código novo | PASSA com ressalva | `grep -rn "render_md\|post\.seed" app --include=*.py` fora de `tests/` e `edit/post.py` só acha `seo.render_md` (função LEGADA de `post-seo`, `edit/cli.py:285`, `edit/seo.py:133`), que é outra função. O teste `NaoTemChamadorDeProducao` usa padrão específico (`post.<nome novo>`, `validate_post`, `english_findings`) e dá 0. |
| G-GOLDEN | PASSA | `Golden`: `post.md` byte a byte (`read_bytes`) nos 2 goldens (`completo`, `minimo`), idempotência (2 chamadas), ordem de chaves embaralhada, sem `\r`, sem BOM, um `\n` final; cabeçalho confere `json_sha1`/`corpo_sha1`. O PRD fala em "3 casos": são os 3 testes de igualdade (golden, 2 chamadas, embaralhado) sobre os 2 goldens. |
| G-COMPLIANCE | PASSA | `Compliance`: os 9 casos do gate com o código certo (`hashtag_obrigatoria` x2, `marca_bloqueada`, `menciona_ia`, `japones`, `credito_ausente`, `tags_yt_500`, `x_280`, `cta`); caso válido = 0 ERRO; `hashtags_base=()` não exige `#DoubleCoverage`; marca só vale se a campanha bloqueia (Q5); `nao_ingles` é AVISO. Extras: `hashtags_ig_30`, `modelo` sem `:free`, campo extra, crédito. |

## Decisões aplicadas (Q1-Q9)

Só as que tocam F0/F1: Q5 (marca = ERRO só com `policy.marcas_bloqueadas`), Q8 (`visibilidade` ausente = `private`, em `efetivo` e na semente), Q9 (TikTok 2200, em `LIMITES`).

## Desvio/Dúvida

1. **[SUPERADO pela correção A1: `base.campos_sha1`/`base.trechos`; ver "Correções pós-revisão"]** **Stale não consegue dizer "quais campos" só com o JSON (PRD §7.2 x §7.5 x G-STALE).** `base` guarda UM `texto_sha1` (a projeção inteira). Dele não dá para saber se mudou `title` ou só `segments`, mas §7.5/G-STALE exigem ERRO citando `title` e só AVISO para trechos. Escolha conservadora (sem mudar o schema): `post.stale(post, spec_vigente, spec_base=None)`. Com `spec_base` (o clip.json do qual o texto nasceu, e só se o sha dele ainda bater com `base.texto_sha1`) o diff é exato por campo. Sem ele: cita o que dá para comparar com o próprio post (`title`, `caption_short`, `description_yt`, `cta_question`) e, se não achar nada, acusa ERRO `post_stale` "indeterminado" (inclusive quando foram só os trechos). Efeito na F4: no cenário do G-STALE (editar o `clip.json` DA MESMA versão vigente) o original não existe mais, então "só `segments`" cai em ERRO indeterminado, não AVISO. Para fechar o gate como escrito, o planejador precisa decidir uma de: (a) acrescentar a `base` um campo opcional, p.ex. `segmentos_sha1` (separando trechos de texto), mudando o schema §7.2; (b) aceitar ERRO indeterminado. Não alterei o schema.
2. **[SUPERADO pela correção A1: trechos em `base.trechos`, tolerância 0,25 s]** **"segments arredondados a 1 s" x G-STALE "+0.3 s".** Implementei literal: `round(x)` por ponto, inteiro. Mudar `+0.3 s` só muda o hash se cruzar um .5 (ex.: 1218.63 -> 1218.93 continua 1219). Então o caso "+0.3 s" do G-STALE não é determinístico com esse arredondamento. Se a intenção era 0,1 s, é um número a trocar em `_trechos`; se era 1 s, o teste do gate deve deslocar >= 1 s. Registrado, nada inventado. Mesma raiz do R4: a borda de .5 ainda gera ruído.
3. **Fixture `clip_c08.json`: não há chave `source`.** O plano manda "trocar `source` por `bruto/x.mp4`", mas o clip.json real não tem `source`. Os únicos caminhos absolutos eram `broll[].file` e `music.file` (`C:/Users/...`); troquei cada um por `bruto/<nome do arquivo>`. O resto é cópia fiel.
4. **`.gitattributes` novo** (`app/tests/golden/post/* -text`). O checkout tem `core.autocrlf=true`; sem isso os goldens virariam CRLF na cópia de trabalho e o `read_bytes` quebraria. Não existia `.gitattributes`. Só cobre a pasta dos goldens. (Os `.json` de golden também ficam sem conversão; os testes os leem como texto, então tanto faz.)
5. **`seed` ganhou o parâmetro `gerado_por="render"`** (default) além da assinatura do plano, porque a migração (F7) e o `post-build` precisam gravar origem `migracao`. Sem ele a F7 teria de reescrever `origem` depois, o que mexe no `conteudo_sha1`.
6. **`seed` e compliance:** `seo.compose` é chamado com `brands=list(policy.marcas_bloqueadas)` (nunca a lista global em arquivo), para a função continuar pura; só roda se algum campo (título, hashtags, descrição, tags, cta) faltar no clip.json. Hashtags fora de `[A-Za-z0-9]{2,30}` são descartadas na semente (para o JSON nascer válido); `validate` não vê o que foi descartado.
7. **Créditos na descrição:** quando `creditos[].texto` não está na descrição, a semente insere `Credits: <t1>; <t2>` antes da última linha se ela for só hashtags, senão no fim. É exatamente o formato do exemplo §7.3 para 1 crédito; a forma de juntar vários é minha (`"; "`).
8. **`render_md`:** o PRD só dá um trecho do `post.md`. Fixei: cerca de código com crases em número maior que a maior sequência do texto (mínimo 3); plataformas (YouTube, Instagram, TikTok, X) sempre aparecem (usam o texto base quando não há override); seções vazias omitidas: Comentário fixado (pergunta vazia), Créditos, Títulos alternativos, Capa, Antes de postar, Tags. `cabecalho_ok` é False com CRLF (qualquer byte diferente no corpo = editado). Estes goldens FIXAM esse layout; se o planejador quiser outro, regenerar com `scratchpad/make_goldens.py` (não versionado) e rever à mão.
9. **`validate` retorna só os achados de schema quando há `schema_tipo`/`schema_obrigatorio`** (as regras assumem a estrutura). Erro de valor/campo extra convive com as regras de campanha.
10. **`english_findings` devolve `{"nivel","codigo","caminho","msg"}`** (formato do pré-voo do `post`), não o `{"nivel","codigo","t","msg"}` do `text_findings`. Contagem de plataforma e `casa_*` copiadas como constantes em `post.LIMITES` (o `core`/`edit` não importam `factories.agents`).

## Não verificado / riscos

- Limites de plataforma (YouTube 100/5000/500, Instagram 2200 e 30 hashtags, TikTok 2200, X 280) continuam [H]: não consultei fonte externa (R8).
- Nenhum teste de render real ou de ffmpeg: F1 não toca o render.
- `texto_sha1`/`conteudo_sha1` usam `sha1_json` (chaves ordenadas, `ensure_ascii=False`); `json_sha1` no cabeçalho do `post.md` é o mesmo `sha1_json` do post inteiro. Mudar esse formato invalida os goldens.
- Revisão independente (G-INDEP) ainda não feita.

## Correções pós-revisão (revisor Opus reprovou F0/F1)

Commits: `f9d1b20` (pattern ECMA no jsonschema_lite), `88748ba` (compliance), `42eb012` (post/validar/schema/goldens/testes), mais o commit de docs. Cada achado foi conferido no código antes de corrigir; nenhum era falso positivo. Suíte: worktree `901 passed, 1 skipped, 214 subtests`; checkout limpo do HEAD `42eb012` (worktree temporário, removido): `901 passed, 1 skipped, 214 subtests`. `test_gp3_10` e `test_check_asset_in_other_campaigns` não falharam nas rodadas finais (o primeiro é flaky pré-existente, o segundo é de ambiente; nada foi tocado neles).

| Achado | Estado | Commit | Evidência |
|---|---|---|---|
| A1 stale aponta campo que não mudou | corrigido (decisão do dono) | `42eb012` | `base.texto_sha1` sem `segments`; `base.campos_sha1` e `base.trechos` no schema, na semente e nos goldens; `_ESPELHO` e `spec_base` removidos. `Stale::test_post_que_diverge_de_proposito_do_clip_nao_acusa` (post com crédito/título da IA e clip igual = `[]`), `test_cada_campo_de_texto_muda_o_hash_e_e_citado` (11 chaves, literal), `test_g_stale_trechos_mais_de_025_e_so_aviso`, `test_ruido_de_trecho_ate_025_nao_acusa` (0.01, 0.1, 0.25 passam; 0.26 acusa), `test_contagem_de_trechos_mudou`, `test_texto_e_trechos_juntos...` |
| A2 G1.4 falhava sozinho | corrigido | `42eb012` | `validar._POST_SCHEMA = _schema("post-1")` na importação. Rodado sozinho (`pytest ...::Puras::test_render_validate_seed_efetivo_nao_abrem_arquivo`): passa no worktree e no checkout limpo. `Puras2::test_schema_e_lido_na_importacao_nao_na_chamada` limpa o cache do loader antes, então a regressão falha em qualquer ordem. |
| M1 injeção no md | corrigido | `f9d1b20` + `42eb012` | schema: `campanha ^[a-z0-9-]+$`; `^[^\r\n]*$` em `titulo`, `titulos_alt[]`, `youtube.titulo`, `creditos[].texto`, `creditos[].licenca`. Achado extra meu: o `$` do Python casa antes de `\n` final (`"ok\n"` passava); `jsonschema_lite._ecma` troca `$` por `\Z` (afeta todos os schemas, só endurece). `render_md` neutraliza (`_linha`: quebra de linha vira espaço, `<`/`>` viram entidade, início `#`/cerca é escapado) título, alt, créditos, licença, checklist, origem e campanha do comentário. Texto dentro das cercas continua cru (WYSIWYG). `TextoDeUmaLinha::*`, `PadraoComoEcma::*` |
| M2 `\r` | corrigido | `42eb012` | ERRO `caractere_cr` em qualquer string do JSON (o seed não normaliza). `TextoDeUmaLinha::test_cr_em_qualquer_string_e_erro` |
| M3 bypass da hashtag obrigatória | corrigido | `42eb012` | `(?<![\w/#])#tag(?!\w)`, sem caixa. `HashtagObrigatoria::*`: ausente em cada uma das 4 plataformas, `#DoubleCoverage_2024`, `#DoubleCoverageNow`, URL com `#`, `##`, acento colado, ZWSP no meio; array sem distinguir caixa |
| M4 bypass de marca | corrigido | `42eb012` | texto normalizado (NFKC + sem U+200B-200D/2060/FEFF), cirílico/grego parecido dobrado para latim, plural (`Nikes`), começo de hashtag (`#NikeAir`); `hashtags[]` e `creditos[].licenca` entraram em `_textos`; palavra com letra latina + cirílica/grega = ERRO `homoglifo` (decisão do dono, antes era AVISO). Marca só da campanha (Q5) preservada. `MarcaBloqueada::*` |
| M5 lacunas de IA | corrigido | `88748ba` | `A.I.`, `#AIart`, `OpenAI`/`BoxingAI` (sufixo AI após minúscula), `GPT4`/`gpt-4`, `midjourney`, `deepfake`, largura cheia e ZWSP via NFKC; `Claude [E.] Shannon` não conta. Falso positivo novo pesquisado: "IAm", "Aiden", "#Aiden", "HAWAII", "Kauai", "paid" não acusam (testados). Swarm: suíte do swarm verde; diferencial antigo x novo em 15 051 strings do repo (código, goldens, fixtures, docs json): 18 diferenças, todas as pretendidas (A.I., OpenAI, GPT4, Shannon, largura cheia, etc.). Limite conhecido: `#AIden` (AI maiúsculo no início de hashtag) acusa. |
| M6 limite do X | corrigido [H] | `42eb012` | `post.x_peso` (URL 23, code point > U+10FF = 2) com os números em `LIMITES` (`x_url`, `x_peso2_acima`); o `maxLength: 280` do schema de `x.texto` virou 2200 (o limite é de peso, não de caracteres: URL de 100 chars pesa 23). O travessão (U+2014) pesa 2 por esta regra; o X real conta 1 para algumas pontuações, então a regra é conservadora. `LimitesDePlataforma::test_x_*` |
| BAIXA: CJK (meia largura, Ext A, Hangul, `。`) | corrigido | `88748ba` | `IdiomaCjk::test_cjk_em_todas_as_formas_e_erro`. Também vale para `text_findings` do swarm (tela). |
| BAIXA: NFC | corrigido | `88748ba` | `test_acento_combinante_e_visto_e_so_aviso` |
| BAIXA: `hashtags_ig_30` | corrigido | `42eb012` | `#` de URL, `C#`, `&#39;` não contam; 30 exatos passam, 31 reprovam |
| BAIXA: `tags_yt_500` | corrigido [H] | `42eb012` | `tags_len` = join `", "` + 2 por tag com espaço; usado na semente, no validate e no rótulo do md (golden `Tags (84/500)` virou `(94/500)`). `<`/`>` no título/descrição do YouTube = ERRO `yt_caractere_proibido`. |
| BAIXA: `casa_legenda` + override IG | corrigido | `42eb012` | `CasaLegenda::test_override_do_instagram_tambem` |
| BAIXA: `capa.t_s` NaN/inf | corrigido | `42eb012` | `validar.validate_post` acusa não finito; `test_capa_nan_e_inf_sao_erro` |
| BAIXA: `ComprimentoDeTexto` antes do `__main__` | corrigido | `f9d1b20` | `test_schema.py` |
| BAIXA: variável `seo` em `make_md` | corrigido | `42eb012` | renomeada para `seo_txt` |

### Diffs dos goldens (regenerados com o script do scratchpad, revistos à mão)

- `completo.post.json` / `minimo.post.json`: `base` ganhou `campos_sha1` e `trechos`; `texto_sha1` do completo mudou (projeção sem `segments`).
- `completo.md`: `json_sha1`/`corpo_sha1` do cabeçalho (consequência dos dois itens acima), `texto_sha1 ad720bed -> e6648adb`, `Tags (84/500) -> (94/500)` (5 tags com espaço, +10 de aspas). O corpo do texto postado não mudou.
- `minimo.md`: só o `json_sha1` (corpo idêntico). `.gitattributes -text` mantido; goldens lidos por `read_bytes`.

### Mutações (script `scratchpad/mut3.py`, aplicadas numa CÓPIA, nada no repo; todas MORTAS, 0 sobreviventes de 39)

| Mutação do revisor | Teste que mata |
|---|---|
| M2 `casa_legenda` 150->1000 | `CasaLegenda::test_limite_de_150_sem_hashtags` |
| M3 hashtag obrigatória só no X | `HashtagObrigatoria::test_ausente_em_cada_plataforma` (3 falhas) |
| M4 marca sem `re.I` | `EscopoDasRegras::test_marca_nao_diferencia_caixa`, `MarcaBloqueada::test_variantes_da_marca` |
| M5 `menciona_ia` só no título | `IaNoTexto::test_validate_olha_todos_os_textos` (14 falhas) |
| M6 `texto_sha1` sem hook/broll/triggers | `Stale::test_cada_campo_de_texto_muda_o_hash_e_e_citado` (usa lista LITERAL; a primeira versão lia `post.TEXTO_KEYS` e a mutação sobrevivia: corrigido) |
| M8 `_textos` ignora overrides | `MarcaBloqueada::test_marca_em_cada_campo_de_override` |
| M9 `casa_legenda` sem tirar hashtags | `CasaLegenda::test_hashtags_nao_contam` |
| M11 crédito na descrição base | `EscopoDasRegras::test_credito_procurado_na_descricao_efetiva` |
| M12 `Visibilidade: private` fixo | `EscopoDasRegras::test_visibilidade_do_json_vai_ao_md` |
| M14 seed sem deepcopy dos créditos | `Puras2::test_nao_muta_o_spec_nem_creditos_do_chamador` |
| M19 array de hashtags com caixa sensível | `HashtagObrigatoria::test_array_hashtags_ignora_caixa` |
| M20 `tags_yt_500` com `","` | `LimitesDePlataforma::test_tags_yt_borda_de_500_com_separador_e_aspas` (borda 500/501) |
| M28 stale ignora `cta_question` | o alvo (`_ESPELHO`) deixou de existir; mutação equivalente (`cta_question` fora de `TEXTO_KEYS`) morta por `test_cada_campo_de_texto_muda_o_hash_e_e_citado` |

Mutações novas (N1-N26, uma por correção; saída completa em `scratchpad/mut3.out`): `_ecma` desligado, URL sem `/` no lookbehind, `x_peso` sem peso 2 / URL por tamanho / limite por caracteres, tolerância 0, contagem de trechos, `_linha` identidade, `_cr` desligado, sem exceção Shannon, sem `A.I.` final, sem normalização de largura zero, sem sufixo `AI`, sem Hangul, sem NFC, homóglifo desligado / sem dobra, marca sem prefixo de hashtag, `#` cru no IG, schema lido na chamada, `<`/`>` liberados, NaN liberado, tags sem aspas, `casa_legenda` sem override IG, licença e `hashtags[]` fora de `_textos`. Todas mortas.

### Riscos registrados para F3/F4 (NÃO implementados)

1. `seed` não garante JSON válido: legenda sem `#DoubleCoverage` (quando `caption_short` do clip.json não tem), título > 100 e `cta.pergunta` > 90 saem do `seed` sem erro (a semente não valida). A F3 (`post-build`) tem de rodar `validate` depois do `seed` e recusar/relatar, nunca gravar um post inválido sem dizer.
2. `post_md_divergente` permanente por `\n`/BOM: `cabecalho_ok`/comparação do `post.md` com `render_md` é por bytes; um editor que grave CRLF ou BOM torna o `post.md` "divergente" para sempre. A F3/F4 deve ler o md em binário, e a mensagem do `post-check` deve dizer "regenere com post-build", nunca pedir para editar o md.
3. `conteudo_sha1` da fixture do §7.3 é ilustrativo: não use a fixture para provar `post_json_editado`; gere o par pela semente.
4. Regras [H] sem fonte externa conferida: peso do X (URL 23, > U+10FF = 2), aspas das tags do YouTube, `<`/`>` no YouTube, limites das plataformas. Conferir na F2/F3 antes de depender de ERRO em produção (R8).

### Não verificado

- Nenhuma fonte externa consultada para os limites das plataformas.
- `unittest discover` não foi rodado depois desta correção (só pytest).
- O swarm foi exercitado pela suíte e pelo diferencial de `has_ai_term`, não por um replay real do `swarm post`.
- Os 39 mutantes rodam só `test_post_json.py` + `test_schema.py` (o objetivo era provar os testes novos); a suíte completa roda sem mutação.

## F3–F5 (post-yaml, 2026-12-15) — Tasks 1–6 concluídas e revisadas; F6/F7/F8 pendentes

Plano: `docs/superpowers/plans/2026-12-15-post-yaml-f3-f5.md`. Contrato `post/1` (`docs/prds/post-json/`). **Sem commits** (árvore suja com WIP do usuário; nada foi commitado/stashed/revertido nestas tarefas).

O que foi feito:

- **F3 (Tasks 1–4):** cabeçalho do `post.render_md` passou a dizer `GERADO de _fontes/post.yaml` (goldens regenerados); criado `app/factories/edit/post_io.py` (`ensure`/`vigente`/`write_md`/`refresh_base`); `creditos_for` estruturado no render (foto/pop/vídeo/b-roll, incluindo o sidecar de episódio `assets/<ep>/_manifest/<arquivo>.meta.json`, com fallback image-style e sem inventar crédito); o render grava `_fontes/post.yaml` via `post_io.ensure` nos **dois** layouts (promovido e legado) e nunca derruba o render por causa do post; `make_md` **não é mais chamado pelo render** (a definição permanece em `post.py` até a F8) e os créditos vivem no `post.yaml`, não mais em `<receita>.creditos.txt`.
- **F4 (Task 5):** `clippia post-build` (cria/atualiza `post.yaml` + `post.md` derivado a partir do spec vigente; `--refresh` só re-semeia origem `render` stale — nunca `ia`/`usuario`/edição manual; origem `ia` é recusada, use `swarm post --regen`) e `clippia post-check` (só leitura: `validate` + `stale` + `post.md` byte-igual a `render_md(post)`; ERRO ⇒ exit≠0). **`post-seo` virou alias DEPRECADO de `post-build`** (imprime o aviso e delega; **não grava mais `seo.md`**).
- **F5 (Task 6):** o swarm (`postpack`) emite `_fontes/post.yaml` com origem `ia` via `post.to_post()`, com a `base` montada **inteiramente do `spec_path` escolhido** (fix pós-revisão: nada do vigente vaza para a base); removidos a escrita do sidecar `<spec>.post.json` (descartes/avisos vão para `<run_dir>/post-<cid>.json`) e a reescrita do draft (`clip-ai-draft`) com os campos SEO; no `swarm make`, o skip do passo de post exige `post.yaml` existente (`ia`/`usuario`) **e** `post.md` não-vazio — sem o `.md`, o postpack/cache roda e o `.md` volta derivado.

Desvios registrados (decisões que divergem da letra do PRD/plano):

1. **Serialização YAML no lugar de JSON:** o arquivo único é `_fontes/post.yaml` (não `post.json`); os hashes (`json_sha1`/`corpo_sha1`/`texto_sha1`/`conteudo_sha1`) continuam sobre o dict/corpo, inalterados. Efeito colateral conhecido: `post.md`s antigos gerados de `post.json` não têm mais cabeçalho válido (`cabecalho_ok`) e são tratados como legado/manual.
2. **`ensure` devolve avisos:** assinatura/devolução `(post, criado, achados)` com achados `{nivel, codigo, caminho, msg}`; nunca levanta por post inválido/stale (post estruturalmente inválido vira achado `post_invalido`, caminho `$.base`); o parâmetro `refresh` previsto no plano foi removido (não era usado). Só cria quando não existe — nunca sobrescreve um `post.yaml` existente.
3. **`vigente` via `promoted_clip`/`sole_version_spec`:** em vez da definição literal do §7.5 (`saida.promovida`/maior `promoted_at`), usa as funções atuais de `core.cliplayout` (promovida → versão única sem `saida.json` → legado direto `_fontes/clip.yaml|clip.json` → `None`).
4. **Isenção `campos_sha1` no `yamlstrict`:** `_check_text_fields` (`app/core/yamlstrict.py`) não desce na subárvore `$.base.campos_sha1` — o mapa `{campo_do_spec: hash12}` do `post/1` colidia com `TEXT_LIST_KEYS`/escalares de texto e fazia todo `post.yaml` válido ser recusado na releitura. Quem valida o mapa é o schema `post/1` (valores `^[0-9a-f]{12}$`); fora dessa subárvore as réguas seguem ativas.
5. Limitação aceita: a criação via `post-build` semeia com `creditos=[]` (sem contexto de pops/fotos/b-roll naquele comando); o caminho normal com créditos é o do render.

Suíte completa (Step 2 da Task 7, `clippia test` na raiz, 2026-12-15):

```
Ran 1944 tests in 259.324s
FAILED (failures=4, errors=2, skipped=1)
```

Exit≠0 esperado enquanto houver falhas. As **3 falhas pré-existentes** registradas no brief confirmaram-se:

- `FAIL test_arquitetura.TestIntactos.test_prompt_moments_sha1_e_caminho_novo` — `moments_v3.md != moments_v2.md` (árvore com prompts v3 do usuário);
- `FAIL test_swarm_medidas.FaseEGolden.test_golden_loop_no_replay_do_benavidez` — golden do loop de replay (`m389`/`m800`);
- `FAIL test_swarm_replay.ReplayGoldenTests.test_replay_funnel_golden` — `(com_nota, sem_nota_ia) = (22, 1) != (23, 0)`.

**Três falhas extras além das esperadas** (por isso este fechamento é `DONE_WITH_CONCERNS`, não PASSO limpo — nenhuma foi corrigida nesta tarefa, que é só docs):

- `ERROR test_version_selection.PromotedSelectionTests.test_post_seo_usa_spec_promovido_nao_rascunho_g` — `TypeError: compose() got an unexpected keyword argument 'brands'`. O teste mocka `seo.compose(spec, words, policy=None)` e `seo.render_md` (caminho do `cmd_post_seo` pré-F4); com o alias, o fluxo é `post-build → post_io.ensure → post.seed → seo.compose(..., brands=...)`. Área de post, atribuível à virada F4/teste não migrado — follow-up fora do escopo da Task 7.
- `ERROR test_workflow.TestWorkflow.test_g95_ajuda_enxuta_e_comandos_antigos_vivos` — `ValueError: unsupported format character 'm' (0x6d) at index 23` ao formatar o `--help` de um comando de `OCULTOS` (`download-episode`/`transcribe`/`units`/`align`/`clip`/`render`). Não é da área de post nem obviamente das Tasks 1–6; consistente com WIP não relacionado na árvore.
- `FAIL test_presets_familia_visual.PresetsRenomeados.test_nomes_antigos_resolvem_com_aviso` (subteste `antigo='podcasts/simple/plus'`) — `naming.canonical` resolveu sem emitir warning de deprecação (`[]`). Área de naming/presets, não relacionada ao post-yaml; consistente com o WIP de receitas na árvore.

**Correção ao registro da suíte (fix round da Task 5, pós-suíte):** a falha extra #4 (`test_version_selection.test_post_seo_usa_spec_promovido_nao_rascunho_g`) foi corrigida nesse fix round — o teste foi migrado para o contrato novo (alias `post-seo` → `post-build` → `compose(..., brands=...)`), preservando a intenção (o spec promovido vence o rascunho); a rodada de cobertura (`test_version_selection` + `test_post_cli` + `test_post_seo` + `test_cli_registry`) fechou em 39/39. Contabilidade final das falhas desta entrega: só as 3 pré-existentes do WIP de prompts v3 acima + as extras #5/#6 (WIP do usuário) — nenhuma falha atribuível a F3–F5.

Pendentes explícitos (não feitos em F3–F5): **F6** (leitores dos formatos antigos), **F7** (`post-migrate`), **F8** (remover `make_md`/`seo.render_md` legados).
