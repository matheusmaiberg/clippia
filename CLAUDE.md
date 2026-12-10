@AGENTS.md

## Regra de uso das skills (resumo; detalhes em AGENTS.md)
- Para o fluxo de fases comece por `clippia workflow status`. Antes de **qualquer comando da ferramenta**, invocar `/clippia`: é sempre `clippia <comando>`, nunca `py -3.12 -I -X utf8 app/run.py ...`. Use `--compact`/`--json` para não ler saída verbosa.
- Antes de renderizar ou entregar qualquer clipe novo/alterado: invocar a skill `/clip-preflight` (gera o roteiro com `--preflight-only` e lê como espectador frio). ERRO do pré-voo bloqueia o render.
- Não existe receita padrão obrigatória (`split` deixou de ser padrão). Clipes ficam em `cortes/C##/<receita>.mp4`.
