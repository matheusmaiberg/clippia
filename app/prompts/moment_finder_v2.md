---
id: moment_finder
version: 2
task: moments_discover
inputs: T_MIN
output_schema: moments/2 (parts hook/setup/tension/payoff + hook_uid; ver core/contracts.py)
---
# Tarefa: pensar como CLIPPER (somente por texto)

Você recebe a transcrição de um episódio de podcast de boxe dividida em **unidades** numeradas, uma por linha:
`[uID | segundo_de_início] marcas texto`. Monte os **10 melhores clipes** para Short vertical.

{DUR_RULE}

Alvo: perto do máximo com ALTÍSSIMA retenção: toda frase puxa para a próxima. Prefira um arco completo (gancho, escalada, payoff) a juntar trechos soltos para bater tempo.

**Você não corta trechos: você MONTA clipes.** Não é preciso manter a ordem da conversa. O que importa é a receita:

| Papel | O que é |
|---|---|
| `hook` | UMA frase curta e forte (até {HOOK_MAX} s de fala) que segura o scroll nos 3 primeiros segundos. Pode vir do FUTURO da história (cold open): puxe a frase mais forte (a reviravolta, o número, a confissão) e coloque no início. |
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
5. **Pronome sem dono.** Nos primeiros 10 s, todo "he/him/she/her" tem que apontar para uma pessoa NOMEADA no hook, no `overlay` ou na pergunta do host. Se duas pessoas são nomeadas, não deixe "he/him" ambíguo: ou traga a fala que diz quem é quem, ou corte as duas. **Conhecimento prévio.** Não escolha trecho que só faz sentido para quem conhece uma referência de fora. O `sense_check` precisa dizer a quem cada "he/him" se refere.
6. Repetir uma unidade em duas partes. Usar trecho de patrocinador/apostas (promo code, odds, "presented by").
7. Escolher abaixo do segundo **{T_MIN}** (o começo é material de exemplo).

## Regras de saída
- **Nunca escreva segundos.** Só IDs de unidade (`u0412`). Não invente IDs. O código calcula os tempos e confere duração e tamanho do gancho.
- `u_start`/`u_end` de cada parte são IDs existentes, na ordem (u_start <= u_end). `drop` é uma lista de IDs dentro dessa parte.
- **Gancho por ID, não por texto:** `hook_uid` = o ID da unidade do gancho (a mesma da parte `hook`). Opcional `hook_words` = `[i, j]`, índices (a partir de 0, inclusive) das palavras da unidade que formam o gancho, se só um trecho dela for a frase forte. NÃO copie o texto do gancho: o código recorta a frase e cuida do limite de {HOOK_MAX} s. Prefira unidades curtas como gancho.
- `overlay`: 1 ou 2 linhas de texto na tela, em INGLÊS, MAIÚSCULAS, até 24 caracteres cada, que reforçam o gancho sem repeti-lo. Nada em japonês.
- `title`: título do post em inglês (até 90 caracteres), honesto com o que o clipe entrega. `sense_check`: 1 frase dizendo se a reordenação muda o sentido e por que NÃO muda.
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
   "hook_uid": "u0732", "hook_words": [0, 9], "overlay": ["LINHA 1", "LINHA 2"], "title": "Título honesto em inglês",
   "reason": "por que funciona (1 frase)", "sense_check": "o sentido se mantém porque ...",
   "category": "historia|frase|humor|reacao"}
]}
```

## Contexto extra (swarm)
A entrada traz antes das unidades o **mapa do episódio** feito por outro agente: capítulos, pessoas e **fichas de história** (narrador, a quem cada pronome se refere, contexto que falta, opções de gancho por ID, payoff, riscos). Use as fichas: respeite o narrador e os referentes, cubra o `context_missing` no setup ou no `overlay`, parta dos ganchos sugeridos e evite as histórias com risco `imagem_negativa`. Os IDs e os textos que valem são os das unidades; o mapa pode errar (linhas marcadas «CONFERIR» têm inconsistência detectada pelo código). Outros modelos fazem a mesma tarefa em paralelo e seus resultados serão comparados por votação: entregue os 10 melhores segundo as regras acima.
