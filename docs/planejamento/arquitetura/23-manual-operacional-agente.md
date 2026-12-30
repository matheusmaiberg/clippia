# 23 — Manual operacional do agente (novo canal / nova campanha)

> Lar canônico: `docs/planejamento/arquitetura/` (roteador `docs/planejamento/AGENTS.md` → "manual operacional / novo canal"). Checklist executável, PT-BR direto.
> Escopo: da coleta da campanha no Content Rewards à submissão do clipe — sem redescobrir nada.
> Evidência: campanha `guillaume-dulude` (2026-12-15) — `docs/prds/guillaume-dulude-fluxo-01/{prd,tempos}.md`; plano de câmeras em **HOLD** (`docs/prds/cameras-desacopladas/plano.md`, nada implementado além do aviso barato multirosto).
> Verificação: cada comando abaixo foi conferido com `<comando> --help` nesta sessão (31 verificações, Apêndice A). O que não pôde ser confirmado está marcado **VERIFICAR** no texto — nunca inventar.

---

## 0. Boot de sessão (2 min)

- [ ] Skill `clippia` invocada **sempre** antes de qualquer comando (regra de ouro: `clippia <cmd>`, nunca `py -3.12 ... app/run.py`).
- [ ] Skill `clip-preflight` lida antes de montar/alterar qualquer clipe novo (e ao reentregar clipe criticado).
- [ ] `clippia workflow status --campaign <apelido>` (`--episode <e>` se a campanha tem 2+ lives) — o próximo comando exato sai daqui. `workflow run [--until FASE]` executa as fases automáticas e **para** nas manuais; nunca roda `clip-review`, `gatilhos-approve` nem render sem `--render`.
- [ ] ICM (antes de mexer / ao terminar): `docs/planejamento/AGENTS.md` (tarefa→arquivo) + `docs/planejamento/arquitetura/README.md` (tema→doc NN). Mudou comportamento/contrato/fluxo/comando? atualize o doc NN dono no mesmo passo (regra no README da arquitetura).
- [ ] Ler, da campanha em foco: `documentos/REGRAS.md` + `documentos/fontes.yaml` (mandam sobre qualquer default) e `.clippia/campanha.json` (política: grupo/plataformas Postiz, template de clipe, sinais).
- [ ] Env vars só por referência, nunca imprimir valor: `Test-Path Env:\NOME` ou `[ -n "$env:NOME" ]`. Chave NVIDIA fica no `.env` — **nunca ler/imprimir**. Se faltar, perguntar ao usuário.
- [ ] Economia de tokens: `clippia --compact`/`--json` (ler `dados` antes de `resumo`); log completo só em `.cache/clippia/<comando>-<ts>.jsonl` quando o resumo não bastar.
- [ ] Nunca ler mp4 nem transcrição inteira: inspecionar por trecho com `clippia words INI FIM --campaign <c> [--episode <e>]` e `clip-score`.
- [ ] Pré-voo: ler **só** `cortes/C##/_fontes/<v>/preflight.md` (legado: `_fontes/preflight.md`), nunca o exit code (ver §3).

## 1. Campanha nova do zero

> **Contas da marca ainda não existem?** Criar/configurar/aquecer (perfil browse dedicado da marca, FB/YouTube/X/Instagram/Google, conexão no Content Rewards sem autorizar conta errada, projeto Concat já com os assets) → **`24-contas-da-marca-aquecimento-e-projeto-concat.md`** (evidência kazlic, 2026-12-29). Sem senhas/códigos naquele doc — só onde recuperar.

### 1.1 Coleta (scraper)

- [ ] Edge pareado no ar (CDP 9222, logado no Content Rewards) — sem ele o tick degrada com `browser_cdp_erro` em tudo.
- [ ] Descoberta normal: `clippia scraper tick` (`--dry-run` = zero escrita). CPM **desconhecido** (None/0 no payload real) entra como candidata `cpm_desconhecido` — **não** é `cpm_abaixo_piso`; só CPM real < piso barra.
- [ ] **URL forçada** (bypass de discover — categoria fora dos termos, ex. `Entertainment`, ou CPM desconhecido): `clippia scraper collect <url>` (`--dry-run` zero escrita). Coleta 1 campanha na prateleira **sem filtro RF20 nem teto de pastas**; pasta já existente ⇒ `ja_existente`, zero navegação/escrita. Sem provider live = `browser_indisponivel` nomeado (nunca finge coleta).
- [ ] Aprovar destino: `clippia scraper decide <external_id> aprovar --destino <tipo>/<influenciador>/<campanha>` (`--dry-run` mostra sem escrever). O `decide` respeita o cadeado do tick (`runs/.tick.lock` fresco ⇒ falha rápida nomeada `tick_em_execucao`, nada escrito) — esperar o tick acabar, não forçar.
- [ ] Promover: `clippia scraper promote` (imprime o plano) e repetir com `--confirm <plan_sha1>` do plano. `--rollback <run_id>` desfaz pelo journal.
- [ ] Projetar: `clippia scraper project --campaign <apelido>` (`--snapshot <json>` opcional; `--dry-run` só diff). Gera `documentos/fontes.yaml` (episódios), `documentos/REGRAS.md`, `.clippia/campanha.json`. ⚠️ Histórico guillaume: snapshot cru com `queries."submissions/summary/campaign"=[null]` foi rejeitado — remédio foi cópia limpa sem o `[null]`. **VERIFICAR** se o loader tolerante (proposta P4) já cobre o caso hoje; o sintoma a reconhecer é o mesmo.

### 1.2 Projeção manual (o que o `project` não adivinha)

Conferir/editar em `.clippia/campanha.json` da campanha (template pronto e testado no PRD §11.3):

- [ ] `marca_dagua`: sem a chave o default é `arquivo`; brief "sem logos/watermarks" ⇒ gravar `"nenhuma"` (foi o que a sessão principal fez na guillaume — sem isso o portão de marca d'água barra/render errado).
- [ ] `postiz.group` + `postiz.platforms`: guillaume = grupo `business`, `[youtube, tiktok, instagram, facebook, x]`. Política do usuário (2026-12-15): postar em **todos** os canais conectados, mesmo fora do payout (Facebook/TikTok têm monetização própria).
- [ ] Bloco `clip` (template, fallback — explícito do autor no spec sempre vence, inclusive `""`):

  ```json
  "clip": {
    "eyebrow": "• DR. GUILLAUME DULUDE",
    "watermark": null,
    "hashtags": ["psychology", "communication"],
    "keywords": ["psychology", "communication", "Dr. Guillaume Dulude"],
    "caption_tpl": "{hook} Dr. Guillaume Dulude explains it. Follow for more psychology that actually helps."
  }
  ```

  `caption_tpl` aceita `{hook}`/`{title}`/`{name}`/`{cta}`. `description_yt` **não** sai de molde (segue authored por clipe; sem ele o seed do post cai em título+hashtags).
- [ ] Handles/arquivos de watermark **por plataforma**: a receita `janela-elegante` declara PNGs `watermark-youtube/tiktok/instagram.png` na identidade — **VERIFICAR** os nomes reais na pasta `identidade/` da campanha antes de referenciar.
- [ ] `documentos/REGRAS.md` + `documentos/fontes.yaml`: regras de marca/hashtags/logo/câmera são **por campanha** — não herdar de outra. Sem vídeo/imagem/voz gerados por IA, sem imagem negativa do convidado, texto de tela em inglês.

### 1.3 Alias, download, transcrição, momentos

- [ ] Alias à mão em `settings/campaigns.yaml` (nenhuma CLI cria apelido): `aliases:` (apelido → caminho **com `<tipo>`**, ex. `guillaume-dulude: "podcast/guillaume-dulude/dr-guillaume-dulude"` — corrigir o nome real ao gravar), `domains:` (assets-find/smart) e `postiz_groups:` quando `campanha.json` não declarar `postiz.group` (o do `campanha.json` tem precedência).
- [ ] Download dos episódios: caminho scraper = `clippia scraper download --campaign <apelido>` (plano → `--confirm <plan_sha1>`; `--snapshot` obrigatório exceto com `--rollback`). Caminho avulso: `clippia download-episode --campaign <c> --url <link> [--arquivo <nome>] [--max-res <px>]` → `bruto/` (só por pedido explícito do usuário). `bruto/` e `.llc` são **somente leitura** — nunca escrever/mover/apagar. Desde 2026-12-19 o download também persiste `transcricao/yt_meta.json` com os capítulos do YouTube (vieram no info do yt-dlp; antes eram descartados) — `episode_map`/`pool`/`metrics` os consomem sem custo extra; falha ao gravar a meta é só `AVISO`, não derruba o download (detalhe em `arquitetura/05`).
- [ ] **Antes do transcribe**: `clippia doctor --fix` (dry-run: lista daemons órfãos do fsmonitor). Com órfãos ≥1 h/pai morto, `--fix --apply` encerra só os listados. Sem isso o transcribe morre de `mkl_malloc` (incidente guillaume: 1.045 daemons, 43,6 GB).
- [ ] Transcrever: `clippia transcribe --campaign <c> [--episode <e>]`. Default **NÃO-batched** — e não trocar sem OK: `--batched` é ~26% mais rápido no slice, mas funde segmentos e perde palavra (muda o artefato-fonte). Defaults confirmados no código (`app/factories/transcribe/cli.py:90-103`): `--model medium.en`, `--threads 4`, `--block 300`. ⚠️ **VERIFICAR/bug**: `clippia transcribe --help` hoje **quebra** (`ValueError: unsupported format character` no help do `--batched`) — flags conferidas lendo o parser, não a help. Pós-transcrição/reparo aplicado: hook best-effort gera `contexto-<ep>.md` (`pos-transcricao`/`pos-repair-gaps`); falha só avisa, nunca derruba.
- [ ] (Opcional, corrida de publicação) Legenda automática do YouTube: `clippia captions --campaign <c> [--episode <e>] [--force]` → `transcricao/<ep>.yt.json` + `<ep>.yt.txt` **provisórios** no schema do Whisper. Exige `url:` declarada em `fontes.yaml`; sem legenda publicada ainda sai ≠ 0 (repetir depois ou seguir com o `transcribe`). **Não** substitui o Whisper nem entra nas fases automáticas do workflow — é o texto aproximado para antecipar a descoberta de moments; o corte final continua no Whisper + `align` (detalhe em `arquitetura/05`).
- [ ] Unidades: `clippia units --campaign <c> [--episode <e>] [--force]`. Palavras por trecho: `clippia words INI FIM --campaign <c> [--episode <e>] [--file <json>]`.
- [ ] Momentos (swarm): `clippia swarm run --campaign <c> [--episode <e>|all]` → gera `documentos/moments.md` (só nota, sem portão). Ler o ranking como **leitor frio**: gancho na 1ª fala, promessa cumprida dentro do trecho, banda-alvo **25–60 s** de edição. Momento fora da banda: montar cortando (início no hook, fim na frase do payoff) via `--segs`/`--units` — não esticar enchendo silêncio. A faixa genérica 20–45 s do scorecard é **aviso**, nunca gate (decisão PRD §9.1#6; elegante é desenhada para ~45 s).

## 2. Postagem e submissão — ordem obrigatória

Ordem: **render conferido (§3) → post-build/post-check limpos → post-send/post-upload (TikTok browser ∥ bloco Postiz) → submissão ao destino resolvido (Content Rewards × Whop/Reach) em ≤30 min**. Métodos/flags/registro e o roteio por destino moram em `arquitetura/21-seo-postagem.md` (§§Métodos de postagem e submissão roteada, 2026-12-22); o passo a passo operacional mora na skill `clippia` (`referencias/comandos.md` §§Métodos/Postagem paralela/Content Rewards-Whop; `referencias/tiktok.md`).

**Fluxo novo (kazlic e marcas browse) — `post-job` + `submit-queue`:** ordem exata: `clippia post-job --campaign <c> --clip C## --platform <p>` (publica fase a fase; verify exige URL viva) → o job grava `submit_at` (~20min após publish/verify, atraso só em estado em disco) → `clippia submit-queue --campaign <c> --submit` (submissão no CR/Whop). Proibições: não submeter antes do `submit_at`; não forçar expired sem OK explícito (`--force-expired`); não usar `post-send` como caminho da marca. O fluxo velho abaixo (Postiz/`post-send`/`post-upload`) segue válido para outras campanhas — não foi removido.

- [ ] Texto da postagem vem da **versão promovida**: `clippia post-build --campaign <c> --clip C##` gera/atualiza `_fontes/post.yaml` (fonte — edite este) + `post.md` derivado (nunca editar o `.md`). Se o spec foi editado depois do render, `post-build --refresh` re-semeia **só** origem `render` stale (nunca `ia`/`usuario`).
- [ ] `clippia post-check --campaign <c> --clip C##` limpo (sem ERRO ⇒ exit≠0; corrigir o `post.yaml`, não o `.md`).
- [ ] Cola de postagem (Fase 1/2, 1 comando): `clippia post-upload --campaign <c> --clip C##` (ou `clippia workflow upload --campaign <c> --clip C##`). Sem `--confirm`: post-check + dry-run completo e PARA (nada enviado). Com `--confirm` (decisao explicita): envia de verdade e encadeia coleta de releaseURL com wait limitado (`--wait`/`--interval`, default 180s/15s) + deadline CR; termina com link ou pendencia nomeada; nao reenvia cego (proximo passo = coleta read-only, nao resend).
- [ ] Postiz: `clippia post-send --campaign <c> --clip C## --confirm` (**sem `--confirm` é dry-run** — nada sai). Caminho provado: `--platforms youtube,facebook,instagram` **explícito**. Sem `--platforms`, plataforma da cfg sem canal no grupo vira AVISO e pula (corrigido em teste na Rodada 9-A; **prova viva pendente** — na dúvida, use explícito). `--platforms` explícito com canal ausente **barra** com erro nomeado.
- [ ] Grupos/contas: `clippia postiz-accounts --campaign <c>` resolve o grupo da campanha e lista as contas (sem `--campaign`: todos os grupos). Hash: o grupo `business` da guillaume **não tem instagram** conectado — conferir antes de prometer plataforma.
- [ ] **TikTok browser-first automático** (app TikTok do Postiz devolve `ERROR App not approved for public posting` — esperado, não retry): `browserpost.publicar_tiktok` no Edge pessoal via browse/Bridge (anti-duplicata no Studio/content, cópia em Temp <50MB, capa thumb externa/frame, `legenda_curta` exata), em trilha paralela ao bloco Postiz; `--no-tiktok-browser` volta ao TikTok ao Postiz; o caminho manual no Studio fica só como fallback (`referencias/tiktok.md`).
- [ ] Conferir `releaseURL` publicado: `postiz posts:list` (CLI **externo** do Postiz, não é subcomando `clippia`; filtros `--customer <id>`, `--startDate/--endDate` ISO) filtrado pela janela do post — URL presente = publicado de verdade, não só agendado.
- [ ] **Submissão ao destino em ≤30 min** da postagem (YouTube/Instagram/TikTok nas plataformas pagas; Facebook postado, mas fora das pagas do Whop jake-paul — a UI recusa, não insista). Coletor somente-leitura: `clippia contentrewards-links --campaign <c> --clip C## [--wait <s>] [--interval <s>] [--tiktok-url <url>]` (poll `postiz posts:list` por `postId`, fallback `posts:missing`; deadline = envio+30min em `dados`, com `dados.destino` resolvido best-effort; exit ≠0 se pendente, preserva links parciais). Submissão automática roteada por destino: `clippia contentrewards-links --campaign <c> --clip C## --submit [--campaign-id <id>] [--dry-run]` — Content Rewards (`contentrewards.com`) via API dentro da página logada (`crsubmit.submeter`: candidate-videos p/ dedupe → POST submissions) × Whop/Reach (`reachclipping.whop.site`) via DOM (`whopsubmit.submeter_whop`: Submit clip → "Or paste a link" → "Clip link 1" → "I've read…" → Submit → "Clip submitted!"/"In review", validado ao vivo 2026-12-22 no C018); resolução por host/`source` da campanha (`contentrewards.destino_submissao`); `destino_desconhecido` = nada submetido. Origem padrão na CLI (`--browser auto`) = prefere o Edge pessoal via extensão browse conectada (com `--cr-cdp-url`/env explícito usa CDP; sem browse conectado cai no profile legado — não usar como caminho novo; login único manual no site do destino; deslogado = `login_necessario`, sem preencher nada). Manual comprovado segue como fallback nos dois destinos: página da campanha → "Enviar clipe"/Submit clip → colar o link → "Li os requisitos"/"I've read" → conferir "Clipe enviado"/"In review" por plataforma. Estourou a janela? Mirar <30 min, usar sem pânico. Detalhe/fatos: `arquitetura/21-seo-postagem.md` §§Métodos de postagem e submissão roteada.
- [ ] Registrar a URL manual no tracking da campanha (`url_post`/`postiz_id` quando houver) p/ `metrics`/submitter enxergarem os dois caminhos.
- [ ] **Marca com perfis browse dedicados (kazlic): `clippia post`** — fila YT→CR→IG→CR→X→CR com assert dos dois perfis (`--check-profiles`), estado idempotente `.clippia/post/<CLIP>.json` (`post-state/1`), relógio de 30 min por plataforma e bloqueio TikTok após 3 falhas de verificação; sem ação = dry-run. Runbook completo: `24-contas-da-marca-aquecimento-e-projeto-concat.md` §4.1. Postiz continua opcional atrás de `posting_profiles.<camp>.postiz.enabled` (default desligado = ponte browse).

## 3. Clip novo ponta a ponta (tempos medidos)

### 3.1 Escolha do momento e dos trechos

- [ ] Voltar às `words` do trecho candidato como **espectador frio**: a quem cada "he/him/she" se refere? Que conhecimento prévio o trecho exige? O gancho promete o que o fim entrega? (skill `clip-preflight`).
- [ ] Banda 25–60 s; fora da banda ⇒ cortar na montagem, nunca esticar.

### 3.2 Quem está em tela (guest × host) — o erro mais caro

- [ ] Identificar quem é guest e quem é host comparando com um **frame de closeup conhecido** da pessoa. **Nunca confiar em track/autocam** para identidade: o autocam (`face.track` esparso, 1 rosto/amostra por `prefer`) escolhe a pessoa errada em wide **em silêncio** (medido: `3000–3008 cx=420` numa janela cuja fala é da pessoa da direita).
- [ ] Wide multirosto (2+ rostos): conferir frames dos trechos antes de fechar janelas. O detector acha as 2 pessoas ~100% do tempo — o problema é **qual** cx usar. Ressaídas: janela explícita `[de, ate, cx]` em `spec.cameras` (fonte origem, medida no frame) tem precedência máxima e sempre vence; bloco sem janela cai em `default_cx` (centro entre as duas pessoas = ninguém) com aviso `(padrão)` ⇒ gate do render barra >1,5 s.
- [ ] Aviso barato vigente (Rodada 9-B): trecho multirosto emite aviso nomeado "câmera escolheu rosto possivelmente errado — confira" no build/render. Plano completo de câmeras desacopladas (shots por episódio) está em **HOLD** aguardando OK do usuário — não existe comando `cameras-plan` hoje. **Nunca aprovar plano de câmeras sem o usuário** (§5).
- [ ] Segmento A de host vazando para clipe do guest é o sintoma típico: conferir o **primeiro** trecho com frame (§3.4) antes de renderizar o resto.

### 3.3 Montar + pré-voo

```
clippia clip --campaign <c> [--episode <e>] --id C## --name "<Título>" \
  (--units uA-uB[,uC-uD] | --moment m### --run <id> | --segs a-b,c-d) \
  --hook "L1|L2" --title "..." --recipe <receita> --preflight-only
```

- [ ] `--id` aceita `005`/`5` e normaliza p/ `C005`; pasta nova nasce `004 <nome>` pelo `--name` (pasta existente nunca é renomeada). `--recipe` vem da campanha/decisão do usuário (`simple-plus` para momentos do swarm) — sem receita padrão obrigatória, sem marca escrita na tela, sem japonês no texto.
- [ ] `--preflight-only` persiste o spec em `_fontes/<v>/clip.yaml|json` sem renderizar. **Ler `preflight.md`; ERRO bloqueia.** O exit code continua **0** mesmo com ERRO (só `--strict` muda) — quem manda é o arquivo. `--ignore-preflight` só com decisão explícita do usuário (§5).
- [ ] `final_incompleto` = palavra final cortada pela borda do segmento ⇒ recuar/estender à **frase completa** (o snap atual nunca pousa no interior de palavra e expande até cobrir a palavra — Rodada 5; spec manual/`--segs` ainda pode disparar).
- [ ] `emenda_em_fala` = emenda no meio da fala ⇒ **fundir os trechos** (o builder junta adjacentes acima de `MAX_SPANS=7` trechos; a sugestão do pré-voo nomeia as palavras dos dois lados — mover para a pausa entre elas).
- [ ] Corte estendido (≥4 trechos **e** ≥40 s finais): o builder gera `phases` default (1º=hook, último=payoff); spec montado à mão sem `phases` ⇒ ERRO `fases_obrigatorias`.
- [ ] Câmeras automáticas no caminho: com tracking na receita e `spec.cameras: []`, `clip`/`render` rodam a detecção esparsa **antes** do pré-voo e regravam o spec (exceto `--no-camera`). Falha/vazio = erro nomeado com o comando manual exato (`faces`/`track` com `--spec <clip.yaml>` explícito contornam a resolução por pasta ambígua). Wide resolvido por autocam ≠ wide certo — §3.2 manda conferir.

### 3.4 Render + conferência de frames (obrigatório)

```
clippia render --campaign <c> --spec <cortes/C##/_fontes/<v>/clip.yaml> --recipe <receita> [--version <letra>]
```

- [ ] Nunca sobrescrever versão entregue: nova versão = nova letra (`-a`, `-b`, …). Render idêntico é barrado pela guarda (`content_hash` + `engine_marker` sha1 de `captions.py`+`graph.py` entra no hash desde a Rodada 9-C: fix de legenda/código muda a identidade e libera re-render; espec repetido após edição nesses arquivos pode gerar 1 render duplicado ~25–45 s — direção segura).
- [ ] Depois do render, **extrair frames e lê-los** (3+ instantes cobrindo hook/meio/fim), ex.:

  ```
  ffmpeg -ss 2  -i <mp4> -frames:v 1 -y <temp>/f02.png
  ffmpeg -ss 15 -i <mp4> -frames:v 1 -y <temp>/f15.png
  ffmpeg -ss 28 -i <mp4> -frames:v 1 -y <temp>/f28.png
  ```

  (sintaxe padrão ffmpeg; **VERIFICAR** na 1ª execução do agente novo canal — não executado na sessão que escreveu este manual). Conferir em **cada** frame: pessoa certa em tela (guest × host, §3.2), hook/manchete legível, legenda presente e sem colidir com borda clara (caption branca sobre borda branca da janela luxury foi defeito real — se colidir, é defeito de spec/receita, não de leitura); com `captions.kinetic` + `face_anchor`, conferir também se a coluna ao lado do rosto não cobre boca/microfone nem sai da janela — ajustar `gap_px`/`face_half_px`/`grid_*` na receita.
- [ ] `clippia clip-score --campaign <c> --clip C## [--all]` e consertar o que for defeito (correção de TP: quando o relatório acusar TP > 0, override no spec `audio.loudnorm.TP: -3` e re-renderizar nova versão — foi o caso de 1 clipe desta campanha; a receita `janela-elegante` declara `TP: -1.5` e o TP estourado foi só daquele clipe).
- [ ] Se editou o spec depois do render (TP, caption, título): `post-build --refresh` (só origem render stale) e `post-check` limpo **de novo** antes de postar (§2).

## 4. Armadilhas já pagas nesta campanha (checklist)

- [ ] **fsmonitor órfão antes do transcribe**: `clippia doctor --fix` → `--apply` só nos listados. Sem isso: 4× `mkl_malloc`, ~3,5 min de limpeza manual.
- [ ] **CPM 0 ≠ abaixo do piso**: payload real sem campo de CPM ⇒ `cpm_desconhecido` (candidata p/ triagem), nunca descarte silencioso. CPM real < piso continua barrando.
- [ ] **Categoria fora do discover** (`Entertainment` ∉ termos `podcast/gaming/business`): campanha invisível por horas ⇒ `scraper collect <url>` forçado.
- [ ] **Spec órfão a/b/c**: versões `_fontes/<letra>` com spec e sem `saida.json` ao lado de versão renderizada (15 candidatos nos 6 clipes guillaume; 26 dirs, 4,3/clipe). **Só listar** (`versoes_spec_sem_saida()` em `core/cliplayout.py`); **nunca apagar sem OK do usuário** (§5). Pasta vazia `00N` pelada não envenena mais o id (rollback sem arquivos), mas spec duplicado por versão continua custando build+pré-voo por letra.
- [ ] **Render idêntico barrado** (`content_hash` + engine marker): spec "igual" ao já renderizado ⇒ SystemExit. Mudar texto/cor de captions **não** entrava no hash (só encode) — engine marker de `captions.py`/`graph.py` corrigiu; se a guarda barrar um re-render legítimo pós-fix, reporte, não apague a versão na mão.
- [ ] **Caption branca sobre borda branca da janela luxury**: defect de contraste real — conferir nos frames (§3.4).
- [ ] **Segmento A de host vazando p/ clip do guest**: conferir frame do 1º trecho (§3.2/§3.4); autocam `prefer` troca de pessoa sem aviso em wide.
- [ ] **post_stale após editar spec**: `post-build --refresh` + `post-check` limpo antes de postar; texto de postagem sempre lido da **versão promovida** (`promoted_clip`), nunca do 1º spec sob `_fontes/`.
- [ ] **TP estourado só neste clip**: medir com `clip-score`; conserto = override `audio.loudnorm.TP: -3` no spec + nova versão (§3.4).
- [ ] **Cadeado do tick** (`runs/.tick.lock`): `decide`/`collect` podem falhar rápido nomeado — esperar o tick, não insistir em loop.
- [ ] **Snapshot `[null]` no project**: ver §1.1/VERIFICAR.
- [ ] **Postiz 503 transiente**: leituras têm retry curto (1 s/2 s); escrita (`posts:create`) **fora** do retry por desenho — erro permanente sai nomeado na 3ª tentativa, sem duplicar post.

## 5. Decisões/gates que são do USUÁRIO (nunca do agente)

- [ ] `clip-review` e `gatilhos-approve` — **a IA nunca roda** (regra R1 do plano effects-library).
- [ ] `--confirm` de post público (`post-send`): dry-run é o default seguro; publicar exige OK.
- [ ] `--ignore-preflight` (render/post com ERRO no pré-voo): só decisão explícita.
- [ ] Aprovar plano de câmeras (F0–F3 em `docs/prds/cameras-desacopladas/plano.md`) e trocar default de transcribe (`--batched` como padrão): **gate do usuário**, ganho medido ≠ aprovado (§1.3).
- [ ] Apagar qualquer coisa: órfãos de `_fontes/`, cache, `.clippia/`, pastas vazias em `bruto/` — listar primeiro, apagar só com confirmação.
- [ ] Qualquer escrita/movimentação em `bruto/` (e legado `raw/`) e `.llc`: somente leitura, sem confirmação nem se toca.

## 6. Tempos de referência (`guillaume-dulude`, 2026-12-15) e onde está o teto

Medidos dos `.cache/clippia/*.jsonl` do dia (todas as campanhas operadas no dia — ordem de grandeza do loop, não custo exato por clipe; `wall_s` do evento `FIM`) e de `tempos.md`/PRD §12:

| Etapa | Medido | Nota |
|---|---|---|
| Coleta avulsa (`scraper collect`) | ~1 min | snapshot→prateleira; tick completo ≈3m20s de máquina |
| Decide/promote/project | segundos (×3) | miolo é espera de cadeado ~43 s |
| Download ep1 (557,7 MB) | **160,1 s** (~3,5 MB/s) | serial ep1→ep2, sem sobreposição c/ transcribe |
| Transcribe ep1 (`medium.en`, ~117 min de áudio) | **3.583 s (~60 min/ep, 1,97x)** | **TETO do pipeline** (~80% do relógio URL→postável) |
| Units | ~0,2–1 s | 1.463 unidades |
| Captions YouTube (`captions`, 2026-12-19) | segundos (download+conversão; json3 do sean-omalley = 869 KB) | disponibilidade do ASR é externa/variável: ep do Jake Paul sem legenda nem em T+20 min do upload (checagens 15:47/15:51/16:02 -03, 2026-12-19); capítulos do `-j` saem completos no ato (12 cap., 0–2132 s) |
| Swarm run (105 momentos) | **382 s** | run `20261215-043330_swarm`, ~49 chamadas LLM — por campanha, amortiza |
| Build `clip` (dia, n=22) | mediana **16,6 s** (máx 47,5 s) | inclui autocam+template; C006 = 43,0 s |
| Render (dia, n=46 c/ dry/provas) | mediana 21,1 s; renders reais ~25–45 s | C01 real 24,6 s; C006 43,3 s (encode 26,5 s) |
| `clip-score` (n=12) | mediana **1,9 s** | barato — sem desperdício |
| `post-send` (n=41) | mediana **10,5 s** | maior taxa de erro do dia: 18/40 (45%), pré-Rodada 9-A |
| Submit CR manual | ~2–4 min/clipe | browser, por plataforma paga |
| `test` suíte (dev loop, não-produção) | n=11, mediana 124 s/dia | custo de sessão, não de clipe |

**Onde está o teto e os ganhos restantes:** transcribe domina (60 min/ep). `--batched` daria ~−15 min/ep **se validado** (hoje diverge: funde segmentos, perde palavra — proposta R4-2, gate do usuário). Threads=8 não ganha (pior dentro do ruído). Restam, declaradas e não implementadas: chunk-resume com retomada por bloco (R5), paralelismo download/transcribe (P7), clone de workers. Por clipe, o ganho recorrente já entregue é ~1–1,5 min (post sem `--platforms` sem erro + texto da promovida) + condicional (aviso multirosto antes do encode; engine no hash) — o relógio continua sendo transcribe + render.

## Apêndice A — Comandos verificados × VERIFICAR (nesta sessão de escrita)

Verificados via `<comando> --help` (ou `--version`) executando de verdade — 31:

`clippia --help` · `clippia --version` · `workflow status|run|phase|make` · `scraper tick|collect|decide|promote|project|download|submit` · `campaign-init` · `download-episode` · `doctor` · `units` · `words` · `align` · `captions` · `swarm run` · `swarm make` · `clip` · `render` · `clip-score` · `post-build` · `post-check` · `post-send` · `postiz-accounts` · `faces` · `track` · `postiz posts:list` (CLI externo Postiz, não `clippia`).

**VERIFICAR** (não confirmado por help executado):

1. `transcribe --help` **quebra** hoje (`ValueError` de formatação `%` no texto do `--batched`) — flags lidas do parser em `app/factories/transcribe/cli.py:90-103`; comportamento em runtime do `--batched` não reexecutado.
2. `scraper submit` automatizado: existe e o parser confere, mas **falhou na campanha guillaume** (campo não achado) — caminho manual do §2 é o comprovado.
3. Loader tolerante do snapshot `[null]` no `project` (P4): sintoma e remédio históricos registrados; cobertura atual não reconfirmada por help.
4. Upload no TikTok Studio (browser) e clipboard/subida via temp: runbook do PRD §9.4 + sessão guillaume; não reexecutado aqui.
5. Comando `ffmpeg -ss … -frames:v 1` de conferência de frames: sintaxe padrão, não executado sobre mp4 real nesta sessão (regra: não tocar em `Cortes/`).
6. Nomes exatos dos PNGs de watermark/handle por plataforma na pasta `identidade/` de campanha nova: dependem da campanha (§1.2).

## Apêndice B — Mapa estendido de comandos (destino do que saiu da skill `clippia`)

A skill `clippia` (`.claude/skills/clippia/SKILL.md`) ficou só com regra de ouro + fluxo essencial + regras duras curtas. O mapa detalhado mora aqui e nos docs NN de `arquitetura/`:

- **Fluxo**: `workflow status|run|phase|make` (comece sempre por `status`); comandos fora da `--help` principal mas funcionais: `download-episode`, `transcribe`, `units`, `align`, `captions`, `clip`, `render` (todos com `--help` próprio — exceto o bug do `transcribe`, §Apêndice A).
- **Momentos sem swarm**: `clippia find --method heuristic --campaign <c> --episode <ep> --top 10` (lê `runs/erros.jsonl`); sinais de áudio: `clippia signals --campaign <c> --episode <ep> [--top 20] [--force]` (liga via `campanha.json.sinais`).
- **Auditoria de clipe**: `clippia clip-audit --campaign <c> --clip C## [--refresh-preflight]` → `_fontes/erros.json` + `runs/erros.jsonl`; emendas: `clippia seams --campaign <c> --clip C##`.
- **IA preparo/avaliação** (NVIDIA direto; nunca ler/imprimir chave): `clippia llm-ping` · `llm-models-refresh` · `llm-prepare [--batch-min 20]` → `llm-ingest --run <id>` · `swarm metrics` (gera `moments.md`) · `eval`/`blind`/`score --blind <pasta>` (comparação/julgamento cego).
- **Produção em massa**: `clippia swarm make --campaign <c> --ids m001,m002 [--render] [--no-camera]` (receita `simple-plus` + `broll.md`; falha em qualquer id = exit≠0) · `swarm post --campaign <c> --clip C##` (grava `post.yaml` origem `ia`, contrato `post/1`).
- **Assets/B-roll**: `assets-scan|assets-check|assets-find [--campaign C|--domain D|--all-domains]|assets-fetch|assets-describe [--pending|--force]|assets-migrate-schema --apply|assets-catalog build|check|export|migrate` (catálogo por sha1 em `C:/Users/mathe/Videos/biblioteca/_catalogo`; domínio via mapa `domains:` de `settings/campaigns.yaml`). B-roll de clipe: `clippia download-asset --campaign <c> --clip C## --url <link> --start <s> --dur <s> --note "..."` → `assets/<ep>/broll/` + manifesto; com `--with-audio` o trecho também ganha transcrição de palavras (Whisper `word_timestamps`, tempos relativos ao início do arquivo) gravada no item do manifesto como `transcript` {status ok/error/skipped, model, language, segments[{start,end,text,words[{w,s,e,p}]}]} para legendas futuras — falha de transcrição não derruba o download (`status=error` + aviso), sem áudio grava `skipped`, `--no-transcribe` dispensa, reuso de item com áudio sem transcript faz backfill oportunístico e `--refresh` re-transcreve; referenciar no spec como `broll[].file = asset:<sha12>` (folha de contato: preencher `visual.tags`/`visual.description`/`visual.read_by`, schema `video-meta/2` em inglês; B-roll ≤2 s na tela, 1 a cada ≥15 s — o pré-voo lista os slots). Diagn?stico determin?stico por slot (sem LLM): `clippia clip-broll-status --campaign <c> --clip C## [--version v] [--all]` cruza `broll.md` x manifesto/arquivo x preflight e classifica `ok_limpo|pendente|asset_faltando|nao_revisado|ia|sensivel|logo_nao_conferido` (logo sem confirma??o humana => `logo_nao_conferido`; evid?ncia `frames.jpg`/credit). O `PENDENCIAS.md` inclui o resumo/classifica??o por slot.
- **Referências de estilo**: `clippia ref-add <url> --slug x` · `ref-analyze x` · `ref-style` (ver `arquitetura/10-fluxo-edicao-assistida.md`).
- **Campanha `fortnite-creative`** (exceção registrada): `--recipe gaming/split-uefn`, sem logo; `--hook` em inglês ≤24 caracteres/linha com EXTRAEMILY/EMIRU; legenda off por padrão (liga com `"overrides": {"captions": {"enabled": true}}` no spec); lives em `bruto/` declaradas em `fontes.yaml` com offset por arquivo.
- **Pré-voo — promessa e limites** (resumo executável; detalhe em `arquitetura/08-momentos-e-prevoo.md`): exit do `--preflight-only` é 0 mesmo com ERRO (exceção: `swarm make --ids` sai ≠0 em falha — `reprovado_no_preflight` continua 0 e se lê no `preflight.md`); `validate_interludes` é porta única (pré-voo limpo + render barrando = bug, reporte); `sem_janela_camera` é AVISO; receita `dark-motivation`: `broll.cada_s=17` (2 inserts ≤25 s passam, zero broll = ERRO `broll_obrigatorio`), `dead_air` encolhe silêncios >0,45 s p/ 0,25 s (só com a chave na receita), grade/moldura/cortina por cima do compósito com marca d'água e legenda limpos por último. Wide com tracking: §3.2 deste manual.
- **Logger**: todo comando grava `.cache/clippia/<comando>-<ts>.jsonl` (`STEP/INFO/WARN/ERROR/ARQUIVO/METRICA/FIM`); `--compact`/`--json` funcionam antes ou depois do comando; detalhe em `arquitetura/13-logger.md`.
- **Postagem**: `post-build`/`post-check`/`post-send`/`postiz-accounts` no §2; `post-seo` está **deprecado** (alias de `post-build`, não grava mais `seo.md`); detalhe em `arquitetura/21-seo-postagem.md`.

## Apêndice C — Mapa de códigos de erro que o agente precisa reconhecer

- `cpm_desconhecido` ≠ `cpm_abaixo_piso` (§1.1) · `tick_em_execucao` (cadeado, §4) · `browser_cdp_erro`/`browser_indisponivel` (Edge fora do ar) · `submit_janela_expirada`/`submit_conta_barrada`/`submit_sem_confirmacao` (submit CR, §2) · `ja_existente` (collect idempotente) · `final_incompleto`/`emenda_em_fala`/`fases_obrigatorias` (pré-voo, §3.3) · `<plataforma>: 0 canais no grupo…` (só com `--platforms` explícito) · `mkl_malloc` (fsmonitor, §4) · `yt_dlp_falhou` (manifesto do download agora traz a cauda do stderr em `detalhe`).
