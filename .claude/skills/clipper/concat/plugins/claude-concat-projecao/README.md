# claude-concat-projecao — ESQUELETO (não ligar)

Mesma ideia do adapter OpenCode (`../opencode-concat-projecao`), para o Claude:
após `timeline_read`/`project_get` do Concat, trocar a saída crua pela projeção
do núcleo (`scripts/projecao/projetar.mjs`).

Estado: só a casca (manifest + matcher de hook + script pass-through).
Nada aqui está funcional ainda — o script apenas ecoa o payload original.

Para ligar no futuro:

1. Confirmar o contrato de substituição de output do `PostToolUse` na versão
   alvo (campo exato de updated output) e o nome efetivo das tools MCP
   (`mcp__concat__*` no matcher de `hooks/hooks.json`).
2. No script, importar o núcleo (`../../../scripts/projecao/projetar.mjs`
   relativo a esta pasta do plugin dentro da skill) e aplicar
   `projetarTimeline` (trigger primário: leitura pós-seleção) /
   `projetarDocumento` (secundário, timeline ativa), com fail-open.
3. Instalar o plugin no perfil do Claude e testar com um `timeline_read`
   real antes de confiar o resultado à IA.
