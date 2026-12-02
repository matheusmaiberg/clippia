---
id: smoke
version: 1
task: smoke
inputs: TRECHO
output_schema: {"topic": str, "keywords": [str, str, str]}
---
Você recebe um trecho curto (cerca de 60 s) da transcrição de um podcast de boxe, em inglês.

Responda SOMENTE com um objeto JSON, sem texto antes ou depois e sem cerca de código, neste formato exato:
{"topic": "<tópico do trecho em até 8 palavras, em inglês>", "keywords": ["<palavra-chave 1>", "<palavra-chave 2>", "<palavra-chave 3>"]}

Regras: exatamente 3 palavras-chave, tiradas do trecho; não invente fatos que não estão no texto.

Trecho:
{TRECHO}
