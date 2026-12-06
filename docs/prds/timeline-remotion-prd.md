# PRD inicial — Sistema de edição de vídeo (Timeline + Remotion + FFmpeg)

**Origem:** escrito pelo usuário com o Claude web (sem acesso ao projeto), 2026-12-06, @Matheus Maiberg.
**Status:** v0.1, NÃO validado. Tudo é hipótese construída a partir dos problemas vividos com o sistema atual em Python. Antes de implementar, o agente deve dizer se o plano funciona.

**Como validar:** para cada seção responder viável / viável com ajustes / não viável, com justificativa; apontar requisitos ausentes, vagos ou contraditórios; checar se o MVP é o menor escopo que resolve os riscos; propor mudanças concretas; responder às perguntas abertas.

## Contexto e problema
O sistema de edição atual é em Python. Usa IA para achar os melhores momentos de um vídeo e monta o resultado com FFmpeg e Remotion. A edição, principalmente o controle de camadas, é onde estão os problemas. Causa raiz proposta: não existe uma representação única e declarativa do que acontece em cada momento do vídeo; sem ela é difícil prever, depurar e repetir um render.

Decisão central: um único `timeline.json` é a fonte da verdade. O Remotion renderiza a partir dele, o FFmpeg cuida do trabalho auxiliar com os assets, e o projeto continua em Python.

## Objetivos e não-objetivos
Objetivo: toda edição descrita, validada e reproduzida a partir de um único arquivo.
1. Toda a edição em um `timeline.json` validado por schema.
2. Render reproduzível: mesmo JSON + mesmos assets = mesmo vídeo.
3. A IA gera o timeline inicial (momentos sugeridos); pessoa ou código ajusta depois.
4. Erros de tempo, asset ou camada aparecem antes do render, não durante.

Não-objetivos: reescrever em Rust/Go (fica Python); editor visual completo; transições complexas e efeitos avançados no MVP; colaboração entre usuários.

## Usuário e casos de uso
Usuário: o próprio criador, sozinho, com ajuda de IA.
1. Achar momentos: a IA analisa um vídeo longo e devolve os melhores momentos (início, fim, motivo) que viram clipes no timeline.json.
2. Ajustar a edição: mudar tempos e camadas no JSON e conferir no preview.
3. Renderizar: um comando gera o vídeo final a partir do JSON.
4. Corrigir uma camada: trocar só a legenda ou o áudio sem refazer análise nem normalização.
5. Reaproveitar: usar um timeline como modelo para outro vídeo.

## Escopo do MVP
Três tracks (vídeo, áudio, legenda) e o ciclo analisar → montar timeline → validar → renderizar.

| Item | MVP | Fase posterior |
|---|---|---|
| timeline.json com schema validado | Sim | |
| Tracks de vídeo, áudio e legenda | Sim | |
| Probe de assets com ffprobe | Sim | |
| Normalização de assets (H.264, 30 fps, 48 kHz) | Sim | |
| Análise por IA com cache em disco | Sim | |
| Legendas com timestamp por palavra | Sim | |
| Render pelo Remotion a partir do JSON | Sim | |
| Preview em baixa resolução | Sim | |
| Migração entre versões do schema | | Sim |
| Ducking automático e loudness final | | Sim |
| Transições (crossfade, J-cut, L-cut) | | Sim |
| Interface visual para ajustar clipes | | Sim |

## Arquitetura e decisões técnicas
Python orquestra, o timeline.json guarda a edição, o Remotion só renderiza o que o JSON descreve. Assets passam pelas FFmpeg Skills e pela análise de IA, viram timeline.json, e só então o Remotion renderiza e o resultado é checado.

| Decisão | Escolha | Motivo |
|---|---|---|
| Linguagem | Python para orquestração | Chamadas de IA são I/O-bound; o peso está no FFmpeg e no Chromium; ecossistema de IA é Python primeiro |
| Fonte da verdade | Um único timeline.json | Camadas em arquivos separados escondem a relação entre elas, onde os bugs nascem |
| Formato | JSON (não YAML/Markdown) | Validável por schema; Remotion lê direto. Markdown só para roteiro e notas |
| Render | Remotion | Camadas, texto e animação são componentes React; evita filter_complex gigante |
| FFmpeg | Só apoio | Executado pelas FFmpeg Skills (probe, fit, loudness, export, check), não por comandos à mão |
| Unidade de tempo | Frames inteiros | Unidade do Remotion; elimina erro de arredondamento |

Estrutura proposta: `videos/projeto-x/{timeline.json, assets/, cache/, roteiro.md, out/}`.

## Integração com RemoCN e FFmpeg Skills
(Da documentação pública, consultada em 2026-12-06; a instalação local NÃO foi inspecionada; assume-se o ffmpeg-skill de kajisho5, versão com contrato JSON.)

**RemoCN:** registry estilo shadcn; o código dos componentes é copiado para `components/remocn/` e passa a ser do projeto. Dois grupos: `remocn` (animações, transições, cenas guiadas por frame) e `remocn-ui` (primitivos de interface guiados por estado). Transições entram em `TransitionSeries.Transition` com `linearTiming`/`springTiming`. Canvas padrão 1280×720 a 30 fps; o PRD usa 1080×1920, então cada componente precisa ser testado nessa proporção. Regras do skill: aleatoriedade só com `@remotion/random` e seed (nunca `Math.random()`); estáticos em `public/` via `staticFile()`; o `Sequence` deve durar pelo menos o tempo próprio do componente. O catálogo muda: consultar `https://remocn.dev/llms-components.txt` e a página .md de cada componente, nunca de memória.

**FFmpeg Skills:** ferramentas Python stdlib, cada uma com `--help`, `--dry-run`, `--json`. Fluxo: probe, edição, check, verify. Aceitam argumentos tipados (ex.: `--aspect 9:16`), não filtros crus. `contract --json` descreve as 41 ferramentas (schemas de entrada/saída). Erros: `{"status":"failed","error":{...}}`. `loudness.py`: EBU R128 em duas passagens, alvo -14 LUFS / -1 dBTP.

| Necessidade | Usa | Efeito |
|---|---|---|
| Probe de assets (RF2) | probe.py --json | Substitui ffprobe direto |
| Normalização (RF3) | fit.py e loudness.py | Formato exato (H.264, 30 fps, 48 kHz) a confirmar |
| Candidatos a momentos (RF4) | scenes.py | Entrada extra para a IA |
| Legendas (RF6) | caption.py --transcribe | Verificar se exporta tempo por palavra sem queimar; senão Whisper direto |
| Ducking e loudness (RF10) | audio.py e loudness.py | RF10 pode subir da fase 3 para a 1 |
| Cortar silêncio | silence.py | Novo, opcional |
| Entrega e QA | export.py --preset, check.py --platform, look.py | Nova etapa pós-render |
| Texto animado, fundos, cenas | componentes remocn | Novo tipo de clipe `component` |
| Transições (risco 8) | Transições do RemoCN | Fase 3 |
| Assets no Remotion | public/ e staticFile() | Caminhos em `assets` relativos a public/ |

Novo tipo de clipe: `{ "id": "c2", "component": "soft-blur-in", "props": { "text": "Olha isso" }, "from": 0, "dur": 60 }`. O lado Remotion mantém `components.registry.ts` ligando nome ao código em `components/remocn/`. `component` fora do registry = erro de validação; `dur` menor que a duração própria do componente = aviso.

Decisões: (1) Python chama as ferramentas por subprocess com `--json` e lê status/error; sem comandos FFmpeg à mão. (2) Na inicialização, `contract --json` é lido e os argumentos usados são checados contra o `input_schema`. (3) timeline.json continua a fonte da verdade; o `render.py` das FFmpeg Skills (project.json) não pode competir — usar só se o project.json expressar as camadas do Remotion; senão, só as ferramentas individuais. (4) Legenda renderizada em um lugar só: no Remotion (animada) OU queimada pelo caption.py, nunca nos dois. (5) Depois de todo render, check.py e look.py entram nos critérios de aceite. (6) Nenhum componente usa `Math.random()`.

## Schema do timeline.json
Três partes: configuração do vídeo, catálogo de assets, lista de tracks com clipes.
```json
{
  "version": 1, "fps": 30, "width": 1080, "height": 1920,
  "assets": {
    "narr": { "type": "audio", "path": "assets/narracao.mp3" },
    "b1": { "type": "video", "path": "assets/broll1.mp4" }
  },
  "tracks": [
    { "id": "video", "type": "video", "z": 1, "clips": [ { "id": "c1", "asset": "b1", "from": 0, "dur": 150, "trim": 30 } ] },
    { "id": "legendas", "type": "text", "z": 3, "clips": [ { "id": "t1", "text": "Olha isso", "from": 10, "dur": 60 } ] },
    { "id": "audio", "type": "audio", "clips": [ { "id": "a1", "asset": "narr", "from": 0, "dur": 600, "volume": 1.0 } ] }
  ]
}
```
Regras: `from`, `dur`, `trim` são frames inteiros, nunca segundos; `from` = posição no vídeo final, `trim` = início dentro do asset; toda track visual tem `z` explícito e empate é erro; clipes apontam para assets por ID (caminho só em `assets`); `version` obrigatório; campo desconhecido é erro.

## Requisitos funcionais
| ID | Requisito | Prioridade |
|---|---|---|
| RF1 | Validar o timeline.json contra o schema e apontar o caminho exato do campo com erro | MVP |
| RF2 | Ler cada asset com ffprobe (duração, fps, codec, sample rate) e comparar com o declarado | MVP |
| RF3 | Normalizar assets (H.264, 30 fps constante, 48 kHz) com FFmpeg Skills (fit e loudness), em cache | MVP |
| RF4 | Analisar vídeo com IA e devolver momentos (início, fim, motivo) em JSON estruturado, com cache por hash do arquivo | MVP |
| RF5 | Converter a lista de momentos em clipes do timeline | MVP |
| RF6 | Transcrever o áudio com timestamp por palavra e gerar a track de legendas | MVP |
| RF7 | Renderizar com Remotion usando o timeline.json como inputProps | MVP |
| RF8 | Gerar preview em baixa resolução antes do render final | MVP |
| RF9 | Migrar timeline.json entre versões do schema por script | Fase 3 |
| RF10 | Ducking da música sob a voz e loudness final | Fase 3 |

CLI Python com comandos separados: `validate`, `probe`, `analyze`, `build`, `preview`, `render`.

## Requisitos não funcionais
Metas numéricas em aberto até medir o sistema atual. Determinismo; fail fast; custo de IA (cache em disco indexado pelo hash da entrada); robustez nas APIs (asyncio, limite de concorrência, timeout, retry com backoff); desempenho (preview claramente mais rápido que o render final; meta a definir); observabilidade (log por etapa com tempo e assets); versionamento (timeline.json e roteiros no git; assets pesados no .gitignore); linguagem (Python orquestra, Remotion em TypeScript só para o render).

## 10 riscos e mitigação
1. A/V fora de sincronia (FPS variável, arredondamento) → FPS constante e tempo em frames (RF3, schema).
2. Duração real ≠ declarada → probe + validação antes do render (RF2).
3. Ordem das camadas ambígua → z explícito, empate é erro (RF1, schema).
4. Legendas fora do tempo da fala → transcrição com timestamp por palavra no JSON (RF6).
5. Render lento / preview pesado → preview em baixa resolução, render paralelo, cache de assets (RF8).
6. Assets quebrados/codec incompatível → manifest, checagem prévia, conversão automática (RF2, RF3).
7. Schema evolui e projetos antigos quebram → campo version + script de migração (RF9).
8. Transições/sobreposição mal definidas → fora do MVP; fase 3 com overlap explícito.
9. Mistura de áudio desbalanceada → volume por clipe no MVP; ducking e loudness na fase 3 (RF10).
10. Editar JSON à mão é lento → preview com hot reload (Remotion Studio) e depois interface simples.

## Critérios de aceite e métricas
MVP pronto quando, num vídeo de teste de 1 minuto com as três tracks: renderiza só com timeline.json + assets sem ajuste manual; JSON inválido falha no `validate` com mensagem que aponta o campo; desvio áudio×legenda ≤ 1 frame (~33 ms a 30 fps); rodar `analyze` de novo no mesmo vídeo não chama a API; trocar só o texto de uma legenda não dispara nova análise nem normalização; asset com FPS variável é normalizado sem quebrar a sincronia; dois renders do mesmo JSON têm mesma duração e frames equivalentes nas posições verificadas.
Métricas (linha de base ainda não coletada): tempo de render por minuto de vídeo; erros pegos no validate vs. só no render; custo de API por vídeo; retrabalho (renders até ficar bom).

## Roadmap por fases
Quatro fases; cada uma só começa depois que o gate da anterior passa. Datas em aberto. A fase 3 inclui ducking/loudness das FFmpeg Skills e transições do RemoCN (ducking pode subir para a fase 1).

## Perguntas abertas para o agente validar
- Schema em Pydantic exportado como JSON Schema para o Remotion, ou duplicado em Zod? Qual evita mais divergência?
- O Remotion dá conta do volume esperado em tempo aceitável? Duração típica e quantos vídeos por semana?
- Onde o render roda: local ou servidor? (Remotion depende de Chromium.)
- A licença do Remotion permite o uso comercial pretendido?
- A IA que acha os momentos devolve JSON estruturado confiável? Como validar antes de virar clipe?
- Saída só vertical 1080×1920 ou também horizontal?
- Normalizar sempre todo asset antes de entrar no timeline é aceitável em tempo e disco?
- Do código Python atual, o que é reaproveitado e o que é descartado?
- O MVP de três tracks é o menor escopo que resolve os problemas de camadas?
- Qual FFmpeg Skill está instalada? (assumido o ffmpeg-skill de kajisho5)
- O project.json do render.py consegue expressar as camadas do Remotion? Vale unificar com o timeline.json?
- Os componentes do RemoCN funcionam bem em 1080×1920?
- O caption.py --transcribe exporta timestamp por palavra sem queimar a legenda?
- Quais componentes do RemoCN entram no MVP e como cada um é validado contra as props da documentação?
