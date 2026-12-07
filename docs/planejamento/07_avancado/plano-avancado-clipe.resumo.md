# Resumo — `plano-avancado-clipe.md` (71 KB, 628 linhas, ~18k tokens)

**Propósito:** plano do nível AVANÇADO (N3) do clipe C23 "Four careers / Miami life" no estilo `papel-meio-tom@1` (2026-11-30, Opus planeja, Sonnet executa). Arquitetura A de `04_edicao/processo-replicavel-A.md` com portões do B. **Já implementado:** receita `podcasts/advanced-papel` (hoje `split/papel`), provada no C23 — estado vigente em `app/ARCHITECTURE.md` l.277-289. **LAB: não postar até a Reach responder sobre a regra 11.**
Anexo: `plano-avancado-clipe.beats.json` (rascunho `visual_plan/1` do C23, 50 itens).

## Fatos-chave (copiados do §0)
1. C23 ~27,6 s a 1,15x; cold open "They think they balling, but they never balled."; base = trecho C05 (nota 2 no julgamento cego).
2. Estilo: mesa de papel creme, folhas rasgadas, meio-tom, carimbos, fita, letras de resgate; tinta quase preta + acento único amarelo #FFE600; movimento "em dois" (15 desenhos/s) com overshoot.
3. 28 elementos desenhados em código (CSS/SVG + PNG assados por numpy/Pillow com semente). Nada de IA. Pessoa real só como recorte meio-tom que desliza e assenta.
4. 18 beats, 7 cenas, 3 modos do podcast (`split`, `full`, `card`), 6 transições.
5. Camadas: `under` (HyperFrames, mp4 opaco) → podcast (ffmpeg) → `over` (HyperFrames, webm alfa) → marca d'água → barra → ASS → sfx → loudnorm.
6. Tudo após o concat trabalha em segundos do vídeo FINAL a 30 fps.
7. N1 intocado: caminho novo é `graph.build_layered`; `graph.build` não muda (goldens provam).
8. Fallback: N3 → palco liso + `over` → `split-cards` com `fallback_cards`. Sempre sai MP4.
9. A/B: `advanced-papel-a` (N3) × `split-cards-a` do mesmo clip-a.json; variável única = pacote visual.

## Contratos definidos aqui
`stylepack/1` (`style.json`, l.108), `visual_plan/1` (chave do clip.json, l.212), `motion/1` (`_fontes/<rn>.motion.json`, gerado, l.249), `overlay/1` (manifesto do motor, l.260), `style-check` (l.273).

## Mapa de seções
| Linhas | Seção |
|---|---|
| 25-38 | §0 Resumo |
| 39-101 | §1 Escolha do C23 e alternativas que perderam |
| 102-282 | §2 Style pack (style.json completo) e contratos |
| 283-318 | §3 Biblioteca de 28 elementos |
| 319-351 | §4 Storyboard beat a beat (tempos do vídeo final) |
| 352-539 | §5 Execução: árvore (l.354), receita (l.388), assinaturas Python (l.399), bases de tempo (l.459), HyperFrames (l.472), SFX (l.484), grafo ffmpeg (l.495), fallback (l.521), pré-voo/score (l.526) |
| 540-559 | §6 Fatias de implementação |
| 560-591 | §7 Teste: pré-voo esperado, quadros a conferir, revisor frio, A/B |
| 592-628 | §8 Riscos, hipóteses, perguntas (Reach antes ou depois?) |

## Leia o original só se...
- for criar outro style pack ou mexer em `stylepack/1`/`visual_plan/1` → §2;
- for depurar bases de tempo ou o grafo em camadas → §5.5 e §5.8;
- for refazer o C23. Para só RENDERIZAR `split/papel`, basta `07_avancado/CONTEXT.md` + a seção "Nível avançado" de `app/ARCHITECTURE.md` (linhas no `00_contexto/architecture.indice.md`).
Caminhos `cuts/C23/...` e `app/editing/...` no original são antigos (hoje `cortes/C##/` e `app/factories/edit/`).
