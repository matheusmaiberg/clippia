---
name: concat
description: Use SEMPRE que for montar, revisar, legendar, aplicar efeitos ou exportar qualquer corte/timeline no editor Concat via MCP (`concat --mcp`, tools `tools.concat.*`). Cobre abrir/fechar projeto (lock), leitura de timeline, legendas palavra-a-palavra que ACENDEM (armadilha `wordLooks`/`words`), efeitos eficientes (embutido no clipe + keyframe vs layer solta), títulos/cards e export com verificação por frame. Ativa com menções a Concat, timeline, clipe C##, legenda brainrot, efeito, zoom, render/export do Concat — mesmo sem dizer "MCP".
---

# concat

Trabalhe no Concat **pelo MCP** (`tools.concat.*`, via `execute`/`search` na namespace `concat`). Regras curtas aqui; o detalhe de cada área mora num arquivo em `references/` — **leia só o arquivo do passo atual**.

**Sync da skill:** esta pasta no repo (`.claude/skills/clipper/concat/`) é a fonte; a cópia global sincroniza com `install.ps1 -Apply` + `-Check` verde após editar. A sessão global só recarrega na próxima sessão.

**Preferências têm dono único:** valores de gosto (tamanho/altura/espaçamento de legenda, cores, manchetes) moram em `references/preferencias.md` — **leia-o antes de qualquer legenda/título/efeito** e aplique o perfil ativo (default `matheus-brainrot`). Pedido de ajuste (“menor”, “mais junto”) = atualizar `preferencias.md` na mesma tarefa, com motivo no histórico do arquivo. Técnica (como o Concat funciona) fica nos outros arquivos; gosto (o que mostrar) fica lá.

**Endereços têm dono único:** onde as coisas moram (raízes, campanha, projeto Concat, assets/efeitos, logs, skills) moram em `references/enderecos.md` — **endereço não se chuta**: confira lá e na fonte dona (`settings/*.yaml`) antes de abrir/escrever qualquer caminho. Aquele arquivo guarda só ponteiros (nunca cópia congelada de caminho/catálogo); se houver conflito marcado, pare e confirme a fonte antes de gravar.

## Antes de qualquer coisa

0. **Referência primeiro — a maioria vence:** se o projeto já tem timelines entregues, confira **todas elas** (`timeline_read` filtrado, `leitura-timeline.md`) e copie o padrão da maioria — no DC 002, C1–C6 **sem efeito/grade contínuo nos crus** (scale **1,8 centralizado**, sem efeito). Exceção só com pedido explícito: grade `concat.adjust` da C7; scales 1,9–2,13 da C6 só quando o rosto sai do centro. Não invente enquadramento/grade nova. Antes de editar montagem nova, backup datado (`project.concat.bak-AAAA-MM-DD-HHmm`) — `projeto-e-lock.md` item 0.
1. `concat_version` — confirma modo (`window` 127.0.0.1:7420 vs `headless`) e versão. Se `window`, o projeto aberto na tela está **protegido**: agente não abre o mesmo projeto por cima.
2. **Lock é real:** projeto aberto = `concat.lock`. Enquanto o MCP estiver com o projeto aberto, **você não consegue usar o editor nele**. Por isso a skill FECHA sempre ao terminar (abaixo).
3. Descubra as tools com `search({namespace:"concat"})` — não chute nome/assinatura. `timeline_read` primeiro, edição depois.

## Fluxo em camadas (fases isoladas 0–6)

Trabalho no Concat é **em fases** — freeze por fase = snapshot legível + save (fechar é só no fim/handoff/gate humano). Detalhe, contrato de freeze e regra de invalidação (mexeu na fase N, refaz N+1…): ler `references/fases.md` **antes** de qualquer edição.

```
0 brief/lock → 1 cuts → 2 legendas → 3 b-roll → 4 títulos/cards → 5 efeitos → 6 QA/export
```

Por fase: `open/selecionar timeline → ler (timeline_read) → editar só a camada da fase → conferir frames (preview_frame) → salvar` (snapshot+save = freeze; **não** feche entre fases — feche só no fim da tarefa/handoff/gate humano; ver `fases.md`).

**Fechar é parte do trabalho, não favor.** Ao terminar a tarefa (não cada fase — fase = snapshot+save, ver `fases.md`):

1. `project_save` (se editou) → `project_close` com `save:true`.
2. Verifique: `project_get` deve dar `notOpen`, ou `project_list` sem o projeto.
3. Reporte “desconectado/fechado” **e** deixe o caminho do projeto para o usuário abrir no editor.

Detalhe do ciclo abrir/lock/fechar: `references/projeto-e-lock.md`. Gates humanos só no brief (0) e no QA (6); no meio, gate automático de conferência.

## O que ler conforme o passo

| Passo | Ler |
|---|---|
| Processo em camadas: fases 0–6, freeze, invalidação, gates | `references/fases.md` |
| **Preferências/estilos (valores de gosto — ler antes de legendar)** | `references/preferencias.md` |
| **Endereços (onde mora cada coisa — conferir antes de abrir/escrever caminho)** | `references/enderecos.md` |
| Abrir, selecionar timeline, lock, fechar/desconectar | `references/projeto-e-lock.md` |
| Entender a timeline (clips, trilhas, ids, mídias) | `references/leitura-timeline.md` |
| Legenda palavra-a-palavra que acende (amarelo/pop/vermelho) | `references/legendas.md` |
| Efeito eficiente: embutido no clipe + keyframe vs layer/transição | `references/efeitos.md` |
| Títulos grandes/cards de editor sem quebrar o conteúdo | `references/titulos-e-cards.md` |
| Exportar e verificar (frame ≠ primeira versão) | `references/export.md` |
| Erro estranho (“Your text”, duplicado, cache) | `references/armadilhas.md` |

## Regras de ouro (as que custaram tempo)

- **Legenda que acende ≠ `captions_add` simples.** Sem `style.words` (tempo por palavra) + `wordLooks` (spoken amarelo / keyword vermelho / motion pop), tudo fica branco. O highlight por palavra **só** pega com os dois juntos — ver `references/legendas.md`.
- **Nunca restyleie legenda com `clip_update` “só trocando a cor”.** Patch parcial de título pode apagar `content`/`words` e virar “Your text”. Para corrigir: apague e recrie, ou envie `content` + `words` + `wordLooks` **juntos** na mesma chamada.
- **Efeito contínuo/zoom/pulse = no clipe, não em layer.** Layer solta = clip extra pra posicionar, cortar e desalinhar. Keyframe de `scale` faz o zoom sem trilha nova. Layer só quando o efeito precisa cobrir **vários cortes** num pedacinho só — ver `references/efeitos.md`.
- **Imagem vai em `videoEffects`; `filters` é áudio.** E `videoEffects`/`filters` são a **lista inteira**: leia a cadeia atual e **mescle**, nunca substitua às cegas. “Ok” sem readback não prova nada — releia `timeline_read` e compare o hash do `preview_frame` antes/depois (ver `references/armadilhas.md`).
- **Inventário completo antes de edição estrutural.** Inserir/mover/splitar/ripple/apagar exige inventário de TODOS os clips da timeline (projeção sem filtro ou `scripts/inventario_timeline.py`) e **mapa de impacto**: cada clip exatamente uma vez (MOVE / SPLIT+MOVE / EXTEND / KEEP / NEW), incluindo os que atravessam o ponto, os de span inteiro (logo/música) e layers/transições. Leitura focada (`--janela`/`--refs`) serve pra conferir trecho, nunca como inventário. Pós-edição: re-inventariar e reconciliar contagens por lane/kind — a fase 1 não congela sem mapa reconciliado (`references/leitura-timeline.md` §Inventário completo; gate em `references/fases.md`).
- **Cru padrão: scale 1,8 centralizado, sem efeito.** Só reenquadra (1,9–2,13) se o rosto sair do centro. Grade contínua é exceção com pedido explícito — C1–C6 não têm.
- **Salve antes de conferir frame final; feche antes de liberar pro usuário.** `preview_frame` pode servir cache da janela **ou voltar preto** (inclusive na timeline de referência): se vier preto, exporte MP4 de conferência e extraia frame com ffmpeg antes de mexer no enquadramento.
- **Uma chamada `captions_add` = uma lane.** Não repita a mesma lista em chamadas separadas: cada repetição clona as legendas e empilha camadas na mesma posição.

## Saída esperada

Reportar sempre: o que foi feito, o que falhou, o que foi pulado, caminhos (projeto/timeline), e o estado final do lock (**fechado e liberado para o editor**). Se algo ficar aberto por engano, diga explicitamente — o usuário precisa saber.
