# Gates — Studio Frontend

**PRD:** `docs/prds/studio-frontend/prd.md` · **Plano:** `docs/prds/studio-frontend/plano-implementacao.md`
Cada gate é objetivo: comando ou contagem, com critério de passa/falha. Uma fase só fecha com todos os itens em PASSA. Comandos: `clippia <comando>`.
<!-- Evite "funciona bem", "está limpo". Escreva o comando e o número. Hipótese de medição ([H]) diz como medir se a ferramenta não existir. -->

## GG — globais (todas as fases)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` | 0 falhas e 0 erros |
| GG2 | Nada escrito fora do lugar | listagem/hash de `bruto/` e `content/` antes/depois da fase | 0 alteração |
| GG3 | Grafo atualizado | `graphify update .` | exit 0 |
| GG4 | Nenhuma flag muda diretório | revisão dos comandos novos (UI só spawna `scraper tick/decide`; caminhos de `settings/*.yaml`) | 0 flag de diretório |
| GG5 | Nenhum segredo na UI/logs | grep por senha/cookie/TOTP nos logs e arquivos gerados na sessão de teste + grep `type="password"` no fonte da UI | 0 ocorrências |
| GG6 | IA nunca roda review | auditoria dos comandos spawnados pela UI na sessão de teste | 0 chamadas a `clip-review`/`gatilhos-approve` |

## G0 — F0 spike casca + ponte

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G0.1 | Protótipo spawna o CLI de verdade | botão no protótipo → `clippia scraper tick --dry-run` executado | saída com contadores visível; tempo de spawn registrado |
| G0.2 | Leitura de arquivos da prateleira | fixture `index.yaml` + `runs/*.json` abertos pelo protótipo | nomes/contadores renderizam sem spawn |
| G0.3 | Registro do spike da ponte Rust escrito | parágrafo no PRD §6.1 ou nota da fase citando tempo gasto | spawn+leitura provados em ≤2 sessões; dificuldades registradas como redução de escopo da ponte (casca Tauri 2/Rust fixada, sem troca) |
| G0.4 | Layout no repo decidido (Q1) | pasta do app criada; nenhum arquivo existente modificado (git status) | só arquivos novos |

## G1 — F1 adaptador live (Edge pareado) · [muda comportamento]

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G1.0 | **Gate humano: sessão Edge pareada pronta antes do live** | usuário confirma Edge pareado aberto e logado no Content Rewards | confirmação registrada antes de qualquer tick real |
| G1.1 | Sem sessão = degradação honesta | `clippia scraper tick` sem Edge pareado | sai `skipped_browser_unavailable`, manutenção local aplicada, exit 0 |
| G1.2 | Com sessão = coleta real | `clippia scraper tick` com Edge pareado (busca default `podcast`) | ≥1 pasta criada/atualizada sob `data/campaigns/` **ou** contadores de motivo nomeados por card; `index.yaml` regenerado |
| G1.3 | Dry-run zero escrita | hash da árvore da prateleira antes/depois de `clippia scraper tick --dry-run` | hashes idênticos |
| G1.4 | Sem credencial no adaptador | revisão do adaptador + grep de senha/cookie-import nos logs do smoke | 0; sessão reusada é só a do Edge do usuário |
| G1.5 | Suíte scraper verde com provider falso | `clippia test` (testes `test_scraper_*`) | 0 falhas; nenhum teste bate na rede |

## G2 — F2 `decide` mínimo · [muda comportamento] · [dados da prateleira]

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G2.1 | Idempotência | `decide <id> aprovar` 2× seguidas; sha1 de `decisao.yaml` | sha1 idêntico e `decided_at` inalterado |
| G2.2 | Troca de decisão preserva campos manuais | aprovar com `--destino` → rejeitar; reler arquivo | `status`/`decided_at` mudam; `destino` intacto |
| G2.3 | Dry-run não escreve | hash antes/depois de `decide --dry-run` | idênticos |
| G2.4 | Erro nomeado sem escrita | id inexistente; destino com `/` ou `..` | erro nomeado, 0 arquivos novos/alterados |
| G2.5 | Suíte verde | `clippia test` | 0 falhas |

## G3 — F3 primeira tela read-only + Refresh · [gate humano: visual]

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G3.0 | **Gate humano: usuário aprova o visual da 1ª tela** | revisão do usuário sobre a tela rodando (sidebar, lista, empty state) | OK explícito registrado antes de F4 |
| G3.1 | Estreia vazia honesta | abrir com `data/campaigns/` ausente/vazia | "Nenhuma campanha na prateleira ainda" (+ botão dry-run) visível; nenhum erro cru |
| G3.2 | Lista fiel ao `index.yaml` | fixture com card agrupado e stale | selo "números do grupo — ver detalhe"; stale conforme `settings/scraper.yaml` |
| G3.3 | Chips RF20 são do YAML | mudar piso em `settings/scraper.yaml` e reabrir | chip muda junto (nada hardcoded) |
| G3.4 | Refresh dry-run zero escrita | hash da prateleira antes/depois do dry-run pela UI | idênticos; resumo exige confirmação antes do tick real |
| G3.5 | Shell confere com o PRD | checklist: sidebar 264px recolhível, tokens, Inter Tight/Inter, toggle de tema persiste, H1 por horário | todos marcados |
| G3.6 | Nenhuma senha pedida | grep `password` no fonte da UI | 0 campos de senha |
| G3.7 | Sem spawn na abertura | log de comandos do app ao abrir | 0 spawns (leitura local apenas) |

## G4 — F4 ligações (decide/brief/folder)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G4.1 | Approve/Reject reais | aprovar pela UI → reler `decisao.yaml` → selo na lista | `status: aprovada` no arquivo; selo bate |
| G4.2 | Idempotência via UI | aprovar 2× pela UI | sha1 de `decisao.yaml` idêntico ao da 1ª |
| G4.3 | Brief honesto | fixture sem materiais pré-join; fixture sem brief | "bloqueado até entrar" visível; estado nomeado (nunca drawer em branco mudo) |
| G4.4 | Open folder certo | clicar numa linha | Explorer abre a pasta `<prateleira>/<id>/` |
| G4.5 | Promote inertíssimo | clicar/hovers no Promote; log de spawns | desabilitado, tooltip "F11 pendente", 0 spawns |
| G4.6 | Auditoria (GG6) | log de spawns da sessão inteira | só `scraper tick`/`scraper decide` |

## G5 — F5 hardening (stale/warnings/lock/sessão)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G5.1 | Lock vira estado, não hang | fixture com lock fresco → Refresh now | `skipped_locked` nomeado + próxima ação; UI livre em ≤5s |
| G5.2 | Warnings visíveis | run fixture com `warnings[]` | cada warning aparece verbatim (rótulo traduzido, texto não) |
| G5.3 | Pill de sessão nos 4 estados | cenários: pareado / sem Edge / Bitwarden travado / tick rodando | pill correta nos 4; nenhum pede senha; cada estado com próxima ação humana |
| G5.4 | Sem retry cego | matar a sessão no meio de um tick pela UI | run termina com erro nomeado; 0 tentativas automáticas em loop |
| G5.5 | Limpeza final | `clippia test` + GG1–GG6 | todos PASSA |
