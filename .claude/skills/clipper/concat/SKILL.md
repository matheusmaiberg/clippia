---
name: concat
description: Use quando montar, revisar, legendar, aplicar efeitos, exportar ou comparar/remanejar ordem de frases em corte/timeline no Concat via MCP (`tools.concat.*`); ativa com Concat, timeline, clipe C##, legenda brainrot, efeito, zoom, render/export do Concat.
---

# concat

Trabalhe no Concat **pelo MCP** (`tools.concat.*`, via `execute`/`search` na namespace `concat`). Leia só o `reference` do passo atual. Fonte única da skill: esta pasta no repo; sync global via `install.ps1 -Apply` + `-Check` verde após editar (sessão global só recarrega na próxima).

**Donos únicos:** gosto/valores em `references/preferencias.md` (leia antes de legenda/título/efeito; default `matheus-brainrot`, `podcast-split` só sob demanda); endereços em `references/enderecos.md` + `settings/*.yaml` (nunca chute caminho). Diário datado fica fora do caminho vivo em `docs/clipper/historico-*.md`.

## Antes de qualquer coisa

0. **Frame de referência / maioria:** confira as timelines já entregues (`timeline_read` filtrado) e copie o padrão da maioria. No DC 002: C1–C6 sem efeito/grade contínuo nos crus, **scale 1,8 centralizado**. Exceção só com pedido explícito. A maioria vale **para o perfil/lane em questão**: no `podcast-split`, o padrão é o do perfil (push-in/grade discreta de `preferencias.md`), não o do brainrot. Antes de editar montagem nova: **backup datado do `project.concat`** (nunca sobrescrever backup anterior) — detalhe em `projeto-e-lock.md`.
1. **Comparar antes de montar:** se houver ≥2 ordens/trechos plausíveis, a saída É **1 tabela por alternativa** (`N | tempo ini–fim | frase`, última linha **Total**; hook travado = mesma 1ª frase em todas) → 1 linha “Recomendo a X porque …” → **pare e aguarde a escolha**. Template: `fases.md` §Comparar. Sem alternativa plausível: monte direto, sem tabela.
2. **Modo + segredo:** `concat_version` (`window` 127.0.0.1:7420 vs `headless`). Em `window`, projeto aberto na tela está protegido — não abra por cima. **Nunca imprima token/chaves**; use por referência.
3. **Lock:** projeto aberto = `concat.lock`; enquanto o MCP está com ele aberto, o editor não edita o mesmo projeto. Por isso **feche sempre ao fim** (abaixo) e verifique `notOpen`.
4. **Tools:** descubra com `search({namespace:"concat"})`; nunca chute nome/assinatura. `timeline_read` antes de editar.

## Fluxo em camadas (fases 1–9)

`1 brief/modelo → 2 cuts+mapa → 3 b-roll → 4 música → 5 câmera → 6 look → 7 elementos/títulos → 8 legendas → 9 áudio/QA/export`

Contrato completo (freeze, invalidação, gates): `references/fases.md` — leia antes de qualquer edição. Por fase: abrir/selecionar → ler → editar **só a camada da fase** → conferir `preview_frame` → `project_save`. **Não feche entre fases**; feche só no fim/handoff/gate humano.

Ao terminar: `project_save` (se editou) → `project_close{save:true}` → confirmar `notOpen` → reportar fechado + caminho do projeto.

## Roteamento

| Passo | Ler |
|---|---|
| Fases, freeze, invalidação, gates; comparar ordens | `references/fases.md` |
| Valores de gosto/perfis (antes de legenda/título/efeito) | `references/preferencias.md` |
| Onde mora cada caminho/arquivo | `references/enderecos.md` |
| Abrir/salvar/fechar, lock, backup, recuperação | `references/projeto-e-lock.md` |
| Estrutura da timeline, inventário, mapa fala→corte | `references/leitura-timeline.md` |
| Projeção automática pós-leitura/seleção (hook + núcleo) | `references/projecao-hook.md` |
| Legenda que acende (`words`+`wordLooks`) | `references/legendas.md` |
| Efeitos eficientes (`videoEffects` vs layer/keyframe) | `references/efeitos.md` |
| Música/loudnorm/alinhamento | `references/musica.md` |
| Títulos/cards/editor | `references/titulos-e-cards.md` |
| Export + verificar MP4 | `references/export.md` |
| Erro estranho/cache/duplicado | `references/armadilhas.md` |
| Capa/thumbnail 9:16 do Short | `prompts/prompt-thumbnail.md` (template limpo) + `scripts/gerar_thumb.py` (safe zone) |

## Regras de ouro

- **Legenda acende só com `words` + `wordLooks` juntos** (`captions_add` simples fica tudo branco). Nunca restyleie com patch parcial: envie `content`+`words`+`wordLooks` juntos ou apague/recreie.
- **Uma chamada `captions_add` = uma lane.** Repeti-la clona/empilha legendas. Idempotência e lote pelo script: `legendas.md`.
- **Efeito contínuo/zoom/pulse = embutido no clipe (`videoEffects`) + keyframe.** Layer solta só para cobrir vários cortes num trecho curto. `filters` é **áudio**; imagem vai em `videoEffects`. Cadeias são **lista inteira**: leia, mescle, releia — nunca substitua às cegas.
- **Inventário completo antes de edição estrutural** (modo/move/split/ripple/apagar): todos os clips, mapa de impacto 1× por clip (MOVE/SPLIT+MOVE/EXTEND/KEEP/NEW), spans inteiros incluídos; pós-edição re-inventariar e reconciliar. Leitura filtrada não é inventário. Método: `leitura-timeline.md`.
- **Cru padrão:** scale 1,8 centralizado, sem efeito/grade contínua. Só reenquadra (1,9–2,13) se o rosto sair do centro; grade contínua só com pedido explícito.
- **Salve antes do frame final; feche antes de liberar.** `preview_frame` pode voltar cache/preto: se vier preto, exporte conferência e extraia frame do MP4.
- **Áudio:** medir loudnorm (fala/mix ≈ −14 LUFS, cama ≈ −28), aparar música na duração do vídeo, conferir 1ºs. Técnica: `musica.md`. **TP é gate separado:** MP4 final LUFS ≈ −14 **e** TP ≤ −1 dBTP; estourou TP, dip no pico/música e reexporte.
- **Export serializado:** 1 job por vez (`busy`); `export_wait`/`export_status` até `done`/`failed` antes de reexportar/consolidar. MP4 aberto no player = `os error 5`: feche o player antes de exportar por cima.
- **B-roll:** arquivo distinto por slot; reuso só com janela diversa (`used_in`/`sourceStart`); slot sem cobertura fecha com mesmo universo, nunca pessoa errada no nome. `assets-find` casa por **nome**; fonte do slot é o bin `media/` do projeto.
- **B-roll de abertura (regra nova):** ≥**1 inserção nos primeiros 0–4s** do clipe final, dentro de uma das **3 primeiras frases** faladas — vale p/ **brainrot** e **podcast-split** (o `minimalist-podcast-editorial` é sem B-roll, fica fora). Slot de abertura até **3s**; demais ≤2s e ≥15s entre si. Sem janela limpa confirmada na folha, declarar a ausência no relatório — nunca forçar B-roll ruim. Detalhe/justificativa: `references/preferencias.md` §Enquadramento/ritmo/áudio (brainrot) — no split, a inserção entra **em tela cheia sobre o cru** (quebra de abertura, áudio continua) e **não conta** como a quebra obrigatória de 5–10s do `podcast-split`.
- **Abertura com famoso = B-roll beat DELE na abertura:** quando o clipe começa nomeando/mostrando um famoso (celebridade/pessoa pública citada na 1ª frase ou nos primeiros 4s — ex.: “Clavicular”, “LeBron”, “Andrew Tate”, “Jake Paul”), o B-roll de abertura **tem que ser dele** (beat/imagem da própria pessoa, tela cheia sobre o cru, áudio continua na frase que o nomeia) — nunca B-roll genérico do episódio nem de outra pessoa. Casa por **nome** (`assets-find`); sem janela confirmada na folha com a pessoa certa, declarar a ausência no relatório — nunca forçar B-roll da pessoa errada, nunca abrir só com os hosts quando o gancho é o famoso.

## Saída esperada

Reportar: o que foi feito/falhou/pulado, caminhos (projeto/timeline), e o estado final do lock (**fechado e liberado**). Se ficar aberto, diga explicitamente.
