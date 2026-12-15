# Log de elicitação — Studio Frontend

Registro curto da consolidação (Fase 3) das Fases 1–2: inventário do LaunchVFX Studio (Fase 1) + evidências do Clippia e elicitação (Fase 2). Aponta p/ as evidências; não copia o inventário.

**Evidências:** screenshots `C:\Users\mathe\AppData\Local\Temp\opencode\launchvfx\01..18` (17/18 são redirects autenticados, não landing/login) · backend: `docs/prds/scraper-campanhas/` (prd, plano, gates, elicitação) · código verificado na consolidação: `app/scraper/ports.py:12`, `tick.py:662`, `app/factories/scraper/cli.py:716`, `settings/scraper.yaml`, `settings/paths.yaml:16`.

## Fase 1 — Inventário LaunchVFX Studio (o que foi copiado como referência visual)

Shell: sidebar fixa 264px recolhível + main, dark (`--bg #141413`, `--card #191918`, `--raised #1f1f1e`, `--text #ededeb`, `--dim #9a9a97`, acento `--red #ff4122`), Inter Tight/Inter, toggle de tema, saudação por horário no H1. Sidebar: "New edit" ⌘N, Workspace (Clips/Standard+, Schedule/Standard+, Effects), PROJECTS, EDIT HISTORY, card Credits, Tutorial, perfil. `/studio` New edit: drop de clipe/link, tabs Full edit/Cuts/Effects, prompt, seletor de perfil, ditado, attach. `/studio/effects`: presets por perfil + 9 abas (Framing, Intro, Captions, Zooms, Trans, Overlays, SFX, Songs, Extras). `/studio/clips` e `/schedule`: bloqueados no starter. Settings: Account/Usage/Defaults/Appearance/Shortcuts; atalhos revelam Review timeline não observada. **Não existe no Studio:** campanhas, rewards, creators board, analytics, payouts ("Creator" é plano).

## Fase 2 — Evidências do Clippia + elicitação (resumo)

Backend pronto e offline: pipeline `download-episode → transcribe → units → find/swarm → clip → render` via `clippia workflow status/run`; revisão manual (`clip-review`, pré-voo, `clip-score` — a IA nunca roda `clip-review`/`gatilhos-approve`); recipes ≈ "Profiles" do Studio (≠ `profiles/`, identidade/browser pareado); biblioteca de effects `effect/1` com taxonomia própria (≠ 9 abas); posting via `post-send`→Postiz (dry-run sem `--confirm`). Scraper F1–F10 pronto (offline, 241 testes na F10): descoberta POST `/api/campaign/campaigns/discover/search`, filtros RF20 em `settings/scraper.yaml`, detalhe obrigatório p/ card agrupado, brief externo (Google Doc) com episódio/regras, prateleira `data/campaigns/<id>/` (`atual.json` + `campanha.yaml` + `decisao.yaml` manual + `index.yaml`, RF21), `runs/*.json`, lock `.tick.lock`; sessão = Edge do usuário pareado (D13 do scraper), Bitwarden só resolve id→memória, vault travado = handoff.

Gaps verificados na Fase 2 (com correção da consolidação): (a) adaptador `BrowserProvider` live inexistente — tick sem provider só mantém local e sai `skipped_browser_unavailable` **[V]**; (b) `data/campaigns/` não existe no disco **[V]**; (c) "F11 inteira não implementada" — **corrigido na consolidação:** `writers/promote.py`/`purge.py` e `clippia scraper promote` existem **[V]**; falta só o comando `decide` **[V]**; (d) nenhuma ponte UI→backend **[V]**; (e) vocabulário "profile" colide.

### Achados E1–E11 (síntese; portados p/ §9 do PRD)

| # | Achado | Severidade (Fase 2) | Desfecho neste PRD |
|---|---|---|---|
| E1 | Botão de coletar que não coleta | Alto/G | D1: adaptador live é a F1 com gates próprios; UI degrada nomeada antes |
| E2 | Aprovar sem backend | Alto | D2 (`decide` F2) resolve; Promote é D3 |
| E3 | 1ª tela vazia por construção | — | Empty state de estreia é requisito RF8 |
| E4 | Ponte UI→backend inexistente | — | Camada desktop F0/F3 (spawn CLI + arquivos, §6.2) |
| E5 | Sessão é do Edge; UI só detecta/sinaliza | — | RF6/RNF5: pill + handoff, nunca login/senha |
| E6 | Números de card agrupado enganosos | — | RF4: selo "números do grupo — ver detalhe" |
| E7 | Payload frágil pt-BR/SPA | — | RF14: `warnings[]`/`stale` verbatim |
| E8 | Schedule/tick horário apareceria como escopo | — | D5: só manual; agendador futuro |
| E9 | UI poderia disparar review de clipe | — | RF17 + rótulo "Approve campaign"; proibido por gate GG6 |
| E10 | "profile" colide (recipes/profiles/plano) | — | Não usar "profile" na UI v1 |
| E11 | Detalhe depende de brief legível | — | RF10: estado nomeado no drawer |

Hipóteses H1–H3: citadas na Fase 2 sem texto literal nesta consolidação — **TBD-Q5** do PRD (recuperar da fonte das Fases 1–2 ou aposentar os códigos). Nenhuma decisão D1–D5 depende delas.

## Decisões do usuário (2026-12-14, fechadas — registradas no PRD §10)

| # | Decisão | Efeito no plano |
|---|---|---|
| D1 | Adaptador browse live (Edge pareado) **na v1**, com gates próprios — inverte a recomendação 80/20 da Fase 2 | F1 explícita; tela honesta antes (E1) |
| D2 | Comando `decide` mínimo, escreve `decisao.yaml` idempotente | F2 antes de ligar botões |
| D3 | Promote visível **desabilitado**, tooltip "F11 pendente"; promote/purge fora da UI v1 | RF12 (backend já existe **[V]** — exclusão é de UI) |
| D4 | App desktop **Tauri 2/Rust fixado em 2026-12-14, sem fallback Electron** (critérios no PRD §6.1; não expandir `website/` Astro) | F0 prova a ponte Rust; dificuldade vira redução de escopo da ponte, não troca de casca. Electron avaliado e rejeitado |
| D5 | Tick só manual ("Refresh now") na v1; Agendador do Windows fica fora | RF7; agendador em §7.4 (roadmap) |

Nota pós-consolidação (2026-12-14): a pedido do usuário, o framework da interface foi reavaliado — **Astro e Nuxt rejeitados para o app** (Astro = site de conteúdo, benefício some num app 100% interativo; Nuxt = SSR/Nitro sem uso local single-user, e seu ganho exigiria abandonar o desktop). Mantidos **Tauri 2 + React/Vite**; Astro segue apenas para o `website/` público. Motivos detalhados no PRD §6.1.

Métodos usados nas Fases 1–2 (conforme consolidação): inventário visual com screenshots (Fase 1); levantamento de evidências no código + elicitação tipo pre-mortem/red-blue sobre a 1ª tela (Fase 2), que já nasceu com o desenho da §7.1 do PRD (shell adaptada, estados obrigatórios, fluxo dry-run→confirm→tick).
