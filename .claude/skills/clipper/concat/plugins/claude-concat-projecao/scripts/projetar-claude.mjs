// SKELETON — NÃO LIGAR ainda (ver README.md).
// Intenção: hook PostToolUse do Claude lê o payload da tool MCP do Concat no
// stdin, projeta com o núcleo compartilhado e devolve o resultado enxuto.
//
// TODO antes de ativar:
//   1. Confirmar o contrato vigente de substituição de output do PostToolUse
//      (campo de updated output) na versão alvo do Claude.
//   2. Descomentar o import do núcleo e aplicar projetarDocumento/projetarTimeline.
//   3. Fail-open: qualquer erro -> ecoar o payload original intocado.

import { readFileSync } from "node:fs";

const payload = readFileSync(0, "utf8");

//TODO(ativar): const bruto = JSON.parse(payload)?.tool_response ?? JSON.parse(payload);
//TODO(ativar): const { projetarDocumento, projetarTimeline } = await import(chave do núcleo);
process.stdout.write(payload);
