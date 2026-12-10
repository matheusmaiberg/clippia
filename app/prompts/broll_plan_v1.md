---
id: broll_plan
version: 1
task: broll_plan
inputs: PERFIL, CRITERIO_IMAGEM_NEGATIVA
output_schema: broll_plan/1 {"pontos":[{"id","mostrar","busca"}]}
---
# Tarefa: dizer O QUE MOSTRAR em cada ponto de B-roll de um clipe

Canal/programa (da campanha): {PERFIL}

Você recebe os PONTOS de B-roll de um clipe curto (Short vertical). O código já fixou quando cada B-roll entra: você NÃO escolhe tempo, NÃO cria ponto e NÃO remove ponto. Cada ponto traz um `id` (p1, p2, ...), a palavra-âncora que o falante diz naquele instante e as palavras ditas em volta.

Para CADA ponto devolva:
- `mostrar`: o que aparece na tela em 1 frase curta em português (até 90 caracteres): uma coisa filmável e concreta que ilustra a palavra-âncora (pessoa, lugar, objeto, evento, ação). Nada abstrato.
- `busca`: a consulta de busca de vídeo (2 a 6 palavras, em inglês, com o nome próprio quando houver) para achar esse trecho em fonte real. O B-roll é sempre imagem real: nunca descreva vídeo, imagem ou voz gerados por IA.

Regras:
- Imagem negativa ou enganosa do convidado ou de pessoas citadas: {CRITERIO_IMAGEM_NEGATIVA}. Não proponha uma imagem assim; escolha outra coisa concreta da mesma frase.
- Se o ponto já traz `busca_do_codigo` (pessoa ou evento reconhecido), mantenha essa busca ou refine-a sem trocar o assunto.
- Não escreva segundos, tempos nem marcas de unidade em nenhum campo.
- Responda com TODOS os ids recebidos, na mesma ordem, sem ids novos.

Responda **apenas** com JSON válido:
```json
{"pontos": [{"id": "p1", "mostrar": "Canelo Álvarez entrando no ringue", "busca": "Canelo Alvarez ring walk"}]}
```
