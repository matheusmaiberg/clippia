# opencode-concat-projecao (adapter OpenCode V2)

Hook `execute.after` que projeta a saída de `timeline_read`/`project_get` do
MCP Concat para o formato enxuto do núcleo (`scripts/projecao/projetar.mjs`).

- **Trigger principal:** `timeline_read` (leitura logo após `selectTimeline`)
  → inventário completo da timeline selecionada, sem o binário de mídias.
- **Trigger secundário:** `project_get` → projeção da timeline ativa
  (`view.showing`) + resumo das outras; estilos de legenda repetidos viram
  `styleGroups` (1 assinatura + lista de ids).
- Fail-open: erro na projeção mantém o resultado cru e loga no console.

## Instalar

Opção A — copiar p/ a raiz do projeto (carrega automático):

```powershell
Copy-Item -Recurse "...\skills\clipper\concat\plugins\opencode-concat-projecao" ".opencode\plugins\opencode-concat-projecao"
```

Opção B — registrar o caminho no `opencode.json(c)`:

```jsonc
{ "plugins": ["./.claude/skills/clipper/concat/plugins/opencode-concat-projecao"] }
```

O caminho relativo do import do núcleo (`../../../scripts/projecao/...`)
assume a estrutura atual dentro da skill; se copiar p/ outro lugar, ajuste-o
ou copie `scripts/projecao/` junto. Desativar = remover a pasta/entrada.

## Ressalvas

- Confirmar o id efetivo da tool MCP (`ctx.tool.list()` no setup) — o filtro
  usa `includes("project_get")`/`includes("timeline_read")` de propósito.
- Chamadas Code Mode aninhadas (dentro de `execute`) podem não gerar evento
  de tool separado no servidor; nesses ambientes a projeção in-script da
  skill continua sendo o caminho.
