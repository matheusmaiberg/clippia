# Plano 02 — Exportação para editores (CapCut, DaVinci, Kdenlive, LosslessCut)

Status: **pesquisa e plano**, para depois do plano 01. Fatos abaixo vêm da revisão com pesquisa web (datas das fontes anotadas). O que não foi confirmado está marcado.

## Conclusão curta
- **Comece pelo LosslessCut.** Já está no fluxo do usuário, importa CSV/.llc, revisão visual dos candidatos, risco quase zero.
- **Pivô:** um JSON próprio (segmentos com id, start, end, score, motivo, palavras) é a fonte da verdade. Dele saem CSV/.llc, OTIO/FCPXML e SRT/ASS.
- **EDL/CSV não servem de pivô:** não carregam palavras, legendas nem várias faixas.
- **"XML do CapCut" provavelmente não existe como importação.** O caminho real é gerar `draft_content.json`, que é frágil. É o alvo de maior risco.

## Por editor

### LosslessCut — fase 1 (recomendado)
- Última versão vista: 3.70.2 (28/10/2026) — [releases](https://github.com/mifi/lossless-cut/releases).
- Importa/exporta segmentos em CSV (start, end, label, em segundos), TSV, .llc (JSON5), EDL, FCPXML/XMEML, OTIO, SRT, CUE, capítulos — [docs](https://losslesscut.app/docs.html).
- Tem CLI e HTTP API; na 3.70.x a API recusa requisições vindas de navegador.
- Não confirmado: a direção de cada formato (quais só importam, quais exportam). Testar com o `.llc` real do usuário.

### DaVinci Resolve — fase 2
- Import Timeline aceita AAF, EDL (CMX3600), XML (FCP7/FCPXML), DRT, ADL e OTIO ([manual DR18](https://ltbits.github.io/davinci-resolve-manuals/DR18/DR18-RM07-ImportAndConformProjects.pdf)). Funciona na versão grátis.
- Scripting Python: segundo a [Puget Systems (10/09/2026)](https://www.pugetsystems.com/?p=49790), na v21.1 saiu da versão grátis e ficou só no Studio. Não confirmado se o console Lua interno continua.
- Não confirmado: se o Resolve grátis decodifica VP9 em MP4. Se não, gerar proxy H.264 dos trechos.
- Caminho recomendado de automação: gerar OTIO/FCPXML e importar (documentado e estável).

### Kdenlive — fase 3 (opcional)
- `.kdenlive` é MLT XML, legível e gerável.
- OTIO via [otio-kdenlive-adapter](https://pypi.org/project/otio-kdenlive-adapter): os próprios mantenedores dizem estar atrás do Kdenlive e instável; bugs abertos ([505292](https://bugs.kde.org/show_bug.cgi?id=505292), [503692](https://bugs.kde.org/show_bug.cgi?id=503692)); reimplementação prometida para a 25.04 ([#1916](https://invent.kde.org/multimedia/kdenlive/-/work_items/1916)). Estado atual não confirmado.

### CapCut — fase 4 (maior risco)
- Não achei importação de XML/FCPXML no CapCut desktop. As páginas "CapCut XML" na busca são templates de marketing do Pippit ([link](https://pippit.capcut.com/templates/capcut-xml)).
- Caminho real: gerar o `draft_content.json` (+ `draft_info.json`) na pasta de drafts.
- Criptografia: segundo a doc do [capcut-cli](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/jianying-encryption.md) (2026-09), só o JianYing 6.0+ (chinês) criptografa; o CapCut internacional não. Mas a [tabela de versões](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md) diz que o CapCut 10.x rejeita drafts de ferramenta como corrompidos, e a doc do pyCapCut diz que no 10.8 o arquivo não é JSON puro. **As fontes se contradizem; não confirmado.**
- Ferramentas: [pyCapCut](https://github.com/GuanYixuan/pyCapCut) (verificado no CapCut 8.2.0–9.5.0.4050, estável 0.0.4, exportação final manual no CapCut Windows; licença não vista), CapCutAPI/VectCutAPI (servidor HTTP sobre pyJianYingDraft, vários forks, mesma fragilidade).
- Se usar: congelar a versão do CapCut (sem auto-update) e testar import de um draft mínimo antes de investir.

## Arquitetura proposta
```
transcricao/*.json  --->  candidatos.json (pivô: id, start, end, score, motivo, palavras)
                              |--> CSV / .llc        -> LosslessCut (revisão + corte sem recodificar, prévia)
                              |--> OTIO / FCPXML     -> DaVinci Resolve, Kdenlive
                              |--> SRT / ASS         -> legendas
                              '--> draft_content.json-> CapCut (versão congelada, por último)
```

## Fases
1. **LosslessCut:** gerar CSV e `.llc` novos a partir do pivô; importar e conferir tempos. Critério: segmentos batem com o áudio.
2. **Legendas:** SRT/ASS a partir das palavras do JSON, por clipe.
3. **Resolve via OTIO/FCPXML:** timeline com os clipes; testar decodificação do VP9, senão proxy.
4. **Kdenlive** (se o usuário usar) e **CapCut** (draft mínimo, versão congelada) por último.

## Os 8 maiores riscos do projeto
| # | Risco | Prob. | Impacto | Mitigação |
|---|---|---|---|---|
| 1 | Seleção "viral" ruim (só texto) | A | A | Heatmap do YouTube, loudness, densidade; few-shot com os 14 cortes. |
| 2 | Timestamps inventados pelo LLM | A | A | LLM devolve IDs; segundos vêm do JSON do Whisper. |
| 3 | Corte no meio da palavra ou em keyframe errado | A | M | Snap em palavra/silêncio + padding; corte final recodificado. |
| 4 | Formato de draft do CapCut quebra numa atualização | A | A | Pivô JSON próprio; CapCut congelado; Resolve/OTIO como alvo principal. |
| 5 | Transcrição erra nomes/fala rápida | M | M | 1,0x, hotwords/initial_prompt, revisão rápida da legenda. |
| 6 | Tempo de CPU e throttling (30–50 min/episódio) | M | B | Batched, benchmark de 120 s, rodar na tomada, blocos retomáveis. |
| 7 | Processo morre e deixa JSON corrompido | M | M | Blocos de ~5 min, escrita atômica (.tmp → rename), checkpoint. |
| 8 | Direitos/monetização da campanha | M | A | Confirmar regras (duração, marca d'água, créditos) antes de escalar. |

## Pontos a testar antes de depender
1. CapCut atual aceita drafts escritos por ferramenta?
2. Console interno do Resolve grátis ainda roda script após a 21.1?
3. Resolve grátis decodifica VP9 em MP4?
4. Direção de import/export de cada formato no LosslessCut.
5. Estado atual do OTIO no Kdenlive.

## Pergunta em aberto
Qual editor o usuário usa de fato para a finalização (CapCut, Resolve, Kdenlive)? Isso define se as fases 3 e 4 valem o esforço.
