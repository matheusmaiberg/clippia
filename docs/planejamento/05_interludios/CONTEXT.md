# CONTEXT.md — Shelf Interlúdios v2 (05_interludios)

## Inputs
- `docs/planejamento/05_interludios/catalogo.md` — shelf index (5 tipos, contratos, params, sons, pré-voo, prova C24)
- `docs/planejamento/05_interludios/tipos/*.md` — 5 arquivos, um por tipo (formato estável: contrato + params + exemplo + pré-voo)
- `app/factories/motion/catalog/` — código do catálogo (motion/elements.py, catalog/_papel.py)
- `app/factories/edit/recipes/podcasts/standard-interludes/recipe.json` — receita que consome interlúdios
- `cortes/C##/_fontes/clip-*.json` — spec do clipe (para `interlude_planner_v1.md` gerar itens `interludes/1`)

## Processo
1. **Catálogo como shelf index**: `catalogo.md` lista 5 tipos com links relativos para `tipos/*.md`
2. **Tipo = arquivo estável**: cada `tipos/<tipo>.md` tem:
   - Contrato: `interludes/1` item type `<tipo>@1`
   - Parâmetros: tabela (param, tipo, obrigatório, descrição)
   - Exemplo Mínimo: JSON renderizável
   - Pré-voo: códigos ERRO/AVISO específicos do tipo
3. **Integração com receitas**:
   - `recipe.json` referencia tipo via `interludes` array
   - `interludes.prepare_assets` assa sprite (`motion/sprite.py`)
   - `render.make_interludes` recebe vídeo origem; `cache_key` inclui bytes do sprite e fontes
4. **Planejador do swarm**: `interlude_designer.catalog_doc` gera documentação do catálogo a partir do `META` (`descricao`, `dur_s`, `params_doc`). Tipo novo aparece sozinho.
5. **Prompt do swarm**: `interlude_planner_v1.md` só aponta para catálogo gerado (não hardcodeia tipos)
6. **Pré-voo por tipo** (códigos que o código confere):
   - Texto tela: A-Z/0-9/pontuação (`rotulo_nao_ingles`), sem marca/IA/japonês (`compliance.text_findings`), limites tamanho (`texto_longo`), faixas (`interludio_param`)
   - `quote-torn`: sem `quote_say` → `quote_sem_fala`; `quote_say` fora da fala ou diferente de `quote` → `quote_nao_literal`
   - `photo-collage`: pessoa real só deslida/assenta; `enter` ≠ slide, zoom/spin/stamp, rotação >6° → `pessoa_real_animada`; crop encostando em logo boxes → `foto_logo_no_crop`
   - `headline-stack`: `say` de cada linha precisa achar (`interludio_sem_ancora`); fora da janela → AVISO `interludio_linha_fora`
   - Colisão: 5 interlúdios em 25s → AVISO `interludio_colado` (ideal 3-4 por clipe)

## Outputs
- `cortes/C##/<receita>.mp4` — clipe com interlúdios compostos (receita `standard-interludes`, `split-cards`, etc.)
- `cortes/C##/_fontes/interludes.json` — itens `interludes/1` usados no clipe
- `docs/planejamento/05_interludios/catalogo.md` — shelf index atualizado (quando tipo novo adicionado)
- `docs/planejamento/05_interludios/tipos/*.md` — contratos estáveis por tipo

## Check
- `python docs/planejamento/_tools/links.py --graph` → 0 broken links em `05_interludios/` (catalogo.md ↔ tipos/*.md)
- Cada `tipos/*.md` tem estrutura idêntica: Contrato, Parâmetros, Exemplo Mínimo, Pré-voo
- `catalogo.md` lista 5 tipos com links relativos funcionando para `tipos/*.md`
- Exemplo Mínimo de cada tipo é JSON válido schema `interludes/1`
- Pré-voo C24 passa: `cuts/C24/_fontes/clip-i-catalogo.json` → `cuts/C24/standard-interludes-d.mp4` sem ERRO
- `hyperframes check` rc 0 em clipe com interlúdios

## Próximas Stages
- **Swarm**: [06_swarm](../06_swarm/CONTEXT.md) — Swarm v4 (nota → `moments.md`), contratos swarm/1, roteador por capacidade (NVIDIA direto)
- **Advanced**: [07_avancado](../07_avancado/CONTEXT.md) — advanced-papel N3, interlúdios v2 integrados
- **Ferramentas**: [08_ferramentas](../08_ferramentas/CONTEXT.md) — adapters remocn para interlúdios