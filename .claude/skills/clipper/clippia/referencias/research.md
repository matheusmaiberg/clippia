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

Depois de montar/editar um clipe, quem encomendou a montagem dispara **um subagente revisor independente** (sessão separada da que executou — neste sistema, ferramenta `subagent`, agent `general`). **Quem executou não dispara o próprio revisor nem se auto-revisa:** entrega as evidências ao controlador, e o controlador dispara a revisão. O revisor é **read-only: nunca edita** (lock único do projeto) — devolve veredito por item; quem corrige é o executor, com reexport de conferência e nova evidência dos itens FAIL.

Evidência mínima que o executor entrega ao revisor (sem reabrir o projeto): projeção filtrada pós-save (`leitura-timeline.md`), os 3 frames extraídos do MP4 de conferência/instantes-chave, saída do `ffprobe` mínimo (`export.md`) e, havendo legendas por script, os metadados do plano (fallback/`cortada` declarados). Se o revisor precisar abrir o projeto, só em modo leitura, e fecha sem salvar.

### Checklist do revisor — 6 itens binários (PASS/FAIL, sem “quase”)

| # | Item (binário) | PASS = | FAIL = | Evidência exigida por item |
|---|---|---|---|---|
| 1 | **Enquadramento** | crus com **scale 1,8** centralizado; scale diferente (1,9–2,13) só com reenquadramento justificado registrado (rosto do falante fora do centro) | scale inventado (ex.: 3,16), `clip_frame fill` em cru, rosto cortado sem justificativa | projeção (`scale`/`picture.scale` por cru) **e** frame do MP4 em instante de cada cru reenquadrado |
| 2 | **Efeito fora do padrão** | `videoEffects` **vazio** nos crus (maioria C1–C6); grade `concat.adjust` só com pedido explícito registrado (exceção C7); layer curta de beat/transição ok | grade/efeito contínuo inventado, efeito duplicado por layer | projeção `effects[]` por cru **e** frames do MP4 (visual bate com o declarado) |
| 3 | **Legenda acendendo** | `words` + `wordLooks` juntos no estilo; palavra falada **amarela**, keyword **vermelha** quando falada; bloco 1–3 palavras, keyword abre bloco, fallback declarado no plano | tudo branco, “Your text”, bloco estourando a largura | frame do MP4 em instante de palavra comum **e** (havendo keyword falada) em instante de keyword; metadados do plano se gerado por script |
| 4 | **Card × legenda sem colisão** | card Editor legível no topo sem cobrir a punchline; legenda embaixo (`offsetY` do perfil), sem disputar a faixa do card nem cobrir a logo; texto de tela em inglês, sem marca | card sobre punchline, legenda sobre o card/logo, legenda estourada | frame(s) do MP4 nos instantes do card (com legenda ativa no mesmo instante, se houver) |
| 5 | **Áudio presente sem gap** | stream de áudio no arquivo; crus colados na timeline sem buraco de silêncio no corte; música sob a fala audível | sem stream de áudio, gap entre crus, silêncio no corte | `ffprobe` (stream `codec_type=audio`) **e** projeção (start/end dos crus/audio sem lacuna) |
| 6 | **Formato, duração, fim seco** | **1080×1920**, fps da timeline, codec/duração do arquivo conferidos no `ffprobe`; duração ≈ timeline (±0,5 s); **fim seco**, sem cauda de silêncio | horizontal, fps errado, duração divergente, cauda silenciosa | saída do `ffprobe` mínimo **e** frame do MP4 no instante final |

Regras do revisor:

- **Arquivo, não preview:** veredito sai dos frames do **MP4** (conferência ou final). `preview_frame` preto/cache/hash igual **não aprova nem reprova** — item sem frame do MP4 = FAIL por falta de evidência (ver árvore em `export.md`).
- Saída = tabela `item | PASS/FAIL | esperado × achado (com a evidência: frame/instante, campo da projeção, linha do ffprobe)`. Só a lista de desvios; sem sugestão de edição passo a passo.
- Havendo FAIL: executor corrige → novo export de conferência → revisor re-julga **só os itens FAIL** com a nova evidência. Sem FAIL nos 6, entrega.
- Registrado em 20/12/2026 após a C8 (escala 3,16 + grade copiada da C7 + preview preto tratado como erro de vídeo).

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
