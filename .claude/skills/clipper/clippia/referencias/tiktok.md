# TikTok — postagem no navegador real (TikTok Studio)

Procedimento validado ao vivo em 2026-12-21 (clip Dana White C011, conta
`@therealcastclipps` / “Casts Clipps”, UI em PT-BR). Siga literalmente; os
textos de botão citados são os visíveis na UI. Se um rótulo não existir,
pare, tire screenshot e reporte — não chute o próximo clique.

**Regra-mãe:** TikTok **não** vai pelo Postiz (limitação conhecida do app do
Postiz; ver `referencias/comandos.md` §Content Rewards/Whop, item TikTok).
TikTok = **Edge pessoal do usuário** via extensão browse/Bridge, TikTok Studio
web. Origem é sempre esse Edge pessoal via extensão browse (Bridge/relay) —
em todo lugar deste arquivo e do fluxo automático; nunca perfil dedicado,
Edge separado ou `--user-data-dir` próprio como recomendação (só existe o
modo profile legado opt-in do Content Rewards, fora deste fluxo).
**Seleção de browser/perfil (fail-closed, sem fallback):** quando o grupo
declara browser no settings (`postiz_workspaces.<grupo>.tiktok_browser` ou o
mapa `tiktok_browsers.<grupo>.browser` em `settings/campaigns.yaml` — hoje o
grupo `double-coverage` → browser `double-coverage`, conta
`@therealcastclipps`), o autoposter abre a aba SÓ nesse browser
(`browse tabs new --browser <id>`). Browser configurado ausente/desconectado,
aba aberta em outro browser, ou conta logada diferente da declarada =
erro nomeado (`browser_errado`/`conta_errada`) ANTES do upload, nada enviado —
**nunca** cai silenciosamente p/ o browser padrão/pessoal. Sem declaração,
vale o browser padrão do browse (legado). A rota
automática (padrão) é `browserpost.publicar_tiktok` (via
`post-send --confirm`/`post-upload --confirm`, trilha browser em paralelo
com o bloco Postiz); o procedimento manual abaixo é só a
referência/fallback se a automação estiver indisponível — gates, textos de
UI e critérios de comprovação valem iguais para os dois caminhos.

**A submissão ao destino da campanha (Whop/Content Rewards) é passo SEPARADO
mas OBRIGATÓRIO no mesmo ciclo (≤30 min da postagem).** Este fluxo termina em
publicar + comentário fixo + comprovação; o orquestrador (ou o mesmo agente,
se a tarefa mandar) roda `contentrewards-links --submit` em seguida — o
comando **roteia por destino** (Whop/Reach em `reachclipping.whop.site` via
DOM, ou Content Rewards em `contentrewards.com` via API; decisão pelo
`url`/`source` da campanha, saída em `dados.destino`) e submete
TikTok/YouTube/Instagram lá. Se o automático falhar (ex.: HTTP 422 do Content
Rewards, visto no C13/C14), submeta **manual na página da campanha do
destino certo**: “Enviar clipe” → colar o link → “Li os requisitos” →
conferir “Clipe enviado”/“In review” por plataforma.
Facebook postado mas não aceito pela UI (`prod_L3yjvp6j0ykxe`) → reporte,
não insista. **Nunca declare “pronto” sem os 3 “In review” conferidos.**

---

## 1. Pré-condições / gates (não abra o TikTok antes de todos verdes)

### 1.1 MP4 final pronto — onde ele nasce

- O MP4 final nasce na pasta de registro da campanha:
  `C:\Users\mathe\Videos\Cortes\<tipo>\<influenciador>\<campanha>\cortes\<NNN> <título do registro>\<nome>.mp4`
  (layout `00# titulo/`; o número/pasta são do orquestrador — você só lê.
  Nunca crie, renumere ou toque em pasta ocupada por outro clip. Na sessão
  validada: `012` estava ocupada e não foi tocada; o clip reutilizou `011`).
- Exemplo validado: `...\podcast\double-coverage\jake-paul\cortes\011 C11 Dana Walks Out\C11 Dana Walks Out.mp4`.
- **Não poste rascunho:** nada de `exports\`, `*.concat-video.mp4` temporário
  (na sessão apareceu com 0 bytes durante o export), MP4 solto na raiz de
  outro projeto, nem arquivo de conferência com nome tipo `c11c-...-v1.mp4`.
- **Espera com intervalo espaçado** (sem loop apertado de polling): cheque a
  cada ~45 s (shell com `Start-Sleep` entre leituras ou esperas do agente).
  Defina um teto (sessão validada: 540 s de watcher) e, ao estourar, PARE:
  feche suas abas e reporte “aguardando orquestrador” + estado encontrado.
  **Não abra o TikTok antes do MP4 estar pronto.**
- Critério de PRONTO (todos):
  1. `.mp4` presente direto na pasta de registro (fora de `_fontes\`/`exports\`);
  2. **tamanho estável** entre duas leituras espaçadas ≥20 s (sessão: 16.124.725
     bytes idênticos em 21:08:49 → 21:09:54 → 21:10:10);
  3. `ffprobe` confirma **1080×1920**, stream de áudio presente e duração
     esperada do clip (sessão: h264 1080×1920 60fps, `duration=23.983333`,
     stream 1 = AAC);
  4. `_fontes\post.yaml` já existe na pasta (registro montado pelo orquestrador).
- Probe mínimo (PowerShell):
  `ffprobe -v error -show_entries stream=codec_type,width,height -show_entries format=duration,size -of default=noprint_wrappers=1 "<mp4>"`
  e grave o SHA256 (`Get-FileHash -Algorithm SHA256`) — ele é a identidade do
  arquivo que você vai subir (sessão: `C5E9B596…CBF436`, ver §2.4).

### 1.2 Caption pronta no `post.yaml`

- Fonte da verdade: `<registro>\_fontes\post.yaml` (schema `post/1`).
  **Leia em UTF-8** (`Get-Content -Encoding UTF8`, ou Python
  `yaml.safe_load(texto utf-8)`). `Get-Content` sem encoding no PS 5.1 gera
  mojibake e pode corromper sua leitura do texto exato.
- O TikTok usa o campo **`legenda_curta`** (validado por padrão: na `012`, a
  seção “TikTok” do `post.md` é idêntica ao `legenda_curta` do yaml).
  **`post.md` é derivado e pode estar velho**: na sessão, `post.md` (21:09:16)
  trazia um texto de TikTok diferente do yaml atualizado depois (21:09:37).
  Em divergência, **o yaml vence**. Nunca edite o `post.md` (quem regenera é
  `clippia post-build`). Se `legenda_curta` não existir no yaml, **pare e
  reporte registro incompleto** — não monte caption de `titulo`/`descricao_yt`
  por conta própria.
- Hashtags obrigatórias (campanha Double Coverage): **`#DoubleCoverage` e
  `#JakePaul` sempre presentes**. Se faltarem na `legenda_curta`, acrescente
  **só elas, no fim**, nada além. Sessão validada, já completas:
  `Dana White walked out LIVE after Eddie Hearn cooked him on air #DoubleCoverage #JakePaul #DanaWhite #EddieHearn #Boxing` (119/4000).

### 1.3 Anti-duplicata (antes de subir)

Ordem: os gates 1.1/1.2/1.4 vêm **antes** de abrir o TikTok; este 1.3 é a
primeira ação **depois** de abrir o Studio, ainda antes da tela de upload (§2).

1. Abra `https://www.tiktok.com/tiktokstudio/content` (na aba que você vai
   usar para o upload, ou em aba própria sua) e use a busca
   “Pesquise a descrição da publicação” com um fragmento da caption/título;
2. Confira também a lista de “Publicações” (topo = mais recente);
3. Se já existir post com a mesma caption/arquivo (mesmo título+hashtags),
   **PARE e reporte a URL/ID existente** — não suba de novo.
   (Na sessão validada essa conferência prévia não foi executada; a lista foi
   conferida depois. Daqui em diante ela é gate obrigatório pré-upload.)

### 1.4 Thumb pronta

- Capa padrão do fluxo (sessão): 
  `C:\Users\mathe\Desktop\Concat\DC 002\thumbs\template-vertical\de-gemini-texto.png`
  (1080×1920, 2.372.211 bytes; SHA256 `ECED4548…F88`).
  Confira existência + dimensões com `ffprobe` antes. Para outro clip, use a
  thumb que o orquestrador indicar para aquele clip — não presuma caminho.

## 2. Entrada no TikTok Studio e upload

Ordem validada (Edge pessoal via extensão browse/Bridge, conta já logada;
UI PT-BR). Equivalentes em UI EN, se a conta estiver em inglês: “Select video” =
Selecionar vídeo, “Post” = Publicar, “Everyone” = Todos, “Post now” = Agora,
“Edit cover” = Editar capa, “Add comment...” = Adicionar comentário...:

1. `browse.status` → confirme `connected: true` **e**, se o grupo declara
   browser no settings (ver Regra-mãe), o browser configurado listado com
   `connected: true` — sem ele, PARE com `browser_errado` (nada enviado);
   nunca poste pelo browser padrão/pessoal nesse caso. Sem browser nenhum,
   siga o `nextStep` retornado e reporte; não invente login.
2. `navigate` **sem `tab`** (abre aba nova sua, com `group` próprio, ex.:
   `"tiktok-dana-c011"`; no fluxo automático com browser declarado, a aba
   abre com `--browser <id-configurado>`):
   **URL exata de upload: `https://www.tiktok.com/tiktokstudio/upload`**
   (`allowedOrigins`: `["https://www.tiktok.com", "*.tiktok.com"]`).
   Guarde o `tab` retornado e passe-o a todas as tools seguintes.
3. `snapshot` antes de agir. UI PT-BR esperada: menu “Carregar”, “Início”,
   “Publicações”, “Análise”, “Comentários” (…) e a área de envio com o botão
   **“Selecione o vídeo a enviar / Ou arraste e solte aqui / Selecionar vídeo”**
   (compact snapshot: o botão aparece como `button "Selecione o vídeo a enviar
   Ou arraste e solte aqui Selecionar vídeo …"` [ref] e um botão mínimo
   `button "Selecionar vídeo"` logo abaixo).
   Se aparecer tela de login em vez disso → login/2FA é do usuário: `handoff`
   com instrução curta (“Entre no TikTok e clique em Continue”), aguarde o
   retorno, re-snapshot. **Nunca peça senha/código no chat.**
4. Upload do arquivo com `browse.upload` sobre o botão “Selecionar vídeo”
   (ref do snapshot fresco, ou `selector: 'button:has-text("Selecionar vídeo")'`,
   `timeout: 120000`):
   - **Armadilha real (sessão):** caminho direto de `C:\Users\…\Videos\…` foi
     recusado: `… is outside the file roots \\?\C:\Users\mathe\AppData\Local\Temp`.
     Solução que funcionou: **copiar** MP4 e thumb para
     `C:\Users\mathe\AppData\Local\Temp\opencode\<slug-do-clip>\`, conferir
     SHA256 cópia == original, e subir da cópia. O original fica intacto
     (cópia é só leitura na origem). Resposta esperada:
     `files: ["<nome>.mp4"], via: "copy"`.
   - Não use `eval` para “setar” input file nem digite o caminho em diálogo
     do SO: é a tool `upload` que faz isso sem abrir o chooser.
5. **Esperar o processamento terminar — sinal visual:** o editor abre com
   “Detalhes” e o card do arquivo mostra o nome + `1080P` + **`Enviado
   (15.37MB)`** (tamanho no card é o do upload) + botão “Substituir”, e o
   preview mostra o timer `00:00:00 / 00:00:24`. Só prossiga com esse estado
   visível no snapshot (sessão: `wait_for ms≈10000` + snapshot). Se o card
   seguir em progresso/percentual, espere mais e re-snapshot — **não clique
   “Publicar” antes de “Enviado”**.
   Erros comuns aqui: upload recusado por file-root (copiar p/ Temp, acima);
   aba de upload reaberta do zero (refazer do passo 3, sem duplicar posts —
   conferir §1.3 antes de tentar de novo).

## 3. Caption no editor

- Campo “Descrição”: combobox contenteditable que **vem preenchido com o
  nome do arquivo** (sessão: `C11 Dana Walks Out`, contador `18/4000`).
  **Substitua inteiro** com a `legenda_curta` (§1.2) via `fill` no ref do
  snapshot compact imediatamente anterior (sessão: ref `e24`; no modo `aria`
  o mesmo campo era `a208` — refs mudam por modo e expiram ao navegar:
  snapshot fresco antes de agir, sempre).
- Limite do campo: **4000 caracteres** (contador `N/4000` ao lado).
- Verifique por leitura real, não pelo “fill retornou”: 
  `eval` nos `[contenteditable="true"]` → `innerText` deve ser **exatamente**
  o texto esperado (sessão: os 119 chars idênticos, incluindo as 5 hashtags).
- Depois do fill abre o autosuggest de hashtags (options “#Boxing …” etc.):
  aperte **`Escape`** para fechar. **Não clique em sugestão nenhuma**
  (muda o texto) e não clique nos chips “Histórico”.
- Erro comum: ref expirada → `fill` em elemento errado/falha. Saída: novo
  snapshot, reaplicar no ref novo, reverificar o `innerText`.

## 4. Capa / thumbnail (caminho validado — a UI web PERMITE capa enviada)

1. Em “Detalhes” > **“Capa”** > clique no texto clicável **“Editar capa”**
   (`selector: 'text=Editar capa'` funcionou; no snapshot aria é um generic
   com cursor pointer, não um `<button>`).
2. Dialog “Editar capa” (sessão): topo “Cancelar” / “Salvar” (vermelho);
   miolo com preview central + “Prévia no perfil (4:3)” à direita; rodapé com
   slider **“Escala”** e a fileira de frames; botões **“Upload cover image”**
   e “Frame preview”.
3. **“Upload cover image”** → `browse.upload` com a thumb (§1.4, `timeout: 120000`;
   lembrar da cópia em Temp + hash se o caminho direto for recusado). Resposta esperada:
   `files: ["de-gemini-texto.png"], via: "copy"`; o botão vira
   **“Uploaded cover image”** e a miniatura enviada fica selecionada na
   fileira (borda vermelha).
4. Confira no screenshot do dialog: preview com o texto da capa legível
   (sessão: “DANA HUNG UP?! / HE LEFT THE CALL” + rostos, e a prévia de perfil
   4:3 enquadrada). Slider “Escala”: sessão deixou no **padrão (mínimo)** —
   não mexa sem necessidade visual clara.
5. **“Salvar”** → dialog fecha; volte ao editor e confirme que a seção
   “Capa” agora mostra a thumb enviada (sessão: miniatura vermelha em Capa).
- **Fallback (só se “Upload cover image” não existir na interface da conta):**
  use “Frame preview”, escolha um frame do vídeo na fileira (evite o primeiro
  frame/preto; sessão tinha frames bons a partir do 2º), “Salvar”, e reporte
  explicitamente `thumbnail não aplicada: UI não permite upload de capa
  (<evidência/screenshot>)` com o frame usado. Nunca presuma capa aplicada.
- **Não se assuste com a grade do perfil:** na web, os tiles de perfil são
  previews **animados de frames do vídeo** (na sessão, dois screenshots
  seguidos mostraram frames diferentes no tile do mesmo vídeo). A prova de
  que a capa foi aplicada é: (a) editor “Capa” mostrando a thumb antes do
  “Publicar” e (b) **Studio > Publicações: miniatura da linha = capa enviada**
  (sessão: tile vermelho “DANA HUNG UP?!” com badge `00:24`, ver §6).

## 5. Configurações — valores usados (não altere sem pedido)

Tela “Configurações” do editor, estado da sessão validada:

| Item (rótulo UI) | Valor usado | Ação |
|---|---|---|
| Quando publicar | **Agora** (radio `checked`) | deixar |
| Quem pode ver esta publicação | **Todos** (combobox, público) | deixar; não mudar privacidade |
| Carregamentos de alta qualidade | switch ligado (“HD por padrão…” na web) | deixar intocado |
| Verificação de direitos autorais de música | switch ligado | deixar; aguardar “Nenhum problema encontrado” |
| Verificação de conteúdo simples | switch ligado | deixar; ver abaixo |
| Localização (“Buscar locais”) | **vazio** (sugestões ignoradas) | deixar vazio |
| Preview: “Som original - Casts Clipps” | **áudio original do vídeo** | **não** abrir “Sons” p/ adicionar som do TikTok; botões Editar/Sons/Texto intocados |
| “Exibir mais” | não expandido | não abrir/mexer |

- Verificações: na sessão validada, “verificação de conteúdo simples” começou
  como “Verificação em andamento. Isso levará cerca de 10 minutos…” e **liberou
  (“Nenhum problema encontrado…”) enquanto a capa era feita**. Mas no C16
  (2026-12-27) ela **não liberou nem após ~10 min** — e publicar assim mesmo
  funcionou (vídeo entrou “Conteúdo sob análise/Somente eu”, §6.3). Regra
  atual (automático e manual): espere uma graça curta (~1 min) pelos sinais
  limparem; **conteúdo simples pendente NÃO bloqueia** — publique e registre
  o aviso (“sob análise” esperado no passo seguinte). Só **direitos autorais
  de música** pendente ao fim da graça bloqueia: pare, confira a tela e
  reporte. A automação (`browserpost.publicar_tiktok`) já separa os dois
  sinais e grava `verificacoes` no resultado/registro.
- Chips “Histórico” de hashtags e botões “Hashtag”/“@Mencionar”: não clicar.

## 6. Publicar + comprovação (critério de “postou mesmo”)

1. Clique **“Publicar”** (botão inferior direito; sessão: selector
   `button:has-text("Publicar")` com screenshot fresco antes).
   O retorno do clique **não** é prova. **Modal:** com verificação pendente
   (ou por confirmação da UI), “Publicar” sozinho **não publica** — aparece
   o modal **“Publicar agora”**: clique nele (caso C16, 2026-12-27: só o
   “Publicar agora” publicou). A automação clica o modal quando ele aparece
   e registra `modal_publicar_agora_clicks`.
2. Aguarde e re-snapshot (`wait_for ms≈8000` + snapshot/eval URL):
   sucesso = redireciona para `https://www.tiktok.com/tiktokstudio/content`,
   “Publicações” incrementa (sessão: 27) e a **primeira linha** é o seu post
   (caption truncada, duração `00:24`, data/hora `21 de dez, 21:11`).
3. **Estado inicial pode vir “Conteúdo sob análise” / Privacidade “Somente
   eu”** (sessão: foi exatamente assim nos primeiros minutos). Isso é a
   revisão do TikTok, **não** falha de postagem: não reposte. Reabra o
   Studio minutos depois e confirme a coluna “Privacidade” virar **“Todos”**
   (sessão: virou). Reporte os dois estados com horário se os vir. Se passar
   ~15–30 min e seguir em análise, reporte como pendente com o estado lido e
   **não** reposte nem comente (§7 espera o “Todos”).
4. Pegue URL/ID público: no Studio, o link da caption aponta para
   `https://www.tiktok.com/@<conta>/video/<id>` — extraia por `eval`:
   âncoras cujo texto contém o começo da caption (sessão:
   `https://www.tiktok.com/@therealcastclipps/video/7721914242382793990`).
5. Abra a URL do vídeo (`navigate` com o mesmo `tab`) e verifique por
   leitura (`innerText`/snapshot + screenshot): conta “Casts Clipps”,
   `· <tempo> atrás`, **caption integral** (DOM; na tela o TikTok trunca com
   “mais”), duração `00:xx / 00:24`, e o link “Som original”.
   Verificação final: volte ao Studio e confira a miniatura da linha = capa (§4).
- Se após “Publicar”/“Publicar agora” a página ficar no upload sem
   redirecionar, re-snapshot: pode ser o modal ainda aberto, verificação
   pendente ou erro nomeado na UI — reporte o texto visível; não clique
   “Publicar” de novo às cegas (risco de duplicar). Se o post entrar em
   análise (“Somente eu”), **não é falha**: registre URL + estado e deixe o
   comentário fixo (§7) como **pendente nomeado até Privacidade=Todos** —
   a automação grava `estado_publicacao`/`privacidade`/`comentario_fixo`
   no registro sem derrubar o post.

## 7. Comentário fixo (primeiro comentário da conta) — TEXTO POR CLIP

- **O texto varia por clip.** Antes de fechar a sessão, pegue/registre o
  texto do comentário **deste** clip com o usuário/orquestrador. Se ninguém
  o deu, **não invente**: publique o vídeo e reporte
  `Comentário fixo: pendente — texto não fornecido para este clip`.
- Exemplo da sessão validada (**só vale para aquele clip — nunca reutilizar
  em outro**): texto veio na mensagem do usuário ao subagente em 2026-12-21:
  `Dana is a joke 😂 Jake cooked him, he embarrassed himself and ran from the interview 💀`
- **Pré-condição:** só poste o comentário **depois** que o Studio mostrar
  Privacidade = “Todos” (§6.3). Armadilha real da sessão: comentário postado
  durante “Conteúdo sob análise/Somente eu” apareceu na sessão (toast
  “Comentário publicado” + painel “1 comentário” + screenshot) mas **não
  persistiu**: no reload completo o painel voltou a “Inicie a conversa” e o
  Studio marcou 0. Repostado com o vídeo já “Todos”, persistiu no reload.
- Passos (página pública do vídeo):
  1. Abra a aba **“Comentários”** do painel direito (par “Comentários” /
     “Você pode gostar”). Use o **ref do snapshot** dessa aba.
     `button:has-text("Comentários")` é **ambíguo** (casa 2 elementos: a aba
     `data-e2e="comments"` e a tab-bar) e `[data-e2e="comments"]` falhou uma
     vez com “not visible” — o clique pelo ref do snapshot funcionou.
  2. Painel vazio mostra “Inicie a conversa”; campo = textbox contenteditable
     “Adicionar comentário...”, com “@” e emoji ao lado e botão **“Publicar”**
     (nasce `disabled`, habilita ao digitar o texto). O snapshot default
     trunca (~80 itens) **antes** do textbox, que fica no fim do painel: peça
     snapshot com `maxItems` alto (200–300) até o textbox/`Publicar`
     aparecerem, e trabalhe com esses refs.
  3. **Armadilha real:** `click`/`type`/`fill` normais falham com
     `Can't reach textbox: <div …placeholder…>Adicionar comentário...</div>
     … is on top of it` (o placeholder do DraftEditor cobre o campo).
     Solução validada: **`browse.fill` com `force: true`** no ref do textbox.
  4. Verifique o `innerText` do contenteditable == texto exato (emojis
     íntegros) **antes** de enviar; “Publicar” deve sair do estado disabled.
  5. Clique “Publicar”. Confirmação imediata: toast “Comentário publicado”,
     painel “1 comentário”, linha `Casts Clipps · Criador` + texto + tempo.
  6. **Critério final = persistência:** recarregue a página do vídeo
     (`navigate` na mesma URL), reabra a aba Comentários pelo ref fresco e
     releia: o comentário precisa estar lá (sessão pós-reload: “1 comentário /
     Casts Clipps · Criador / <texto> / 20 s atrás”). Screenshot dessa tela.
     Não confie só nos contadores laterais — na sessão eles lagaram (0/0/0 e
     ícone 0) enquanto o painel já mostrava 1; e a coluna “Comentários” do
     Studio também lagou em 0. O painel relido após reload é a fonte.
  7. Se após reload o comentário sumiu (caso do vídeo em revisão): se o vídeo
     já estiver “Todos”, reposte **uma** vez pelos passos 3–6; se sumir de
     novo, pare e reporte pendente com as duas evidências (toast/screenshot
     da postagem × ausência no reload). Não fique em loop de reposts.

## 8. Armadilhas do Edge pessoal via browse/Bridge

- Só mexa nas **abas que você abriu** (as do seu `group`) e nas que o usuário
  emprestou; feche só as suas ao final (`tabs` action `close` no seu `tab`
  ou `group`). Sessão: uma aba só, grupo `tiktok-dana-c011`, no **Edge
  pessoal via extensão browse**; nada mais foi tocado.
- `snapshot` **antes de agir**, a cada mudança de página/modal. Refs são por
  snapshot/modo (compact `e24` ≠ aria `a208` p/ o mesmo campo) e **expiram**
  ao navegar — clique/fill em ref velha falha ou mira elemento errado.
- Verifique cada passo com snapshot/`eval`/`screenshot` novo. Retorno de
  clique/upload sozinho não é prova (upload: confira `Enviado`; publicar:
  confira redirect+linha; comentário: confira reload).
- Upload de arquivo local: só caminhos dentro das file roots do browse
  (erro cita `…\AppData\Local\Temp`). **Copie p/ Temp primeiro** (§2.4),
  confira SHA256 da cópia, suba da cópia. Limites da tool: caminhos lidos do
  disco sem limite quando o browser lê local; cópia via relay ≤50 MB/chamada
  (MP4 de sessão tinha 15,37 MB — ok).
- **MP4 >50 MB = reencode <50 MB na cópia de Temp, original intacto**
  (C13/C14: 188 MB recusado; o que funcionou: `ffmpeg -c:v libx264 -b:v 15M
  -pix_fmt yuv420p -c:a copy`, 1080×1920, áudio copiado). Reporte bytes/SHA
  da cópia enviada; nunca sobrescreva o MP4 do registro.
- **Thumb indicada pode não existir no disco** (`de-gemini-texto.png` ausente
  no C13/C14 — ffprobe deu erro e o fallback de frame entrou). Confira
  existência **antes** do upload; ausente → “Frame preview” (§4 fallback) e
  reporte `thumbnail não aplicada: arquivo ausente` com o frame usado.
  Nunca presuma capa aplicada.
- Login/2FA/passkey/captcha que você não consegue resolver sozinho →
  `handoff` (mensagem curta do que fazer + Continue), aguarde, re-snapshot.
  Nunca peça credencial no chat; nunca tente loop de retry em página bloqueada.
- Relay travado/caído (`browse status` ≠ `connected:true`): ver
  `referencias/comandos.md` §Métodos — nunca pipe de `browse restart`
  (trava o EOF); relançar `browse serve` desanexado e reconferir o status.
- **Armadilhas do matcher de rótulos do autoposter** (caso C16, 2026-12-27):
  o snapshot do editor traz botões ocultos/duplicados com o mesmo nome — além
  de "Salvar rascunho" (oculto) que casava com o "Salvar" do diálogo de capa,
  o editor pós-upload traz o "Publicar" duplicado (oculto + visível). O
  matcher prefere o rótulo EXATO e, havendo duplicados, a ÚLTIMA linha (a
  visível); clicar na ref oculta espera 10 s e falha com `is hidden`.
  Na página de upload NÃO há @ nenhum (só 2 links): a trava de conta é lida
  uma vez no Studio/content (links `/@dono/video/<id>` do próprio canal) e
  NÃO é relida no upload, senão lê vazio e barra a conta certa. No Whop,
  repetir o `--submit` de um link já cadastrado devolve
  "Couldn't submit your clip / That clip has <url>" — duplicata, não falha:
  confira "Your submissions" antes de repetir.
- UI pode abrir modal/diálogo (JS) que pausa a página: responda com a tool
  de dialog quando o retorno indicar `dialog`.
- Contadores/tempos relativos do TikTok lagam (“19 s atrás” repetido, 0/0/0
  pós-reload): use leitura de painel/Studio relida como critério, e anote
  a divergência no relatório em vez de “corrigir” na base da fé.

## 9. Checklist final copiável

```text
TikTok — <clip/conta>
[ ] MP4 final identificado na pasta de registro (caminho: __________)
[ ] Tamanho estável em 2 leituras espaçadas + ffprobe 1080x1920 + áudio + duração ____s
[ ] _fontes/post.yaml lido em UTF-8; caption = legenda_curta (+ #DoubleCoverage/#JakePaul)
[ ] Anti-duplicata no Studio (busca por descrição) — nada igual publicado
[ ] Thumb conferida (1080x1920 via ffprobe) / caminho: __________
[ ] Upload: “Enviado” visível no card do editor
[ ] Caption substituída (sem nome de arquivo) e reverificada por innerText
[ ] Capa enviada via “Upload cover image” + Salvar (ou limitação+fallback registrados)
[ ] Config: Agora / Todos / som original / direitos autorais ok (conteúdo simples pendente = publicar + registrar aviso) / sem localização
[ ] Publicar → redirect Studio/content + linha no topo (duração/data)
[ ] Privacidade saiu de “Somente eu” (análise) para “Todos” (ou pendente registrado)
[ ] URL/ID público aberto e conferido (conta, caption integral, duração, som original)
[ ] Miniatura no Studio = capa aplicada
[ ] Comentário fixo DESTE clip postado após “Todos” + persistência pós-reload
[ ] Screenshots: editor c/ capa, vídeo publicado, comentário pós-reload
[ ] Abas minhas fechadas; destino submetido (Whop/Content Rewards; TikTok/YT/IG “In review”) ou pendente nomeado
```

## 10. Relatório mínimo ao orquestrador/usuário

- MP4 usado: caminho, bytes, duração/probe, SHA256 (curto ok) + tempo de
  espera pelo MP4 se houve espera de orquestrador.
- Caption final publicada **integral** (o que foi ao ar, não o plano).
- URL/ID do TikTok + estado lido da UI em cada checagem
  (ex.: “Somente eu (análise)” → “Todos” às HH:MM).
- Thumbnail: `aplicada` (evidência: screenshot editor “Capa” + miniatura no
  Studio) ou `não aplicada: UI não permite` (evidência) + fallback usado.
- Linha do checklist do comentário fixo: `Comentário fixo × status × evidência`
  (status = publicado-e-persistido-pós-reload / pendente, com o motivo).
- Bloqueios encontrados (login, file-root, placeholder coberto, aba
  ambígua, revisão “Somente eu”) e como saíram — é esse texto que alimenta
  a próxima revisão deste arquivo.
- Confirmações: nada postado além do clip autorizado; abas próprias
  fechadas; destino (Whop ou Content Rewards) submetido (3 plataformas
  “In review”) ou pendência nomeada com motivo.
