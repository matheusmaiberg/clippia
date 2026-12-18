# Títulos que geram emoção (cadeia de decisão)

Referência para escrever títulos de clipe (Shorts/Reels/YouTube) que façam a pessoa sentir algo e clicar. O objetivo é transformar intuição em critérios explícitos que caibam num prompt.

> Nome: "cadeia de decisão" (não "chain-of-thought" do modelo). É um checklist de decisões de copy, não um pedido para o modelo expor raciocínio interno.

## Exemplo-base (Mike Tyson / Double Coverage)

Trecho (payoff real):
> "Boxing is not all about becoming a world champion... You become a world champion in life. Not necessarily in the ring with a belt. This is about making you a champion in life."

Título forte:
**`The belt never made Mike Tyson a champion`**

Por que funcionou:
- **Símbolo concreto**: "belt" (objeto visível) em vez de "winning/success" abstrato.
- **Subversão**: nega a crença óbvia (cinturão = campeão) na voz de quem tem autoridade para negar.
- **Autoridade embutida**: "Mike Tyson" carrega prova; o título não precisa explicar.
- **Curiosidade aberta**: se não foi o cinturão, o que fez dele campeão? O clipe responde.
- **Emoção**: surpresa + respeito + reflexão.
- **Curto e legível**: 8 palavras, uma ideia, leitura de 1 segundo.
- **Fiel ao payoff**: promete exatamente o que o clipe entrega (sem isca falsa).

Contraponto (mais fraco): "This Mike Tyson lesson hits harder than a knockout" — hype genérico; promete impacto agressivo, mas o trecho é reflexivo (quebra de expectativa).

## Cadeia de decisão (rodar antes de escrever)

1. **Payoff real** — qual é a ideia que fecha o clipe? (não o assunto; o *turno*.)
2. **Crença óbvia** — o que o público assume sobre isso? (ex.: campeão = cinturão).
3. **Conflito** — como o payoff bate nessa crença? (nega, inverte, revela custo, expõe contradição).
4. **Imagem concreta** — qual objeto/cena/pessoa carrega a ideia? (cinturão, ringue, nocaute, contrato...).
5. **Emoção-alvo** — escolher 1-2: surpresa, admiração, identificação, indignação, curiosidade, esperança, alívio.
6. **Promessa honesta** — o clipe entrega essa resposta? Se não, reduzir a promessa.
7. **Forma** — 6–12 palavras, sujeito claro, verbo forte, sem adjetivo vazio.

## Padrões que puxam emoção (escolher 1)

| Padrão | Fórmula | Emoção | Exemplo |
|---|---|---|---|
| Subversão | `[símbolo óbvio] never made [autoridade] a [resultado esperado]` | surpresa + respeito | The belt never made Mike Tyson a champion |
| Identidade | `[autoridade]: [verdade humana simples]` | identificação + esperança | Mike Tyson: boxing is about becoming a champion in life |
| Pergunta aberta | `What [autoridade] thinks a real [X] is` | curiosidade + admiração | What Mike Tyson thinks a real champion is |
| Custo oculto | `What [X] really cost [autoridade]` | choque + empatia | (usar quando o payoff é sacrifício) |
| Regra quebrada | `[autoridade] on why [crença comum] is wrong` | curiosidade + tensão | (usar quando há negação explícita) |

## Anti-padrões

- **Hype vazio**: "INSANE", "you won't believe", "shocking" — promessa genérica que o trecho não sustenta.
- **Abstrato no lugar do concreto**: "what winning really means" é mais fraco que "the belt never made...".
- **Resumo sem tensão**: descreve o assunto, não o turno ("Mike Tyson talks about boxing").
- **Isca desconectada do payoff**: emoção forte no título, resposta fraca/ausente no clipe.
- **Dois ganchos em uma frase**; título longo; pergunta que o próprio título já responde.

## Prompt reutilizável (copiar/colar)

```text
Você escreve títulos para clipes curtos (YouTube Shorts/Reels). Gere 5 títulos.

Contexto
- Falante/autoridade: {SPEAKER}
- Trecho (transcrição): {TRECHO}
- Payoff (a ideia que fecha o clipe): {PAYOFF}
- Público: {PUBLICO}
- Plataforma/campanha: {CAMPANHA}
- Restrições: {RESTRICOES} (idioma, marcas proibidas, o que não pode prometer; hashtag vai na legenda, não no título)

Antes de escrever, decida (internamente):
1. Qual é a crença óbvia do público sobre esse assunto?
2. Como o payoff contradiz, inverte ou revela essa crença?
3. Qual imagem concreta (objeto/cena) carrega essa ideia?
4. Qual emoção principal o título deve gerar? (escolha 1: surpresa, admiração, identificação, indignação, curiosidade, esperança)
5. O clipe entrega essa promessa?

Regras de saída
- 6 a 12 palavras por título.
- Pelo menos 2 títulos com subversão (negam a crença óbvia).
- Pelo menos 1 título com imagem concreta.
- Sem hype vazio ("insane", "you won't believe", "shocking").
- Sem resumo genérico; o título deve conter o turno do payoff, não só o assunto.
- Fidelidade: não prometa o que o trecho não diz.
- Retorne por título: texto + (emoção-alvo) + (1 linha de por que funciona).
```

## Checklist rápido (passa/falha)

- [ ] Diz o *turno*, não só o assunto.
- [ ] Tem imagem concreta ou contradição clara.
- [ ] Gera 1 emoção identificável.
- [ ] A resposta está dentro do clipe.
- [ ] Dá para ler em 1 segundo.
- [ ] Sem hype vazio / sem clickbait falso.
- [ ] Respeita restrições da campanha (idioma, marcas, claims; #DoubleCoverage vai na legenda quando a campanha exigir).

## Notas de uso

- O título compete com o scroll: clareza > esperteza.
- Autoridade (quem fala) é parte do título quando a pessoa é reconhecível.
- Para campanhas Double Coverage: manter texto em inglês; não usar imagem negativa do convidado; `#DoubleCoverage` é obrigatório na legenda/caption (não é requisito do texto do título). Ver `documentos/REGRAS.md` / `campanha.yaml` da campanha.
- Validar contra o payoff do clipe (pré-voo/clip-score) antes de postar.