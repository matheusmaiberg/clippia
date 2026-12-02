# AGENTS.md — Projeto de clipping

Instruções para qualquer agente (Claude Code, subagentes, outros) que trabalhe nesta pasta. Responder sempre em português (Brasil), direto, sem suavizar. Se algo no processo do usuário estiver ruim, dizer e explicar por quê.

## Leia antes de agir
0. **`REGRAS.md` da campanha em foco (`content/<tipo>/<marca>/campanhas/<campanha>/REGRAS.md`) e o `campanha.json` dela — mandam sobre tudo, e CADA CAMPANHA É INDEPENDENTE** (hashtags, marcas bloqueadas, marca d'água, câmeras e falantes são POR campanha; nunca herdar de outra). Campanhas: `double-coverage/shannon-briggs` (podcast de boxe), `caleb-hammer/financial-audit` (Financial Audit; marca d'água central; nenhum outro logo), `streams/BenDaDonnn/puffco` (live; sem briefing ainda). Regras comuns a todas: sem vídeo/imagem/voz gerados por IA, sem imagem negativa/enganosa do convidado, texto de tela em inglês.
1. `docs/planejamento/automacoes/01-extracao-cuts.md` — plano de extração de cuts (fonte da verdade do fluxo).
2. `docs/planejamento/automacoes/02-exportacao-editores.md` — exportação para editores e riscos.
3. Se `graphify-out/graph.json` existir, rodar `graphify query "<pergunta>"` antes de buscar em arquivos.

## Estrutura
```
app/                       A CASA DE TUDO (não existe scripts/): código em app/factories (cada factory = pasta app/factories/<nome>/ com factory.json
                           `factory/1` + cli.py com `register(sub)` + código); app/core (paths, atomicio, contratos), app/prompts (prompts centralizados) e a factory de edição app/factories/edit (motor, receitas em recipes/) e a factory de motion app/factories/motion (interlúdios, elementos HyperFrames, estilos em styles/): ver app/ARCHITECTURE.md. Camadas: cli -> factories -> core. O swarm de IA (docs/planejamento/plano-openrouter-multifase.md) entra em app/factories/agents/<nome>/, com prompts em app/prompts/.
                           Ferramenta nova vira COMANDO do app/run.py (nunca script solto): app/cli/ descobre sozinho cada app/factories/<nome>/ (factory.json + cli.py), sem lista manual. Comandos de ferramenta: transcribe, cutout, words.
                           Clipes: cuts/C##/<receita>.mp4 (+ .md); C## = id do segmento (o mesmo do julgamento cego).
                           (LosslessCut/AutoClip não estavam mais em app/ em 2026-11-30; confirmar onde estão.)
content/                     LOCAL, gitignored — nada daqui vai para o github
  <tipo>/<nome>/
    raw/                   vídeos brutos e .llc do usuário — SOMENTE LEITURA
    transcricao/           SÓ transcrição: episodio.json (Whisper), episodio.aligned.json (tempo alinhado ~20 ms), .srt/.txt, yt_meta.json, audio/ (wav 16 kHz), transcricao.log
    runs/                  descoberta de momentos: <data>_<método>/moments.json, blind_*/ (julgamento cego), candidatos_pre.json (método A legado), registro.jsonl
    avaliacao/             prata.json (gabarito), rotulos.jsonl (suas notas), publicados.csv (o que foi ao ar e as views)
    identidade/            logo e marca d'água da marca (o motor usa {identity})
    .cache/                TUDO regenerável (pode apagar): stages/ (units), align/, whisper_blocks/. Nunca versionar nem editar
    cameras/               frames de referência por câmera/anúncio + cameras.json (cx, caixas de logo)
    cuts/C##/              C## = id do segmento (o mesmo do julgamento cego). Raiz: <receita>[-<versão>].mp4 e .md (standard, split-a, split-b...: versões lado a lado
                           para você assistir); o resto em _fontes/ (clip.json, clip-<versão>.json, <receita>[-<v>].recipe.json/.ass/.filter.txt, preflight.md)
  assets/                  biblioteca global de elementos (imagens/sons/gifs) — local
  referencias/             vídeos de referência e guia de estilo — local
docs/planejamento/         planos (este fluxo)
```
Campanhas ativas (2026-12): **Caleb Hammer / Financial Audit** (vídeo em trabalho: https://www.youtube.com/watch?v=PjPpZJC1T8w, 91 min), **Double Coverage / Shannon Briggs** (41m19s, https://www.youtube.com/watch?v=1M5JCzaHF3o) e **BenDaDonn / Puffco** (live). Use `--campaign <nome>` nos comandos; o nome casa por sufixo do caminho (ex.: `financial-audit`, `shannon-briggs`, `puffco`).

## Ambiente (verificado em 2026-11-29)
- Windows 11, PowerShell 5.1 (sem `&&`/`||`), i7-1165G7 4 núcleos/8 threads, 16 GB, **sem GPU dedicada** (Iris Xe): tudo em CPU.
- Python: `py -3.12 -I <script>` (flag `-I` sempre). Pacotes: faster-whisper 1.2.1, ctranslate2, av, onnxruntime, numpy.
- No PATH: `ffmpeg`, `ffprobe`, `yt-dlp`, `node`, `git`, `gh`.
- Não instalados (instalar só com OK do usuário): opentimelineio, librosa/pydub, pycapcut.
- openai-whisper e torch não estão instalados; o cache `C:\Users\mathe\.cache\whisper\medium.en.pt` (1,4 GB) não é usado pelo faster-whisper.
- Antes de depender de uma ferramenta, conferir que existe (`Get-Command`, `pip list`); não assumir.

## Regras duras
- **Nunca** escrever, mover ou apagar nada em `raw/`, e nunca alterar o `.llc` original. Saídas vão para `transcricao/` ou `cuts/`.
- **Não apagar nada sem o usuário confirmar** (inclui o cache do openai-whisper e pastas vazias).
- Todo código fica em `app/` (não existe `scripts/`): ferramenta nova = factory em `app/factories/<nome>/` (`factory.json` + `cli.py` + código) e comando em `app/run.py`; roda com `py -3.12 -I`, aceita entrada/saída/modelo por argumento (preparado para lote) e tem teste em `app/tests/`. Nunca criar código dentro de `raw/`.
- Processos longos: rodar em background, mostrar progresso (% e ETA), gravar de forma incremental com escrita atômica (`.tmp` e renomear).
- Segredos: ver `~/.claude/CLAUDE.md`; nunca imprimir valores de env vars.
- Reportar fielmente: o que foi feito, o que falhou, o que foi pulado, e o que ficou de risco/pendente.

## Skills do projeto (usar, não pular)
- **`/clippia` (`.claude/skills/clippia/SKILL.md`): OBRIGATÓRIA antes de qualquer comando desta ferramenta.** Converte a forma longa `py -3.12 -I -X utf8 app/run.py ...` em `clippia <comando>` (já no PATH) e ensina `--compact`/`--json`. Se você escreveu `py -3.12` numa chamada, pare e reescreva.
- **`/clip-preflight` (`.claude/skills/clip-preflight/SKILL.md`): OBRIGATÓRIA antes de renderizar ou entregar qualquer clipe novo ou alterado**
  (cold open, `parts`, `--units`, trecho acrescentado/removido) e antes de entregar de novo um clipe que o usuário criticou. Passo 1: `app/run.py clip ... --preflight-only`
  (ou `render --spec ... --recipe ... --preflight-only`) gera `cuts/C##/_fontes/preflight.md`. Passo 2: ler o roteiro como espectador frio e responder as 7 perguntas da skill
  (sobre quem é, a quem cada he/him aponta, conhecimento prévio, gancho se cumpre, 3 s iniciais, imagem negativa, emendas). Só então renderizar.
  ERRO do pré-voo (`referente_ambiguo`, `pronome_sem_referente`, `logo_no_quadro`, `patrocinio`, `split_sem_foto`, `video_logo_no_crop`, `imagem_negativa`, `split_sem_video`, `menciona_ia`, `marca_no_texto`, `japones`, `cta_invalida`, `final_incompleto`, `fases_invalidas`, `contexto_antes_do_gancho`) **bloqueia o render**; `--ignore-preflight` só com decisão explícita do usuário.
  A crítica do usuário a um clipe costuma ser de **compreensão**, não de estética (caso C22: Foreman x Ali).
- **IA (OpenRouter, só modelos `:free`)**: `llm-models-refresh`, `llm-ping`, `llm-budget`, `prompts-check`, `llm-task-smoke` (factory `app/factories/agents/models/`); a chave fica no `.env` (nunca ler/imprimir); prompts só em `app/prompts/`; ver `app/ARCHITECTURE.md` seção IA.
- **Swarm de IA (passo 2)**: `swarm-run [--until FASE]`, `swarm-status`, `swarm-approve critic [--ids k001,...]` (factory `app/factories/agents/swarm/`, grafo em `swarm.json`): episode_map -> moment_finder (votação 3 modelos) -> critic (debate 2 rodadas) -> PORTÃO humano (`runs/<data>_swarm/critic.gate.md`) -> `moments.json` (moments/1) que `clip --run` já consome. Depois do critic (sem esperar o portão, em modo provisório): `fit` (duração 25-60 s por código) -> `creator` (pacote de postagem + rascunho `cuts/C##/_fontes/clip-ai-draft.json`, só pré-voo, nada renderizado) -> `rules_reviewer` (só agrava) -> `swarm-visual`/`--with visual_check` (visão sobre MP4 já renderizado); `swarm-benchmark` mede contra prata/rótulos. Rascunho da IA ainda exige `/clip-preflight` e o OK do usuário antes de renderizar.
- **Criativo na IA (passo 4)**: `swarm-visual-plan --campaign C --clip C## [--candidates 3]` (agente `visual_planner`: o `visual_plan` do nível avançado escrito por modelos free e validado/reparado por código -> `cuts/C##/_fontes/clip-adv-swarm.json`) e `swarm-make --campaign C [--ids ...|--clips ...] [--render] [--visual]` (fit -> creator -> visual_planner -> pré-voo -> render -> clip-score -> visão; lê só `runs/<run>/RESULTADO.md`). Nunca roda `swarm-approve`; o pré-voo/olho do usuário continuam valendo. SEO de postagem: `swarm-post --campaign C --clip C## [--spec clip-i] [--regen]` gera só título/legenda curta/descrição do YouTube/keywords/hashtags (creator_v2, validado por `agentes/seo.py`; `episodio_url` e `seo_foco` em `campanha.json`) e escreve `cuts/C##/<receita>.post.md`.
- **`swarm-interludes`** (`app/factories/agents/swarm/agentes/interlude_designer.py`): modelos free planejam interlúdios e criam TIPOS NOVOS declarativos (`interlude-template/1` em `motion/catalog_ai/`), validados e renderizados por código; saída `cuts/C##/_fontes/clip-i-swarm.json` + `runs/<run>/interludes_swarm.json`; LAB, rodar `/clip-preflight` antes de entregar.
- **Seleção do swarm (2026-12-01):** risco (imagem negativa, pronome, marca...) é ANOTAÇÃO no `critic.gate.md`, nunca veto; só falha objetiva rejeita; `t_min`, perfil e critérios ficam em cada `campanha.json`; o pré-portão de código (`swarm/agentes/pregate.py`) conserta antes do crítico (ver `app/ARCHITECTURE.md`).
- **`elicitacao`**: red team / pre-mortem sobre planos e cortes; usada dentro do `/clip-preflight` e nas revisões de arquitetura com o Opus.

## Receitas
- **Todo clipe sai em `split` (padrão do usuário desde 2026-11-30)**; a `standard` só quando o pré-voo permite (sem logo de patrocinador no quadro). Receitas em `app/factories/edit/recipes/<tipo>/<nome>/`.
- **`advanced-papel`** (`podcasts/advanced-papel`, nível AVANÇADO, LAB): overlay HyperFrames (colagem de papel meio-tom em código) + ffmpeg; exige `visual_plan` no clip.json; ~4 min de máquina por clipe; NÃO postar até a Reach responder sobre a regra 11. Pessoa real nunca é animada.
- **`standard-interludes`**: catálogo v2 de interlúdios (stat-counter, quote-torn, photo-collage, headline-stack, timeline-ruler; papel meio-tom com as peças do advanced) em `app/factories/motion/catalog/`; params e quando usar em `docs/planejamento/catalogo-interludios-v2.md`; prova sem IA em `cuts/C24/standard-interludes-d.mp4`.
- **`standard-cards`** (`podcasts/standard-cards`): standard com cartões OVERLAY translúcidos (mesmo `split_cards/1`), estilo sensacionalista (hook de texto + cartões narrando).
- **`standard-interludes`** (`podcasts/standard-interludes`, factory `motion`): standard com interlúdios de motion de ~2 s por cima da fala (title-slam, map-hop, speech-bubbles), podcast >= 60% visível; contrato `interludes/1` em `app/ARCHITECTURE.md`; LAB (regra 11), não postar.
- **`split-cards`** (`podcasts/split-cards`, contrato `split_cards/1`): cartões de texto/contador embaixo, para momentos sem foto nem vídeo. **`clip-score`** mede o clipe pronto (volume, fala, gancho, ritmo visual) contra `docs/estilo/metas.json`; rodar depois de renderizar. Todas as receitas normalizam para -14 LUFS. Texto de tela: nada de marca escrita (`docs/estilo/marcas_bloqueadas.json`), nada de IA/japonês.
- **`split-video`** (`podcasts/split-video`, saída `split-video-<versão>.mp4`): vídeo externo na metade de baixo desde 0 s; contrato `split_videos/1` em `app/ARCHITECTURE.md`. Material de terceiros: o pré-voo avisa de direitos; testar numa plataforma antes de espalhar.
- Famoso nomeado pela primeira vez (fala ou texto de tela) tem a foto dele na tela: pop deslizando na `standard`, foto inteira na metade de baixo no `split` (automático, congelado no `clip.json`).
- (Campanha Briggs) trechos e cartelas de ANÚNCIO do patrocinador não entram em Short: o motor corta tomadas de anúncio (câmeras `kind: ad` em `cameras.json`) e a descoberta pula as faixas de `exclusoes.json`; conferir sempre os frames.

## Fluxo de trabalho dos agentes
1. **Verificar estado real** com comandos de leitura (processos, arquivos, duração via ffprobe).
2. **Perguntar antes de executar** quando houver dúvida de escopo, e propor plano curto; esperar o OK do usuário. Não executar a pesquisa e a execução no mesmo passo.
3. **Executar o plano 01**, em ordem:
   1. Benchmark de 120 s (medium.en vs small.en; `cpu_threads` 4 vs 8; batched).
   2. Extrair áudio (wav 16 kHz mono) para `transcricao/audio/`.
   3. Transcrever a 1,0x com faster-whisper, `word_timestamps=True`, `hotwords`/`initial_prompt` com nomes do episódio, em blocos de ~5 min retomáveis. Saídas: `.json` (fonte da verdade), `.srt`, `.txt`. Comando: `clippia transcribe --campaign <c>` (factory `app/factories/transcribe`).
   4. Coletar sinais: heatmap do YouTube via `yt-dlp` (campo `heatmap`), loudness (`ffmpeg ebur128`), densidade de fala e pausas.
   5. Pré-ranquear janelas; o LLM avalia só o top ~30, **devolvendo IDs de segmento, nunca segundos**.
   6. Snap/padding no código (início −0,15–0,3 s; fim +0,3–0,6 s; ajuste ao silêncio ±1 s); validar 20–60 s e não sobrepor cortes manuais.
   7. Gerar `candidatos.md`, `candidatos.csv` e `.llc` novo em `transcricao/`.
   8. Usuário revisa no LosslessCut (`app/LosslessCut-win-x64/LosslessCut.exe`) e escolhe.
4. **Cortes finais** com recodificação (corte exato). Corte sem recodificar só como prévia (cai em keyframe).
5. **Fechar** com caminhos dos arquivos gerados e pendências.

## Papéis de agentes
- **Principal (Sonnet):** conversa com o usuário, executa, escreve código (em `app/`) e arquivos.
- **Revisor (Opus, subagente `general-purpose` com `model: opus`):** só leitura e pesquisa web; valida estratégia e riscos antes de mudanças grandes de plano. Não edita arquivos.
- Subagentes de exploração: leitura apenas. Colocar nos prompts a regra do graphify quando houver `graphify-out/`.
- Skills úteis: `elicitacao` (red team/pre-mortem sobre planos) e `skill-creator` (transformar o pipeline pronto em skill). Não há skill pronta para transcrição, corte ou CapCut/DaVinci/Kdenlive.

## Decisões já tomadas (não reabrir sem motivo novo)
- Sem áudio acelerado (atempo): degrada nomes e fala rápida.
- Uma passada de transcrição com palavras, não duas.
- Pivô de dados: JSON próprio (id, start, end, score, motivo, palavras). EDL/CSV não são pivô.
- Primeiro editor-alvo: LosslessCut. CapCut é o de maior risco (draft frágil, sem import de XML confirmado); só por último e com versão congelada.

## Pendências em aberto (perguntar ao usuário)
- Lista de nomes para hotwords (convidado, apresentadores, nomes citados). Sem isso, extrair do título/descrição via `yt-dlp` e confirmar.
- Duração-alvo dos clipes (padrão proposto: 20–60 s) e formato final (padrão proposto: vertical 9:16).
- Editor de finalização (CapCut, Resolve ou Kdenlive).
- Usar os 14 cortes manuais (0–434 s do `.llc`) como exemplo do critério do usuário (recomendado).
- Marca d'água do podcast: obter o arquivo no material da campanha (obrigatória em TikTok/Shorts/Reels).
