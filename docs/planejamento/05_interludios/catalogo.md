# Catálogo de interlúdios v2 (papel meio-tom), 2026-12-01

Cinco tipos novos, escritos à mão (sem IA), em `app/factories/motion/catalog/`, montados com as peças polidas do nível avançado (`motion/elements.py`: folha rasgada, etiqueta, carimbo, fita, risco de caneta, `on2`) por meio do kit `catalog/_papel.py`. A placa tem papel com textura, faixa kraft em cima (atrás da marca d'água, tom médio) e outra embaixo. O texto próprio fica em y 300-1160 e 1475-1860, e a faixa da legenda (1180-1460) fica livre. Contrato `interludes/1`, receita `podcasts/standard-interludes` (até 2,5 s cada, até 30% do clipe, podcast visível em pelo menos 60%, gancho e payoff protegidos).

| tipo | quando usar | params | sons | contrato |
|---|---|---|---|---|
| [`stat-counter`](tipos/stat-counter.md) (1,4-2,5 s) | a fala cita um NÚMERO que importa e o salto conta a história (idade, KOs, anos) | `from`, `to` (0-9999, diferentes), `label` <= 24, `unit` <= 14, `stamp` <= 14 | tape_rip, slot_tick por passo, pop no pouso, marker no risco, thud no carimbo | `interludes/1` item type `stat-counter@1` |
| [`quote-torn`](tipos/quote-torn.md) (1,4-2,5 s) | frase curta e forte que é o coração do momento; o espectador precisa LER | `quote` <= 60, `quote_say` (fala literal, obrigatória), `speaker` <= 24, `accent` (trecho da citação) | tape_rip, marker no marca-texto, whoosh da ficha, paper_slide na saída | `interludes/1` item type `quote-torn@1` |
| [`photo-collage`](tipos/photo-collage.md) (1,4-2,5 s) | dizer QUEM é a pessoa ou dar respiro de colagem num momento de orgulho | `photo_say` (frase literal; o quadro sai dela) ou `t_src`; `ref` (face_box de cameras.json) ou `crop`; `label` <= 24, `sub` <= 30, `side` esq/dir, `rot` <= 6 | tape_rip, paper_slide, whoosh da etiqueta | `interludes/1` item type `photo-collage@1` |
| [`headline-stack`](tipos/headline-stack.md) (1,6-2,5 s) | a fala enumera passos ("give it a shot" / "back in the gym" / "looking to fight") | `lines` 2-4 {`text` <= 28, `say`?}, `kicker` <= 20 | tape_rip, pop por linha, thud na última | `interludes/1` item type `headline-stack@1` |
| [`timeline-ruler`](tipos/timeline-ruler.md) (1,5-2,5 s) | a fala compara DOIS momentos no tempo e a distância é o espanto | `from`, `to` (4 a 400 de diferença), `start`, `end`, `marks` até 4 {at, label <= 12}, `label` <= 24, `stamp` <= 12 | marker no traço, pop por marca, slot_tick no marcador, thud no carimbo | `interludes/1` item type `timeline-ruler@1` |

## Regras que o código confere (pré-voo; ERRO bloqueia)
- Texto de tela: A-Z/0-9/pontuação (`rotulo_nao_ingles`), sem marca/IA/japonês (`compliance.text_findings` com as marcas da campanha), limites de tamanho (`texto_longo`) e faixas (`interludio_param`).
- `quote-torn`: sem `quote_say` dá `quote_sem_fala`; `quote_say` fora da fala tocada, ou diferente de `quote`, dá `quote_nao_literal`.
- `photo-collage`: a pessoa real só desliza e assenta. Pedir `enter` diferente de slide, zoom/spin/stamp ou rotação acima de 6° dá `pessoa_real_animada`. Crop encostando nos cantos de selo/patrocinador (`limits.logo_boxes`, padrão nos cantos de baixo do quadro) dá `foto_logo_no_crop`.
- `headline-stack`: o `say` de cada linha precisa ser achado (`interludio_sem_ancora`); fora da janela vira AVISO `interludio_linha_fora`, e a linha entra no ritmo padrão.

## Integração
- `interludes.prepare_assets` assa o sprite (`motion/sprite.py`), `render.make_interludes` recebe o vídeo de origem, e `cache_key` inclui os bytes do sprite e das fontes.
- O planejador do swarm (`interlude_designer.catalog_doc`) gera a documentação do catálogo a partir do `META` (`descricao`, `dur_s`, `params_doc`). Tipo novo aparece sozinho. O prompt `interlude_planner_v1.md` só aponta para o catálogo gerado.

## Prova (sem IA)
`cuts/C24/_fontes/clip-i-catalogo.json` -> `cuts/C24/standard-interludes-d.mp4`: headline-stack (comeback, linhas no ritmo da fala), timeline-ruler 20 -> 54 ("do the math"), photo-collage do Briggs (meio-tom, quadro de "I hold my own"), quote-torn "yo champ, you know, it's not fair", stat-counter 47 -> 54 ("at this age"). Pré-voo sem ERRO; `hyperframes check` rc 0.

## Limitações
- Cinco interlúdios num clipe de 25 s deixam menos de 3 s entre alguns deles (AVISO `interludio_colado`). Para postar, o ideal são 3 ou 4 por clipe.
- As etiquetas do `elements.py` (CourierB 44/30 px) ficam pequenas numa placa de tela cheia. Aumentar exigiria uma variante nova, porque mudar a existente alteraria o HTML do C23.
- A largura do texto é estimada, não medida, então frases muito longas podem quebrar mais cedo do que o necessário.
- O `stat-counter` aceita qualquer `from`. O valor de partida é escolha editorial e precisa ser honesto (no C24, 47 é só o começo do rolo, não um fato).
- Volume: o clipe sai a -16,7 LUFS (meta -14), o mesmo valor dos advanced-papel do C24. O loudnorm está no grafo desta receita. A causa provável é o loudnorm de uma passada com teto de pico -1,5 dBTP num clipe curto, e isso não é bug da receita. Corrigir com loudnorm em duas passadas no `graph.py` vale para todas as receitas (pendente).
