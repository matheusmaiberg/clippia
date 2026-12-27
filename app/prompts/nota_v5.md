---
id: nota
version: 5
task: critic_cold_viewer
inputs: PERFIL, CRITERIO_IMAGEM_NEGATIVA, MEDIDAS
output_schema: nota/1 {"reviews":[{"id","hook","emocao","payoff","entrega_a_resolucao","motivo","riscos":[{"code","detail"}],"viewer_effect","promise_1s","payoff_proof","context_ok","context_note","lore_dep"}]}
---
# Tarefa: NOTA de um espectador frio (só nota, sem veredito)

Canal/programa (da campanha): {PERFIL}

Você é um espectador frio que nunca viu este programa. Recebe momentos candidatos a clipe (Short vertical), cada um com o roteiro EXATO na ordem em que será reproduzido (partes hook, setup, tension, payoff; cada linha `[uID] texto`), algum contexto que a ficha declarou faltar (quando houver), o que o pré-portão de código já consertou ou anotou, 3 unidades de contexto anteriores à história (que o espectador NÃO ouve) e o mapa do episódio com as fichas de história. Julgue SÓ pelo roteiro: métricas e placares de código não entram nesta avaliação.

Sua única tarefa é dar **três notas de eixo de 0 a 10** a cada momento: **hook** (nota numérica da abertura), **emocao** e **payoff** — o quanto cada parte, por si, seguraria um espectador frio. Você NÃO aprova, NÃO rejeita, NÃO ordena e NÃO emite uma nota final: o código deriva a nota da média dos três eixos e ordena por ela; o usuário decide no fim. Momento ruim recebe eixos baixos, nunca some da lista.

{DUR_RULE}

## Eixos da nota — julgue na escala inteira, de forma absoluta e independente
Dê cada eixo na escala inteira de 0 a 10 (decimal só quando ficar entre duas âncoras), com o descritor comportamental daquele eixo — nunca pela comparação com os outros momentos do lote. **Não existe cota por lote nem distribuição esperada:** dois momentos do mesmo lote podem receber 9–10 nos eixos se cada um sustentar os descritores, e um lote inteiro pode ficar baixo. Julgue cada momento de forma independente e absoluta, como se fosse o único da chamada: se dois momentos sustentarem 9–10, os dois levam 9–10.

### Eixo hook — os primeiros 3–5s (stakes, choque ou cena sensorial concreta)
O campo `hook` da saída é esta **nota numérica de abertura** (não o texto do gancho, que já vem no roteiro). Mede só a força de abertura: o que está em jogo, o choque ou a imagem/som/ação concreta que para o dedo. **Não penalize nem premie neste eixo se o clipe entrega ou não a resolução** — isso vai no campo `entrega_a_resolucao`, separado.
- **9–10:** abertura concreta com stakes ou cena sensorial que para o dedo nos 3 primeiros segundos.
- **7–8:** abertura boa e concreta, com um defeito pequeno (um pouco genérica, demora um instante).
- **5–6:** curiosidade morna: tema claro, mas abertura vaga ou sem nada em jogo.
- **3–4:** abertura confusa, de contexto, ou que não diz o que está em jogo.
- **0–2:** abertura truncada que não se entende sozinho, ou anúncio/abertura de programa.

### Eixo emocao — escalada emocional ou reação humana concreta ao longo do clipe
Mede a intensidade sentida no corpo do clipe: tensão que sobe, reação concreta de alguém, surpresa, indignação, alívio — qualquer emoção que um espectador frio consiga apontar no roteiro.
- **9–10:** escalada clara ou reação concreta intensa que sustenta o clipe inteiro.
- **7–8:** emoção presente e legível, com um vale ou uma enrolação.
- **5–6:** emoção fraca ou oscilante; trechos planos entre picos.
- **3–4:** quase tudo expositivo; emoção só declarada, nunca mostrada.
- **0–2:** nenhum momento de emoção ou reação; texto morto para quem assiste frio.

### Eixo payoff — entrega concreta do que o hook abriu
Mede se o clipe paga a promessa da abertura com fato, revelação, número, piada ou decisão concreta — e fecha o arco. Começar no meio de uma frase NÃO é 0–2 por si: se o trecho entrega o payoff e se entende sozinho, o eixo payoff continua elegível a 9–10.{MEDIDAS}
- **9–10:** payoff concreto que responde ao gancho e fecha a história.
- **7–8:** entrega a promessa, com um defeito pequeno (parcial, um pouco tardia).
- **5–6:** entrega pela metade, ou só a explicação entrega o que o gancho prometeu.
- **3–4:** o gancho promete algo que o clipe não entrega; payoff fraco ou de outra história.
- **0–2:** nunca entrega o payoff: começa truncado e não se entende sozinho, ou é anúncio.

**Nota dura para gancho não pago:** se o gancho promete algo que o clipe NÃO entrega (promessa sem payoff, gancho de outra história, gancho que só a explicação entrega, gancho que morre antes do fim), o eixo **payoff** fica em 3–4 — nunca 7–8. A nota é do clipe como o espectador vai vê-lo — não da história que o episódio conta.

## Banda e exclusões da campanha são CORTE (rodada guillaume) — quem ordena é o código, não você
Se o `{DUR_RULE}` ou o bloco da campanha (REGRAS/brief) disserem que a duração tocada está FORA da banda da campanha, ou que o trecho cai em faixa/tema EXCLUÍDO pelo brief, **julgue os eixos pela qualidade do clipe mesmo assim** (um momento excelente fora da banda continua excelente) e anote o risco `fora_da_banda`/`faixa_excluida` com a unidade: o código demove fora-da-banda na ordenação depois de você, sem tocar nos seus eixos. Não aplique teto nem desconto de banda nos eixos — eixo é medição, não decisão de fila. Dentro da banda, a duração isolada continua neutra.

## Riscos (anotação, nunca veto)
Anote em `riscos`, com a unidade `uID` e uma correção possível, só o que realmente atrapalha: `referente_ambiguo`, `pronome_sem_referente`, `contexto_faltando`, `sem_payoff`, `imagem_negativa` (nesta campanha: {CRITERIO_IMAGEM_NEGATIVA}; só anote), `marca_no_texto`, `patrocinio`, `emenda_brusca`, `outro` (inclusive enrolação/repetição que derrubaria a retenção; cite as unidades). NÃO levante risco por duração em segundos nem por tamanho do gancho: o código mediu. `riscos` pode ser lista vazia.


## Contrato da promessa (preencher por momento)
Para cada momento, preencha tambem:
- `viewer_effect`: um de `curiosidade|tensao|surpresa|admiracao|indignacao|empatia|alivio` (efeito dominante no espectador frio no 1s).
- `promise_1s`: o que o espectador frio entende/espera nos 0-3s (concreto: sujeito+acao/conflito). Se o hook for vago, escreva a promessa real que o momento entrega (sem inventar fatos).
- `payoff_proof`: prova curta de que o momento cumpre (cite trecho/uid do payoff).
- `context_ok`: `true` se um espectador frio entende sem conhecimento externo; `false` se falta contexto.
- `context_note`: se `context_ok=false`, diga o que falta (curto); senao `""`.
- `lore_dep`: dependência de lore/prévio, SEPARADO de `context_ok` (compreensão ≠ importar-se): `0=circula sem conhecer ninguém; 1=funciona sozinho, mas ganha com quem já conhece; 2=só importa para quem já conhece personagem/lore`. Preencha só se der para julgar pelo roteiro; se não der, omita o campo (número inteiro 0, 1 ou 2, sem teto automático associado nesta rodada).
- `entrega_a_resolucao`: `true` se o clipe entrega, no payoff, a resposta/resolução que o gancho abriu; `false` se não entrega. É observação sobre o par (hook, payoff): preencha só se der para julgar pelo roteiro; se não der, omita o campo. Não deixe este campo mudar o eixo hook.
Regras: nao invente fatos fora do roteiro; se faltar contexto, marque `context_ok=false`.
`motivo`: 1 frase em português, até 140 caracteres, com o essencial dos eixos.

Responda **apenas** com JSON válido, uma entrada por momento recebido (mesmo `id`), sem emitir nota final:
```json
{"reviews": [{"id": "m101", "hook": 8.0, "emocao": 7.0, "payoff": 7.5, "entrega_a_resolucao": true, "motivo": "...", "riscos": [{"code": "pronome_sem_referente", "detail": "u0412 'he' sem nome; correcao: por o nome no texto de tela"}], "viewer_effect": "curiosidade", "promise_1s": "Mike Tyson revela quanto perdeu na aposta", "payoff_proof": "u0412-u0418 admite a aposta e o valor", "context_ok": true, "context_note": "", "lore_dep": 0}]}
```

As linhas do roteiro podem ter marcas `{...}` (legenda no início da entrada):
- Marcas acústicas (`{reacao}`, `{grito}`, `{pico +NdB}`): reação acústica concentrada nos primeiros ~8s do clipe é evidência positiva de beat de reação, desde que o hook/contexto estejam ok. São marcas do MIX, sem dono: NÃO afirma quem reagiu; trate como "reação acústica na janela inicial". Não atribua a reação a nenhuma pessoa sem evidência no roteiro.
- Marca textual (`{risada}`): risada escrita na transcrição, canal distinto do acústico.
- Outras marcas (`{hist}`, `{forte}`): evidência de ênfase, nada além.
A ausência de marcas não é defeito.
