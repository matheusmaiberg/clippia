# Gates — Eficiência do workflow

**PRD:** `docs/prds/workflow-eficiencia/prd.md` · **Plano:** `docs/prds/workflow-eficiencia/plano-implementacao.md`
Cada gate é objetivo. Uma fase só fecha com todos os itens em PASSA. Comandos: `clippia <comando>`.

## GG — globais (todas as fases)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` | 0 falhas e 0 erros |
| GG2 | Nada escrito fora do lugar | listagem de `bruto/`, `content/`, `.clippia/` antes/depois | 0 alteração indevida |
| GG3 | Grafo atualizado | `graphify update .` | exit 0 |
| GG4 | Sem rede, sem render nos testes | revisão dos testes novos | 0 chamada de LLM, 0 ffmpeg |
| GG5 | Regras duras mantidas | grep de `clip-review`/`gatilhos-approve` em código automatizado | 0 chamadas automáticas |
| GG6 | Caminhos travados | nenhuma flag de diretório nova | `--out`/`--dir` inexistentes |

## G1 — lote de mudanças + prova visual

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G1.1 | Patch aplica tudo de uma vez | `clip-edit --patch` com hook+music+broll | spec atualizado sem render |
| G1.2 | Patch inválido falha antes do render | patch com `broll` fora do teto | SystemExit antes de qualquer ffmpeg |
| G1.3 | Contact sheet sem loudnorm/encode final | `render --contact-sheet` | gera `.jpg`, não gera `.mp4` |
| G1.4 | Mudança só de música reutiliza prova | patch só de `music` | 0 extração de frames nova |
| G1.5 | Fluxo 1 patch → 1 pré-voo → 1 prova → 1 render | e2e com fixture | exatamente 1 encode final |

## G2 — gatilhos fora do caminho

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G2.1 | Draft ignorado quando aprovado | `gatilhos-draft --if-needed` com `gatilhos.yaml` aprovado | 0 chamada de LLM, saída "já aprovado" |
| G2.2 | Esqueleto determinístico | duas execuções com mesma entrada | YAML idêntico |
| G2.3 | IA só para lacunas | esqueleto com `broll_eventos` preenchido | 0 chamada de LLM |
| G2.4 | `reasoning: "off"` no draft | log do LLM | `reasoning: off` registrado |
| G2.5 | Sem escalonamento de tokens | falha por `length` | erro acionável, sem retry com dobro |

## G3 — deduplicação e reúso de assets

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G3.1 | Sem download quando já existe | `download-asset` com URL+trecho já no manifesto | 0 `yt-dlp`, retorna `reutilizado: true` |
| G3.2 | Chave correta | mesmo `video_id` + `start_s` + `dur_s` | encontra o asset certo |
| G3.3 | Reúso lê formato novo | `build_index` com `item.visual` | tags do manifesto entram no ranking |
| G3.4 | Fallback ao legado | `build_index` com `.meta.json` | continua lendo assets antigos |
| G3.5 | Lock de escrita | downloads paralelos | manifesto íntegro, sem perda de atualização |

## G4 — cache retomável no `make_ids`

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G4.1 | No-op reutiliza MP4 | `make_ids` com hash inalterado | 0 render, MP4 existente devolvido |
| G4.2 | Spec alterado gera novo pré-voo | `make_ids` com spec modificado | novo pré-voo executado |
| G4.3 | Score reutilizado no no-op | `make_ids` com hash inalterado | 0 nova medição de score |
