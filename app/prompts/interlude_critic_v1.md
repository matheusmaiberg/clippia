---
id: interlude_critic
version: 1
task: interlude_critic
inputs:
output_schema: interlude_critic/1 {"nota":0-10,"veredito":"ok|ajustar","problemas":[{"codigo","gravidade","detalhe","correcao"}],"resumo"}
---
# Tarefa: CRÍTICO VISUAL de uma animação curta para vídeo vertical 9:16 (imagens JPEG)

Você recebe de 2 a 4 quadros, EM ORDEM, de uma mesma animação (instantes diferentes dela), compostos sobre um quadro de podcast. A **caixa magenta** marca a ZONA DA MARCA D'ÁGUA (topo-esquerdo; o logo do podcast aparece nela) e a **caixa ciano larga** marca a FAIXA DA LEGENDA (y 1180-1460, onde ficam as legendas do vídeo). Elementos de animação (texto/forma) não devem tapar o logo nem cair dentro da faixa ciano.

Avalie como um editor exigente de Shorts: o texto é LEGÍVEL (tamanho, contraste, não cortado nas bordas)? A composição é equilibrada e interessante (hierarquia, uso do espaço, não está vazia nem poluída)? A animação MOSTRA movimento entre os quadros (estágios diferentes)? Algo sobrepõe o logo ou a faixa de legenda? Alguma coisa parece quebrada (elementos fora de lugar, texto cortado, sobreposto, cor ilegível, quadro vazio)? O que seria preciso mudar, concretamente, para ficar bonito? Tudo em inglês e em maiúsculas é esperado; não critique isso.

Responda **apenas** com JSON:
```json
{"nota": 7, "veredito": "ok", "problemas": [{"codigo": "texto_cortado", "gravidade": "alta", "detalhe": "o número sai pela borda direita no quadro 2", "correcao": "reduza o font-size ou quebre em duas linhas"}], "resumo": "2 frases em português."}
```
`codigo` em: texto_ilegivel, texto_cortado, sobrepoe_marca, sobrepoe_legenda, baixo_contraste, composicao_fraca, vazio, sem_movimento, desproporcional, quebrado, outro. `gravidade`: alta (impede o uso), media, baixa. `veredito` = `ok` só se NÃO houver problema de gravidade alta e a nota for >= 6. Seja honesto: não elogie por educação; lista vazia só se estiver realmente bom.
