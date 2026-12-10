# Elicitação — workflow desacoplado (2026-12-10)

Artefato: o fluxo atual do Clippia, fase a fase. Objetivo: cada fase com contrato de entrada/saída, substituível, testável e executável sozinha, com menos código, não mais.

| Método | O que revelou que os anteriores não | Decisão |
|---|---|---|
| Pre-mortem (a G10 real) | O bug do `moments.json` não foi lógica: foi **dois donos para o mesmo nome**. Corrigido com um `dict` de 2 entradas que falha de novo na 3ª colisão. | F1: nome do wrapper de fase não colide por construção (`<id>.phase.json`), sem dict. |
| Red Team × Blue Team | Blue: "criar `api.py` por factory e contratos Pydantic". Red: isso é o framework que o usuário já recusou; `test_arquitetura` já prova que a regra de import só falha porque só olha `cli.py`. | Só 1 `edit/api.py` (≤ 40 linhas, re-exports) + 1 regra de teste. Sem classes, sem plugin, sem schema novo. |
| Challenge YAGNI | Unificar as 6 fontes de config e os 5 formatos de B-roll parece óbvio e é caro. Nada quebrou por eles; o que quebrou foi nome duplicado e aviso enganoso. | Config e formatos de B-roll **não** são unificados; ganham teste de contrato e uma tabela. |
| Análise de dependências | `swarm make --ids` funde 5 fases (montar, plano de B-roll, pré-voo, render, score) numa função de ~90 linhas; 3 lugares resolvem "momento por id" com 3 regras. | F3 (resolução única) e F4 (fronteira) antes de qualquer divisão do `make`. |
| Hindsight (o que dói em 3 meses) | `moment_referents` do pré-voo **nunca é passado por ninguém**: o desambiguador por episode_map é código morto, então o ERRO de pronome é cego ao que o swarm já sabe. | F5 pequena: passar os referentes; o ERRO continua bloqueando. |

Descartado por não acrescentar: Tree of Thoughts sobre "event bus" (nenhuma fase precisa de fan-out) e Round Table (as perspectivas coincidiram com o Red Team).
