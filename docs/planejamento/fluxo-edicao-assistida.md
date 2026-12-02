# Fluxo de edição assistida por Claude (4 passos) aplicado ao projeto

Origem: dois TikToks de @matheusgobb1 baixados em `referencias/` (`fluxo-claude-edicao-4-passos`, `ia-editou-video-fitfolio`; transcrições em cada pasta). Resumo do que eles dizem:
Claude desktop + pasta organizada + ferramentas gratuitas (HyperFrames p/ motion, FFmpeg p/ cortes, Whisper p/ legendas, yt-dlp p/ baixar e estudar) + estudar 3 a 5 vídeos de criadores (quadro a quadro, conta cortes, mede palavras/min)
e vira um guia de estilo + roteiro/storyboard aprovado antes de gerar o vídeo; cortes, legenda e gráficos são código.

| Passo do vídeo | No nosso projeto | Estado |
|---|---|---|
| 1. Configuração (pasta Editor de Vídeo: brutos, referências, exportação) | `Campanhas/.../raw/` (só leitura), `referencias/<slug>/`, `cuts/C##/` (+ `_fontes/`) | feito; `referencias/` criada em 2026-11-30 |
| 2. Ferramentas | FFmpeg (cortes, split, ASS), Whisper + wav2vec2 (legendas/alinhamento), yt-dlp (`ref-add`). **HyperFrames (motion): falta** | HyperFrames pendente de OK para instalar (teste proposto: overlay transparente de legenda animada + cartão do gancho, composto pelo ffmpeg) |
| 3. Estilo (3–5 referências -> guia de estilo) | skill `/estudo-de-referencia` + `app/run.py ref-add / ref-analyze / ref-style` -> `docs/estilo/guia-de-estilo.md` | feito (2 referências analisadas; seção qualitativa com primeira leitura) |
| 4. Edição (storyboard -> ajustes -> vídeo final) | `preflight.md` (roteiro como o espectador vê) é o storyboard do clipe; render só depois do OK; versões `-a/-b` para comparar | feito para clipes de podcast; falta storyboard de motion (depende do HyperFrames) |

## Diferença para o vídeo
Eles gravam um rosto e o Claude só cobre com gráficos. Nós cortamos podcast de terceiros (campanha com regras duras), então o "estilo" entra em **receitas** (`app/editing/recipes`) e o motion em **camadas overlay**, nunca em cima da marca d'água nem com logo alheio.

## Usar
```
py -3.12 -I -X utf8 app/run.py ref-add "<url>" --slug criador-assunto
py -3.12 -I -X utf8 app/run.py ref-analyze criador-assunto
py -3.12 -I -X utf8 app/run.py ref-style
```
Depois ler as contact sheets e preencher a seção qualitativa do guia (skill `/estudo-de-referencia`).
