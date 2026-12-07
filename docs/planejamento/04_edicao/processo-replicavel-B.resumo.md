# Resumo — `processo-replicavel-B.md` (41 KB, 290 linhas, ~10k tokens)

**Propósito:** lente B (revisor cético, subagente só leitura, 2026-11-30): tentar quebrar o processo de "clipe com estilo animado próprio" antes de existir. Métodos: Red/Blue Team, Pre-mortem, Round Table, YAGNI. Par: `processo-replicavel-A.resumo.md`.

## Fatos-chave (copiados do Sumário executivo e do Resumo final)
1. Os maiores riscos não são de edição: (a) regra 11 com banimento permanente de todas as campanhas Reach — ninguém perguntou se animação/colagem em código conta como IA; (b) teto de ~600 views é provavelmente de conta/audiência (regra 4: ≥50% anglófono)/volume, não de estilo.
2. Linha de base: 607 views (C01 standard), 574 (C03); A/B do C01 em split teve 0. Meta da campanha 10.000.
3. Skills: só HyperFrames vira motor (overlay transparente offline). gbro e take-one (rotas com imagem/vídeo) violam regra 11; take-one custa 0,4-0,7 M tokens por filme de 30 s; lemo é só catálogo (docs CC BY-NC); claude-animation fora ("Not for talking-head video editing").
4. Versão mínima (4 estágios): template único → beats por regra ou LLM curto → render HF offline + composição na receita → portões + 1 olhada humana. 0-10k tokens e ~4 min CPU por clipe.
5. Degraus básico → avançado por retorno/esforço: D1 SFX + punch-in (ffmpeg) → D2 formas/ênfase em ASS → D3 motion em HF → D4 colagem → animação completa (não). Avançado entra dentro do grafo da receita, abaixo de legenda/marca d'água, antes do loudnorm.
6. Modularidade: UM ponto de extensão (`overlay/1`) com núcleo fixo; generalizar só com gatilho concreto.
7. Teste: retenção ("viewed vs swiped"), ~16 clipes por braço; "sem estilo" ganha o empate; n=1 não prova nada.

## Mapa de seções
| Linhas | Seção |
|---|---|
| 9-20 | Sumário executivo |
| 21-30 | §0 Linha de base |
| 31-73 | §1 Pré-mortem (março/2027), P×I |
| 74-85 | §2 Veredito por skill |
| 86-111 | §3 Versão mínima replicável |
| 112-145 | §4 Portões medíveis e A/B |
| 146-171 | §5 Checklist de operação |
| 172-188 | §6 Riscos que só o usuário decide |
| 189-239 | §7 Módulos e camadas (ataque à superengenharia) |
| 240-283 | §8 Salto básico → avançado |
| 284-290 | Resumo |

## Leia o original só se...
for decidir investir em estilo/avançado (§1, §6, §8) ou montar A/B de estilo (§4).
