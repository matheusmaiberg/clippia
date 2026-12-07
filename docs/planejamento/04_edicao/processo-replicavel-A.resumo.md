# Resumo — `processo-replicavel-A.md` (46 KB, 397 linhas, ~12k tokens)

**Propósito:** lente A (arquitetura e cadeia de pensamento, subagente Opus, 2026-11-30) para transformar "clipe com estilo próprio e animado" em processo com estágios, contratos, portões e testes, do básico ao avançado, sem nada gerado por IA (regra 11). Par crítico: `processo-replicavel-B.resumo.md`. Aplicado depois em `07_avancado/plano-avancado-clipe.md` (C23).

## Fatos-chave (copiados do §0)
1. Estilo é a ÚLTIMA alavanca: melhor clipe ~600 views; nenhum estilo salva momento ruim ou roteiro confuso (C22). Estilo entra no estágio 6.
2. Arquitetura escolhida (T3): núcleo fixo + estilos como DADOS (style pack) + motores plugáveis + elementos "assados" por código. Só HyperFrames entra como motor.
3. Sete camadas: política → contratos → estágios determinísticos → elementos/animação → estilos → motores → orquestração e portões.
4. Níveis: N1 básico (ASS/ffmpeg), N2 overlay de motion HyperFrames, N3 cenas de colagem; todos usam o mesmo `visual_plan`.
5. Regra proposta: pessoa real nunca vira boneco animado; só recorte estático que desliza/assenta (protege regras 9 e 11).
6. Regra proposta [H]: podcast real visível em ≥60% do tempo e da área.
7. Fora: geração de imagem, vídeo de modelo, voz TTS, música gerada.
8. Licença: `STYLE.md` do lemo-opuscar é CC BY-NC 4.0 (aprender gramática, não copiar texto); código lemo/take-one/claude-animation/gbro é MIT.
9. Um estilo = `style.json` (`stylepack/1`) + `STYLE.md` em 9 seções + templates do motor + stills golden.
10. Pendência que bloqueia N3 em produção: Reach confirmar que animação desenhada por código não é "AI-generated video".

## Mapa de seções
| Linhas | Seção |
|---|---|
| 26-42 | §0 Resumo em 12 linhas |
| 43-60 | §1 O que foi feito à mão (C22, C14) → estágio |
| 61-76 | §2 Tree of Thoughts: T1 estúdio por skill, T2 receita por estilo, T3 núcleo+pack+motor (escolhida) |
| 77-140 | §3 Arquitetura em 7 camadas |
| 141-163 | §4 Níveis N1/N2/N3 |
| 164-177 | §5 As 5 skills: usa/descarta/custo/IA |
| 178-256 | §6 Contrato `stylepack/1` |
| 257-279 | §7 Árvore conteúdo → estilo (`beats/1`) |
| 280-345 | §8 Cadeia de pensamento em estágios com portões G |
| 346-364 | §9 Plano em fatias |
| 365-391 | §10 Alinhamento com metas; §11 Critique and Refine |
| 392-397 | §12 Pendências para o usuário |

## Leia o original só se...
for desenhar um estilo/nível novo (§3, §6, §7) ou revisar a decisão de arquitetura (§2). Para editar clipe hoje: `04_edicao/CONTEXT.md`.
