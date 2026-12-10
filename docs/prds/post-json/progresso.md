# Progresso — post.json

Branch `feat/post-json` (worktree `clipping-postjson`). Executor: Sonnet. Revisor Opus independente: pendente (G-INDEP).

## Estado

| Fase | Estado | Commit |
|---|---|---|
| F0 rede de proteção | feita | ver `git log` (`test(post-json): F0 ...`) |
| F1 contrato puro | feita | ver `git log` (`feat(post-json): F1 ...`) |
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

1. **Stale não consegue dizer "quais campos" só com o JSON (PRD §7.2 x §7.5 x G-STALE).** `base` guarda UM `texto_sha1` (a projeção inteira). Dele não dá para saber se mudou `title` ou só `segments`, mas §7.5/G-STALE exigem ERRO citando `title` e só AVISO para trechos. Escolha conservadora (sem mudar o schema): `post.stale(post, spec_vigente, spec_base=None)`. Com `spec_base` (o clip.json do qual o texto nasceu, e só se o sha dele ainda bater com `base.texto_sha1`) o diff é exato por campo. Sem ele: cita o que dá para comparar com o próprio post (`title`, `caption_short`, `description_yt`, `cta_question`) e, se não achar nada, acusa ERRO `post_stale` "indeterminado" (inclusive quando foram só os trechos). Efeito na F4: no cenário do G-STALE (editar o `clip.json` DA MESMA versão vigente) o original não existe mais, então "só `segments`" cai em ERRO indeterminado, não AVISO. Para fechar o gate como escrito, o planejador precisa decidir uma de: (a) acrescentar a `base` um campo opcional, p.ex. `segmentos_sha1` (separando trechos de texto), mudando o schema §7.2; (b) aceitar ERRO indeterminado. Não alterei o schema.
2. **"segments arredondados a 1 s" x G-STALE "+0.3 s".** Implementei literal: `round(x)` por ponto, inteiro. Mudar `+0.3 s` só muda o hash se cruzar um .5 (ex.: 1218.63 -> 1218.93 continua 1219). Então o caso "+0.3 s" do G-STALE não é determinístico com esse arredondamento. Se a intenção era 0,1 s, é um número a trocar em `_trechos`; se era 1 s, o teste do gate deve deslocar >= 1 s. Registrado, nada inventado. Mesma raiz do R4: a borda de .5 ainda gera ruído.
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
