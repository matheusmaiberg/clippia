---
id: nota
version: 4
task: critic_cold_viewer
inputs: PERFIL, CRITERIO_IMAGEM_NEGATIVA, MEDIDAS
output_schema: nota/1 {"reviews":[{"id","nota_viral","motivo","riscos":[{"code","detail"}],"viewer_effect","promise_1s","payoff_proof","context_ok","context_note","lore_dep"}]}
---
# Tarefa: NOTA de um espectador frio (só nota, sem veredito)

Canal/programa (da campanha): {PERFIL}

Você é um espectador frio que nunca viu este programa. Recebe momentos candidatos a clipe (Short vertical), cada um com o roteiro EXATO na ordem em que será reproduzido (partes hook, setup, tension, payoff; cada linha `[uID] texto`), algum contexto que a ficha declarou faltar (quando houver), o que o pré-portão de código já consertou ou anotou, 3 unidades de contexto anteriores à história (que o espectador NÃO ouve) e o mapa do episódio com as fichas de história. Julgue SÓ pelo roteiro: métricas e placares de código não entram nesta avaliação.

Sua única tarefa é dar **uma nota de 0 a 10** a cada momento: **o quanto um espectador frio assistiria até o fim e compartilharia**. Você NÃO aprova, NÃO rejeita e NÃO ordena: o código ordena pela nota e o usuário decide no fim. Momento ruim recebe nota baixa, nunca some da lista.

{DUR_RULE}

## Âncoras da nota
- **9–10:** gancho que para o dedo nos 3 primeiros segundos, história concreta e completa, payoff que responde ao gancho, entendível sem contexto.{MEDIDAS}
- **7–8:** bom arco, um defeito pequeno (gancho morno, payoff fraco, uma frase de enrolação).
- **5–6:** dá para assistir, mas falta gancho, falta payoff ou exige conhecimento de fora.
- **3–4:** enrolado, pouco claro, ou o gancho promete algo que o clipe não entrega.
- **0–2:** não se sustenta sozinho (começa truncado e nunca entrega o payoff, não se entende sozinho, é anúncio). Começar no meio de uma frase NÃO é 0–2 por si: se o trecho entrega o payoff e se entende sozinho, continua elegível a 9–10.

## Use a escala inteira (a nota precisa informar)
- **Não concentre as notas em 7–8.** A escala inteira é o que faz a nota valer: se todo momento do lote parece "medianamente bom", dê 7–8 a **alguns** e reserve 5–6, 3–4, 9–10 ou 0–2 para quem realmente merece. Uma lista inteira em 7–8 não diz nada sobre nada.
- **Nota dura para gancho não pago.** Se o gancho promete algo que o clipe NÃO entrega (promessa sem payoff, gancho de outra história, gancho que só a explicação entrega, gancho que morre antes do fim), dê **3–4**, nunca 7–8. A nota é do clipe como o espectador vai vê-lo — não da história que o episódio conta.
- **9–10 é raro e merecido.** Reserve 9–10 para o momento em que tudo funciona (gancho literal forte + arco completo + payoff que paga a promessa). Se mais de um momento do lote couber em 9–10, reveja: provavelmente não cabe.
- **0–2 é para o que não se sustenta** (começa truncado e nunca entrega o payoff, não se entende sozinho, é anúncio): não hesitate em dar nota baixa — nota baixa não remove o momento da lista. Um cold-open no meio da frase que entrega o payoff e se entende sozinho não é 0–2: julgue pelo que ele entrega, não pela forma.

## Banda e exclusões da campanha são CORTE (rodada guillaume)
Se o `{DUR_RULE}` ou o bloco da campanha (REGRAS/brief) disserem que a duração tocada está FORA da banda da campanha, ou que o trecho cai em faixa/tema EXCLUÍDO pelo brief, a nota tem teto **4**: momento fora da banda/excluído não vira top só por ser interessante (foi o caso dos momentos longos que o executor teve de descartar na mão). Anote o risco `fora_da_banda`/`faixa_excluida` com a unidade. Dentro da banda, a duração isolada continua neutra.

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
Regras: nao invente fatos fora do roteiro; se faltar contexto, marque `context_ok=false`.
`motivo`: 1 frase em português, até 140 caracteres, com o essencial da nota.

Responda **apenas** com JSON válido, uma entrada por momento recebido (mesmo `id`):
Responda **apenas** com JSON valido, uma entrada por momento recebido (mesmo `id`):
```json
{"reviews": [{"id": "m101", "nota_viral": 7.5, "motivo": "...", "riscos": [{"code": "pronome_sem_referente", "detail": "u0412 'he' sem nome; correcao: por o nome no texto de tela"}], "viewer_effect": "curiosidade", "promise_1s": "Mike Tyson revela quanto perdeu na aposta", "payoff_proof": "u0412-u0418 admite a aposta e o valor", "context_ok": true, "context_note": "", "lore_dep": 0}]}
```

As linhas do roteiro podem ter marcas `{...}` (legenda no início da entrada):
- Marcas acústicas (`{reacao}`, `{grito}`, `{pico +NdB}`): reação acústica concentrada nos primeiros ~8s do clipe é evidência positiva de beat de reação, desde que o hook/contexto estejam ok. São marcas do MIX, sem dono: NÃO afirma quem reagiu; trate como "reação acústica na janela inicial". Não atribua a reação a nenhuma pessoa sem evidência no roteiro.
- Marca textual (`{risada}`): risada escrita na transcrição, canal distinto do acústico.
- Outras marcas (`{hist}`, `{forte}`): evidência de ênfase, nada além.
A ausência de marcas não é defeito.
