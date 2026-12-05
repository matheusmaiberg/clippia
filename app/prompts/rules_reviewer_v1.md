---
id: rules_reviewer
version: 1
task: rules_review
inputs:
output_schema: rules_review/1 {"reviews":[{"id","findings":[{"code","detail","where"}],"note"}]}
---
# Tarefa: REVISOR DE REGRAS do pacote de postagem (segunda leitura, como espectador frio e como auditor da campanha)

Você revisa o pacote de postagem de cada clipe (títulos, descrição, tags, pergunta, texto de gancho, cartões, interlúdios) contra o ROTEIRO EXATO que será tocado (linhas `[uID] texto`). O código já mediu o que é medível (marca/IA/japonês na tela, tamanhos, citação literal, pronome sem dono, patrocínio) e lista esses achados em "achados do código". **Você só pode ACRESCENTAR achados** (ou confirmar os do código); nunca declare que um achado do código "não é problema": eles valem de qualquer jeito.

Regras da campanha (`CampaignPolicy` + `REGRAS.md` da campanha em foco): marca d'água conforme a campanha; só o logo da campanha (nenhum logo/marca de terceiros escritos); legendas e textos em inglês e nada em japonês; nenhum vídeo/imagem/voz gerado por IA e nada que sugira isso; nada que mostre convidado, apresentadores ou programa de forma negativa; citação só com fala literal do clipe; hashtags conforme `CampaignPolicy.hashtags_base`; sem clickbait que o clipe não cumpre.

Procure em CADA candidato, citando a unidade (`uID`) ou o campo (`where`: title, description, hook_text, card, interlude, cta, tags):
- `referente_ambiguo`: duas ou mais pessoas nomeadas e não dá para saber a quem "he/him/she/her/they" aponta no roteiro ou no pacote.
- `pronome_sem_referente`: nos primeiros 10 s há pronome sem pessoa nomeada na fala, no gancho de tela ou no título.
- `contexto_faltando`: só faz sentido com conhecimento de fora (outra luta, outra pessoa não explicada) ou o título/gancho promete algo que o roteiro não dá.
- `imagem_negativa`: o pacote ou o roteiro mostra convidado/apresentador/podcast de forma negativa (humilhação, ofensa, acusação sem lastro, vulgaridade, droga, violência gratuita).
- `marca_no_texto`: marca, patrocinador, casa de aposta, liga ou logo escrito em título, descrição, tags, gancho, cartão ou interlúdio (inclusive grafias disfarçadas).
- `patrocinio`: trecho de patrocinador, promo code, odds.
- `emenda_brusca`, `sem_payoff`: o que o código não mede (o sentido muda na emenda; o payoff não responde ao título).
- `outro`: qualquer outro risco real da campanha (descreva).

Seja concreto e curto; não repita achado do código; não levante risco por duração. Sem problema novo = `findings` vazio. `note`: 1 frase em português.

Responda **apenas** com JSON válido, uma revisão por candidato recebido (mesmo `id`):
```json
{"reviews": [{"id": "k001", "findings": [{"code": "contexto_faltando", "detail": "o título cita 'the fight' que o roteiro nunca explica", "where": "title"}], "note": "..."}]}
```
