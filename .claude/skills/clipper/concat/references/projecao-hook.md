# Projeção automática pós-leitura (hook)

Objetivo: a IA receber **sempre** a timeline organizada e enxuta — todos os
elementos, sem binário de mídias nem shape cru do documento — em vez de
depender de lembrar de projetar na mão a cada leitura.

## Momento de aplicação (decisão)

- **Primário — leitura da timeline selecionada** (`timeline_read` logo após
  `selectTimeline`): é quando a IA precisa do mapa completo p/ trabalhar.
  Projeção **completa** (zero filtro): todos os clips 1x, por lane.
- **Secundário — `project_get`**: documento inteiro; projetar só a timeline
  **ativa** (`view.showing`) por completo + resumo das outras (id/nome/qtd).
  Inspeção de item específico continua manual no `execute`:
  `projetarTimeline(bruto, { refs: ["c123"] })` ou `project_get` cru.

## Núcleo (fonte única)

`scripts/projecao/projetar.mjs` — JS puro, sem dependências:

- `projetarTimeline(tl, F)` — re-exporta `scripts/projecao_timeline.mjs`
  (payload de `timeline_read`; `F={lane,kind,janela,refs}`).
- `projetarDocumento(doc, opts)` — payload de `project_get`/`project.concat`.
  Saída: tempos em segundos, mídia resolvida por nome, `effects`/`filters`
  com package+params, `picture` (scale + keys em `at_source_s`, offsets,
  motion enter/exit), `sound` (volume/muted/fades), título resumido
  (shadow normalizado: ausente = `true`), `shape`. Com
  `collapseTextStyles` (default), clips de texto com `words` viram entradas
  slim (`id,start,end,texto`) + `lane.styleGroups` (1 assinatura + ids).
- `extrairTextoResult(result)` — texto JSON dos formatos usuais de result.

Tempos: o documento guarda ticks (TPS 705600000); se os valores já vierem em
segundos (< 1e6), o núcleo não converte.

## Adapters

| Ambiente | Pasta | Estado |
|---|---|---|
| OpenCode V2 | `plugins/opencode-concat-projecao/` | hook `execute.after` funcional, fail-open |
| Claude | `plugins/claude-concat-projecao/` | **esqueleto** PostToolUse pass-through — ver README dela |

Instalação OpenCode: copiar a pasta do adapter p/ `.opencode/plugins/` do
projeto (carrega automático; ajustar o import relativo do núcleo se sair da
skill) ou registrar o caminho em `plugins` no `opencode.json(c)`. Recarrega
sem restart (watcher/`/reload`). Desativar = remover pasta/entrada.

## Ressalvas

- Confirmar o id efetivo das tools MCP (`ctx.tool.list()`) — o adapter casa
  por `includes("project_get")`/`includes("timeline_read")`.
- Chamadas Code Mode **aninhadas** (dentro de `execute`) podem não gerar
  evento de tool no servidor; nesses ambientes vale a projeção in-script
  (regra de `leitura-timeline.md`) e o hook é redundante, não conflitante.
- Fail-open sempre: erro de parse/projeção mantém o resultado cru + log.

## Verificação rápida do núcleo

```powershell
node -e "import('./scripts/projecao/projetar.mjs').then(async m=>{const fs=await import('node:fs');const doc=JSON.parse(fs.readFileSync('CAMINHO/project.concat','utf8'));const p=m.projetarDocumento(doc,{timelineId:'tl653'});console.log(p.timeline,p.total_clips)})"
```
