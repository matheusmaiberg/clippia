# Elicitação — falhas da montagem C8 (20/12/2026)

Métodos: Hindsight/Pre-mortem, Stakeholder Round Table, Challenge (YAGNI). Subagentes A/B disparados; A travou no limite gratuito — esta consolidação é do executor com as evidências verificadas na sessão.

| # | Problema | Método | Evidência | Impacto/Esforço |
|---|---|---|---|---|
| E1 | Exceção (grade C7) copiada como padrão | Round Table (Mantenedor) | C1–C6 `videoEffects` vazio vs C7 com adjust | G/P |
| E2 | Sem default de enquadramento na skill | Pre-mortem | C8 scale 3,16 via `clip_frame fill`; padrão real 1,8 | G/P |
| E3 | Preview preto tratado como erro de vídeo | Hindsight | Preto na C7 original a 1,0s; export provou OK | G/P |
| E4 | Leitura despeja ~200 mídias; reaberturas | Round Table (Executor) | 4× close/open; `timeline_read` integral | M/P |
| E5 | Legenda manual chamada a chamada | Pre-mortem | 12 `clip_update`; parser do PowerShell 2× | M/M |
| E6 | Busca de momento com flags + sem `<ep>.json` | YAGNI (cortar fluxo manual) | `FileNotFoundError ep001.json` | M/M |

Decisões incorporadas ao PRD: D1 padrão copiado das referências, D2 arquivo é a verdade, D3 revisor independente, D4 scripts sobre o MCP atual. Ficou de fora: editor próprio (custo), duplicar timeline (109 tracks), postagem automática (readback humano obrigatório).
