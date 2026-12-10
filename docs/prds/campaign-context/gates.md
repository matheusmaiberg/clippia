# Gates — Contexto de campanha

**PRD:** `docs/prds/campaign-context/prd.md` · **Plano:** `docs/prds/campaign-context/plano-implementacao.md`
Cada gate é objetivo: comando ou contagem, com critério de passa/falha. Uma fase só fecha com todos os itens em PASSA. Comandos: `clippia <comando>`. Tokens = `ceil(bytes_utf8 / 3,5)`.
Fixtures (sintéticas, em `app/tests/fixtures/context/`): **N1** campanha nova, 1 live, 3 runs sobrepostos, 4 clipes `NNN Título` em estados diferentes; **N2** campanha nova com 2 lives em `fontes.yaml`; **L1** legado (`cuts/C01`, `runs/` na raiz, `moments/1`, `rotulos.jsonl`, `publicados.csv`); **V** units v1×v2 (run sobre transcrição antiga, cache `units/` dos dois); **B15** "Benavidez sintético" (15 clipes, 13 runs com as mesmas classes medidas, 49 registros).

## GG — globais (todas as fases)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` | 0 falhas e 0 erros |
| GG2 | Nada escrito fora do lugar | hash de `bruto/`, `content/`, `.clippia/`, `cortes/`, `assets/` das fixtures antes/depois | 0 alteração |
| GG3 | Grafo atualizado | `graphify update .` | exit 0 |
| GG4 | Nenhuma flag muda diretório | revisão dos argumentos de `context`/`moment` | nenhuma opção de caminho; destino só de `settings/*.yaml` |
| GG5 | Zero rede/LLM/ffmpeg | teste com `socket.socket` e `subprocess.Popen` trocados por função que falha | 0 chamada |

## G-ARQ — desacoplamento (restrição do usuário; vale da F1 em diante)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G-ARQ.1 | `context` importa só `core`, stdlib e `yaml` | novo teste em `app/tests/test_arquitetura.py`, mesmo padrão de `test_effects_imports_only_core` (`imports_of` sobre `py_files(APP/"factories"/"context")`) com **allowlist**: raiz em {`core`, `yaml`} ∪ módulos da stdlib (`sys.stdlib_module_names`) ∪ `factories.context.*` | 0 import fora da lista (qualquer `factories.<outra>` ou `cli` reprova) |
| G-ARQ.2 | Nenhuma outra factory importa `context` | varredura de `factories/*/` ≠ context | 0 |
| G-ARQ.3 | Renderers puros | `imports_of(render.py)` | sem `factories.context.leitores*`, `core.paths`, `core.cliplayout`, `os`, `pathlib`; `render.*` chamado com o mesmo dict 2× dá a mesma string |
| G-ARQ.4 | Registro só por `factory.json` | `git diff --stat` da fase | fora de `app/factories/context/`, só `app/tests/*` (e `core/cliplayout.py`, `.gitattributes` na F0) |
| G-NEUTRO | Nada de campanha/marca/esporte no código e no yaml | teste que varre `app/factories/context/**` (py, yaml, json) por: nomes de campanha de `settings/campaigns.yaml` (chaves e caminhos), `boxe`, `boxing`, `podcast`, `DoubleCoverage`, nomes de `marcas_bloqueadas.json` | 0 ocorrência (fixtures ficam em `app/tests/`, fora da varredura) |

## G0 — Rede de proteção, `cortes` legado e LF

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G0.1 | `scan_clips` vê legado `cuts/` | teste com L1 | 1 clipe (`C01`, layout `legado`) |
| G0.2 | Layout novo inalterado | testes atuais de `test_cliplayout*.py` | verdes, sem editar asserts |
| G0.3 | Goldens LF no checkout | `git ls-files --eol app/tests/golden` | nenhum `w/crlf` depois de `git rm --cached -r app/tests/golden && git reset --hard` num clone limpo |
| G0.4 | `status` só muda na linha de cortes do legado | diff do stdout de `clippia status --campaign <fixture>` antes/depois | diff vazio em N1; em L1 só o bloco "cuts" |

## G1 — Portas de leitura

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G1.1 | Cada porta: bom / schema desconhecido / corrompido / ausente | `test_context_leitores.py` (4 casos × 10 portas) | 40/40; nenhum levanta; desconhecido ⇒ `ok=False` + aviso `formato_desconhecido` com o schema lido |
| G1.2 | Porta não escreve | hash da árvore da fixture antes/depois de chamar todas as portas | idêntico; `.clippia/` sem arquivo novo (inclui `cache/stages` e `transcript_health`) |
| G1.3 | Contrato com os donos | `test_context_contratos.py`: porta `runs` × `swarm.runner.approval`; porta `review` × `edit.review.gerar_revisoes` (estado e `desatualizado`); porta `tracking` × `campaign.tracking.TrackingFile` (`posted` por clipe) | mesma resposta nas fixtures N1, L1 e numa fixture de tracking com 3 status |
| G1.4 | Episódio do run e units velhas | fixture V | run v1 marcado `transcricao_velha=True`; sem cache de units ⇒ `units_nao_verificavel`, nunca exceção |
| G1.5 | Saída ordenada | chamar a porta sobre a árvore copiada com `os.listdir` embaralhado (monkeypatch) | mesma saída |

## G2 — Momentos (G-DEDUP)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G2.1 | Duplicata exata entre runs | 2 runs, mesmo span | 1 grupo, 2 membros |
| G2.2 | Contido | [100,160] e [110,150] | 1 grupo (sobreposição 1,0) |
| G2.3 | Borda do limiar | sobreposição 0,59 e 0,60 | 2 grupos e 1 grupo |
| G2.4 | Cadeia sem transitividade | A~B=0,7, B~C=0,7, A~C=0,1 | A e B juntos; C separado (ligação completa) |
| G2.5 | Episódios diferentes, mesmos segundos | N2 | 2 grupos |
| G2.6 | Transcrição diferente, mesmos segundos | V | 1 grupo (dedup em segundos) |
| G2.7 | Estabilidade por prefixo | para k = 1..n runs, agrupar os k primeiros | âncora e membros dos grupos já existentes iguais em todo k |
| G2.8 | Determinismo | entrada embaralhada 20× (seed fixa) | mesma saída byte a byte (JSON) |
| G2.9 | Números reais (F7) | script de validação | Benavidez 49 → 19; shannon 85 → 27 (sem os 4 registros `units_sha1: teste`) |
| G2.10 | Ligação clipe→momento | B15 | 15/15 ligados; `momento_em_2_clipes` para os 2 pares plantados |

## G3 — Fatos, `etapas.yaml`, avaliador

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G3.1 (G-FONTE) | Próximo comando por estado | tabela de 8 casos: sem `fontes.yaml`; sem download; sem transcrição; saúde `erro`; só runs velhos; portão pendente; clipe com pré-voo ERRO; clipe renderizado sem review | 8/8 iguais ao esperado (texto exato, com `--campaign`/`--episode` preenchidos) |
| G3.2 (G-ETAPA) | Etapa nova só no yaml | teste copia `etapas.yaml` para tmp, acrescenta `{id: teste_extra, nivel: episodio, ok: {fato: "ep.{e}.alinhado", igual: true}, bloqueia: false, quem: ia, proximo: "clippia words 0 1 --campaign {c}"}`, aponta o avaliador para a cópia | a etapa aparece no modelo e no `checklist.md` renderizado; `git diff --stat -- 'app/**/*.py'` vazio durante o teste (nenhum `.py` alterado) |
| G3.3 | yaml inválido | `id` repetido; fato fora do catálogo; chave desconhecida; condição fora do vocabulário | erro de carga com a linha/etapa; exit 2 |
| G3.4 (G-R1) | Ação humana nunca vira comando da IA | para toda etapa cujo `proximo` contém `clip-review`, `gatilhos-approve`, `swarm-approve`, `download-episode`, `campaign-tracking` | `quem: usuario` e o checklist imprime `[usuário]` |
| G3.5 (G-DEGRADA) | Porta que levanta não derruba | monkeypatch de `leitores.review.ler` para levantar `RuntimeError` | exit 0; aviso `leitor_falhou: review`; etapas `review` = `?`; demais etapas normais |
| G3.6 | Sem `if` por etapa | `ast` de `avaliador.py` | nenhum literal de `id` de etapa do yaml aparece no código |

## G4 — Modelo e renderers (G-GOLDEN, G-TOKENS)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G4.1 | Golden por arquivo | `render.*(context_fixture)` vs `app/tests/golden/context/{checklist,moments,clips,assets}.md` | igual em **bytes** (`read_bytes`), sem normalizar CRLF |
| G4.2 | Sem relógio | rodar com `time`/`datetime.now` mockados em 2 datas | mesma saída |
| G4.3 | Schema | `context/1` da fixture contra `schemas/context-1.schema.json` (`jsonschema_lite`, desconhecido = ERRO) | 0 erro |
| G4.4 | Tokens | goldens de B15 e de 60 clipes | `checklist.md` ≤ 2 500 (B15) e ≤ 4 000 (60); `moments.md` ≤ 2 000; stdout normal ≤ 1 500 |
| G4.5 | `dados_ate` | fixture com timestamps conhecidos | = maior ISO lido |

## G5 — Comando `context` (G-SEMESCRITA, G-DETERMINISMO, G-STALE, G-LEGADO)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G5.1 (G-SEMESCRITA) | Só 4 arquivos em `documentos/` | hash de toda a árvore de N1 antes/depois de `clippia context --campaign <N1>` | mudam só `documentos/{checklist,moments,clips,assets}.md`; nenhum `.tmp` sobra; nada em `.clippia/`, `cortes/`, `bruto/`, `assets/` |
| G5.2 | Escrita atômica | monkeypatch de `os.replace` falhando no 3º arquivo | os 2 primeiros novos, os outros antigos inteiros; nenhum arquivo truncado; próxima execução completa |
| G5.3 (G-DETERMINISMO) | Idempotente | 2 execuções seguidas | 2ª: 0 bytes escritos, mtimes iguais, `arquivos` = `igual` nos 4 |
| G5.4 | Arquivo humano protegido | `documentos/checklist.md` sem marcador | não sobrescrito; aviso `arquivo_humano`; os outros 3 escritos |
| G5.5 (G-LEGADO) | Legado não escreve | L1 (sob `roots.legado`) | 0 escrita; stdout com o checklist; aviso `legado_somente_leitura`; clipes de `cuts/` listados |
| G5.6 | `--check` | `.md` adulterado / igual | exit 1 / exit 0; 0 escrita nos dois |
| G5.7 (G-STALE) | Avisos de estado velho | fixtures plantadas: run em units v1; `moments.json` só com ids; `review.json` com `mp4_sha1` diferente; clipe renderizado sem `post.json` (com post-json ativo) e com `post.md` só (antes); 2 clipes no mesmo momento; `usado_em` divergente | cada aviso presente exatamente 1×, com o alvo certo |
| G5.8 | 2 lives | N2 sem `--episode` | checklist com as 2 seções; todo comando sugerido traz `--episode <id>` |
| G5.9 | `--json` | `clippia --json context --campaign <N1>` | `dados` válido contra `context/1` |

## G6 — `moment show`

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G6.1 | Resolve apelido e canônico | `M02` e `<run>/<id>` | mesma saída |
| G6.2 | Comando seguro | fixture V | sugere `--segs` em segundos do run; nunca `--moment` |
| G6.3 | Id inexistente | `M99` | exit 1 + até 5 ids próximos |

## G7 — Validação real (somente leitura)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G7.1 | Nada escrito nas campanhas | hash de toda a árvore de `david-benavidez` e `shannon-briggs` (fora de `bruto/`, por tamanho+mtime para vídeo) antes/depois | idêntico |
| G7.2 | Números | relatório | 19 e 27 únicos; 13 runs classificados (2 vazio, 5 só mapa, 2 sem candidatos, 1 no portão, 1 aprovado, 1 com make, 1 com finder só); 15 clipes; 9 assets |
| G7.3 | Avisos esperados no Benavidez | relatório | `runs_transcricao_velha`, `moments_json_sobrescrito`, `momento_em_2_clipes` (005/016, 002/015), `usado_em_divergente` (4), `tracking_pasta_base`, `final_por_mtime` (002) |
| G7.4 | Próximo comando do Benavidez | relatório | `clippia swarm-run --campaign david-benavidez --episode benavidez --new` (ou o que o usuário decidir em Q8) |
| G7.5 | Tempo e tokens | `time` | ≤ 10 s; checklist ≤ 2 500 tok |
| G7.6 | `.md` gerados em temporário | caminho do relatório | dentro do scratchpad; `Cortes\` só com OK (Q9) |

## G8 — Docs

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G8.1 | Skill e ARCHITECTURE citam `clippia context` | `rg "clippia context" .claude/skills/clippia app/ARCHITECTURE.md` | ≥ 1 cada |
| G8.2 | AGENTS.md só com OK | registro do OK na mensagem do commit | OK presente ou AGENTS intocado |
| G8.3 | Resumo de PRDs atualizado | `docs/prds/prds.resumo.md` | status da linha = o do cabeçalho |

## G-LIMPO e G-INDEP (fechamento de cada fase)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G-LIMPO | Suíte em checkout limpo | `git clone` local da branch para pasta temporária, `clippia test` lá (com `core.autocrlf=true`) | 0 falha (pega golden CRLF e fixture esquecida fora do git) |
| G-INDEP.1 | Revisor Opus independente | sessão nova, sem histórico do implementador; lê só PRD, gates e diff | parecer escrito com PASSA/FALHA por item |
| G-INDEP.2 | Mutações pegas pelos testes | o revisor aplica, uma por vez, em cópia: (a) limiar 0,6→0,5; (b) ligação completa→simples; (c) ordenação por mtime em vez de nome; (d) `quem: usuario`→`ia` na etapa `review`; (e) `render.py` com `datetime.now()` no cabeçalho; (f) escrita sem `.tmp`; (g) `import factories.edit.review` dentro de `leitores/review.py`; (h) porta `runs` sem capturar schema desconhecido | 8/8 mutações quebram ≥ 1 teste |
