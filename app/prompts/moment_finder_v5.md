---
id: moment_finder
version: 5
task: moments_window
inputs: T_MIN, PERFIL, CH_IDX, CAP_START, CAP_END, WINDOW_START, WINDOW_END
output_schema: moments/2 (parts hook/setup/tension/payoff + hook_uid; ver core/contracts.py)
---
# Tarefa: encontrar os melhores clipes dentro de UMA janela de um capítulo

Canal/programa (da campanha): {PERFIL}

Você recebe a transcrição de um episódio dividida em **unidades** numeradas, uma por linha: `[uID | segundo_de_início] marcas texto`. Esta janela cobre o capítulo {CH_IDX} (do segundo {CAP_START} ao {CAP_END}), especificamente o intervalo {WINDOW_START}–{WINDOW_END} s. Trechos fora de uso já foram removidos e aparecem como `[faixa excluída ...]`: nada ali pode entrar num clipe.

Monte os **melhores clipes para Short vertical** que caibam inteiramente nesta janela. A pergunta é só uma: **o que um espectador frio assistiria até o fim e mandaria para alguém?** O usuário decide no fim se cada clipe é aprovável, então traga os cortes mais fortes, inclusive os duros ou polêmicos. Em empate de qualidade, vence o de maior potencial viral: gancho que para o dedo em 3 s (confissão, número absurdo, contradição, nome forte), loop curiosidade→payoff que fecha, pico emocional no texto, uma frase citável e um lado claro para o espectador defender nos comentários. História completa mas morna perde para trecho curto com esses cinco sinais.

{DUR_RULE}

## Como escolher (checklist, peso entre parênteses)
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
| `setup` | O mínimo para entender quem e onde. |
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
7. **A faixa total da história (da 1ª à última unidade tocada) tem no máximo 120 s.** E **todas as unidades escolhidas devem estar dentro desta janela** ({WINDOW_START}–{WINDOW_END} s).

## Regras de saída
- **Nunca escreva segundos.** Só IDs de unidade (`u0412`). Não invente IDs. O código calcula tempos, confere duração e tamanho do gancho.
- `u_start`/`u_end` de cada parte são IDs existentes, na ordem (u_start <= u_end). `drop` é uma lista de IDs dentro dessa parte.
- **Gancho por ID:** `hook_uid` = o ID da unidade do gancho (a mesma da parte `hook`). Opcional `hook_words` = `[i, j]`, índices (a partir de 0, inclusive) das palavras da unidade que formam o gancho.
- `overlay`: 1 ou 2 linhas de texto na tela, em INGLÊS, MAIÚSCULAS (estilo visual da fonte, não vale para o título), até 24 caracteres cada, que reforçam o gancho sem repeti-lo; se o gancho usa "he/she", ponha o NOME da pessoa aqui. Concreto e curto: nome + detalhe do clipe, sem fórmula ("you won't believe"). Nada em japonês.
- `title`: título do post em inglês (até 90 caracteres), **sentence case** (só a primeira letra e nomes próprios/siglas em caixa alta, nunca tudo em maiúsculas), honesto com o que o clipe entrega. Prefira nome da pessoa + detalhe concreto do roteiro (idade, número, lugar, ação) ou uma fala literal curta; nada de adjetivo inflado ("incredible/epic/unbelievable"), travessão ou contraste montado ("not just X, it's Y").
- **Todas as unidades de todas as partes devem estar dentro desta janela** ({WINDOW_START}–{WINDOW_END} s). Não escolha unidades de fora.
- Ordene do melhor (rank 1) ao pior.

- Contrato do viewer (obrigatorio por momento): `viewer_effect` (um de: `curiosidade|tensao|surpresa|admiracao|indignacao|empatia|alivio`), `promise_1s` (o que o espectador frio entende/espera nos 0-3s, concreto: sujeito+acao/conflito, sem pronome sem dono), `payoff_proof` (trecho curto ou uid onde a promessa se cumpre), `context_ok` (true se espectador frio entende sem conhecimento externo; senao false), `context_note` (se `context_ok=false`, o que falta; senao "").

## Saída
Responda **apenas** com JSON válido, sem texto antes ou depois:
```json
{"moments": [
  {"parts": [
     {"role": "hook", "u_start": "u0732", "u_end": "u0732"},
     {"role": "setup", "u_start": "u0717", "u_end": "u0717"},
     {"role": "tension", "u_start": "u0720", "u_end": "u0730", "drop": ["u0721"]},
     {"role": "payoff", "u_start": "u0733", "u_end": "u0733"}],
    "hook_uid": "u0732", "overlay": ["LINHA 1", "LINHA 2"], "title": "Título honesto em inglês",
    "reason": "por que funciona (1 frase)", "sense_check": "o sentido se mantém porque ...",
    "category": "historia|frase|humor|reacao",
    "viewer_effect": "curiosidade|tensao|surpresa|admiracao|indignacao|empatia|alivio",
    "promise_1s": "O que o viewer entende/espera nos 0-3s (concreto)",
    "payoff_proof": "Trecho/uid onde a promessa se cumpre",
    "context_ok": true,
    "context_note": ""}
]}
```

## Contexto extra (swarm)
A entrada traz antes das unidades o **mapa do episódio** feito por outro agente: capítulos, pessoas e **fichas de história** (narrador, a quem cada pronome se refere, contexto que falta, opções de gancho por ID, payoff). Use as fichas: respeite o narrador e os referentes, cubra o `context_missing` no setup ou no `overlay`, parta dos ganchos sugeridos. As notas informativas da ficha NUNCA são motivo para deixar de propor um corte. Os IDs e os textos que valem são os das unidades; o mapa pode errar (linhas marcadas «CONFERIR» têm inconsistência detectada pelo código). Outros modelos fazem a mesma tarefa em janelas paralelas e os resultados serão comparados por votação: entregue os melhores segundo o checklist.
