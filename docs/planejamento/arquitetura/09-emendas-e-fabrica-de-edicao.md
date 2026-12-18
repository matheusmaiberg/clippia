> Fonte original: `app/ARCHITECTURE.md` (seções "Corte dentro da frase: emendas e guardas de sentido (`factories/edit/seams.py`, `factories/edit/preflight.py`)" e "Fábrica de edição (`app/factories/edit`)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Corte dentro da frase: emendas e guardas de sentido (`factories/edit/seams.py`, `factories/edit/preflight.py`)
Elicitação de 2026-11-30 (Red Team, Pre-mortem, Round Table, Tree of Thoughts): o Whisper cola as palavras (82% das fronteiras com intervalo zero) e erra ±50–100 ms, então
cortar no tempo dele deixava a emenda em cima de fala (10 de 22 bordas dos C01/C12/C22 acima de −38 dB). Regra: **o texto propõe o corte, o áudio decide.**
- **Snap acústico (`seams.snap_segments`, roda no `clip` e no `render` de clip.json antigo):** leva cada borda ao vale de silêncio (<= piso de ruído + 10 dB) dentro de ±120 ms, sem
  engolir nem trazer palavra inteira. Sem vale, a borda NÃO se move e é acusada. Se a borda interna segue sem vale, tenta outra fronteira de frase com vale: **expande** (traz até 0,6 s e 2 palavras)
  ou **encolhe** no máximo 0,8 s. O relatório fica em `clip.json` (`snap_report`, `segments_origem`). Comando de medição: `app/run.py seams --clip C## [--out ab/clip.json]`.
- **Tempo morto entre falas (`seams.trim_dead_air`, receita com `dead_air.enabled`, ex.: `podcasts/dark-motivation`):** na montagem do spec (`montar_spec`, depois do snap), silêncios embutidos nos trechos maiores que `dead_air.min_gap_s` (default 0,45 s, por palavra) encolhem para `dead_air.keep_s` no total (default 0,25 s, meio a meio), cabeça/cauda inclusive. Com o wav do episódio, cada borda nova é levada ao vale com `snap`; sem vale, aplica o corte pela margem `keep_s` (fallback por margem de palavra), sem pular o gap inteiro. Os trechos tocados reais são os `segments` gravados; `segments_origem`/`dead_air_report` registram o que saiu. `dead_air_report` (schema `clip/1`) inclui `gap_de/gap_ate/gap_dur_s` (gap por palavra, diagnóstico pré-snap) e `de/ate/removido_s` (corte aplicado) + `origem_inicio`/`origem_fim` (`snap` | `margem_palavra` | `borda_segmento`) por borda. `parts_map` e `phases` são calculados **depois** do corte, então continuam verdadeiros. Sem `dead_air` na receita, desligado. O pré-voo (`preflight.md`) mostra seção "Dead-air" com duas visões nomeadas: `gap_palavra` (word timestamps, diagnóstico) e `corte_aplicado` (efetivo, com origem por borda) — deixando explícito por que o número difere do corte (ex.: fallback por margem sem vale de áudio).
- **Critério de emenda ruim (corrigido):** uma emenda junta o fim mantido do trecho A com o começo mantido do trecho B; é limpa se pelo menos UM lado é silêncio (fim de palavra + pausa, ou
  início de palavra depois de pausa) e ruim só quando os DOIS lados têm fala. `seams` mede o áudio MANTIDO junto de cada borda (não o descartado). Resultado com as palavras alinhadas:
  emendas ruins antes -> depois do ajuste: C01 1 -> 1, C12 1 -> 0, C22 1 -> 0. As emendas que sobram são fala contínua emendada em fronteira de palavra (AVISO `emenda_sem_pausa`).
- **Segmentos refeitos com palavras alinhadas:** `clip` recalcula o padding com os tempos alinhados (antes o fim do C22 incluía um "I" do começo da frase seguinte). Clip.json antigo precisa ser
  regenerado (`clip --units ...`) para aproveitar isso; só o snap é aplicado automaticamente no `render`.
- **Fade de borda do áudio:** 30 -> 15 ms (antes eram ~60 ms de queda em cada emenda: fade-out + fade-in). Golden da `standard` atualizado de propósito.
- **Guardas no pré-voo:** `emenda_em_fala` (energia por emenda; ERRO acima de limiar+15 dB), `ressalva_cortada` (negação, condição, "but/although/thought/if", número que SAI de uma frase tocada em
  parte: ERRO), `marcador_orfao` ("excuse me / I mean" abrindo trecho emendado), `corte_em_palavra_incerta` (Whisper com p < 0,6 ou duração < 0,06 s), `emendas_demais`
  (> 6 ou > 1 a cada 4 s) e a tabela "Frases alteradas pelo corte (origem -> tocado)" no `preflight.md` para o humano aprovar regra 9.
- **Sinal promessa/viewer (AVISO por padrão):** o pré-voo também emite achados `promessa_*` (`core.viewer_promise`) sobre clareza da abertura 1s (âncora concreta, sem host/CTA/deíctico órfão, alinhamento com payoff). Sinal novo = AVISO por padrão (não bloqueia); `pronome_sem_referente`/`referente_ambiguo` existentes continuam valendo.
- **Ainda não feito (plano):** limpeza automática de repetição/falso começo nas pontas, cláusulas como unidade do LLM (contrato `moments/1` estendido, nunca índice de palavra),
  alinhador forçado (wav2vec2; precisa de torch) e teste cego sobre o MP4. O Whisper some com as hesitações ("uh/um": 8 em 41 min), então cortar hesitação pelo texto não funciona.

## Fábrica de edição (`app/factories/edit`)
**Receita = formato; clip.json = conteúdo.** Mudar o visual/áudio de todos os clipes novos = editar `recipe.json`, nunca o código.
- **Saída por clipe** (`<campanha>/cortes/C##/`, raiz em `settings/paths.yaml`; legado `content/<...>/<campanha>/cuts/C##/` só leitura; o id C## do segmento, o mesmo do julgamento cego; o nome descritivo fica no clip.json): raiz só com o `<receita>-<v>.mp4` promovido (um por receita) e o `post.md` derivado
  do `_fontes/post.yaml` (fonte única de postagem — ver `21-seo-postagem.md`). Em `_fontes/`: `clip.json` (compartilhado), `<receita>.recipe.json` (cópia do que foi usado),
  `<receita>.ass`, `<receita>.filter.txt`. Nunca nomear arquivo com parâmetros (`x115`, `riser`, `v2`): isso é a receita.
- **Sem receita padrão obrigatória** (o `split` deixou de ser o padrão; a receita vem da campanha/decisão do usuário). Fotos do split são AUTOMÁTICAS e congeladas no clip.json (`split_auto`):
  `people.plan_photos` põe a foto inteira de cada famoso quando ele é nomeado (texto de tela = desde 0 s), cada foto fica >= 2,5 s e, se passar de 8 s, rodízio com outra foto da
  mesma pessoa; sem famoso com foto, foto genérica de boxe (tags `fallback_q`) com aviso; sem nada, a receita recusa. Só entram fotos liberadas (licença/IA/logo/sensível).
- **Receitas existentes:** `podcasts/standard` (aprovada: 9:16, zoom-out 30%/2,5 s, hook na altura da cabeça, legenda 2 palavras em uma linha, barra, marca d'água,
  riser, 1,15x) e `podcasts/split` (vídeo 1080x960 em cima, foto 1080x960 embaixo, legenda no meio, sem hook/pop). Cada receita é uma cópia independente.
- **Comandos:** `clip --name "descrição" [--id C07] (--moment m003 --run RUN | --units uA-uB[,uC-uD] | --segs a-b,c-d) --hook "L1|L2" --title ... --tags ... [--say "frase=img.png"]`
  e `render --spec .../_fontes/clip.json [--recipe podcasts/split]`.
- **O que é determinístico (zero tokens):** corte e padding pelas palavras vizinhas (`resolve.py`), jump cut de enrolação curta (regex na receita), plano de câmera
  (troca de plano por `scene` do ffmpeg + identificação da câmera por miniatura contra `<campanha>/cameras/*.jpg`; plano desconhecido cai no cx padrão com aviso),
  gatilhos por frase dita (pop do PNG, troca de foto no split), legenda ASS sem sobreposição, grafo ffmpeg, MD do post, checagem de asset no manifesto
  (licença/IA/logo). **O que ainda custa tokens:** escolher o momento (método C), o texto do hook e o título. Próximo passo barato: o prompt v2 já pedir
  `overlay` e `title` por momento.
- **Garantias:** `standard` tem teste golden (filtro idêntico byte a byte ao aprovado) e a re-renderização pelo motor deu SSIM 1.0 contra a versão manual.
  Renderização recusa clipe sem marca d'água, asset bloqueado e duração fora de 15–60 s (aviso).
- **Nota (regra 12, campanha Briggs):** o que a campanha não quer é ANÚNCIO do patrocinador no Short (trechos/cartelas), não a camiseta; as caixas de logo do Briggs foram removidas do `cameras.json`. A receita `split` recorta o vídeo acima desse
  logo (janela da fonte y 0–800). Conferir sempre os frames antes de postar.
