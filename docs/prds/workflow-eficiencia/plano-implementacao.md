# Plano de implementação — Eficiência do workflow (rev. 6: caminho único até moments)

**PRD:** `docs/prds/workflow-eficiencia/prd.md` · **Gates:** `gates.md` · **Elicitação:** `elicitacao-log.md` · **Plano vivo (bugs da campanha real, fila de subagentes, cronômetro):** `workflow-vivo.md` · **Rev. 6:** Q4/Q9/Q11 decididas (ver item 7 de "Antes de começar" e F1.2/F2.4/F3.2)
**Para quem:** modelo executor (Sonnet/Haiku). Siga a ordem. Cada passo tem arquivo exato, mudança, teste, aceite e rollback. Leia "Antes de começar" e "Armadilhas" (fim do arquivo) antes de cada fase.

**O que mudou na rev. 4 (decisão do usuário, 2026-12-13):**
- **Removida** a F5 da rev. 3 (`workflow run --preparar N`) e a pergunta Q3: era flag extra, um segundo caminho para o que `moments` já faz, e obrigava a decidir "quantos?" antes de ver os momentos.
- **Nova prioridade 1:** `clippia workflow run` vai sozinho do download até `documentos/moments.md` e para. Um comando, confiável e rápido. Hoje há bugs que impedem isso (lista em `workflow-vivo.md`).
- **Nova prioridade 2:** `clippia workflow make <ids>` monta clip.json + broll.md + pré-voo + folha de prova + pacote de revisão **sem renderizar**; render só com `--render`; `workflow status` imprime o próximo comando **já preenchido** (campanha, episódio, run).
- `gatilhos-draft`, `clip-score` e `clip-audit` rodam dentro das fases. Só `clip-review` e `gatilhos-approve` ficam com o humano (a IA nunca roda).

**O que mudou na rev. 5 (correção de consistência):** (a) `gatilhos-draft` **fora** do `workflow run` padrão (comando avulso 1×/campanha) — a fase `gatilhos_draft` com `gera: []` nunca ficava pronta e quebrava o "2ª execução = 0 subprocesso" (F3.2 reescrita); (b) Q9/Q4/Q11 explicitamente pendentes — F1.2, o não bloqueio de gatilhos e a base de código **não** são dados como decididos, e os gates correspondentes são condicionais; (c) hotwords pelo workflow fora de escopo (PRD §3); (d) G8.1/G8.3 viram proxies **[E]** informativos; (e) F0.3 corrigido para "(F1.4)".

**O que mudou na rev. 6 (decisões Q4/Q9/Q11, 2026-12-13):** (a) **Q9 = opção A** — URL declarada via `url:` em `fontes.yaml` (padrão existente do projeto), **não** via flag `--url` no `workflow run` (opção B descartada; F1.2/G1.2-A); (b) **Q4 = sim** — gatilhos **não bloqueante**: o workflow segue sem `documentos/gatilhos.yaml` aprovado, e `gatilhos-draft` fora do run padrão (F2.4/F3.2/G2.6-Q4 deixam de ser condicionais); (c) **Q11** — implementar sobre o topo da pilha (`feat/edit-recipes-effects`, feito) e mergear a pilha em ordem **#1→#2→#3→#4** quando o CI estiver verde (item 7 abaixo). Nenhuma outra decisão nova.

Mapa rev. 3 -> rev. 4: F0 = F0 · **F1 nova** (caminho até moments; absorve o antigo F1.1) · **F2 nova** (`make <ids>` + status pronto; absorve F1.2 e F3) · F3 = F1.3 + F2 (gatilhos) · F4 = F4 (+ `clip-audit`) · F5 = F6 · F6 = F7 · F7 = F8 · F8 = F9 · ~~F5 `--preparar`~~ removida.

---

## Antes de começar (obrigatório, toda sessão)

1. Leia `AGENTS.md` (raiz), este arquivo e a fila em `workflow-vivo.md` (§ "Fila para subagentes"). Do `prd.md`, só a seção que o passo citar.
2. `graphify query "<pergunta>"` antes de abrir código. Abra só as linhas citadas.
3. Comandos da ferramenta: `clippia <comando>` (skill `/clippia`), nunca `py -3.12 ... app/run.py`.
4. Teste focado, rodado **de dentro de `app/`**:
   ```
   cd app; py -3.12 -X utf8 -m unittest discover -s tests -p "test_workflow.py"
   ```
   Gate de fase = suíte inteira: `clippia test` (0 falhas, 0 erros).
5. Depois de mudar código: `graphify update .`.
6. **Proibido em toda fase:** rodar `clip-review`, `gatilhos-approve`, `post-send --confirm`, `render`/`--render` sem OK do usuário, `swarm run --fresh` sem OK; criar `--out`/`--dir`/`--output`; escrever em `bruto/`/`content/` fora do `download-episode` pedido pelo usuário; editar `.clippia/` à mão; apagar arquivo; ler/imprimir `.env`; commit.
7. **Base do código [DECIDIDA — Q11, rev. 6]:** implementar sobre o **topo da pilha** (`feat/edit-recipes-effects`) — feito — e mergear a pilha em ordem **#1→#2→#3→#4** quando o CI estiver verde (ver `workflow-vivo.md`, "PRs abertos").
8. Fim de cada passo: atualizar a linha do bug/item em `workflow-vivo.md` (status, teste que cobre). Fim de fase: anotar em `docs/prds/workflow-eficiencia/progresso.md` (data, passos, saída do gate, falhas, pulos, riscos).

## Ordem e dependências (por minutos humanos economizados)

```
F0.2 motivo no FIM ─┐
                    ├─> F1 caminho único até moments ─> F2 make <ids> + status pronto ─> F4 pacote de revisão ─> F5 cache make_ids ─> F8 medir
F0.3 lead_time ─────┘          (prioridade 1)               (prioridade 2; inclui prova)        ▲
                                                             F3 gatilhos (robusto, fora do run) ─┘
F6 assets (independe; depois da F0)
F7 transcrição (independe; bloqueada pela Q6)
```
- F0.2 entra **antes** da F1: sem motivo no log não dá para depurar a campanha real (todos os `FIM status=erro` de `workflow`, `transcribe` e `units` de 07/12 a 12/12 estão sem causa, e os `.log` estão vazios).
- F1, F2 e F3.2 mexem em `workflow/cli.py`, `fases.json` e `test_workflow.py`: **uma pessoa por vez** (faixa W em `workflow-vivo.md`). F2.1, F2.2, F4 e F5 mexem em `swarm/make.py`: em sequência (faixa S).
- O resto pode ir em paralelo por arquivos disjuntos (tabela de faixas em `workflow-vivo.md`).

| Fase | Minutos humanos que ataca (PRD §1.2) | Linhas de app [E] |
|---|---|---:|
| F0 | torna tudo mensurável e depurável | ~25 + script ~110 |
| F1 | ~10 comandos e várias voltas até `moments.md` numa campanha nova; humano preso esperando entre fases | ~120 |
| F2 | tentativa e erro de comando (~15 min) + renders de iteração (33 min) | ~70 |
| F3 | gatilhos no caminho (25 min) | ~50 |
| F4 | revisão, revisão repetida, espera (~13 min) | ~100 |
| F5 | reexecução após edição (espera) | ~50 |
| F6 | B-roll (21 min, parte) | ~40 |
| F7 | nenhum direto (calendário) | ~10 + script ~70 |

---

## F0 — Medir e depurar (sem mudar comportamento visível)

### F0.1 Baseline da suíte
- `clippia test`; anotar "Ran N tests ... OK" em `progresso.md` (criar com `# Progresso — Eficiência do workflow`).
- Suíte já vermelha -> PARE e reporte. (Em 2026-12-13 a suíte local de `test_workflow.py` passa: 16 testes; o CI do PR #1 está vermelho, ver `workflow-vivo.md`.)

### F0.2 Motivo e argv no `FIM` de erro
- **Arquivo:** `app/cli/output.py`, `executar` (l.94-143).
- **Mudança:**
  1. Função no módulo:
     ```python
     def _ctx_erro(e: BaseException | None) -> dict:
         from core.llm_client import mask
         argv = " ".join(mask(x) for x in sys.argv[1:])[:500]
         motivo = mask(str(e))[:300] if e is not None and str(e) else ""
         return {"argv": argv, **({"motivo": motivo} if motivo else {})}
     ```
     (`import sys` no topo se faltar.)
  2. Modo normal (l.104-112): capture `as e` nos dois `except`; código ≠ 0 -> `clog.finish("erro", **_ctx_erro(e))`.
  3. Modo compacto/json: `erro_exc = None` ao lado de `status, codigo, dados` (l.118); guarde `erro_exc = e` nos `except` (l.123, l.129); `except BaseException` -> `clog.finish("erro", **_ctx_erro(e))`; l.137 -> `clog.finish(status, **(_ctx_erro(erro_exc) if status == "erro" else {}))`.
- **Teste** `app/tests/test_log.py`, classe nova `TestFimComMotivo` (reuse o jeito do arquivo de apontar o log para pasta temporária): SystemExit("falta --run") -> último evento `FIM` com `motivo` contendo "falta --run" e `argv`; `sys.argv` com `--key=sk-abc123SEGREDO` -> jsonl sem `sk-abc123SEGREDO`; execução ok -> `FIM` sem `motivo`.
- **Aceite:** G0.2. **Rollback:** reverter `app/cli/output.py`.
- **Atenção:** o PR #1 mexe em `app/cli/output.py`. Base conforme a Q11 decidida (rev. 6): topo da pilha.

### F0.3 `lead_time.py` (só leitura)
- **Arquivo novo:** `docs/planejamento/_tools/lead_time.py` (estilo dos outros scripts de `_tools/`). Escreva com a ferramenta Write.
- **Faz:**
  - Lê `.cache/clippia/*.jsonl`; por arquivo, o último evento `level == "FIM"`; comando = regex `^(.+?)-\d{8}-` no nome. Ignora `test`.
  - Tabela por comando: n, falhas, % falha, mediana e p90 de `wall_s`, soma (min).
  - Top-10 `(comando, motivo)` das falhas; motivo vazio = `(sem motivo: log anterior à F0)`.
  - `--sessoes`: ordena eventos por `ts`; nova sessão quando o intervalo entre comandos > 10 min. Por sessão: início, fim, duração (min), nº comandos, nº com erro, renders com `wall_s > 5`, `clip-review` executados.
  - `--fases`: lê os eventos `STEP` `workflow-fase` (F1.4) e imprime minutos de máquina por fase (alimenta o cronômetro de `workflow-vivo.md`).
  - `--desde AAAA-MM-DD`.
- **Aceite:** roda em < 30 s; para 2026-12-12 mostra uma sessão ~21:35–23:24 com 88 comandos e 42 erros (PRD §1.1, §8).
- **Rollback:** arquivo novo; não apagar sem OK.

### F0.4 Baseline
- Rodar `lead_time.py` e `lead_time.py --sessoes --desde 2026-12-10`; colar em `progresso.md`. **Gate:** G0.

---

## F1 — Caminho único até `moments` (PRIORIDADE 1)

> Objetivo: numa campanha nova, `clippia workflow run --campaign <c>` (em background) vai de "nada baixado" até `documentos/moments.md` e para, sem nenhum outro comando. Rodar de novo com tudo pronto = no-op (0 subprocesso). Os bugs que hoje impedem isso estão em `workflow-vivo.md` (WV-01 a WV-12); cada passo abaixo fecha um ou mais.

### F1.0 Abrir espaço em `workflow/cli.py` (refatoração sem mudança de comportamento)
- **Por quê:** `test_g97_tamanho_sem_classes` (`app/tests/test_workflow.py:180-183`) limita `cli.py` a 150 linhas e o arquivo tem 148. Qualquer passo da F1/F2 quebra o teste (WV-12).
- **Arquivos:** `app/factories/workflow/cli.py`, novo `app/factories/workflow/fases.py`, `app/tests/test_workflow.py`.
- **Mudança:** mover para `fases.py` as funções puras de leitura (`_fases`, `_ep_do_run`, `_achados`, `_pronta`, `_argv`, `PLACEHOLDERS`); `cli.py` fica com `BLOQUEADOS`, `_seguro`, `_exec`/`EXEC`, `_roda`, `cmd_*`, `register` e importa de `.fases`. `test_g97` passa a checar **cada** `*.py` da pasta (≤ 150 linhas, sem classes). `test_g94` (sem import de `factories`/`cli`) continua valendo para os dois.
- **Teste:** a suíte `test_workflow.py` inteira passa sem mudar nenhum assert de comportamento (só o de tamanho).
- **Aceite:** G1.0. **Rollback:** reverter os três arquivos.

### F1.1 WAV automático antes da transcrição (WV-01, WV-08)
- **Por quê:** `transcribe` sem WAV usa `transcricao/audio/<ep>.wav` (`app/factories/transcribe/cli.py:33`), mas **nenhum código cria esse arquivo** a partir de `bruto/` (Grep por `-ar 16000`/`"audio" /` em `app/`: só leitura). Numa campanha nova a fase `transcribe` do workflow sai com "wav não encontrado". A mensagem ainda usa `a.episode` em vez do episódio efetivo (`cli.py:77`) e manda criar `episodio.wav`.
- **Arquivos:** `app/factories/transcribe/cli.py`; novo `app/factories/transcribe/audio.py`; novo `app/tests/test_transcribe_audio.py`.
- **Mudança:**
  1. `audio.py`: `extrair_wav(video: Path, wav: Path, runner=subprocess.run) -> Path`: `ffmpeg -hide_banner -loglevel error -y -i <video> -vn -ac 1 -ar 16000 -c:a pcm_s16le <wav>.tmp.wav` e `os.replace` para `wav` (escrita atômica; `.tmp` removido se falhar). `wav.parent.mkdir(parents=True, exist_ok=True)`.
  2. `cmd_transcribe`: antes do `if not wav.exists()` (l.74), se `not a.wav` e o WAV falta: `from core import sources`; `video = sources.caminho(c, ep)`; se `video.is_file()` -> `print(f"extraindo áudio: {video.name} -> {wav}")` e `extrair_wav(video, wav)`. `bruto/` só é lido.
  3. Mensagem de erro (l.75-80): usar o episódio efetivo (`ep` de `resolve_paths`; devolver `ep` junto ou recalcular com `c.episode_id`) e dizer qual arquivo de `bruto/` faltou.
- **Teste** `test_transcribe_audio.py` (runner falso, sem ffmpeg): WAV ausente + vídeo presente -> runner chamado 1x com `-ar 16000 -ac 1` e o destino final é `transcricao/audio/<ep>.wav`; falha do runner -> nenhum `<ep>.wav` e nenhum `.tmp` sobra; WAV presente -> runner 0x; mensagem de erro sem vídeo cita o episódio efetivo, não `episodio`.
- **Aceite:** G1.1. **Rollback:** reverter `transcribe/cli.py`; arquivos novos ficam (não apagar sem OK).

### F1.2 Download automático a partir de `fontes.yaml` (WV-02) — **Q9 DECIDIDA = opção A (rev. 6): `url:` em `fontes.yaml`, sem flag `--url` no `workflow run`**
- **Por quê:** a fase `download` é manual e o comando sugerido tem `<URL>` literal (`fases.json:5`); `fontes.yaml` não tem campo de URL (`core/sources.py:39-59`); `download-episode` termina pedindo ao usuário que cole o trecho do `fontes.yaml` à mão (`download/cli.py:11`).
- **Arquivos:** `app/core/sources.py`, `app/factories/download/cli.py`, `app/factories/download/episode.py`, novo `app/tests/test_sources_url.py`.
- **Mudança (opção A da Q9 — DECIDIDA na rev. 6; opção B descartada):**
  1. `Fonte` ganha `url: str = ""` (lido de `fontes.<id>.url`, opcional; sem validação de rede).
  2. `download-episode`: `--url` deixa de ser obrigatório; novo `--episode` (padrão `DEFAULT_EPISODE`). Sem `--url`, usa `sources.escolher(c, episode).url`; sem URL em lugar nenhum -> `SystemExit("download-episode: declare url: em documentos/fontes.yaml (fonte <id>) ou passe --url")`. O nome do arquivo vem da fonte (`fonte.arquivo.name`), nunca de pasta. Arquivo já existe -> `print("já baixado: ...")` e sai 0 (idempotente).
  3. Nada escreve em `documentos/` (o usuário declara a URL uma vez).
- **Teste:** `fontes.yaml` com `url` -> `download_episode` recebe a URL e o nome da fonte (Downloader falso); sem `url` e sem `--url` -> SystemExit com a mensagem; arquivo existente -> Downloader 0x.
- **Aceite:** G1.2 (núcleo: sem `<URL>`, erro acionável, no-op) + G1.2-A (Q9=A decidida, rev. 6). **Rollback:** reverter os três arquivos.
- **Opção B da Q9 — descartada na rev. 6:** sem flag `--url` no `workflow run`.

### F1.3 Fases do workflow por episódio e sem fase fantasma (WV-03, WV-04, WV-05)
- **Arquivos:** `app/factories/workflow/fases.json`, `app/factories/workflow/fases.py` (da F1.0), `app/factories/workflow/cli.py`, `app/tests/test_workflow.py`.
- **Mudança:**
  1. **Remover a fase `units`** (`fases.json:7`): o swarm já calcula as unidades sozinho (`swarm/runner.py:268-269` e `:290-295` chamam `units_for`), e a fase com `gera: []` faz o `status` apontar `units` para sempre (medido em `sean-omalley`, 2026-12-13). O comando `clippia units` continua existindo.
  2. **Placeholder `{fonte}`** em `precisa`/`gera`: caminho relativo à campanha do arquivo da fonte do episódio (`core.sources.caminho(c, ep)`, relativo a `c.root`). `download`: `gera: ["{fonte}"]`; `transcribe`: `precisa: ["{fonte}"]`. Hoje `precisa: ["bruto/*"]` (`fases.json:6`) faz qualquer arquivo novo em `bruto/` (2ª live, `.llc`) marcar a transcrição de **todos** os episódios como desatualizada (`_pronta`, `cli.py:36-38`).
  3. Fase `download` (com F1.2; Q9 = opção A decidida, rev. 6): `"comando": ["download-episode", "--campaign", "{campaign}", "--episode", "{episode}"]`, `"manual": false`, e sem URL declarada o próprio comando falha com a mensagem acionável e o `run` para ali.
  4. **Swarm numa invocação só:** `fases.json` ganha `"grupo": "swarm"` em `episode_map`, `pool`, `medidas`, `nota`, `moments`. Em `cmd_run`, fases consecutivas não prontas do mesmo grupo viram **uma** execução: a do último membro do grupo (`swarm run --campaign ... --episode ...`, sem `--until`). Hoje são até 5 subprocessos (`fases.json:8-12`), cada um com validação e cliente LLM próprios. `--until <fase do grupo>` continua respeitado (executa só até ela).
  5. Atualizar o campo `"nota"` do `fases.json` (`{fonte}`, `grupo`).
- **Teste** (`EXEC` falso, fixture de campanha): campanha só com transcrição + run do swarm completo do episódio -> `cmd_status` não sugere `units` e `proximo` é a escolha de ids; campanha com transcrição de ep1 e arquivo novo da ep2 em `bruto/` -> `transcribe` de ep1 continua `pronta`; campanha com transcrição e sem run do swarm -> `cmd_run` chama `EXEC` **1** vez para o grupo swarm; `--until pool` -> argv com `--until pool`.
- **Aceite:** G1.3. **Rollback:** reverter os quatro arquivos.

### F1.4 Progresso visível e cronômetro de máquina por fase (WV-06, WV-07)
- **Por quê:** `_exec` (`workflow/cli.py:54-59`) lê o stdout do filho por pipe sem `PYTHONUNBUFFERED`: a saída de uma transcrição de 30-70 min pode chegar em blocos [H]. Em `--compact`, `executar` captura todo o stdout até o fim (`cli/output.py:115-117`). O `workflow-*.jsonl` só tem o `FIM` (`"eventos": 0`): não dá para saber quanto cada fase levou.
- **Arquivos:** `app/factories/workflow/cli.py`, `app/tests/test_workflow.py`.
- **Mudança:**
  1. `_exec`: `env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}` no `Popen`.
  2. `_roda`: medir `time.monotonic()` e gravar `clog.step("workflow-fase", fase=<nome>, argv=" ".join(argv), rc=rc, wall_s=round(dt, 1))` (`from core import log as clog`; core é permitido pelo `test_g94`). `_roda` recebe o nome da fase.
  3. Docstring de `cmd_run` e help de `run`: "processo longo: rode em background e acompanhe por `clippia workflow status`".
- **Teste:** `EXEC` falso -> 1 evento `STEP` `workflow-fase` por execução, com `wall_s` e `rc`; o `env` do `Popen` real não é testado (sem subprocesso), só a montagem (extrair `_env()` puro e testar).
- **Aceite:** G1.4. **Rollback:** reverter os dois arquivos.

### F1.5 `--campaign` obrigatório no workflow (WV-09)
- **Arquivo:** `workflow/cli.py`, `register` (l.141).
- **Mudança:** `sp.add_argument("--campaign", required=True, help="apelido de settings/campaigns.yaml")`. Hoje o padrão é `""`: `Campaign.find("")` cai na busca por sufixo vazio em todas as raízes [H: verificar se vira "N resultados" ou varredura lenta] e o `_argv` remove `--campaign` do comando sugerido (`cli.py:48-49`).
- **Teste:** parser sem `--campaign` -> SystemExit (argparse).
- **Aceite:** G1.5.

### F1.6 Prova de ponta a ponta "campanha do zero" (fecha a F1)
- **Arquivo:** `app/tests/test_workflow.py`, classe nova `TestCaminhoAteMoments`.
- **Mudança:** `EXEC` falso que, para cada argv, **materializa** o artefato que o comando real geraria (`download-episode` -> arquivo da fonte em `bruto/`; `transcribe` -> `transcricao/<ep>.json`; `swarm run` -> `runs/<id>_swarm/{episode_map,pool,medidas,nota}.phase.json` + `run.json` com o episódio + `documentos/moments.md`).
- **Fixture conforme a Q9 decidida (A, rev. 6):** campanha com `fontes.yaml` (com `url`) e mais nada. **Asserts:** **1** chamada de `cmd_run` termina com `documentos/moments.md` existindo, `parou_em` = escolha de ids, execuções na ordem `download-episode`, `transcribe`, `swarm run` (3 subprocessos); segunda chamada -> 0 execuções. `gatilhos-draft` não é fase do run (F3.2 rev. 5), então o "0" vale também depois da F3 — não há subprocesso de checagem de gatilhos escondido.
- **Aceite:** G1.6. **Fechar F1:** `clippia test`, `graphify update .`, `progresso.md`, e **teste real** numa campanha escolhida pelo usuário (protocolo em `workflow-vivo.md`). **Gate:** G1.

---

## F2 — `workflow make <ids>` + `status` com comando pronto (PRIORIDADE 2)

### F2.1 `swarm make --contact-sheet` (faixa S)
- **Arquivo:** `app/factories/agents/swarm/cli.py`, bloco `sp_make` (l.759-766).
- **Mudança:** `sp_make.add_argument("--contact-sheet", action="store_true", help="prova visual 540 px (contact.jpg) depois do pré-voo sem ERRO; não renderiza MP4")`.
- Confirme por `graphify query "make_ids chamado em swarm cli"` que o `Namespace` chega inteiro a `make_ids`/`make_one`.

### F2.2 Prova em `make_ids` (faixa S)
- **Arquivo:** `app/factories/agents/swarm/make.py`, `make_ids` (l.426-501).
- **Mudança:**
  1. Assinatura: `proof_fn=None`; l.433: `proof_fn = proof_fn or visual_proof`.
  2. No ramo `aprovado_no_preflight` (l.482), antes do `if getattr(a, "render", False)`:
     ```python
     if getattr(a, "contact_sheet", False) and not getattr(a, "render", False):
         pv = proof_fn(c, spec_p, recipe_nome, versao, cid)
         res["passos"]["prova_visual"] = pv
         if pv.get("ok"):
             res["status"], res["contact_sheet"] = "aguardando_prova_visual", pv["contact_sheet"]
         else:
             res["status"], res["motivos"] = "falhou_na_prova_visual", res["motivos"] + [pv.get("falha", "")[-300:]]
     ```
  3. Confirme que `visual_proof` (l.146-155) lê `spec.parent / "contact.jpg"` e que é onde `edit/cli.py:121-128` grava para `spec_p` em `_fontes/<v>/`. Se divergir, ajuste só o caminho em `visual_proof`.
- **Teste** `app/tests/test_swarm_make_simple_plus.py` (já injeta `preflight_fn`, `render_fn`, `score_fn`, `spec_fn`): prova sem render -> `proof_fn` 1x, `render_fn` 0x, status `aguardando_prova_visual`; pré-voo com ERRO -> `proof_fn` 0x; prova + render -> `proof_fn` 0x, `render_fn` 1x.
- **Aceite:** G2.1-G2.3. **Rollback:** reverter `make.py` e `swarm/cli.py`.

### F2.3 `workflow make <ids>` posicional, sempre com prova (faixa W)
- **Arquivos:** `app/factories/workflow/cli.py` (`register` l.133-147, `cmd_make` l.129-131, `_unica` l.115-120), `app/tests/test_workflow.py`.
- **Mudança:**
  1. `sps["make"].add_argument("ids", nargs="*", help="ids de documentos/moments.md: m101 m203 ou m101,m203")`; `--ids` continua como apelido (não obrigatório). Junta os dois, separa por vírgula/espaço, remove duplicados mantendo a ordem; vazio -> `SystemExit("workflow make: diga os ids (ex.: clippia workflow make --campaign <c> m101 m203)")`.
  2. **Sem flag `--prova`:** sem `--render`, `cmd_make` sempre acrescenta `--contact-sheet` ao argv (`_unica(..., extra=["--contact-sheet"])`). Com `--render`, não acrescenta.
  3. No fim, imprimir o caminho do pacote de revisão (`RESULTADO.md` do run do `swarm make`, F4) e o próximo comando (F2.4).
- **Teste:** `make m1 m3` e `make --ids m1,m3` -> mesmo argv, terminando em `--contact-sheet`, sem `--render`; `make m1 --render` -> argv com `--render`, sem `--contact-sheet`; sem ids -> SystemExit.
- **Aceite:** G2.4. Atualizar a linha de `workflow make` em `app/ARCHITECTURE.md` (seção "Orquestrador `clippia workflow`"; localizar via `docs/planejamento/00_contexto/architecture.indice.md`).

### F2.4 `workflow status` imprime o próximo comando já preenchido (faixa W)
- **Arquivos:** `app/factories/workflow/cli.py` (`cmd_status` l.81-88, `_mostra` l.68-69), `fases.py`, `fases.json`, `test_workflow.py`.
- **Mudança:**
  1. Comandos mostrados usam o **nome resolvido** da campanha (`c.name`), não o apelido digitado, e o episódio efetivo. Nada de `<URL>`: conforme a Q9=A decidida (rev. 6) — a fase `download` some do `próximo` quando a URL está declarada (F1.2); sem URL, o `próximo` é a frase "declare `url:` em documentos/fontes.yaml (fonte <id>)".
  2. Depois de `moments` pronta, `próximo` = `clippia workflow make --campaign <c> --episode <ep> <ids>` e uma linha `ids (ordem de documentos/moments.md): m101 m203 m117 ...` com os 8 primeiros, lidos do `moments.json` do último run do episódio (`core.moments_doc.ultimo_run_por_episodio`). O `<ids>` fica literal: quem escolhe é o usuário.
  3. Fase `gatilhos` (`fases.json:13`): comando com `--run {gatilhos_run}` = run mais recente com `runs/*_gatilhos-draft/gatilhos.rascunho.yaml` (função `ultimo_rascunho_gatilhos(c)` em `core/`, não em `factories`, porque o `make.py` da F4 também usa) — este núcleo vale já, qualquer que seja a Q4. **[DECIDIDA — Q4 = sim, rev. 6]** `"bloqueia": false` e "não entra como `próximo`". Aparece numa linha `pendente (não bloqueia; só você roda): clippia gatilhos-approve --campaign <c> --run <id>`. Sem rascunho: `pendente: rascunho de gatilhos ainda não gerado — rode 1x por campanha: clippia gatilhos-draft --campaign <c> --if-needed`. 
  4. Fases por clipe (`broll`, `preflight`, `render`, `review`, `post`, `post_send`; `fases.json:15-20`) deixam de ser avaliadas por glob da campanha inteira (hoje `sean-omalley` mostra `clip_json` pronta e `broll` manual ao mesmo tempo). `status` as resume numa linha: `clipes: N com clip.json, M com prova, K com MP4; pacote: <RESULTADO.md>` (F4.2). `cmd_run` não muda para elas (continua parando na escolha de ids).
  5. Retorno de `cmd_status` ganha `"comando"` (string pronta) além de `"proximo"`.
- **Teste:** fixture com `moments.md` + `moments.json` de 10 momentos -> `comando` começa com `clippia workflow make --campaign <nome> --episode <ep>` e a linha de ids tem os 8 primeiros na ordem; com `runs/20261211-010943_gatilhos-draft/gatilhos.rascunho.yaml` -> linha pendente com `--run 20261211-010943_gatilhos-draft`; `_seguro(["gatilhos-approve", ...], False)` continua levantando SystemExit; apelido `som` resolvido para `sean-omalley` -> o comando mostra o nome resolvido.
- **Aceite:** G2.5-G2.7. **Fechar F2:** `clippia test`, `graphify update .`, `progresso.md`. **Gate:** G2.

---

## F3 — Gatilhos dentro das fases, aprovação fora do caminho

### F3.1 `gatilhos-draft` robusto (faixa G)
- **Arquivo:** `app/factories/effects/cli.py`: parser (l.532-537), `cmd_gatilhos_draft` (l.626-664), `_rascunho_ia` (~l.666-698).
- **Mudança:**
  1. Parser: `--if-needed` (`store_true`, help "não faz nada se gatilhos.yaml já aprovado ou se há rascunho esperando aprovação").
  2. Início de `cmd_gatilhos_draft` (depois de `episode = ...`), se `a.if_needed`:
     - `documentos/gatilhos.yaml` existe e `validar_gatilhos(yaml.safe_load(...) or {}, campanha_esperada=c.name) == []` -> `print("gatilhos já aprovados: nada a fazer")`; `return {"run": "", "modo": "pulado"}`.
     - Existe `c.runs/*_gatilhos-draft/gatilhos.rascunho.yaml` -> `print(f"rascunho esperando sua aprovação: clippia gatilhos-approve --campaign {c.name} --run {<mais recente>}")`; `return {"run": <id>, "modo": "pendente"}`.
  3. Mover `run_dir = c.new_run_dir("gatilhos-draft")` (l.634) para logo antes de `caminho = run_dir / "gatilhos.rascunho.yaml"` (l.657).
  4. `_rascunho_ia`: constante `MODELO_GATILHOS = "nvidia/nemotron-3.5-lightning-30b-a3b"`; depois de `make_client(...)`, se o modelo não está no catálogo (`_catalog`; leia `core/llm_setup.py:make_client` para saber o tipo) -> `SystemExit("gatilhos-draft: modelo ... fora do catálogo NVIDIA; rode clippia llm-models-refresh")`.
  5. `params={"temperature": 0.2, "max_tokens": 1500, "reasoning": "off"}`.
  6. Docstring: "Exige OPENROUTER_API_KEY" -> "Provedor NVIDIA (chave no .env; nunca imprimir)".
- **Teste** `app/tests/test_effects_gatilhos.py` (fakes de cliente existentes): aprovado + `--if-needed` -> 0 chamada LLM, 0 run novo; rascunho pendente + `--if-needed` -> 0 chamada, mensagem com `--run`; YAML inválido -> SystemExit e 0 pasta `*_gatilhos-draft` nova; modelo fora do catálogo -> SystemExit antes de `complete`.
- **Aceite:** G3.1. **Rollback:** reverter o arquivo. **Atenção:** o PR #4 mexe em `effects/cli.py`.

### F3.2 `gatilhos-draft` FORA do `workflow run` padrão (faixa W, depois da F3.1 e da F2.4) — rev. 5
- **Por quê (corrige a rev. 4):** a fase automática `gatilhos_draft` com `gera: []` nunca ficava "pronta" (`_pronta`: `gera` vazio = não detectável = não pronta), rodava em **toda** reexecução e quebrava O3/G1.6 ("2ª execução = 0 subprocesso"). Draft é configuração de campanha 1×, não artefato de episódio: não pertence ao caminho download→moments.
- **Arquivos:** `app/factories/workflow/fases.json`, `app/tests/test_workflow.py` (só o teste; `cmd_run` não muda para isto).
- **Mudança:**
  1. **Nenhuma** fase `gatilhos_draft` no `fases.json`. O `workflow run` segue download→WAV→transcribe→swarm→`moments.md` e para na escolha de ids, como na F1.
  2. O draft continua comando avulso robusto da F3.1 (`gatilhos-draft --if-needed`, 1×/campanha). Quem o sugere pronto é o `status` (F2.4, item 3) e o pacote (F4.1) — texto impresso, nunca fase executada pelo `run`.
  3. A fase manual `gatilhos` (aprovação) permanece como está na F2.4 conforme a Q4 decidida (rev. 6): `--run` preenchido sempre; **não bloqueante** (o workflow segue sem `documentos/gatilhos.yaml` aprovado).
- **Teste** (`EXEC` falso): campanha com `moments.md` e sem `gatilhos.yaml` -> `cmd_run` **não** executa `gatilhos-draft` nem `gatilhos-approve` e para na escolha de ids; segunda chamada -> 0 execuções (inclusive sem qualquer subprocesso de checagem de gatilhos).
- **Aceite:** G3.2. **Rollback:** reverter `fases.json`/teste. **Armadilha:** `BLOQUEADOS` não muda; `gatilhos-approve` continua só impresso.

---

## F4 — Pacote de revisão (coração do PRD)

### F4.1 `write_result` em ordem de risco, com comandos para o usuário (faixa S)
- **Arquivo:** `app/factories/agents/swarm/make.py`, `write_result` (l.288-325) + o chamador em `swarm/cli.py` (ache com `graphify query "write_result caller"`).
- **Mudança:**
  1. Assinatura: `write_result(run, new, campanha: str = "", episodio: str = "")`; o chamador passa `c.name` e o episódio.
  2. Ordem dos clipes: chave `(0 se ERRO de pré-voo, 1 se falhou, 2 se AVISO>0 ou score fora da meta, 3 ok)`, depois `cid`.
  3. Topo do arquivo: `# PACOTE DE REVISÃO — <campanha> (<run>)` e "Nada aqui foi assistido por humano. A IA prepara; você decide." Se `documentos/gatilhos.yaml` não existe: "Gatilhos pendentes: clipes saem sem foto de pessoa/B-roll de evento. Para aprovar: `clippia gatilhos-approve --campaign <c> --run <id>`" (id via `core.ultimo_rascunho_gatilhos`, F2.4).
  4. Por clipe: título; status; duração/wpm do score se houver; 3 primeiras linhas de `falas.txt` se existir; ERROs (até 6) e nº de AVISOs; prova (`contact.jpg`); MP4; `B-roll pendente: N`; se `music` mudou desde a prova anterior -> "música mudou: confira o áudio no MP4".
  5. Bloco final **"Comandos para você (a IA não executa)"**:
     - Render do lote sem ERRO: `clippia workflow make --campaign <c> --episode <ep> <ids sem ERRO> --render` ("rode só depois de olhar as provas").
     - Para cada clipe renderizado **ainda não revisado**: `clippia clip-review --campaign <c> --clip <NNN> --saida <rn> --estado <aprovado|rejeitado>` — o texto literal `<aprovado|rejeitado>` **fica** (em PowerShell `<` é erro de sintaxe: impossível colar sem decidir).
     - Postagem dos já aprovados: `clippia swarm post --campaign <c> --clip <NNN>` e, separado, `clippia post-send --campaign <c> --clip <NNN>` (sem `--confirm`).
  6. "Já revisado": ler `<clip_dir>/_fontes/<v>/review.json`; se `mp4_sha1` == sha1 do MP4 atual e `atual.estado` existe, mover para "Já revisados (não revisar de novo)" sem comando de `clip-review`. sha1: helper `sha1_file` (`core.hashing`).
- **Teste** (`test_swarm_resultado.py` novo): 3 clipes falsos (ERRO, AVISO, ok) -> ordem ERRO, AVISO, ok; `--render` só com ids sem ERRO; `--estado <aprovado|rejeitado>` literal; nenhum `--estado aprovado ` sem `<`; `review.json` de mesmo sha1 -> "Já revisados" e sem comando.
- **Aceite:** G4.1-G4.4. **Rollback:** reverter `make.py` e o chamador.

### F4.2 `workflow status` e `workflow make` mostram o pacote (faixa W)
- **Arquivo:** `workflow/cli.py`, `cmd_status`, `cmd_make`.
- **Mudança:** se existir `RESULTADO.md` em algum run do episódio (`c.runs.glob("*/RESULTADO.md")`, filtrar por `_ep_do_run`, mais recente por mtime) -> `print(f"pacote de revisão: {caminho}")`; incluir no retorno (`"pacote"`).
- **Teste:** fixture com `runs/x_swarm/RESULTADO.md` e `run.json` do episódio -> `cmd_status(...)["pacote"]` aponta para ele.
- **Aceite:** G4.5.

### F4.3 `clip-audit` dentro do `make` depois do render (faixa S) (WV-14)
- **Por quê:** `make_ids` roda `clip-score` depois do render (`make.py:490`), mas `clip-audit` (que agrega pré-voo + score + spec em `errors/1` e alimenta o `find`; `audit/cli.py:1`) nunca roda dentro de fase.
- **Arquivo:** `make.py`, `make_ids`; injetável `audit_fn=None` (padrão: subprocesso `clippia clip-audit --campaign <c> --clip <cid>`, como `score`).
- **Mudança:** depois do `score_fn` com render ok -> `res["passos"]["audit"] = audit_fn(c, cid, rn)`; falha do audit vira aviso no pacote, não muda o status do clipe.
- **Teste:** render ok -> `audit_fn` 1x; sem render -> 0x; `audit_fn` falhando -> status do clipe inalterado e aviso em `res`.
- **Aceite:** G4.6. **Fechar F4:** `clippia test`, `graphify update .`, `progresso.md`.

---

## F5 — Reexecução sem custo (`make_ids`) (faixa S)

- **Arquivo:** `make.py`, `make_ids` (l.437-501), `_estado_ids` (l.400-403).
- **Mudança:**
  1. Depois de garantir `spec_p` (l.456-468): `key = sha1_json({"spec": read_json(spec_p), "recipe": recipe_nome, "versao": versao, "render": bool(getattr(a, "render", False)), "prova": bool(getattr(a, "contact_sheet", False))})` (`sha1_json` já usado em `make_one`, l.183).
  2. `passos_ok = st.get("passos", {}) if st.get("key") == key else {}`.
  3. Pular com `{"...": ..., "cache": True}`: `broll_plan` se `md.is_file()`; `preflight` se `preflight.md` existe e `mtime >= mtime(spec_p)`; `prova_visual` se `contact.jpg` existe; `render` se o MP4 existe; `score`/`audit` se os arquivos de saída existem.
  4. O `write_json(stf, ...)` da l.469 passa a gravar `{"cid", "folder", "version", "episode", "key", "passos"}`, atualizado após cada passo `ok`. Passo com falha não entra.
- **Armadilhas:** chave pelo **conteúdo** do `clip.json`; sem caminhos absolutos na chave; quando a chave muda, o comportamento atual (regerar `broll.md`) continua — mudar isso é decisão do usuário (anote em `progresso.md`).
- **Teste** `test_swarm_make_simple_plus.py`: 2 execuções iguais -> 2ª com 0 chamadas a `spec_fn`/plano de B-roll/`preflight_fn`/`proof_fn`/`render_fn`/`score_fn`; `clip.json` editado entre elas -> `preflight_fn` chamado; render falhou na 1ª -> chamado na 2ª.
- **Aceite:** G5. **Rollback:** reverter `make.py` (estado antigo sem `key` = sem cache: compatível).

---

## F6 — Assets: não baixar de novo, reusar o que já foi descrito

### F6.1 `build_index` lê `item.visual` (faixa A1)
- **Arquivo:** `app/factories/edit/broll_reuse.py`, l.89-99.
- **Mudança:** depois de `meta = _jl(mdir / f"{arq}.meta.json")`:
  ```python
  if (it or {}).get("visual"):
      meta = {**(meta or {}), "visual": it["visual"]}
  ```
  e usar esse `meta` em `domain_ok` e `_item`. Não mexer nas l.100-116.
- **Teste** `app/tests/test_broll_reuse.py`: item com `visual` e sem sidecar -> termos das tags entram; item com sidecar e sem `visual` -> igual ao antes.
- **Armadilha:** a normalização (`AS.normalize_visual`) já acontece em `_item` (l.40); não duplique. O PR #4 mexe em `broll_reuse.py`.

### F6.2 `download-asset` consulta o manifesto antes do `yt-dlp` (faixa A2)
- **Arquivo:** `app/factories/download/asset.py`, antes da l.153. Teste em arquivo **novo** `app/tests/test_download_reuso.py` (o `test_download.py` é tocado pela faixa D e pelos PRs #2/#4).
- **Mudança:**
  ```python
  _YT = re.compile(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})")
  def _chave_url(url: str) -> str:
      m = _YT.search(url or "")
      return f"yt:{m.group(1)}" if m else (url or "").split("#")[0].rstrip("/")
  def _ja_baixado(manifest: dict, url: str, start: float, dur: float):
      k = _chave_url(url)
      for sha, it in (manifest.get("items") or {}).items():
          req = ((it or {}).get("clip") or {}).get("requested") or {}
          vis = (it or {}).get("visual") or {}
          if _chave_url(it.get("url", "")) == k and abs(float(req.get("start_s", -99)) - start) <= 0.05 \
             and abs(float(req.get("dur_s", -99)) - dur) <= 0.2 and (vis.get("read_by") or vis.get("lido_por")):
              return sha, it
      return None
  ```
  (confira em `build_meta`, `asset.py:65-80`, e em `normalize_visual` o nome real do campo de quem leu.) Se achar: `register_asset_use(...)`, `print("reutilizado: asset:<sha12> ... nada baixado")` e retornar as **mesmas chaves** do retorno normal + `"reutilizado": True`. Caminho normal ganha `"reutilizado": False`.
- **Teste:** `watch?v=abcdefghijk` vs `youtu.be/abcdefghijk`, dur 1,8 vs 2,0, visual lido -> `fetch` 0x, `reutilizado: True`; visual vazio -> baixa; start diferente em 1 s -> baixa.
- **Aceite:** G6. **Rollback:** reverter `asset.py`/`broll_reuse.py`.

---

## F7 — Transcrição (máquina; bloqueada pela Q6)

> Só com OK do usuário (Q6). Em background, um por vez, nunca junto de render.

1. **Script** `docs/planejamento/_tools/bench_transcricao.py`: antes, abra 1 bloco em `transcricao/blocks_*/` para ver o formato. Recebe `--base`, `--cand` (repetível), `--nomes`; junta palavras, normaliza, `difflib.SequenceMatcher(...).ratio()`, conta nomes, lê `progress.json` quando houver. Só leitura. Aceite: base vs base = 1,0.
2. **Grade** (300 s, mesmas `--hotwords`; confirme com `clippia transcribe --help` e no `.log` que `--limit` + `--tag` só escrevem `transcricao/blocks_<tag>/`):
   ```
   clippia --compact transcribe --campaign <c> --episode <e> --limit 300 --tag bench_m4  --model medium.en --threads 4 --hotwords "<nomes>"
   clippia --compact transcribe --campaign <c> --episode <e> --limit 300 --tag bench_m8  --model medium.en --threads 8 --hotwords "<nomes>"
   clippia --compact transcribe --campaign <c> --episode <e> --limit 300 --tag bench_m8b --model medium.en --threads 8 --batched --hotwords "<nomes>"
   clippia --compact transcribe --campaign <c> --episode <e> --limit 300 --tag bench_s8b --model small.en  --threads 8 --batched --hotwords "<nomes>"
   clippia --compact transcribe --campaign <c> --episode <e> --limit 300 --tag bench_d8b --model distil-large-v3 --threads 8 --batched --hotwords "<nomes>"
   ```
   Modelo indisponível -> anotar e seguir (não instalar sem OK).
3. **Troca de padrão** (só com OK): `app/factories/transcribe/cli.py` l.93-94; se batched vencer, `default=True` + `--no-batched` (`store_false`, `dest="batched"`). Verifique se o fingerprint dos blocos (`fp`) inclui modelo/threads/batched; se não, inclua. Teste do parser e do `fp`.
- **Armadilha:** `--batched` descarta `hotwords` (`transcribe.py:137-138`). O critério de nomes existe por isso. Passar hotwords pelo `workflow` (WV-13) está **fora de escopo** na rev. 5 (PRD §3/D12): o bench usa `--hotwords` manual via CLI, sem gate de workflow.
- **Aceite:** G7.

---

## F8 — Medir de novo e fechar

1. `lead_time.py --sessoes --fases --desde <data da F0>` em `progresso.md`, ao lado do baseline.
2. Cronômetro do usuário em `workflow-vivo.md` (§ Cronômetro) para 1 episódio real: presença por fase. É proxy **[E]** informativo (auto-reportado; baseline ~109 min é soma [E] de janelas) — **não reprova a F8** (G8.3). A IA não roda `clip-review`, `gatilhos-approve`, `post-send --confirm` nem render sem OK.
3. Com OK do usuário: status do PRD, `docs/prds/prds.resumo.md`, roteador `docs/planejamento/AGENTS.md`.
- **Gate:** G8.

---

## Armadilhas para o implementador

1. **Exit code do pré-voo mente**: `--preflight-only` sai 0 com ERRO. Use `pf["erros"]`.
2. **`BLOQUEADOS`** (`workflow/cli.py:7`) nunca perde item. O pacote e o `status` **escrevem** comandos de `clip-review`/`gatilhos-approve`/`post-send`; nenhum código os executa (gate GG5 faz grep).
3. **`<aprovado|rejeitado>` e `<ids>` ficam literais.** Não "facilite" preenchendo a decisão do usuário.
4. **Nada de flag de diretório.** WAV, prova, blocos, pacote e estado ficam onde já ficam.
5. **`documentos/` não é escrito** por nenhuma fase deste plano (o `moments.md` é do swarm, como já é hoje). A URL em `fontes.yaml` é o usuário quem escreve.
6. **`bruto/` só é lido**, exceto pelo `download-episode` que o usuário pediu (URL conforme a Q9 decidida: declarada via `url:` em `fontes.yaml`).
7. **Logger só redige strings**: `argv` como string + `mask()`.
8. **`--batched` perde `hotwords`.**
9. **Duas lives = `--episode` obrigatório**, inclusive em `workflow run` e `workflow make`; não escolha episódio pelo usuário.
10. **Testes sem rede/ffmpeg/LLM**: injetáveis (`preflight_fn`, `render_fn`, `score_fn`, `spec_fn`, `proof_fn`, `audit_fn`, `dl`, `runner`, `describer`, `EXEC`).
11. **Swarm importa de edit só por `factories/edit/api.py`**; a prova vai por subprocesso (`visual_proof`). `make.py` não importa `factories.workflow`; `workflow/` não importa `factories`/`cli` (`test_g94`): função compartilhada vai para `core/`.
12. **`workflow/*.py` ≤ 150 linhas cada** (`test_g97`, ampliado na F1.0). Se estourar, divida por responsabilidade; não aumente o limite sem OK.
13. **Heredoc**: `cat > arquivo` sem heredoc trava; use a ferramenta Write.
14. **Arquivo > 40 KB**: índice antes (`app/ARCHITECTURE.md` -> `docs/planejamento/00_contexto/architecture.indice.md`).
15. **Linhas citadas são de 2026-12-13 (topo da pilha `feat/edit-recipes-effects`).** Se não baterem, ache pelo texto (Grep/graphify); não edite "pela linha".
16. **Faixas de arquivo** (`workflow-vivo.md`): um subagente por faixa por vez; F2.1/F2.2/F4/F5 no mesmo `make.py` em sequência, suíte verde entre elas.
17. **`workflow run` é processo longo** (transcrição 25-76 min): rode em background, nunca em primeiro plano numa ferramenta com timeout de 10 min.
18. Ao terminar: reportar feito / falhou / pulado / risco pendente (AGENTS.md §2). Sem commit.
