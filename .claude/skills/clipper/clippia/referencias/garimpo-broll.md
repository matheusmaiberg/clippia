# Garimpo de B-roll faltante — processo auditável

> Processo do subagente que garimpa os B-roll de um clipe quando a decupagem
> (fase 3 do `concat`) exige um conceito que a biblioteca ainda não tem.
> Validado na campanha guillaume-dulude/C3 m426 (2026-12-23): 3 de 4 conceitos
> baixados e confirmados na folha, 1 declarado NÃO ENCONTRADO — nenhum material
> fraco forçado, nada inserido na timeline nesta etapa.

## Princípio

Biblioteca local primeiro, fonte externa depois. Download só pelo comando
oficial (o manifesto grava URL/trecho — yt-dlp direto para a biblioteca se
perde). Um bom por conceito basta; sem janela limpa, declarar a ausência.

## Passo 0 — Denylist de pesquisa (cache de previews)

Cache permanente de candidatos já inspecionados em
`C:\Users\mathe\Videos\broll\.metadata\research-previews\`:

```
research-previews\
  index.jsonl        # 1 linha por video_id: {video_id, url, titulo, conceito,
                       #   veredito, motivo, asset_sha12?, baixado_em}
  <video_id>\        # thumb.jpg + storyboard.webp + cheat.jpg (folha dos tiles)
```

Antes de inspecionar **qualquer** candidato externo, consulte o `index.jsonl`:
`video_id` com veredito `excluido` ⇒ **pular sem baixar nada de novo** (vale
para qualquer campanha/conceito — a exclusão é do vídeo, não do slot).
ID novo ⇒ baixar só thumb + storyboard (KB, nunca o vídeo) p/ a pasta do ID,
montar a `cheat.jpg` dos tiles e inspecionar ali. Primeira regra de reprovação:
**texto na tela em qualquer tile ⇒ veredito `excluido` permanente por ID**
(legenda queimada, título, handle/@, logo ou watermark visível em qualquer
instante — não importa se o trecho usado seria limpo). Ao excluir, na mesma
operação: reportar o motivo literal, gravar a linha `excluido` no
`index.jsonl` e **apagar do HD tudo do vídeo** — pasta `research-previews\<id>\`
inteira (thumb, storyboard, cheat, tiles recortados) e qualquer frame solto
dele em Temp. Nada de thumbnail de vídeo negado sobrevive no disco; a única
memória dele é a linha no índice. Nunca mais inspecionar esse ID. Reupload com
ID novo passa por inspeção nova — a denylist é por `video_id` exato.

Denylist em arquivo (`index.jsonl`), sem banco de dados nesta fase: 1 linha
JSON por ID é suficiente p/ milhares de entradas e grep é instantâneo; migrar
p/ SQLite só se o índice passar de ~10k linhas ou precisar de consulta
relacional (conceito×veredito×campanha) — decisão futura, não agora.

Preview limpo **não aprova** (tile de ~50px não prova zero texto fino): ele só
libera o candidato p/ o passo 2 (download oficial + folha confirmando). A folha
do asset baixado continua sendo o portão final.

## Passo 1 — Varrer a biblioteca existente

Para cada conceito faltante, busque na biblioteca global com vários sinônimos
(em inglês) e abra a folha de **cada** candidato plausível antes de baixar
qualquer coisa:

```
clippia assets-find --video --all-domains <termo1> <termo2> ...
# --video sem --limit = sem corte; --all-domains ignora o filtro de domínio
```

- Raiz dos originais: `C:\Users\mathe\Videos\broll\` (`<sha12>-<nome>`);
  folhas em `C:\Users\mathe\Videos\broll\.metadata\frames\`.
- Conferir na folha: conceito legível nos tiles **e** zero texto queimado na
  tela. Conceito resolvido localmente ⇒ não baixar nada para ele.

## Passo 2 — Garimpar fora (clip.cafe primeiro; YouTube Shorts sem texto na tela)

Só para o conceito que a biblioteca não cobriu. Critério nº 1 do garimpo:
**sem texto na tela** (nada de legenda/título queimados). Duas fontes externas,
mesma denylist (ids namespaced: `clipcafe:<clipID>` ou `video_id` do YouTube):

- **clip.cafe via requisição (preferido p/ descrição visual)** — o site busca
  pelas imagens (`We search the pictures`), não só pelas legendas:
  `clippia asset-search "<verbo + sujeito + onde, em inglês>" --external-only`
  devolve `clipcafe:<id>` ranqueados (sim visual, facetas de cena, duração,
  resolução) sem abrir browser/DOM. Excluído na denylist nunca aparece.
- **YouTube Shorts** — queries em inglês por conceito, ex.:
  `bride wedding traditional ceremony short`, `man behind prison bars short`,
  `mother clapping porch smiling short`, `woman crying tears close up short`.
  Links que o usuário mandar são candidatos prioritários — inspecionar primeiro.

Download do candidato clip.cafe (preview por folha escolhe a janela; mesma
cauda oficial folha→visão→manifesto, com proveniência `origin`):

```
clippia download-asset --campaign <c> --clip <C##> --from clipcafe:<id> \
    --concept "<o que aparece>"
# conceito invisivel no preview aborta so este download (sem denylist);
# texto/logo no preview = excluido permanente + nada baixado.
# override manual (dispensa o preview): --start <s> --dur <s>
```

Fluxo Shorts, como antes:

Fluxo por candidato (barato → caro, reprovar cedo):

1. Consultar a denylist (passo 0) e inspecionar o preview cacheado
   (`thumb.jpg` + `storyboard.webp` + `cheat.jpg` em
   `.metadata\research-previews\<video_id>\`): conceito certo + zero texto na
   tela em qualquer tile. Texto/marca visível ⇒ `excluido` no índice + apagar
   os previews. Dúvida ⇒ reprovar. **Não** baixar o asset final neste passo.
2. Aprovado ⇒ baixar o trecho pelo fluxo oficial, 4–6s centrados no momento
   bom (margem p/ corte; a inserção usa ≤3s):

   ```
   clippia download-asset --campaign <c> --clip <C##> --url <link> \
       --start <s> --dur <s> --note "<o que aparece>"
   ```

   Default sem `--no-describe` exige a visão NVIDIA e **falha** se ela cair
   (comportamento verificado no `--help`); com a screening fora, a rodada
   aprovada usou `--no-describe` (item fica `describe_status=pending`, visual
   vazio explícito) e a folha foi lida manualmente — declarar `manual` no
   relatório, nunca fingir descrição automática.
3. Abrir a folha gerada e confirmar de novo: conceito legível + sem texto.
   Folha reprovou ⇒ 1 reposição no máximo; senão declarar NÃO ENCONTRADO.

## Critérios duros de aceite/reprovação

| Critério | Origem |
|---|---|
| Sem texto queimado na tela (legenda/título do vídeo fonte) | critério de garimpo do usuário |
| Sem logo/marca/watermark visível; conteúdo limpo e profissional | brief da campanha (`documentos/REGRAS.md`) |
| Sem imagem negativa do convidado; sem IA (vídeo/imagem/voz gerados) | regras duras do projeto |
| Conceito literalmente legível na folha (não “parecido”) | fase 3 do `concat`: nome citado = imagem daquele nome |
| Máximo 1 download por conceito (+1 reposição se a folha reprovar) | economia: empilhar não melhora o slot |

## Relatório por conceito (formato obrigatório)

- **RESOLVIDO na biblioteca** — arquivo `<sha12>-nome`, folha (path), instante
  do tile bom.
- **BAIXADO** — URL da fonte, comando `download-asset` exato, arquivo global,
  folha (path), janela limpa (local no trecho).
- **NÃO ENCONTRADO** — buscas tentadas (termos/queries) + motivo literal das
  reprovações (ex.: “legenda amarela queimada”, “logo TikTok + @usuário”).

Relatório fecha declarando: nada inserido no Concat, nenhum download além dos
declarados, projeto Concat nem aberto (lock intocado) quando a tarefa é só
garimpar.

## Caso validado — C3 m426 (guillaume-dulude, 2026-12-23)

| Conceito | Resultado | Evidência |
|---|---|---|
| Noiva/tradição (S2) | BAIXADO (link do usuário `XzZIe8-l7A0`) | `1d6f2071e6f6-the-bride…-0s.mp4`; janela 2,08–2,92s (casal sorrindo/noiva visível) e 0–1,67s (ritual do véu); zero texto |
| Prisão (S3) | BAIXADO (prioridade do usuário reprovada) | `TSGTGQCJgCY` reprovado: corredor de revista, detentos ajoelhados — caótico/humilhante, não grades limpas. Aceito `Qnpb6nzbuUE`: `06ec2bd8f8e1-…2s.mp4`, trecho inteiro 0–5s limpo |
| Mãe aplaudindo (S4) | NÃO ENCONTRADO | Biblioteca 0; 5 Shorts reprovados por texto/logo/watermark ou conceito errado; near-miss escuro/embaçado descartado como fraco |
| Lágrima literal (abertura/S5) | BAIXADO com ressalva | `94716ad40d22-crying-woman-eye…-0s.mp4`: gota escorrendo de 0,83s em diante, zero texto. Ressalva: close extremo de olho, não rosto inteiro (rostos inteiros choravam sem lágrima literal) |

Downloads via `clippia download-asset --campaign guillaume-dulude --clip C3
--no-describe` (a CLI atual não tem `--episode`); manifesto gravado em
`Videos\broll\.metadata\manifests\dr-guillaume-dulude-ep1.json`.
