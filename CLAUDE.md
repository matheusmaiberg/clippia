@AGENTS.md

## Regra de uso das skills (resumo; detalhes em AGENTS.md)
- Antes de renderizar ou entregar qualquer clipe novo/alterado: invocar a skill `/clip-preflight` (gera o roteiro com `--preflight-only` e lê como espectador frio). ERRO do pré-voo bloqueia o render.
- Todo clipe sai em `split`; `standard` só se o pré-voo passar. Clipes ficam em `cuts/C##/<receita>.mp4`.
