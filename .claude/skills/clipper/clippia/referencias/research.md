# Research — busca total de momento (interna + externa)

Fonte única do processo descrito em `docs/prds/busca-total/prd.md`. Uso: achar micro-momentos de 3–5 s que os clippers **não** estão usando, para emendar em clipes dos episódios.

## Fluxo (uma palavra → mapa completo)

```
palavra
 ├─ interna: grep units/SRT/manifestos locais (campanhas em settings/*.yaml)
 └─ externa: subagente Gemini/YouTube (pesquisa, sem baixar nada)
→ relatório: hits internos | hits externos (usado×não usado) | par sugerido (gancho/ponte/payoff)
```

## Pesquisa externa (prompt-mestre do subagente)

```
Reaproveite este formato: links com views, timestamps exatos, frase em inglês, fato vs rumor.
Foque em micro-momentos de 3 a 5 segundos sobre <PALAVRA> nos episódios Double Coverage.
1) TODAS as falas curtas (3-5s): quem falou, link, timestamp exato, frase exata em inglês.
2) Quais clippers JÁ usam (views/canal/título/link) e quais NÃO estão em nenhum Short indexado — priorize os não usados.
3) Para cada não usado: função no Short (gancho de abertura, reação/payoff, ponte, fechamento).
   Sugira um par: micro-momento externo + momento interno que conversam.
Ordene por potencial de comentário. Marque fato confirmado vs rumor. Sem fonte, diga "não encontrado" — nunca invente timestamp.
```

## Revisão por subagente (obrigatória antes de entregar)

Depois de montar/editar um clipe, rode **um subagente revisor independente** (não o mesmo que executou) com a timeline aberta em modo leitura. Ele confere, com evidência:

1. **Padrão das referências:** scale dos crus = 1,8 centralizado (só muda com reenquadramento justificado); sem efeito/grade inventada que as outras timelines não têm.
2. **Texto de tela:** card Editor não cobre a punchline; legenda não estoura a largura nem cobre a logo; inglês, sem marca.
3. **Áudio:** música sob a fala audível; sem gap de silêncio no corte.
4. **Arquivo, não preview:** se o `preview_frame` vier preto, exige export + frame extraído com ffmpeg — preview preto não reprova nem aprova sozinho.

O revisor devolve só a lista de desvios (campo, valor esperado × valor achado). Se houver desvio, corrige e reexporta; se não houver, entrega. Registrado em 20/12/2026 após a C8 (escala 3,16 + grade copiada da C7 + preview preto tratado como erro de vídeo).

## Regras

- Externo nunca inventa timestamp; sem link, é “não encontrado”.
- Micro-momento de 3–5 s é **emenda** (gancho/ponte/payoff), não Short solo (banda atual 15–25 s).
- Interna é determinística e sem rede; falha externa não derruba a interna.
- Nomes próprios sofrem erro de transcrição (ex.: “Jayo Batay” = Opetaia); conferir no áudio antes de citar no texto de tela.

## Exemplo provado — Opetaia (2026-12-20, Gemini)

Saturado (não repetir): David 9:48–9:53 “I want Opetaia first, Usyk second, Beterbiev third” — já em ≥5 Shorts (705k views no maior).

Não usados (oceano azul):
- Jake 15:52–15:57 — “their other biggest fighter, Jai Opetaia… similar fate to Conor Benn” → gancho polêmico.
- David 12:43–12:48 — “doors open… Usyk, Jai Opetaia, Beterbiev” → ponte.
- Jake 3:05–3:09 — Glanton (ex-rival do Opetaia) no camp → credibilidade.
- Zach 28:12–28:16 — ponte Jake-vs-Joshua → corrida do David → fechamento.

Par sugerido (12–15 s): David 12:43 (ponte) → Jake 15:52 (payoff) → Jake 16:04 “best fighter in the world” (fecho). Texto de tela em inglês, sem marca.
