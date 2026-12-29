# Prompt de implementação — Fase 1: rota browser+conta do submit (Whop/CR)

Cole o bloco abaixo numa nova sessão. Ele é autocontido: a sessão não precisa deste PRD aberto, mas deve lê-lo se algo abaixo parecer ambíguo.

```prompt
Você vai implementar a FASE 1 do PRD docs/prds/accounts-routing/prd.md no repo
C:\Users\mathe\Videos\clipping (projeto Clippia, Windows/PowerShell).
Leia o PRD inteiro antes de codar — ele é a spec. Resumo do que entregar:

CONTEXTO MÍNIMO (já verificado, não redescubra)
- Hoje o submit Whop/Content Rewards abre aba no browser PADRÃO implícito do
  browse (browser_id="") e só confere "sessão logada existe", nunca QUAL conta.
  Se outro perfil estiver no padrão, submete na conta errada sem erro.
- A infra fail-closed JÁ existe e está testada no TikTok: BrowseSessao com
  browser_id declarado => browser_errado antes da aba, sem fallback
  (app/factories/campaign/crsubmit.py:641-666); _checar_conta fail-closed com
  retries (app/factories/campaign/browserpost.py:447-472, _JS_CONTA :194-216).
  O gap é só: declarar o esperado, plumbar, e checar a identidade nos 2 destinos.
- Inventário (NÃO operacional): settings/accounts.yaml — personal logado em
  Whop @maibergs e CR maibergs; double-coverage logged_out nos dois.
- Config operacional atual: settings/campaigns.yaml:50-72 (postiz_workspaces
  comentado; tiktok_browsers só p/ double-coverage/TikTok). NÃO toque nisso.
- Fonte da verdade (decisão do PRD §6.1): campaigns.yaml continua a ÚNICA fonte
  operacional nesta fase; accounts.yaml segue inventário. Não crie parser de
  accounts.yaml, não inverta a fonte, não duplique routing nas duas.

LEIA PRIMEIRO, NESTA ORDEM
1. graphify-out/graph.json existe: rode via shell, antes de qualquer grep/read:
   graphify query "BrowseSessao browser_id crsubmit whopsubmit"
   graphify explain "tiktok_browser_do_grupo"
   graphify path "_tiktok_browser_da_campanha" "publicar_tiktok"
   (graphify explain "_JS_CONTA" NÃO encontra — constante JS; leia o arquivo.)
2. docs/prds/accounts-routing/prd.md (spec completa, RF1-RF9 são o seu escopo).
3. Linhas localizadas pelo graphify/PRD:
   app/core/settings.py:81-94, 243-338, 359-368
   app/factories/campaign/postsend.py:103-126, 1113-1165, 1595-1626, 1695-1777
   app/factories/campaign/crsubmit.py:129-132, 590-600, 641-666, 731-812
   app/factories/campaign/whopsubmit.py:123-130, 417-470
   app/factories/campaign/contentrewards.py:580-602
   app/factories/campaign/browserpost.py:194-216, 260-273, 447-472
   app/tests/test_settings.py (molde: test_tiktok_browsers_parseia_e_normaliza) e
   os fakes de test_crsubmit.py / test_whopsubmit.py / test_post_send.py.

ESCOPO EXATO DA PRIMEIRA FATIA (PRD RF1-RF9 — nada além)
1. settings/campaigns.yaml: nova seção submit_browsers por DESTINO
   (whop e contentrewards), cada uma {browser: personal, username: "@maibergs"
   / "maibergs"}, com comentário fail-closed no estilo das seções vizinhas.
2. app/core/settings.py: campo CampaignsCfg.submit_browsers +
   _submit_browsers_campanhas() espelhando _tiktok_browsers_campanhas(), mas:
   destino fora de {whop, contentrewards} => SystemExit nomeado; username
   OBRIGATÓRIO (sem ele, SystemExit nomeado); reusa _browser_browse_valido e
   _username_tiktok_valido. Resolver submit_browser(destino) espelhando
   tiktok_browser_do_grupo().
3. app/factories/campaign/postsend.py: _submit_browser_da_campanha(destino)
   espelhando _tiktok_browser_da_campanha() (retorna browser/username/destino/
   fonte ou {}). Em cmd_contentrewards: resolver ANTES de criar a
   sessao_factory (login e submit) e passar browser_id=cfg à
   criar_sessao_factory; no submit passar conta_esperada=cfg.username no
   submit_kw; gravar dados["submit_rota"] e imprimir linha de rota no dry-run
   dos DOIS ramos (Whop e CR). Sem declaração: linha de AVISO nomeado de legado
   (browser padrão, sem trava) — NÃO bloqueie nesta fase (o gate é fase futura).
4. app/factories/campaign/crsubmit.py:
   a) criar_sessao_factory: browser_id não-vazio + browser="auto" sem cdp_url
      => resolve "extension" (NUNCA downgrade p/ profile — hoje auto cai p/
      profile se o browse não estiver conectado, linhas 739-745);
      browser_id + cdp_url explícita juntos => CRSubmitError nomeado de
      conflito, sem precedência silenciosa. cdp/profile EXPLÍCITOS ficam como estão.
   b) submeter(..., conta_esperada=""): após o check de login atual e ANTES de
      planejar/executar, checar identidade (helper no padrão de
      browserpost._checar_conta: retries ~6x0.5s, normaliza @/case).
      JS NOVO com marcador /*clippia-cr-submit:conta*/ que devolve a LISTA de
      candidatos só do header/nav adjacente ao "Account menu" + links-raiz
      /@handle (nunca o corpo inteiro). Decisão em Python: 1 candidato =>
      compara; 0 ou >1 => erro. Erros: _erro_conta_errada espelhando
      _erro_browser_errado (:129-132), codigo "conta_errada";
      codigo "identidade_nao_exposta:contentrewards" quando zero/ambíguo.
      conta_esperada="" => legado, nenhuma checagem (back-compat total).
5. app/factories/campaign/whopsubmit.py: espelho do item 4 —
   submeter_whop(..., browser_id="", conta_esperada=""), garantir_login_whop
   com browser_id, _sessao_padrao repassando browser_id à criar_sessao_factory
   (hoje descarta, :466-470). Checagem DEPOIS de navegar+eh_login_whop e ANTES
   de _urls_na_pagina/_submeter_um (zero preenchimento se falhar). JS com
   marcador /*clippia-whop-submit:conta*/: candidatos de links-raiz de perfil
   /@handle e aria-label/title/texto "@handle · Creator" (menu da conta).
   NÃO clique em menu/botão desconhecido nesta fase. Erros via _erro_whop
   (:127-130) com os mesmos codigos ("identidade_nao_exposta:whop").
6. contentrewards.submeter() já repassa **kw — só confirme que os dois
   transportes aceitam conta_esperada/browser_id sem quebrar o caminho com
   transporte injetado (seam de teste).
7. Testes novos nos moldes existentes (fakes/seams, ZERO navegador real/rede):
   - test_settings.py: válido normaliza @/case; destino desconhecido, campo
     desconhecido, username ausente, browser inválido => SystemExit; YAML real
     declara whop+contentrewards.
   - test_crsubmit.py: auto+browser_id desconectado => extension (nunca
     profile); browser_id+cdp_url => erro nomeado; conta igual => POSTs;
     diferente => conta_errada e ZERO POST (spy no fetch); zero/ambíguo =>
     identidade_nao_exposta:contentrewards e zero POST; sem conta_esperada =>
     legado intacto.
   - test_whopsubmit.py: conta diferente => conta_errada sem nenhum
     _submeter_um/fill; igual => fluxo segue; _sessao_padrao repassa browser_id.
   - test_contentrewards.py: dispatcher repassa conta_esperada/browser_id aos
     dois transportes (spy).
   - test_post_send.py: dry-run com declaração expõe dados["submit_rota"];
     sem declaração mostra o aviso de legado.

PROIBIÇÕES (regras duras do repo)
- NÃO poste, NÃO submeta, NÃO abra navegador real, NÃO rode --login/--submit real.
- NÃO edite .clippia/ à mão; saídas só via settings/*.yaml; não escreva em bruto/.
- browser_id declarado NUNCA cai silenciosamente p/ o browser padrão nem p/
  profile; sem declaração é legado com aviso, nunca invenção de trava.
- E-mail NÃO é chave de roteamento: nenhum campo de e-mail em submit_browsers,
  nenhum scrape de perfil do Chrome (inventário segue como está, salvo talvez
  1 linha de comentário no header apontando submit_browsers — opcional).
- NÃO altere: tiktok_browsers, postiz_workspaces, _publicar_via_browser,
  browserpost.py, app/factories/scraper/cli.py (o BrowseSessao() vazio de lá,
  :1173, é pendência P1-3 p/ fase futura — só registre no relatório).
- NÃO inverta a fonte da verdade (accounts.yaml continua não-operacional).
- NUNCA imprimir segredos/env/cookies; mensagens de erro nomeadas, curtas.
- Escopo é só a Fase 1 (RF1-RF9): nada de aliases, frescor, postiz_integrations,
  validador de paridade nem gate de obrigatoriedade — são fases 2/3 do PRD.

AO FIM, rode e reporte
- Focalizado: python -m pytest -q app/tests/test_settings.py
  app/tests/test_crsubmit.py app/tests/test_whopsubmit.py
  app/tests/test_contentrewards.py app/tests/test_browserpost.py
  app/tests/test_post_send.py
  (NO Windows use o python do projeto se `python` não resolver; reporte o comando
  exato usado.) Não rode a suíte inteira sem necessidade.
- NÃO rode graphify update se você não tiver certeza de que deve (só docs/código
  mudaram nesta fatia; se rodar, diga no relatório).

FORMATO DO RELATÓRIO FINAL (sua última mensagem, em PT-BR, direto)
1. O que foi feito (arquivo:linha por peça).
2. Testes: comando exato + resultado (passaram/quantos, quais casos novos).
3. O que falhou ou ficou de fora (incl. P1-3 scraper/cli.py:1173 intacto).
4. Riscos/pendências: destaque se a superfície de identidade Whop/CR parecer
   exigir abrir menu (NÃO implemente clique genérico — nomeie o risco R1 do PRD).
5. Próximo passo sugerido = Fase 2 do PRD §8. Nada de postar/submeter.
```

## Por que este prompt

- A primeira fatia é a menor unidade que fecha o buraco P0 inteiro (declaração → plumbing → trava) nos dois destinos, reusando infra e fakes que já existem — sem tocar TikTok/Postiz.
- As proibições são as regras duras do `AGENTS.md` traduzidas para esta tarefa; os itens "não altere" protegem os caminhos validados (`browserpost`, workspace Postiz) e o chamador do scraper, que é escopo próprio.
