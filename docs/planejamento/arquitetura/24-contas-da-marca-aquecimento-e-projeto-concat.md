# 24 — Contas da marca: criar/configurar, aquecer e projeto Concat da campanha

> Lar canônico: `docs/planejamento/arquitetura/` (índice em `README.md` desta pasta; roteador em `../AGENTS.md`). Complementa o `23-manual-operacional-agente.md` §1 (campanha nova do zero): o 23 cobre coleta→clip→post→CR; este doc cobre a parte anterior que faltava — **a marca ainda não tem contas**.
> Evidência: campanha `kazlic` (`entertainment/kazlic/kazlic`), sessão de 2026-12-29 (criação/configuração das contas KazliccMindset + aquecimento inicial + projeto Concat). Cada afirmação abaixo foi verificada na sessão por snapshot/screenshot ou pela tool citada; o que não pôde ser feito está marcado **PENDENTE/BLOQUEADO**, nunca como feito.
> **Segredos — regra dura deste doc:** NUNCA escrever aqui senha, código OTP/e-mail, token ou chave. Senhas geradas em sessão ficam com o usuário (chat da sessão de criação) e/ou no gerenciador de senhas do perfil de navegador da marca; este doc diz só **onde recuperar**. Código de verificação é one-time: método de leitura abaixo, valor nunca registrado.

---

## 0. Identidade padrão da marca (preencher antes de criar qualquer conta)

Pedir/confirmar com o usuário, nesta ordem, antes do primeiro cadastro:

- [ ] E-mail da marca (conta-mãe Google dela é o ideal: YouTube nasce dela; X/IG/Facebook usam o mesmo e-mail).
- [ ] Nome de exibição (ex.: `Kazlic Mindset`).
- [ ] Handle base (ex.: `KazliccMindset`, 14 caracteres). Conferir por plataforma: X aceita ≤15; Instagram guarda minúsculo (`kazliccmindset`) mesmo digitado misto; Facebook username pode ser recusado em conta nova (ver §2.1). Se o handle exato estiver ocupado numa plataforma, **não inventar variação sem o usuário** — registrar e perguntar.
- [ ] Data de nascimento a usar em todos os cadastros: reutilizar a que já está nas contas-mãe criadas pelo usuário (Facebook/Google), nunca inventar outra por plataforma. Na kazlic: 21 de outubro de 1995 (já pública no perfil do X/Facebook).
- [ ] Foto de perfil: localizar a **última imagem baixada** (`%USERPROFILE%\Downloads` ordenado por data), **abrir e olhar** o arquivo antes de usar (nome pode enganar). Kazlic: `Kazlic_Clips_profile_maxres.jpg` (2048×2048). O original nunca é movido/copiado por cima; uploads via browse exigem cópia temporária em `Temp` (ver §1.3).
- [ ] Bio única, curta, em inglês (regra da campanha): `Podcast clips & mindset shifts. New cuts every day.` Replicar igual em Facebook/YouTube (descrição)/X/Instagram.
- [ ] Banners/capas: só aplicar se houver arte paisagem própria. Foto quadrada de perfil **não** vira banner (corta o rosto). Sem arte ⇒ deixar vazio e registrar pendência.

## 1. Perfil de navegador dedicado + pareamento (browse)

### 1.1 Um perfil por marca, browser id explícito sempre

- Criar/usar perfil de navegador separado para a marca e parear a extensão `browse` nele. Pareamento kazlic (2026-12-29): o binário `browse` 0.5.2 já estava instalado e o relay rodando para outros browsers (`personal` default, `double-coverage`); o perfil novo do Edge apareceu como **`edge-this-computer`** (“Edge on this computer”) só depois do pareamento.
- **Armadilha nº 1:** o browser **default** é o `personal` (contas pessoais/do usuário). Toda chamada de página da marca (`navigate`/`tabs new`) precisa passar `browser: "edge-this-computer"` (o id que o `browse status` listar para o perfil da marca). Sem isso, abre a conta errada.
- Parear: com a extensão instalada no perfil da marca, rodar localmente `browse pair` (ele imprime o código e aguarda; o `irm https://opencode.ai/browse/install.ps1 | iex` da página da extensão é só o instalador completo — se o binário já existe, o equivalente local é `browse pair`/ `browse install`). O usuário cola o código `XXXX-XXXX` no campo da tela “Connect your agent” e clica **Pair**; a tela vira “Connected · <browser-id>”. Conferir com `browse pair --list` + `browse status` (novo browser `paired just now`).
- Ler a skill `browse:browse` antes da primeira automação da sessão; depois: `snapshot` antes de agir, agir por refs, re-snapshot/screenshot para verificar cada passo. Um site sensível por vez, uma ação por vez (pacing).

### 1.2 Login/2FA/verificação — quem faz o quê

- Senha/código que o agente tem (sessão já logada no perfil, código lido no Gmail da marca): o agente completa e verifica a página logada.
- **Rosto/câmera, passkey/impressão digital, CAPTCHA de imagem que não limpa:** é do usuário via `handoff` na aba (uma tentativa simples com controle visível antes; travou ⇒ handoff com 1 frase plaina). Nunca recarregar/repetir a mesma verificação em loop, nunca contornar.
- Código por e-mail: o Gmail da marca aberto em outra aba do mesmo perfil mostra o código na **linha da conversa** (assunto/preview, ex. “NNNNNN é seu código…”), sem precisar abrir o e-mail. Códigos expiram — se vencer, pedir reenvio no próprio fluxo (“Enviar novamente”), nunca reutilizar código antigo registrado em lugar nenhum.

### 1.3 Upload de imagem via browse (vale para todas as plataformas)

- O `upload` do browse só aceita arquivo dentro dos **file roots** (na prática, sob `%TEMP%`). Arquivo em `Downloads\` volta erro “outside the file roots”.
- Receita que funcionou: copiar a imagem para `%LOCALAPPDATA%\Temp\opencode\<nome>` → `upload` com esse caminho (`via: copy`) → ao final apagar a **cópia** temporária (o original em `Downloads\` fica intacto). Não deixar a única cópia só em Temp/Downloads a longo prazo: para o Concat, o item importado por referência a `Downloads\` quebra se a pasta for limpa — mover uma cópia para `<campanha>/identidade/` numa fase futura (ver §5).

## 2. Configuração por plataforma (ordem executada na kazlic)

Conferir cada plataforma com screenshot depois de salvar. **Propagação de avatar pode atrasar** (YouTube e Google mostraram o “K” antigo no primeiro reload e a foto certa depois): se a plataforma confirmou o save (alerta Publicar/“atualizada”), esperar e rechecar — não reenviar em loop.

### 2.1 Facebook (perfil pré-existente)

1. Abrir `facebook.com`, dispensar diálogo “Remember Password” com **Not Now** (não salvar senha que o agente não conhece).
2. Foto: perfil → **Profile picture actions → Choose profile picture → Upload photo** (upload §1.3) → crop → **Save** → alerta “Your profile picture has been updated”. Screenshot conferiu recorte centrado.
3. Bio: **Edit profile → About → Intro → About you** → preencher → **Save** (vira público; o botão pós-save mostra o texto da bio).
4. Username: Accounts Center (`accountscenter.facebook.com` — abrir em **aba nova** com allowedOrigins `*.facebook.com`; a aba antiga restrita a `www.facebook.com` é barrada ao navegar para lá) → perfil → **Username** → digitar o handle. **BLOQUEADO na kazlic:** o Meta respondeu “You're currently unable to choose a username.” (conta nova) e o Done fica desabilitado — não insistir; revisitar com o tempo de conta. URL segue `facebook.com/profile.php?id=<id>`.
5. Capa: sem arte paisagem ⇒ vazia (pendente).

### 2.2 YouTube (canal já criado na Conta Google da marca)

1. Confirmar no menu da conta: nome + `@handle` já corretos (kazlic já era `@KazliccMindset` — não mexer no identificador sem necessidade; trocar handle tem cooldown de 14 dias).
2. **Personalizar o canal** (abre o Studio em aba nova) → Personalização → aba **Perfil**:
   - **Foto**: é o **segundo** botão “Enviar” (o primeiro é o banner — não confundir). Upload (§1.3) → diálogo “Personalizar foto” → **Pronto**.
   - **Descrição**: preencher (bio curta + linha de handles). **Dados de contato**: e-mail público da marca (kazlic: o próprio Gmail da marca).
   - **Publicar**; salvar confere quando Publicar/Cancelar voltam desabilitados. Verificação final na página pública do canal (avatar + linha da descrição + About).
3. Banner: sem arte 2048×1152 ⇒ vazio (pendente).

### 2.3 X (criado do zero)

1. Fluxo que funcionou foi o **e-mail** na landing do X, nesta ordem: e-mail → **teste de rosto/câmera** (usuário via handoff, §1.2; clicar o botão 1× na aba em background **não** avança) → **código do Gmail** (auto-avança ao digitar) → data de nascimento → nome/usuário/**senha** (o campo era obrigatório neste fluxo; gerar senha forte única por conta, entregar ao usuário no chat, nunca gravar o valor aqui) → “Nome de usuário disponível” observado antes de Continuar → preferências de privacidade **todas desligadas** (manter assim) → onboarding: pular interesses (**Saltar**) → **upload da foto** no passo Post-setup → Aplicar → pular passkey (**Ignorar por enquanto** — passkey é biometria do usuário, não criar pelo agente) → pular notificações (**Agora Não**).
2. Perfil final em **Settings → Profile** (dialog “Edit profile”): bio + **Website** = URL do canal do YouTube. Salvar e conferir na página pública (avatar, nome, `@handle`, bio, link, “Born …”, “Joined …”).
3. Handles oficiais de terceiros no X: **`@KazlicIRL` não existe no X (404)**. O oficial atual é **`@Kazlic`** (evidência na busca: conta antiga `@KazGambles` diz “INACTIVE NEW ACCOUNT IS @Kazlic”). `@KazlicRewards` é conta separada de rewards — não confundir com fonte.
4. Banner/localização: vazios na kazlic (sem arte/local a inventar).

### 2.4 Instagram (criado do zero, fluxo Meta unificado)

1. `instagram.com/accounts/emailsignup/`: e-mail, senha (gerar única, entregar ao usuário, nunca gravar), nome completo, usuário. **Não aceitar o usuário pré-preenchido** pelo Meta (na kazlic veio `clippia.kazlic` válido a partir do e-mail): digitar o handle da marca e esperar o alerta “A entrada Nome de usuário é válida.”
2. **Data de nascimento = combobox customizado, não `<select>`** (a tool `select` falha com “Element is not a <select>”): clicar o combobox → clicar a **option** por ref, um campo de cada vez. **Armadilha paga:** o clique no dia selecionou 27 em vez de 21 na primeira tentativa — **conferir a linha inteira por screenshot antes de Enviar** (dia/mês/ano).
3. **Enviar** → “Insira o código de confirmação” → código do Gmail da marca (linha da conversa) → Continuar → aguardar o loading terminar (a conta entra direto no feed; perfil aparece nas sugestões como `kazliccmindset`).
4. **Editar perfil** (`/accounts/edit/`): **Mudar foto** via upload direto (§1.3 — sem diálogo de crop na web; aplicar e conferir o avatar no topo/sidebar). Bio → **Enviar**.
5. **Limites da web:** campo **Site/links fica desabilitado** (“Somente é possível editar os links no celular”) — link do YouTube só pelo app do Instagram; telefone de recuperação é opcional (não inventar número); switch **“Perfil gerado por IA”** ficou desligado na kazlic (decisão do usuário se a foto for IA — o agente não liga sozinho).

### 2.5 Conta Google / Gmail (a “foto do e-mail”)

1. `myaccount.google.com/personal-info` → **Foto do perfil** → **Enviar arquivo do dispositivo** (§1.3) → “Cortar e girar” → **Avançar** → “Salvar como foto do perfil” (visibilidade “Visível para todos”, adequada para marca pública) → alerta “A foto do perfil foi atualizada”.
2. A foto vale para Gmail/YouTube-conta Google; a linha “Foto do perfil” e o avatar do topo propagam com atraso — rechecar com reload.
3. Na mesma página conferem-se de uma vez: nome, e-mail/contato de recuperação configurado, data de nascimento, idioma. Telefone de recuperação: opcional, não inventar.

## 3. Aquecimento legítimo (e o que nunca fazer)

Definição adotada: **completar perfil + sinais reais de uso + tempo**, um passo de cada vez, com o usuário presente para os passos de pessoa (rosto/passkey). O aquecimento de verdade é o post gradual de conteúdo real — decisão de vídeo é do usuário (na kazlic, em 2026-12-29 o usuário pausou vídeos para pensar; C01 já estava pronto/exportado, ver §5).

**Proibido (bloqueia a conta e a campanha — REGRAS.md da campanha, one-strike do Reach):** follow/unfollow em massa ou em ciclo, likes/comentários/seguidores/views comprados ou automatizados em volume, bots, collab posts pagos, boost, repost em massa e reupload de edit de outro clipper. Agente via browse faz um clique real por decisão, nunca rotina de engajamento falso.

Feito na kazlic em 2026-12-29 (só conta oficial/fonte, 1 ação por plataforma):

| Plataforma | Ação | Verificação |
|---|---|---|
| X `@KazliccMindset` | Seguir **`@Kazlic`** (oficial atual, §2.3) | botão virou “Following/Unfollow @Kazlic” |
| Instagram `@kazliccmindset` | Seguir **`@kazlicirl`** (bio “Running LuxDrop.com…”) | botão virou “Seguindo” |
| YouTube `@KazliccMindset` | **Já estava inscrito** no `@KazlicIRL` (notificações personalizadas) | botão de inscrição/notificação na página do canal + item em Inscrições; não alterar para “todas” sem pedir |
| Facebook | Busca de Páginas “Kazlic IRL” **sem resultados**; busca geral só achou a própria marca e perfis de terceiros/fãs (“Kazlic Clips”, “Kazlic Hype”) | **não** adicionar/seguir fã ou lookalike como se fosse oficial; Facebook fica sem follow de fonte até existir página oficial confirmada |

Segunda rodada do mesmo dia (2026-12-29, ainda 1 sinal real por plataforma, nada em volume):

- **X:** perfil conferido com 2 seguindo (`@Kazlic` + **`@KazlicRewards`**, citado na bio dele — botão virou “Unfollow @KazlicRewards”); post do `@Kazlic` curtido (29→30, “Liked”); feed **Following** navegado/rolado; banner “Get verified” dispensado. Não curtir posts de recompensas em sequência.
- **YouTube:** vídeo oficial mais recente aberto (`We Gambled $2M in Vegas in 24 Hours!`, `watch?v=cSRKGfjwZNI`), assistido ~20s e curtido 1× (120→121, `aria-pressed=true` + screenshot do polegar cheio; o label ARIA não muda, conferir pelo atributo/screenshot). Armadilha: o link do título na grade do canal vem coberto/oculto para clique — ler o `href` via `eval` (só leitura) e navegar direto pela URL. Vídeo pausado com `k` ao sair.
- **Instagram:** lista “seguindo” conferida (`@kazlicirl` no topo, botão “Seguindo”) e feed rolado; oficial tem **0 posts**, então nada a curtir ali — **não** curtir/seguiir sugestões aleatórias do feed (creators/famosos) só para “dar movimento”.
- **Facebook:** perfil e About conferidos (bio pública “Podcast clips & mindset shifts. New cuts every day.”, capa ainda vazia) e feed rolado; nenhuma amizade/grupo sugerido foi aceito.
- **Armadilha de sessão:** as abas do perfil da marca **fecham por idle** (`Tab … is gone`) — reabrir com `navigate` **sem `tab`**, sempre com `browser: "edge-this-computer"` e `group: "kazlic-setup"`; nunca abrir no browser `personal` default.
- **`identidade/capa.webp` NÃO é banner:** é arte promocional da campanha (mostra “$5,300” e logo da Reach) — usá-la como capa de perfil contraria a regra “sem logos” da campanha e deixa a conta com cara de anúncio. Banner só com arte limpa da marca, depois.

Terceira rodada do mesmo dia (2026-12-29, ainda 1 sinal real por plataforma, nada em volume):

- **X:** perfil conferido com 2 seguindo (`@Kazlic` + `@KazlicRewards`, botões “Unfollow” nas duas listagens); posts do `@Kazlic` relidos (topo = 22 dez, “30 Likes. Liked”) — sem post novo desde a rodada anterior, então **nenhum like novo** (não curtir de novo nem curtir posts de rewards); feed **Following** rolado (só posts/reposts de `@KazlicRewards` e reposts dele).
- **YouTube:** vídeo oficial diferente aberto (`my INSANE $137,269 weekend in Aspen`, `watch?v=QkKRWVHtdjE`, 2º da grade — link veio coberto de novo, href lido via `eval` só-leitura e navegado direto pela URL), assistido ~50s, pausado com `k`; curtido 1× (90 → `aria-pressed=true`, conferir pelo atributo/screenshot — o label ARIA não muda); inscrição personalizada conferida na página do canal e na watch (não alterada para “todas”). Aba antiga do YouTube fechou por idle — reaberta com `navigate` sem `tab`, `edge-this-computer` + group `kazlic-setup` (armadilha de sessão acima).
- **Instagram:** oficial segue com **0 posts** (“Ainda não há nenhum post”); “1 seguindo” = `@kazlicirl` conferido na lista (botão “Seguindo”) e feed rolado — nada curtido/seguido além do oficial (sugestões de creators/famosos ignoradas).
- **Facebook:** perfil e About conferidos (bio pública “Podcast clips & mindset shifts. New cuts every day.”, capa ainda vazia — “Add cover photo”) e feed rolado; nenhuma amizade/grupo sugerido foi aceito.
- **Conta Google/Gmail:** só conferência visual (sem alterar nada): nome “Kazlic Mindset”, foto do perfil propagada (avatar no topo e na linha “Foto do perfil”) e e-mail da marca corretos em `myaccount.google.com/personal-info`; aba aberta nova no browser da marca (nenhuma estava aberta).

Tentativa de criação do TikTok (2026-12-29, com OK explícito): signup por e-mail iniciado no perfil da marca (`edge-this-computer`), DOB 21/out/1995 conferida por screenshot antes de enviar o código. **BLOQUEADO na tela do código:** o TikTok marcou “Código de verificação de email expirado” em todas as submissões — código original, reenviado (o reenvio emite e-mail novo) e relido/enviar rápido em script único, inclusive após recomeçar o fluxo pela landing; handoff ao usuário não foi concluído (timeout). Conta **não** criada: username `@kazliccmindset` não confirmado, foto/bio/nome não aplicados (pendentes pós-criação); senha gerada ficou só no chat da sessão de criação. Formulário ficou aberto na tela do código para conclusão manual.

Pendências de aquecimento: **TikTok da marca ainda não existe** (ver parágrafo acima e §0/§4 — é a plataforma paga central da campanha); banners/capas vazios (§2 — aguardando arte limpa, não a `capa.webp` promocional); link no Instagram pelo celular (§2.4); username do Facebook bloqueado (§2.1); contas kazlic ainda **não conectadas** no Content Rewards (§4).

## 4. Content Rewards (Reach): campanha existe; conectar é outro browser — cuidado com a conta errada

- A campanha **já existe** (não criar outra): `$5,300 Kazlic Clipping Campaign` — local em `documentos/campanha.yaml` da campanha kazlic (external_id `7703e40f-53f5-4a86-bc35-82c9014e418c`, URL `contentrewards.com/c/campaigns/<external_id>`). Valor disponível muda com o tempo (no snapshot local de 2026-12-26: US$4.962 restantes; na página ao vivo em 2026-12-29: “$3.463 ainda disponíveis”) — sempre reler os dois, nunca citar budget velho como atual.
- O login do Content Rewards do usuário (`maibergs`) está no browser **`personal`** (default), **não** no perfil Edge da marca. Configurações → **Contas** lista as conectadas (na kazlic: 14 contas de outras frentes — `@clutchythereal` em todas, `@therealcastclipps`, `@menthalithy/@mentalhity`, `@clutchymoments`, `@doublcoverage`, `@fhynancial`, `@clippscast`) e **nenhuma `@KazliccMindset`** em 2026-12-29.
- **Armadilha nº 2:** “Conectar conta” abre OAuth **no mesmo perfil onde o CR está aberto** (o `personal`). Ali as sessões das plataformas são das outras contas — autorizar sem conferir conecta a conta errada, e trocar login ali pode derrubar a sessão de outra campanha. Regra: só autorizar se a tela de consentimento mostrar **exatamente** a conta da marca naquela plataforma; senão cancelar (fechar o popup sem autorizar — foi o que se fez no teste de YouTube em 2026-12-29: popup fechado, nada conectado).
- Caminhos legítimos para conectar, por ordem de preferência: (a) no perfil `personal`, adicionar a conta da marca como sign-in secundário da plataforma (ex.: conta Google no seletor) — pede senha/passkey da marca ⇒ **handoff ao usuário**; (b) logar o Content Rewards (`maibergs`) no perfil Edge da marca e conectar de lá, onde as sessões já são as da marca — pede o login do CR ao usuário; (c) método por username/verificação que o CR oferecer, se houver para a plataforma. **Nunca** deslogar no `personal` a conta de outra campanha para “testar”.
- Conectar acontece **conta a conta** (TikTok/Instagram/YouTube/X/Facebook no picker) e só depois de existir a conta na plataforma (TikTok kazlic: ainda não existe ⇒ nada a conectar nessa plataforma antes de criar).

### 4.1 Postagem repetível da marca: `clippia post` (fila por plataforma, relógio do CR embutido)

Comando rápido (config em `settings/campaigns.yaml > posting_profiles.<apelido>` — browser da postagem, browser do CR, plataformas, handles, `caption_requires`, Postiz opcional desligado por default):

```text
clippia post --campaign kazlic --clip C## --dry-run            # plano completo, zero escrita
clippia post --campaign kazlic --clip C## --check-profiles     # asserta os 2 perfis no browse status (exit≠0 se faltar)
clippia post --campaign kazlic --clip C## --init               # estado .clippia/post/C###.json (post-state/1), retomável
clippia post --campaign kazlic --clip C## --next               # próxima ação executável (retomada nunca reposta)
clippia post --campaign kazlic --clip C## --status             # estado + tempo restante p/ cada deadline
```

- **Dois perfis, nunca o default por presunção:** a fila asserta `browser` (postagem, ex. `edge-this-computer`) e `cr_browser` (CR, ex. `personal`) conectados no `browse status --json` (relay `127.0.0.1:19988`); faltando um, **para** com pedido de handoff de conexão — o `personal` default não conta como perfil da marca.
- **Ordem travada YT→CR, IG→CR, X→CR** (TikTok só entra com `tiktok_exists: true`): postar no perfil da marca → capturar a URL pública viva (Shorts/Reel/status) → submeter no CR no **outro** perfil (≤30 min do `uploaded_at` de cada plataforma) → ler a confirmação ("Clipe enviado"/"In review") → registrar. Driving fino de upload = agente via MCP `browse` com `browser: "<perfil de postagem>"` explícito (upload por arquivo, waits por texto, snapshot novo a cada navegação); TikTok/X reusam `browserpost.publicar_*` quando existirem; o submit Python segue `contentrewards-links --submit --browser-id <cr_browser>`.
- **Idempotência:** `clippia post --mark-uploaded <plataforma> --url <URL viva>` e `--mark-submitted <plataforma> --evidence "<confirmação lida>"` persistem em `.clippia/post/<CLIP>.json`; URL já registrada ⇒ retomada submete no CR (nunca reposta), URL nova na mesma plataforma ⇒ erro nomeado. Submit fora da janela fica marcado `submit_atrasado` (evidência honesta, não sucesso presumido).
- **TikTok bloqueado sem loop:** falha repetida de verificação (`--record-failure tiktok --kind verificacao_email --reason "…"`) infla `verificacao_falhas`; na 3ª a plataforma vira `blocked` com o motivo registrado e a fila **segue as outras** (`--mark-blocked` p/ bloqueio manual: perfil/handoff).
- **Portas:** pré-voo com ERRO bloqueia o `--init` (aceite explícito `--ignore-preflight --por <quem>` fica **registrado** no estado); legenda fora de `caption_requires` (ex.: `Kazlic` como palavra + `#Kazlic`) bloqueia; `--dry-run` não escreve nada nem abre navegador. Postiz segue opcional atrás de `posting_profiles.<camp>.postiz.enabled` (default desligado = ponte browse); ligado, o executor vira o `post-send` existente.
- **Pendências kazlic (usuário):** conectar o perfil `edge-this-computer` na extensão browse (hoje só o `personal` aparece no status), criar o TikTok da marca (código por e-mail "expirado" nas tentativas de 2026-12-29 — registrar `--record-failure` em vez de repetir) e, se quiser, configurar o Postiz self-hosted (URL + env da chave).

## 5. Campanha local e projeto Concat (estado em 2026-12-29)

Campanha: `Cortes/entertainment/kazlic/kazlic/` (alias `kazlic` em `settings/campaigns.yaml`).

- `documentos/REGRAS.md`: regras da campanha (vertical ~11–15s, Kazlic em tela cheia, sem split-screen/logos/IA, `#Kazlic`, fonte = `@KazlicIRL`). Em 2026-12-29 ganhou a seção **Inspiração**: `https://www.youtube.com/@kazlicclipsss` — referência de estilo registrada a pedido do usuário; **não** é fonte de clipe e **não** autoriza reupload do edit dele.
- `documentos/fontes.yaml`: `ep1` (`raw.mp4`, `_5fwE5evEfE`), `ep2` (`DQfkm3d8rpg.mp4`). `bruto/` é **somente leitura** (nunca mover/aparar/apagar).
- `transcricao/`: `ep1/ep2` em `.json/.srt/.txt` (+ progress/yt_meta) — referência para legendas, não vai para o bin do Concat.
- `assets/`: **vazio** (0 arquivos) — nenhum B-roll baixado. Entrada só via `clippia download-asset` (skill `clippia`); yt-dlp direto para `assets/` é proibido (o link se perde).
- `cortes/C01/`: vídeos **já prontos/exportados** (não refazer sem decisão): `Kazlic 1.4M day.mp4` (9,97s), `Kazlic 1.4M day v2 hook.mp4` (16,47s), `Kazlic Humbled in 10.mp4` (18,7s), `Kazlic Humbled in 10-posted-2026-12-27.mp4` (21,4s) — todos 1080×1920 — mais `post.md` e `_fontes/`.
- `identidade/capa.webp` (2048×1152): arte da campanha.

Concat (subagente dedicado, sessão 2026-12-29; escopo cumprido à risca: só criar + importar, nada de montar/legendar/exportar):

- Projeto novo **`Kazlic Campaign`** em `C:\Users\mathe\Desktop\Concat\Kazlic Campaign\` (1080×1920 @30, `Timeline 1` vazia do create). Modo confirmado `concat_version` = **window** — antes de criar, `project_list`/`project_get` mostravam tudo `notOpen` e nenhum `concat.lock` em disco; `template_list` só tem templates do Guillaume Dulude (sem brainrot/vertical), logo projeto default vazio.
- Bin com 8/8 itens importados **por referência** (origens intactas, conferidos tamanho/mtime): `m6 raw.mp4` (1410,97s 1920×1080), `m7 DQfkm3d8rpg.mp4` (1528,09s 1920×1080), `m8–m11` os 4 MP4s do C01 (acima), `m12 capa.webp`, `m13 Kazlic_Clips_profile_maxres.jpg` (referência para `Downloads\` — **frágil**: se Downloads for limpo o m13 quebra; copiar para `identidade\` numa fase futura).
- Encerramento: `project_save` → `project_close{save:true}` → `notOpen` confirmado, `concat.lock` ausente. Sem backup (projeto novo).
- **Pré-existente separado:** `Desktop\Concat\Kazlic 001\` (1080×1920@30, com timelines/backups) **não** foi reutilizado nem mexido — decidir com o usuário se ele aposenta ou vira template; não misturar os dois bins.
- Brutos longos em AV1 ainda sem proxy neste projeto novo (primeiro preview/export pode gerar `cache/proxy`).

## 6. Checklist replicável (marca nova, do zero ao aquecido)

1. [ ] Pedir/completar o §0 (e-mail da marca, nome, handle, DOB já usada, foto olhada, bio EN). Senha: só no chat/gerenciador do usuário — nunca em doc/commit.
2. [ ] Skill `browse:browse` lida; perfil de navegador da marca pareado (§1.1); anotar o browser id e usá-lo em **toda** chamada.
3. [ ] Conta Google da marca no perfil (Gmail aberto): foto (§2.5) + conferir nome/e-mail/recuperação/DOB numa tela só.
4. [ ] YouTube: canal na Conta Google da marca → Studio: foto (2º Enviar), descrição, contato → **Publicar** → conferir página pública (aceitar atraso de propagação, rechecar depois).
5. [ ] Facebook se já existir: foto + bio (§2.1); username tentar 1× — se “currently unable”, registrar e seguir (não insistir).
6. [ ] X: criar por e-mail (§2.3) com handoff de rosto quando/travar; código do Gmail; privacidade desligada; foto no onboarding; depois bio+website no Edit profile.
7. [ ] Instagram: criar (§2.4) com screenshot da DOB antes de Enviar; trocar o username pré-preenchido; código do Gmail; foto via “Mudar foto”; bio; link fica para o celular.
8. [ ] TikTok: só com OK explícito (a kazlic ainda não tem). Signup por e-mail no perfil da marca, código do Gmail, verificação por handoff se aparecer; mesma foto/bio/handle.
9. [ ] Screenshot final por plataforma (avatar+nome+handle+bio) arquivada na sessão; propagação conferida em reload posterior.
10. [ ] Aquecimento legítimo (§3): seguir/assinar **só** a fonte oficial confirmada por evidência (busca pode mostrar fã/lookalike — não seguir como oficial); nenhum engajamento falso.
11. [ ] Content Rewards (§4): abrir logado no perfil certo, conferir a lista de conectadas, conectar **só** com consentimento mostrando a conta da marca; qualquer outra conta na tela ⇒ cancelar.
12. [ ] Campanha local: `REGRAS.md`/`fontes.yaml` conferidos; inspirações novas só na seção Inspiração; B-roll só via `clippia download-asset` para `assets/<ep>/`.
13. [ ] Concat: skill `concat` lida; `concat_version` + `project_list` antes (modo window: nada aberto por cima); projeto novo ou reuse decidido com o usuário; importar bin por referência um a um com `media_probe`; **save → close → notOpen**; reportar caminho, itens e lock.

## 7. Gates do usuário (nunca do agente)

- Rosto/câmera, passkey, CAPTCHA que não limpa, login com senha que o agente não tem, autorizar OAuth de terceiro (Content Rewards/Postiz) em nome da marca.
- Criar conta em plataforma nova para a marca (ex.: TikTok kazlic) sem pedido explícito.
- Decisão de vídeo/postagem (quais cortes, quando postar) e qualquer gasto/boost.
- Ligar rótulo de IA em perfil, trocar handle já estabelecido (cooldown), mandar e-mail público novo — só com confirmação.
