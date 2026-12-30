# PRD — Aquecimento de contas com motor do scraper (80/20, tempos aleatorizados, fail-closed)

**Arquivo:** `docs/prds/aquecimento-contas/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-30
**Documentos irmãos:** `plano-implementacao.md`, `gates.md` (neste diretório)
**Relação com PRDs anteriores:** filho do `scraper-campanhas` (reusa trava de run, tetos, `--dry-run`, log nomeado e config validada de `app/scraper/`, sem tocar o tick de descoberta) e do `accounts-routing` (reusa o desenho browser+conta fail-closed; se a Fase 1 dele existir, o executor consome o mesmo resolver). Operacionaliza o runbook `docs/planejamento/arquitetura/24-contas-da-marca-aquecimento-e-projeto-concat.md` §3 (aquecimento legítimo). Não substitui nenhum deles.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar na implementação/operação.

## Mudanças das revisões (2026-12-30, respostas do usuário)

| Pergunta | Resposta | Onde entrou |
|---|---|---|
| Abordagem? | **A — motor novo no scraper** (planejador puro no pacote + executor via browse; B estender o `BrowserProvider` e C só-checklist-manual descartadas, §6) | §6, §7 |
| Comentários de IA (humanizer/opinião ácida)? | **Fora por enquanto** — nada de comentário nesta versão; ativo = curtir/seguir oficial (§3) | §3, §5 (nenhum RF de comentário) |
| Comentários entram na revisão 2? | **Sim, estrito e condicional (F2b)**: contexto dos comentários visíveis → rascunho humanizer/opinião ácida → aprovação do usuário → executor posta 1×; config nasce desligada e teto é 1/sessão e 1/dia por conta | §3, §5 (RF15–RF18), §7.7, §8 |

---

## 1. Problema

Contas novas de marca (ex.: `@kazliccmindset` no TikTok/Instagram, criada 2026-12-29) precisam de sinais reais e graduais de uso antes de postar campanha — mas hoje esse aquecimento é **manual, sem plano, sem sorteio de tempos, sem teto e sem registro**. Rodar "de cabeça" tende a repetir padrão (mesma ordem, mesmos intervalos, mesmo alvo) e não prova, depois, o que foi feito em cada conta. Pior: qualquer automação ingênua em cima do scraper logaria na sessão errada (o perfil dele é do Content Rewards) ou repetiria ação no mesmo alvo — os dois modos de falha que o doc 24 proíbe (conta errada e engajamento em ciclo/volume, one-strike do Reach).

### 1.1 Estado atual

| Peça | Estado | Evidência |
|---|---|---|
| Porta do scraper (`BrowserProvider`) | **Só leitura**: `navigate`/`inner_text`/`links`/`wait_for`/`html`/`fetch_json`/`wait_for_text`. Sem clique, digitação ou scroll de feed | `app/scraper/ports.py:12-52` |
| Adaptadores live | Playwright de perfil dedicado (`data/browser-profile`, sessão **do CR**) e Edge pareado via CDP; erro de sessão/bot-check vira falha nomeada, sem retry cego | `app/scraper/README.md:181-278` |
| Config validada | `settings/scraper.yaml` (`clippia/scraper-config/1`) lido por loader puro; campo inválido = `ScraperConfigError` nomeado, nunca silêncio | `app/scraper/config.py:1-7`, `:213-295`; `settings/scraper.yaml:1-39` |
| Tick (molde do motor) | Cadeado de run com takeover por idade, tetos por run, `--dry-run` zero escrita, log de run em JSON, manutenção local sempre | `app/scraper/tick.py:1-21` |
| Interação social real | Mora no `BrowseSessao`: `click`/`fill`/`type`/`press`/`upload` sobre o browse, com browser declarado | `app/factories/campaign/browserpost.py:435-490` |
| Contas por browser | `personal` (TikTok `logged_out`), `double-coverage` (TikTok `@therealcastclipps`), `clippia-kazlic-gmail-com` (TikTok+Instagram `@kazliccmindset` verificados 2026-12-29) | `settings/accounts.yaml:7-96` |
| Trava de conta (desenho) | `accounts-routing` propõe browser declarado + identidade esperada fail-closed no submit (`browser_errado`/`conta_errada`/`identidade_nao_exposta`); status **proposto** | `docs/prds/accounts-routing/prd.md:91-114` |
| Runbook de aquecimento | Definição adotada: **completar perfil + sinais reais de uso + tempo**, 1 ação real por decisão via browse; proibido follow/unfollow em massa/ciclo, likes/comentários automatizados em volume, bots, repost em massa. Prática 2026-12-29: 1 sinal/plataforma/dia (seguir oficial, assistir ~20–50s e curtir 1× vídeo oficial, rolar feed sem seguir sugestão aleatória) | `docs/planejamento/arquitetura/24-contas-da-marca-aquecimento-e-projeto-concat.md:83-117` |
| Código de warmup | **Não existe** (busca `warmup|aquecimento` só acha docs acima) | grep no repo, 2026-12-30 |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P0-1 | Sem plano nem sorteio: ordem/intervalos decididos na hora viram padrão repetível e não auditável | doc 24 §3, rodadas 1–3 manuais (`24-...md:89-113`) |
| P0-2 | Sessão do scraper é do Content Rewards; reusá-la como se fosse conta social aqueceria a conta/perfil errado ou falharia por login | `settings/scraper.yaml:37`; `app/scraper/README.md:246-259` |
| P0-3 | Sem trava de conta declarada pro aquecimento: aba no browser errado aquece conta de outra campanha em silêncio | padrão do defeito em `accounts-routing/prd.md:41-49` |
| P0-4 | Sem tetos/cooldown por conta+alvo: repetir like/follow no mesmo alvo vira o ciclo proibido do doc 24 | `24-...md:87` |
| P1-1 | Sem registro de sessão: impossível responder "o que já foi feito nesta conta, quando, em que alvo" | ausência de estado (grep acima) |
| P1-2 | Sem parada nomeada: bot-check/2FA/login caído no meio precisa virar handoff, nunca retry até passar | `browser_edge.py:39-47`, `:558-575` (marcadores de sessão bloqueada) |

## 2. Objetivos

| ID | Objetivo | Medida |
|---|---|---|
| O1 | Toda sessão nasce de um **plano** (`warmup-plan/1`) com tempos sorteados em faixas, ordem embaralhada com seed auditável e `plan_sha1`; nada roda sem plano confirmado | `plan` imprime plano+sha1; `run` sem `--confirm` = 0 ações (§8) |
| O2 | Mistura **80/20 configurável**: ~80% das ações da sessão são passivas, ~20% ativas, sempre dentro dos tetos (comentário, quando habilitado, é no máximo 1 dessas ativas — §7.7) | Contagem do plano (`passivas/(passivas+ativas)`) no dry-run; desvio → plano recusado (§7.3) |
| O3 | Zero ação na conta errada: browser+conta declarados por entrada; divergência aborta **antes** de qualquer clique | Testes com fake (§9); eventos `conta_errada` executados = 0 em operação |
| O4 | Zero repetição de alvo fora do cooldown e zero estouro de teto (sessão/dia/conta) | Validador do plano contra o estado; testes §9 |
| O5 | Histórico por conta (o que/quando/alvo/resultado) consultável em `status`, sem segredos | `clippia scraper warmup status --account <id>` |
| O6 | Nenhuma regressão no scraper CR (tick/`collect`/`submit` intactos) | Suíte focalizada verde (§9) |
| O7 | Comentário (F2b) só nasce de contexto real, passa por rascunho humanizado aprovado pelo usuário e posta no máximo 1×, sem reenvio em dúvida | Gates G2b; 0 comentários sem `aprovado=true`+hash conferido nos logs |

## 3. Não-objetivos (YAGNI explícito)

- **Comentário automático/sem aprovação**: nenhum texto gerado posta sozinho, em lote ou por relógio ("a cada 10 minutos" é padrão de bot). Comentário só via F2b (§7.7): contexto visível → rascunho → OK do usuário → 1 envio conferido. O doc 24 proíbe comentário automatizado em volume (`24-...md:87`).
- DM/mensagem, postar conteúdo próprio, collab, boost, compra de qualquer sinal.
- Curti/seguir **fora da allowlist** de oficiais/fontes declarada na config (nada de "seguir sugestão do feed pra dar movimento" — proibido na prática do doc 24, `24-...md:102`).
- Follow/unfollow em ciclo, unfollow automático, like em post já curtido (reclique conta como engajamento).
- Burlar captcha/2FA/bot-check: sinalizou → para nomeado e handoff (§7.6).
- Agendamento desassistido (tarefa horária) na F1/F2: invocação é manual; cadência automática só na F3, se o gate dela aprovar.
- Tocar a sessão/perfil do Content Rewards (`data/browser-profile`) e o comportamento do tick de descoberta.
- Virar `settings/accounts.yaml` operacional: entrada de aquecimento mora em `settings/scraper.yaml` (seção `warmup:`); o inventário continua evidência.

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Operador (Matheus) | Rodar o plano do dia da conta da marca com teto e sorteio, ver o dry-run antes, confirmar com o sha1 que leu | Depender de lembrar ordem/intervalos/alvos de cabeça |
| Conta da marca (ex.: kazlic) | Sinais reais, poucos, espaçados, só em oficiais/fontes — cara de uso, não de rotina | Receber volume, ciclo ou padrão fixo de horários |
| Outras campanhas/contas | Nunca serem aquecidas por engano (browser default ≠ conta declarada) | Virar alvo de sessão alheia |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito | Fase |
|---|---|---|
| RF1 | Seção `warmup:` em `settings/scraper.yaml`: por conta `{plataforma, browser (browse), username_esperado, allowlist[] de alvos oficiais (handle+URL), tetos}` e faixas globais (§7.2). Loader valida tudo com erro nomeado por campo (molde `ScraperConfigError`); campo desconhecido = erro, nunca chute | 1 |
| RF2 | Planejador puro `planejar(conta, estado, config, *, seed)` → plano `warmup-plan/1` (JSON canônico) + `plan_sha1`: sequência de ações tipadas (§7.3) com `dwell_s`/`gap_s` sorteados por `random.Random(seed)`; seed derivada de `run_id`+conta (reproduzível em auditoria, imprevisível na operação) | 1 |
| RF3 | Regra 80/20: `ativas <= teto_ativos_sessao` **e** `passivas >= ceil(ativas * (80/20))` quando houver ativas; curva exata é config (`passivo_pct`, default 80). Sem ativas, sessão só-passiva é válida | 1 |
| RF4 | Restrições duras do plano: ativa nunca é a 1ª ação; duas ativas nunca coladas (≥2 passivas entre elas); alvo nunca repetido na sessão; alvo/ação em cooldown no estado = fora do plano; conta já seguindo alvo = `follow` fora (vira passiva `view_profile`) | 1 |
| RF5 | `clippia scraper warmup plan --account <id> [--date AAAA-MM-DD]`: imprime o plano legível + `plan_sha1`, **zero escrita** (nem estado, nem log) e zero navegação social | 1 |
| RF6 | `clippia scraper warmup run --account <id> --confirm <plan_sha1>`: re-planeja com a mesma seed/data, compara sha1 (divergiu = recusa nomeada, 0 ações), adquire cadeado por conta e executa via executor (§7.5) | 2 |
| RF7 | Trava de identidade pré-sessão **e** pré-ação-ativa: browser declarado conectado + conta lida na página == `username_esperado` (normalizado `@`/case). Divergência/desconhecido = `conta_errada`/`identidade_nao_exposta`/`browser_errado`, sessão aborta sem clique ativo (molde accounts-routing RF6/RF7) | 2 |
| RF8 | Executor só executa o plano: passivas (abrir feed/perfil, assistir com dwell, rolar, pausar) e ativas permitidas (`like`, `follow`) apenas em alvo da allowlist; toda ativa confere o estado visível antes (já curtido/seguindo = pula com motivo registrado, nunca reclique) | 2 |
| RF9 | Parada nomeada imediata: login/bot-check/2FA/captcha, conta trocada, alvo sumiu, teto estourado por leitura viva → encerra a sessão, grava o parcial e sai com o código; **sem retry cego** (molde `browser_edge.py`) | 2 |
| RF10 | Estado por conta `data/warmup/<conta>/estado.json` (`warmup-state/1`, gitignored): últimas ações por alvo+tipo (p/ cooldown), sessões/dia, contadores dos tetos. Escrita atômica; plano lê, `run` atualiza só ação concluída e conferida | 1 |
| RF11 | Log append-only por run `data/warmup/<conta>/runs/<run_id>.json` (`warmup-run/1`): plano (sha1+seed), cada ação com dwell/gap sorteados e resultado, motivo de pulos/parada. Nunca segredo/cookie/senha | 2 |
| RF12 | `clippia scraper warmup status --account <id>`: lê estado+último run e imprime próximo horário elegível (gap entre sessões), tetos restantes hoje, cooldowns ativos — sem abrir browser | 1 |
| RF13 | Tetos configuráveis por conta e globais, com defaults conservadores (§7.2): `max_sessoes_dia`, `gap_min_horas_entre_sessoes`, `dias_descanso_prob` (dia de folga sorteado), `max_like_sessao`, `max_follow_sessao`, `cooldown_like_h`, `cooldown_follow_h` (follow: permanente até conferência manual de não-seguida) | 1 |
| RF14 | Kill switch por conta na config (`enabled: false` = plano recusa com `conta_desativada`, dry-run mostra) e global (`warmup.enabled: false`); ligar de volta é edição manual do YAML | 1 |
| RF15 | Contexto de comentários visíveis do alvo (F2b): executor captura, só-leitura, até `max_comentarios_contexto` comentários na ordem exibida (handle público, texto truncado, likes se expostos, flag `pinado`, `do_criador`) + legenda/handle do criador, saneado (sem URL token-like, sem cookie/segredo), no pacote `warmup-comment-context/1` gravado sob `data/warmup/<conta>/` | 2b |
| RF16 | Rascunho fora do executor: a sessão de IA gera 1 rascunho por contexto aplicando o `humanizer` (opinião ácida/específica, nunca elogio genérico, emoji em sequência, hashtag, link ou cópia de frase visível) e o registra como `warmup-comment-draft/1` `status: pendente` via loader validador; texto sem contexto visível suficiente = `contexto_insuficiente`, sem rascunho | 2b |
| RF17 | Aprovação humana obrigatória: `clippia scraper warmup comments approve\|reject <draft_id>` só marca o estado (aprovar nunca posta); planner só inclui ação `comment` com rascunho `aprovado`, dentro da validade, com `draft_id`+`texto_sha1` no plano. Sem rascunho aprovado, o slot vira passiva — nunca texto improvisado em execução | 2b |
| RF18 | Envio de comentário com tetos próprios (`comentarios:` na config, **default desligado**): máx. 1/sessão e 1/dia por conta, cooldown por alvo, reply restrito a criador/pinado (`reply_so_criador_ou_pinado: true`), dwell de leitura dos comentários antes de digitar; executor relê caixa de texto == rascunho aprovado antes de enviar 1× e confirma o efeito — dúvida de confirmação = `confirmacao_duvidosa`, **nunca reenvia** | 2b |

### 5.2 Não funcionais

- Fail-closed em tudo que importa: sem declaração de browser/conta, sem allowlist, plano vencido (outro dia), sha1 divergente ou estado ilegível → recusa nomeada, 0 ações. Nunca fallback pro browser default.
- Camadas: planejador/estado/config puros em `app/scraper/warmup/` (sem importar `factories/*`, como o resto do pacote [V `app/scraper/README.md:3-9`]); executor em `app/factories/campaign/warmup.py` sobre `BrowseSessao` (já importa de lá); CLI fina em `app/factories/scraper/cli.py` (molde dos shims existentes).
- Tempos sempre de faixas de config inteiras em segundos; `float` proibido no plano persistido (molde do dinheiro em centavos do scraper).
- Escrita atômica onde o estado/log moram (molde `_atomic_write` do tick); `.clippia/` e `bruto/`/`content/` intocados.
- Testes sem navegador real e sem rede (fakes de sessão existentes); nenhum clique real em teste.
- `settings/scraper.yaml` continua fonte única dos caminhos de saída (molde das regras do repo) — nenhuma flag muda diretório.

## 6. Alternativas e escolha

| Critério | A. Motor novo no scraper (escolhida) | B. Estender `BrowserProvider` | C. Só plano/checklist manual |
|---|---|---|---|
| Reuso real | Reusa config/trava/tetos/dry-run/log do tick; interação fica no `BrowseSessao`, onde já mora clique com browser declarado [V] | Dirigiria TikTok/IG via Playwright — perfil social duplicado fora do browse, sem a trava de conta que lá existe | Zero código novo de execução; mantém a prática atual do doc 24 |
| Risco de conta errada | Baixo: trava por entrada (§7.5) antes de qualquer clique | Alto: sessão Playwright por conta = nova superfície de login misturado, fora do inventário | Baixo (humano confere), mas não escala nem audita |
| Superfície nova | 1 planejador puro + 1 executor fino + 3 subcomandos | Métodos de interação na porta + 2 adaptadores + perfis novos | Só um gerador de plano |
| Custo | M (F1) + M (F2) | G | P |

**Escolha: A** (resposta do usuário, revisão 1). B cai porque a sessão social das marcas **já vive nos perfis browse** (`settings/accounts.yaml:64-96`) e a interação com browser declarado já está provada no `BrowseSessao`; duplicar isso no Playwright criaria duas fontes de sessão. C cai como produto final (não audita, não sorteia com seed, depende de memória), mas é a **F1** deste desenho: plano/dry-run primeiro, executor só depois do gate.

## 7. Solução escolhida

### 7.1 Peças e arquivos

| Peça | Arquivo | Papel |
|---|---|---|
| Config | `settings/scraper.yaml` (bloco `warmup:`) + loader em `app/scraper/config.py` | Contas, allowlist, tetos, faixas de tempo; erro nomeado por campo |
| Planejador | `app/scraper/warmup/planner.py` (+ `models.py`) | Puro: estado+config+seed → `warmup-plan/1` |
| Estado | `app/scraper/warmup/state.py` | Lê/grava `warmup-state/1` atômico sob `data/warmup/<conta>/` |
| Executor | `app/factories/campaign/warmup.py` | Dirige `BrowseSessao` (browser declarado), trava de conta, executa e confere cada ação |
| CLI | `app/factories/scraper/cli.py` (`scraper warmup plan\|run\|status`) | Shim fino; `plan`/`status` não instanciam sessão |

### 7.2 Schema de config (exemplo; valores-default são proposta [H], ajustáveis no YAML)

```yaml
warmup:
  enabled: true
  passivo_pct: 80                    # regra 80/20 (RF3)
  faixas:                            # segundos, sorteio uniforme inteiro
    gap_entre_acoes_s: [6, 40]
    dwell_watch_s: [15, 90]          # assistir vídeo/post
    dwell_scroll_s: [3, 12]
    duracao_sessao_min_s: [480, 900] # 8–15 min
  tetos_globais:
    max_sessoes_dia: 1
    gap_min_horas_entre_sessoes: 20
    dias_descanso_prob: 0.15         # sorteado por dia+conta (seed)
    max_like_sessao: 1
    max_follow_sessao: 1
    cooldown_like_h: 72
    cooldown_follow_h: 8760          # ~1 ano: na prática, nunca repetir follow
  comentarios:                       # F2b: nasce DESLIGADO; ligar é decisão por conta
    enabled: false
    max_por_sessao: 1
    max_por_dia: 1                   # por conta, não global
    cooldown_alvo_h: 168             # 7 dias sem comentar de novo no mesmo post/alvo
    reply_so_criador_ou_pinado: true
    max_comentarios_contexto: 10
    validade_rascunho_h: 24
    dwell_ler_comentarios_s: [20, 60]
  contas:
    kazlic-tiktok:
      plataforma: tiktok
      browser: clippia-kazlic-gmail-com
      username_esperado: "@kazliccmindset"
      enabled: true
      allowlist:                     # só oficiais/fontes confirmadas
        - handle: "@Kazlic"
          url: "https://www.tiktok.com/@Kazlic"   # [H] confirmar handle oficial antes da F2
```

Defaults conservadores de propósito: a prática provada no doc 24 é **1 sinal ativo por plataforma por dia** [V]; teto maior só sobe com gate da F3 e evidência de sessão limpa.

### 7.3 Contrato do plano (`warmup-plan/1`, JSON canônico como o `campaign/1`)

```json
{"schema":"clippia/scraper/warmup-plan/1","conta":"kazlic-tiktok","plataforma":"tiktok",
 "data":"2026-12-31","seed":"<run_id>:kazlic-tiktok","passivo_pct":80,
 "acoes":[{"tipo":"watch","alvo":"feed","dwell_s":42,"gap_s":0},
          {"tipo":"scroll","alvo":"feed","dwell_s":7,"gap_s":18},
          {"tipo":"like","alvo":"@Kazlic","dwell_s":25,"gap_s":31}],
 "contadores":{"passivas":8,"ativas":1}}
```

Tipos: passivas = `open_feed`, `watch`, `scroll`, `view_profile`, `pause`; ativas = `like`, `follow` e, só na F2b com `comentarios.enabled`, `comment` (carrega `draft_id`+`texto_sha1`, nunca o texto no plano). Regras RF3/RF4 validadas no `planejar` e de novo no `run` antes do cadeado; no máximo 1 `comment` por plano (RF18).

### 7.4 Sorteio de tempos (o coração do "muito cuidado")

- Um `Random(seed)` por plano; cada `dwell_s`/`gap_s` = `randint` inteiro na faixa da config do tipo. Nada de tempo fixo entre ações, nada de sessão começando sempre no mesmo minuto: a **janela de início** (`inicio_janela: ["19:00","21:30"]` por conta [H]) só é conferida no `run` (fora da janela = recusa nomeada `fora_da_janela`), e o plan pode sugerir horário dentro dela.
- `dias_descanso_prob`: sorteio por (data, conta) — caiu no descanso, o plano sai marcado `dia_de_descanso: true` e o `run` recusa. Garante folga irregular sem calendário fixo.
- Ordem: passivas embaralham entre si; ativas entram em posições sorteadas respeitando RF4 (nunca 1ª, nunca coladas). Mesmo alvo no máximo 1× por sessão.
- Auditoria: seed no plano/log → qualquer sessão é reproduzível depois, exatamente como o plano foi sorteado.

### 7.5 Executor e trava de conta

1. Resolve a entrada pela conta; confere `enabled`, janela, gap entre sessões e teto do dia contra o estado (falha = recusa nomeada, 0 navegação social).
2. Abre **só** no `browser` declarado (`BrowseSessao(browser_id=...)`, molde `browserpost.py`); browser ausente/desconectado = `browser_errado`, sem fallback.
3. Lê a identidade na superfície da plataforma (perfil/header — extrator por plataforma, molde `_checar_conta` do TikTok): diferente = `conta_errada`; não exposta após retries = `identidade_nao_exposta:<plataforma>`. **Nenhuma** das duas deixa passar passiva sequer: sessão inteira aborta (conta errada aquecendo passivo também ferra a outra campanha).
4. Executa na ordem do plano com `sleep(dwell_s+gap_s)` entre ações (interruptível por Ctrl+C → grava parcial nomeado). Antes de `like`/`follow`, relê o estado visível do alvo (já curtido/seguindo → `pulado:<motivo>`). Depois, confere o efeito (aria-pressed/texto de botão, molde doc 24 §3) e só então registra no estado.
5. Sessão-bloqueada (login/2FA/bot-check pelos marcadores de `browser_edge.py:39-47`) em qualquer leitura = parada imediata `sessao_bloqueada` + handoff; nunca tenta logar nem digita credencial.
6. Ação `comment` (F2b, §7.7): confere rascunho aprovado + `texto_sha1`, tetos/cooldown e restrição de reply; lê os comentários visíveis pelo `dwell_ler_comentarios_s` sorteado, digita o texto aprovado em blocos com pausas da faixa de gaps, relê a caixa (texto != rascunho = aborta a ação, `rascunho_divergente`), envia 1× e confirma o efeito na UI. Sem confirmação inequívoca: `confirmacao_duvidosa` e para — reenviar duplicaria o comentário.

### 7.6 Erros nomeados

| Código | Quando | Efeito |
|---|---|---|
| `conta_desativada` / `warmup_desativado` | Kill switch (RF14) | Plano/run recusados; dry-run mostra |
| `fora_da_janela`, `dia_de_descanso`, `gap_entre_sessoes`, `teto_diario` | Ritmo (RF13) | Recusa antes de abrir aba |
| `browser_errado`, `conta_errada`, `identidade_nao_exposta:<plataforma>` | Trava (RF7) | 0 cliques; run logada como recusada |
| `alvo_fora_da_allowlist`, `cooldown_ativo`, `ja_curtido`, `ja_seguindo` | Alvo (RF8) | Ação pulada com motivo; sessão segue no resto do plano |
| `rascunho_nao_aprovado`, `rascunho_divergente`, `contexto_insuficiente`, `teto_comentarios` | Comentário (RF16–RF18) | Ação `comment` pulada/recusada; nunca digita texto não aprovado |
| `confirmacao_duvidosa` | Envio de comentário sem confirmação inequívoca | Para a sessão, grava parcial; jamais reenvia |
| `sessao_bloqueada`, `plano_divergente`, `plano_vencido` | Parada (RF9/RF6) | Encerra, grava parcial, sai nomeado |

### 7.7 Comentários (F2b): contexto → rascunho → aprovação → envio único

O que um usuário comum faz (heurística operacional [H], não estatística de plataforma): consome muito, curte pouco e comenta **raro e por evento** — reagindo a algo específico do post ou de um comentário visível. Por isso o comentário não é agendado por relógio: ele entra como **slot ativo sorteado** do plano (posição respeitando RF4, depois de assistir ao alvo), limitado a 1/sessão e 1/dia.

1. **Contexto** (RF15): no alvo da allowlist, o executor (ou um passo de captura da sessão de IA, somente-leitura) grava o pacote com legenda do post, handle do criador e até `max_comentarios_contexto` comentários visíveis — pinado e do criador sinalizados. Sem contexto legível, não há rascunho.
2. **Rascunho** (RF16): a IA escreve a partir desse contexto aplicando o `humanizer` — opinião ácida e específica vale (é o estilo que tende a gerar like), concordância com detalhe novo, humor ligado ao post ou pergunta curta ao criador. Veta: elogio genérico, emoji em sequência, hashtag/link, repetir frase de outro comentário, atacar pessoa fora do conteúdo do post.
3. **Aprovação** (RF17): fila local `data/warmup/<conta>/comentarios/`; o usuário lê, aprova ou rejeita (`warmup comments approve|reject`). Aprovar só muda estado — quem posta é o executor, depois, dentro de um plano confirmado.
4. **Envio** (RF18, §7.5 passo 6): reply só em comentário do criador/pinado por default; 1 envio conferido, sem reenvio em dúvida. Registrar no estado com cooldown de alvo (default 7 dias) fecha o ciclo anti-volume.

Exemplo de rascunho (schema `warmup-comment-draft/1`): `{"schema":"clippia/scraper/warmup-comment-draft/1","conta":"kazlic-tiktok","alvo":"@Kazlic","tipo":"reply","responde_a":{"handle":"@Kazlic","pinado":true},"texto":"...","texto_sha1":"<sha1>","status":"pendente"}` — o `texto_sha1` é a trava entre o que o usuário aprovou e o que o executor digita.

## 8. Rollout em fases

| Fase | Entrega | Critério de saída |
|---|---|---|
| F1 — Plano sem executor | RF1–RF5, RF10, RF12–RF14: config+loader, planejador, estado, `plan`/`status` (zero escrita no `plan`) | Gates G1; uma semana de planos dry-run conferidos sem execução |
| F2 — Executor com teto mínimo | RF6–RF9, RF11: `run` via browse, trava de conta, parada nomeada, log de run | Gates G2; ≥3 sessões reais limpas na 1ª conta antes de habilitar outra |
| F2b — Comentários aprovados (condicional) | RF15–RF18: captura de contexto, fila de rascunhos, aprovação, envio único (§7.7); `comentarios.enabled` nasce `false` | Gates G2b; só liga com OK do usuário após G2 cumprido na conta |
| F3 — Cadência e ajuste (condicional) | Relatório semanal no `status` (sessões, ativos, pulos), revisão de defaults ([H] §7.2), **só então** avaliar tarefa agendada manual | OK explícito do usuário; zero `conta_errada` executada até aqui |

## 9. Testes

Existentes a rodar (focalizados): `app/tests/test_scraper*.py` (config/tick não regredem), suíte completa no fechamento de cada fase.

Novos casos (fakes, sem navegador/rede):

| Arquivo | Caso |
|---|---|
| `test_scraper_config.py` (estender) | `warmup:` válido normaliza faixas/tetos; campo desconhecido, faixa invertida, conta sem `username_esperado`/`browser`/allowlist vazia → erro nomeado por campo |
| `test_warmup_planner.py` | Mesma seed = mesmo plano byte a byte; seeds distintas variam tempos; RF3 (80/20) e RF4 (ativa nunca 1ª/colada, alvo não repete); cooldown e `ja_seguindo` (via estado) excluem do plano; `dia_de_descanso` sorteado reproduzível; `comment` só com rascunho aprovado+hash no plano (máx. 1), slot vira passiva sem aprovação |
| `test_warmup_state.py` | Estado atômico round-trip; ilegível = recusa nomeada (não "começa do zero"); teto diário/gap calculados do estado |
| `test_warmup_executor.py` | Conta diferente/não exposta → 0 cliques; alvo fora da allowlist → pulado; já curtido → sem reclique; `sessao_bloqueada` no meio → para e grava parcial; `run` com sha1 divergente/vencido → 0 ações; `plan`/`status` nunca instanciam sessão (spy); comentário: sem aprovação/hash divergente → nunca digita; caixa != rascunho → não envia; confirmação duvidosa → 1 envio tentado, 0 reenvios; reply fora de criador/pinado → pulado (F2b) |

## 10. Riscos

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Lock/ban de conta por padrão detectável apesar do sorteio | 5 | 2 | 10 | Tetos mínimos (§7.2), 80/20 passivo, dias de folga, allowlist oficial; F2 começa com 1 conta e 1 sinal/dia | [H] |
| R2 | Aquecer conta de outra campanha (browser default) | 5 | 2 | 10 | Trava RF7 pré-sessão e pré-ativa; sem fallback; `browser_errado` testado | [V] desenho molde accounts-routing |
| R3 | One-strike do Reach por engajamento em volume/ciclo | 5 | 2 | 10 | Cooldowns RF13, anti-repetição de alvo RF4/RF8, comentário só aprovado e limitado (RF18) | [V] regra doc 24 |
| R4 | DOM/superfície de identidade mudar (TikTok/IG) → falso `identidade_nao_exposta` trava tudo | 3 | 4 | 12 | Extrator por plataforma com retries (molde `_checar_conta`); erro nomeado distingue de `conta_errada`; conserto é por plataforma, sem afrouxar a trava | [H] |
| R5 | Estado perdido/corrompido → plano repete alvo dentro do cooldown | 4 | 2 | 8 | Escrita atômica + recusa se ilegível (RF10); executor relê estado visível antes de ativar (RF8) | [V] molde vault do scraper |
| R6 | Jitter virar "tempo robótico uniforme" (randint puro é previsível em distribuição) | 3 | 3 | 9 | Faixas largas por tipo + durações de sessão variáveis + dias de folga; F3 revisa distribuição dos logs reais antes de subir qualquer teto | [H] |
| R7 | Tarefa agendada desassistida rodar com browser desconectado/login caído e empilhar recusas | 3 | 3 | 9 | F1/F2 só manual; F3 condicional com gate próprio; recusa nomeada nunca vira loop de retry | [V] desenho |
| R8 | Comentário ácido lido como spam/briga pela plataforma ou pelo criador (resposta/denúncia) | 4 | 2 | 8 | F2b desligada por default; aprovação humana caso a caso; veto de conteúdo (§7.7 passo 2); reply restrito a criador/pinado; 1/dia com cooldown de alvo | [H] |

## 11. Decisões e perguntas em aberto

Decisões (§topo): abordagem A; 80/20 = proporção de **ações** passivas×ativas por sessão, configurável; comentários só na F2b estrita da revisão 2 (D5), desligados por default.

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Motor novo no scraper + executor via browse | B (estender `BrowserProvider`) / C (só checklist) | §6: sessão social já vive no browse com trava provada; checklist não audita |
| D2 | 80/20 por contagem de ações, default `passivo_pct: 80` | 80/20 por tempo de relógio | Dwell passivo já domina o relógio; a regra tem que limitar a **quantidade** de sinais ativos, que é o vetor de risco |
| D3 | Conta na config (`warmup.contas`), não no inventário | Operacionalizar `accounts.yaml` agora | Header do inventário declara não-operacional (`settings/accounts.yaml:1-3`); flip é do `accounts-routing` |
| D4 | Plano+`plan_sha1`+`--confirm` antes de agir | Rodar direto do `plan` | Molde provado do scraper (`download`/`promote`) e do `post`; o sha1 é o "li e aprovei isto" |
| D5 | Comentário como F2b condicional, desligado por default, com contexto visível + aprovação + hash (revisão 2) | Comentário automático por cadência, ou manter fora de vez | Usuário comum comenta raro e por evento [H]; aprovação+hash unem o estilo ácido que ele quer com o anti-volume do doc 24 |

Perguntas em aberto (só dependem do usuário/observação):

1. Defaults de §7.2 (faixas, tetos, cooldowns, janela) estão bons como ponto de partida, ou quer mais conservador/agressivo?
2. Primeira conta/plataforma da F2: kazlic no TikTok, no Instagram, ou as duas em dias alternados? (Inclui: tetos de comentário da F2b — 1/sessão, 1/dia, cooldown 7d/alvo, reply só criador/pinado — servem como default?)
3. Allowlist inicial por conta: confirmar os handles oficiais exatos (ex.: `@Kazlic` no TikTok é [H] em §7.2) antes de qualquer `run`.
4. F3 (cadência automática) só com OK depois das primeiras sessões — não adiantar.
