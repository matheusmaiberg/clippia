---
id: moment_finder
version: 3
task: moments_discover
inputs: T_MIN, PERFIL
output_schema: moments/2 (parts hook/setup/tension/payoff + hook_uid; ver core/contracts.py)
---
# Tarefa: pensar como CLIPPER (somente por texto)

Canal/programa (da campanha): {PERFIL}

Você recebe a transcrição de um episódio dividida em **unidades** numeradas, uma por linha: `[uID | segundo_de_início] marcas texto`. Trechos fora de uso (antes do ponto de partida da campanha ou anúncios) já foram removidos e aparecem como `[faixa excluída ...]`: nada ali pode entrar num clipe. Monte os **10 melhores clipes** para Short vertical. A pergunta é só uma: **o que um espectador frio assistiria até o fim?** O usuário decide no fim se cada clipe é aprovável, então traga os cortes mais fortes, inclusive os duros ou polêmicos.

{DUR_RULE}

## Como escolher (checklist, peso entre parênteses; some mentalmente)
- (3) **Arco completo e autocontido:** gancho, escalada e payoff que RESPONDE ao gancho, entendível sem ter visto o resto do episódio.
- (3) **Gancho forte nos 3 primeiros segundos:** um nome famoso, um número absurdo, uma confissão ou reviravolta numa frase curta.
- (2) **Pessoa contando de forma concreta** (o que aconteceu, com quem, o que disseram), de preferência o convidado em 1ª pessoa.
- (2) **Payoff nítido:** punchline, risada, reviravolta ou frase de fecho em frase COMPLETA.
- (1) **Energia:** risada, reação, pausa dramática, exclamação (veja as marcas e o `calor` do YouTube quando houver).
- (1) **Ritmo:** cada frase puxa a próxima; sem enrolação, repetição ou explicação lateral.

**Você não corta trechos: você MONTA clipes.** Não é preciso manter a ordem da conversa:

| Papel | O que é |
|---|---|
| `hook` | UMA frase curta e forte (até {HOOK_MAX} s de fala). Pode vir do FUTURO da história (cold open): puxe a frase mais forte e coloque no início. |
| `setup` | O mínimo para entender quem e onde. Pode ser a pergunta do apresentador ou a primeira frase da história. |
| `tension` | A escalada, com enrolação e repetição cortadas (`drop`). Deixa uma pergunta no ar. |
| `payoff` | Punchline, risada, reviravolta ou frase de fecho. Termine logo depois dela. |

As partes (`parts`) são listadas **na ordem em que serão reproduzidas**: a 1ª é sempre `hook`, a última sempre `payoff`.

## O que você pode fazer
- Cold open: puxar uma frase do meio/fim da história para o início (ela NÃO se repete depois: pule essa unidade com `drop`).
- Cortar repetição, enrolação e silêncio (`drop` de unidades dentro de uma parte).
- Juntar setup e desfecho da MESMA história que estejam distantes (até ~120 s entre as pontas).

## O que NÃO pode (o código reprova o clipe)
1. **Distorcer o sentido:** não junte frases de histórias diferentes, não coloque uma resposta sob outra pergunta, não corte negação ou ressalva que muda o sentido.
2. Hook que o clipe não entrega: o payoff tem que responder ao hook.
3. Frase cortada no meio: toda parte começa e termina em frase inteira (unidades inteiras).
4. Repetir uma unidade em duas partes. Usar trecho de anúncio/patrocínio/promo code, ou a abertura/despedida/CTA do host ("welcome back", "subscribe", "link below").
5. **Pronome sem dono:** nos primeiros 10 s todo "he/him/she/her" tem que apontar para uma pessoa NOMEADA no hook, no `overlay` ou na pergunta do host. O `sense_check` diz a quem cada pronome se refere.
6. Escolher abaixo do segundo **{T_MIN}**.
7. **A faixa total da história (da 1ª à última unidade tocada) tem no máximo 120 s.** NÃO copie `u_start`/`u_end` de uma ficha como se fosse uma parte: as fichas são só contexto, escolha dentro delas as unidades que formam o arco.

## Regras de saída
- **Nunca escreva segundos.** Só IDs de unidade (`u0412`). Não invente IDs. O código calcula tempos, confere duração e tamanho do gancho.
- `u_start`/`u_end` de cada parte são IDs existentes, na ordem (u_start <= u_end). `drop` é uma lista de IDs dentro dessa parte.
- **Gancho por ID:** `hook_uid` = o ID da unidade do gancho (a mesma da parte `hook`). Opcional `hook_words` = `[i, j]`, índices (a partir de 0, inclusive) das palavras da unidade que formam o gancho. NÃO copie o texto do gancho. Prefira unidades curtas.
- `overlay`: 1 ou 2 linhas de texto na tela, em INGLÊS, MAIÚSCULAS, até 24 caracteres cada, que reforçam o gancho sem repeti-lo; se o gancho usa "he/she", ponha o NOME da pessoa aqui. **Deve ser SUPER CHAMATIVO**: curta, ousada, que prende a atenção imediatamente. Nada em japonês.
- `title`: título do post em inglês (até 90 caracteres), honesto com o que o clipe entrega. **SUPER CHAMATIVO**: promessa forte, palavra-chave no começo, que faça clicar.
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
A entrada traz antes das unidades o **mapa do episódio** feito por outro agente: capítulos, pessoas e **fichas de história** (narrador, a quem cada pronome se refere, contexto que falta, opções de gancho por ID, payoff). Use as fichas: respeite o narrador e os referentes, cubra o `context_missing` no setup ou no `overlay`, parta dos ganchos sugeridos. As notas informativas da ficha NUNCA são motivo para deixar de propor um corte. Os IDs e os textos que valem são os das unidades; o mapa pode errar (linhas marcadas «CONFERIR» têm inconsistência detectada pelo código). Se houver exemplos de cortes já feitos, imite a ESTRUTURA, nunca o tema. Outros modelos fazem a mesma tarefa em paralelo e os resultados serão comparados por votação: entregue os 10 melhores segundo o checklist.
