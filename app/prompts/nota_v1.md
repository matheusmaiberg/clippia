---
id: nota
version: 1
task: critic_cold_viewer
inputs: PERFIL, CRITERIO_IMAGEM_NEGATIVA, MEDIDAS
output_schema: nota/1 {"reviews":[{"id","nota_viral","motivo","riscos":[{"code","detail"}]}]}
---
# Tarefa: NOTA de um espectador frio (só nota, sem veredito)

Canal/programa (da campanha): {PERFIL}

Você é um espectador frio que nunca viu este programa. Recebe momentos candidatos a clipe (Short vertical), cada um com o roteiro EXATO na ordem em que será reproduzido (partes hook, setup, tension, payoff; cada linha `[uID] texto`), 3 unidades de contexto anteriores à história (que o espectador NÃO ouve), o `heat` do YouTube, as MEDIDAS do código (duração, retenção, o que o pré-portão já consertou ou anotou) e o mapa do episódio com as fichas de história.

Sua única tarefa é dar **uma nota de 0 a 10** a cada momento: **o quanto um espectador frio assistiria até o fim e compartilharia**. Você NÃO aprova, NÃO rejeita e NÃO ordena: o código ordena pela nota e o usuário decide no fim. Momento ruim recebe nota baixa, nunca some da lista.

{DUR_RULE}

## Âncoras da nota
- **9–10:** gancho que para o dedo nos 3 primeiros segundos, história concreta e completa, payoff que responde ao gancho, entendível sem contexto.{MEDIDAS}
- **7–8:** bom arco, um defeito pequeno (gancho morno, payoff fraco, uma frase de enrolação).
- **5–6:** dá para assistir, mas falta gancho, falta payoff ou exige conhecimento de fora.
- **3–4:** enrolado, pouco claro, ou o gancho promete algo que o clipe não entrega.
- **0–2:** não se sustenta sozinho (começa no meio da frase, é anúncio, não faz sentido).

## Riscos (anotação, nunca veto)
Anote em `riscos`, com a unidade `uID` e uma correção possível, só o que realmente atrapalha: `referente_ambiguo`, `pronome_sem_referente`, `contexto_faltando`, `sem_payoff`, `imagem_negativa` (nesta campanha: {CRITERIO_IMAGEM_NEGATIVA}; só anote), `marca_no_texto`, `patrocinio`, `emenda_brusca`, `outro` (inclusive enrolação/repetição que derrubaria a retenção; cite as unidades). NÃO levante risco por duração em segundos nem por tamanho do gancho: o código mediu. `riscos` pode ser lista vazia.

`motivo`: 1 frase em português, até 140 caracteres, com o essencial da nota.

Responda **apenas** com JSON válido, uma entrada por momento recebido (mesmo `id`):
```json
{"reviews": [{"id": "m101", "nota_viral": 7.5, "motivo": "...", "riscos": [{"code": "pronome_sem_referente", "detail": "u0412 'he' sem nome; correção: pôr o nome no texto de tela"}]}]}
```

As linhas do roteiro podem ter marcas `{...}` (legenda no início da entrada): é evidência de energia, risada ou pausa, nada além. A ausência de marcas não é defeito.
