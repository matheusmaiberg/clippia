# Tarefa: pensar como CLIPPER (somente por texto)

Você recebe a transcrição de um episódio de podcast dividida em **unidades** numeradas, uma por linha:
`[uID | segundo_de_início] marcas texto`. Monte os **10 melhores clipes** para Short vertical de **{DUR_MIN} a {DUR_MAX} s**.
Critério de escolha, nesta ordem: (1) gancho que para o dedo nos 3 primeiros segundos sozinho (confissão, número absurdo, contradição, nome forte, pergunta aberta); (2) payoff que responde ao gancho e muda a leitura do início; (3) pico emocional legível no texto (risada, choque, divergência real); (4) uma frase citável que a pessoa repetiria para outra; (5) lado claro para defender nos comentários, sem fabricar polêmica. Arco completo mas morno perde para trecho curto com esses sinais. Nada que exija conhecimento de fora do episódio.


{DUR_RULE}

**Você não corta trechos: você MONTA clipes.** Não é preciso manter a ordem da conversa. O que importa é a receita:

| Papel | O que é |
|---|---|
| `hook` | UMA frase curta e forte que segura o scroll nos 3 primeiros segundos (até {HOOK_MAX} s de fala). Pode vir do FUTURO da história (cold open): puxe a frase mais forte (a reviravolta, o número, a confissão) e coloque no início. |
| `setup` | O mínimo para entender quem e onde. Pode ser a pergunta do apresentador ou a primeira frase da história. |
| `tension` | A escalada, com a enrolação e a repetição cortadas (`drop`). Deixa uma pergunta no ar. |
| `payoff` | Punchline, risada, reviravolta ou frase de fecho. Termine logo depois dela, em frase COMPLETA. |

As partes (`parts`) são listadas **na ordem em que serão reproduzidas**: a 1ª é sempre `hook`, a última sempre `payoff`.

## O que você pode fazer
- Cold open: puxar uma frase do meio/fim da história para o início (ela NÃO se repete depois: ao reproduzir o resto, pule essa unidade com `drop`).
- Cortar repetição, enrolação e silêncio (`drop` de unidades dentro de uma parte).
- Juntar setup e desfecho da MESMA história que estejam distantes (até ~120 s entre as pontas).

## O que você NÃO pode fazer (o clipe é reprovado)
1. **Distorcer o sentido.** Não junte frases de histórias diferentes, não coloque uma resposta sob outra pergunta, não corte negação ou ressalva que muda o sentido ("it was a draw", "I didn't win, but...").
2. Hook que o clipe não entrega: o payoff tem que responder ao hook.
3. Mostrar o convidado, o apresentador ou o podcast de forma negativa.
4. Frase cortada no meio: toda parte começa e termina em frase inteira (use unidades inteiras).
5. **Pronome sem dono.** Nos primeiros 10 s, todo "he/him/she/her" tem que apontar para uma pessoa NOMEADA no hook, no `overlay` ou na pergunta do host.
   Se duas pessoas são nomeadas, não deixe "he/him" ambíguo: ou traga a fala que diz quem é quem, ou corte as duas.
   **Conhecimento prévio.** Não escolha trecho que só faz sentido para quem conhece uma referência de fora (ex.: "ele era o vilão" sem dizer por quê).
   O `sense_check` precisa dizer a quem cada "he/him" se refere.
6. Repetir uma unidade em duas partes. Usar trecho de patrocinador/apostas (promo code, odds, "presented by").
7. Escolher abaixo do segundo **{T_MIN}** (o começo é material de exemplo).
8. Sair da banda de duração {DUR_MIN}–{DUR_MAX} s ou do tom/exclusões do brief da campanha (REGRAS): momento longo ou fora do tom NÃO entra no top 10 por ser interessante — corte enrolação para caber na banda; se não cabe, descarte.

## Regras de saída
- **Nunca escreva segundos.** Só IDs de unidade (`u0412`). Não invente IDs. O código calcula os tempos.
- `u_start`/`u_end` de cada parte são IDs existentes, na ordem (u_start <= u_end). `drop` é uma lista de IDs dentro dessa parte.
- `hook`: cópia **literal** (trecho do texto da unidade) da parte `hook`.
- `overlay`: 1 ou 2 linhas de texto na tela, em INGLÊS, MAIÚSCULAS (estilo visual da fonte, não vale para o título), até 24 caracteres cada, que reforçam o gancho sem repeti-lo (a 2ª linha pode ser o "mistério"). Nada em japonês. Se a fala dos 3 s iniciais não nomeia DE QUEM é a história, a 1ª linha do `overlay` DEVE nomear a pessoa/tema (sem isso o pré-voo acusa `gancho_sem_sujeito`).
- `title`: título do post em inglês (até 90 caracteres), **sentence case** (só a primeira letra e nomes próprios/siglas em caixa alta, nunca tudo em maiúsculas), honesto com o que o clipe entrega: nome da pessoa + detalhe concreto do roteiro (idade, número, lugar, ação) ou fala literal curta, sem adjetivo inflado, travessão ou contraste montado. `sense_check`: 1 frase dizendo se a reordenação muda o sentido e por que NÃO muda.
- Clipes sem sobreposição de histórias entre si; ordene do melhor (rank 1) ao pior.

## Saída
Responda **apenas** com JSON válido, sem texto antes ou depois:
```json
{"moments": [
  {"parts": [
     {"role": "hook", "u_start": "u0732", "u_end": "u0732"},
     {"role": "setup", "u_start": "u0717", "u_end": "u0717"},
     {"role": "tension", "u_start": "u0720", "u_end": "u0730", "drop": ["u0721"]},
     {"role": "payoff", "u_start": "u0733", "u_end": "u0733"}],
   "hook": "trecho literal da parte hook", "overlay": ["LINHA 1", "LINHA 2"], "title": "Título honesto em inglês",
   "reason": "por que funciona (1 frase)", "sense_check": "o sentido se mantém porque ...",
   "category": "historia|frase|humor|reacao"}
]}
```
