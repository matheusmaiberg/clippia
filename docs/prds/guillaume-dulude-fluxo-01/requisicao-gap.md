# Auditoria de requisição CR — `guillaume-dulude` (2026-12-15, só leitura + 1 diff de config)

> Pergunta-mãe: “Quais informações mais podemos adicionar na requisição que não estão
> preenchidas ainda?” + reforço: melhorar envio/SEO nos próximos clips (e IG retroativo
> C001–C005 só se o usuário aprovar). Fontes: página CR ao vivo (browser, aba deixada
> aberta — fechar falhou por arrasto do usuário), snapshot
> `.clippia/scraper/snapshots/2026-12-15T031845_43c7d7af.json` (brief gdoc completo),
> `documentos/REGRAS.md|fontes.yaml|campanha.yaml|tracking.md`, `.clippia/campanha.json`,
> `settings/campaigns.yaml`, `cortes/C001–C007/{post.md,_fontes/post.yaml,_fontes/<v>/clip.yaml}`,
> `.clippia/postiz/C001–C007.json`, `clippia --json post-check --all`,
> `clippia --json workflow status` (ep1/ep2), `clippia --json postiz-accounts`,
> `tempos.md`, `repurpose-instagram.md`. **Nada postado/submetido; nenhum mp4 aberto;
> nenhum dado de view/geo/engajamento inventado.**

## Resumo executivo (contagem)

| Severidade | Nº | O que é |
|---|---|---|
| **CRÍTICA** (rejeição/payout direto) | **4** | caption sem handle correto por plataforma no artefato; IG C001–C005 nunca postado; tracking sem URL nenhuma; REGRAS/payout locais zerados |
| **ALTA** | **6** | descrição YT <300 em 6/6; legenda >150 em 5/7; hashtags=2 em C006/C007; `post_ausente` C001 + `post_stale` C006; ep2 sem mp4 em `bruto/`; vínculo OAuth TikTok/IG no CR sem prova |
| **MÉDIA** | **8** | visibilidade `private`↔`public` divergente; `phases` ausente nos specs promovidos C004/C007; `creditos/checklist=[]`; `handles`/`hashtags_base`/`sinais` ausentes; fontes ep2 sem `tipo`; likes visíveis/links fixados sem prova local; grafia de conta divergente; bio/link IG pendente |
| **INCONTROLÁVEL** (só listar) | **4** | geo US/UK/AU ≥50%; engajamento ≥0,50%; 1K/clipe e 10K total; valor CPM/payout (snapshot sem taxa) |

**Top 5 por impacto no payout/aprovação**
1. **Caption sem o @ correto por plataforma** nos `post.yaml` — C001–C004 e C006(v. e) sem handle nenhum; C005 usa `@dr.guillaume.dulude` (TikTok) também no IG; C007 usa `@guillaume.dulude` (IG) também no TikTok. O operador corrigiu **na mão no TikTok Studio** (legendas vivas vistas no diálogo CR: “At 20, @dr.guillaume.dulude was training…”), mas o artefato local continua errado — e o IG C006/C007 saiu pelo Postiz com a legenda do `post.yaml`.
2. **Instagram C001–C005 nunca postado** (`.clippia/postiz/C001–C005.json` = só YT/FB) → 5 submissões IG perdidas; retroativo depende de decisão do usuário (colar link já foi aceito p/ YT C001 estourando 30 min).
3. **`tracking.md` sem nenhuma URL** — 18 linhas `scheduled`, URL Post e Cloud URL vazios, views 0: hoje não dá p/ provar post vivo/links a partir do ledger local.
4. **`REGRAS.md` local esqueleto** — payout `US$ 0.00`, “brief externo não incluído”, hashtag “(nenhuma)”: quem opera só pelo doc local não enxerga nenhum requisito real (o brief completo vive só no snapshot/gdoc e na página).
5. **Descrições YT 211–297 chars (casa 300–2000) + tags em 3 quando o molde semeia** — SEO/descoberta fraca nos 6 clips com `post.yaml` (C001 nem tem).

## 1. Gap table — requisito/campo × evidência × o que preencher (ordenada por impacto)

| # | Requisito/campo | Estado | Evidência (arquivo/link) | O que adicionar/preencher | Onde | Impacto no payout | Depende de |
|---|---|---|---|---|---|---|---|
| 1 | Caption menciona @ por plataforma (TikTok `@dr.guillaume.dulude`, IG `@guillaume.dulude`, YT `@DrGuillaumeDulude`) | **vazio/errado no artefato** (vivo TikTok corrigido na mão) | snapshot `configuration.rules.caption.platformScopes`; página CR ao vivo; `post.yaml` C002–C004 `legenda_curta` sem @; C005 `@dr.guillaume.dulude` em IG/TikTok/X; C006-e/C007 `@guillaume.dulude` em IG/TikTok/X; diálogo CR “Não pode ser enviado” mostra legenda viva TikTok com `@dr.guillaume.dulude` | legenda **por plataforma** com o @ certo + CTA “Follow @… for more” (template §3) | `post.yaml` (futuro: seed/post-build) + specs `caption_short` | **rejeição automática** | eu (template/código) + usuário (aprovar retroativo) |
| 2 | Post em IG Reels (plataforma paga do pool) C001–C005 | **vazio** | `.clippia/postiz/C001–C005.json` sem `instagram` (C006/C007 têm) | postar C001–C005 no IG e submeter (colar link) — **só com OK do usuário** | Postiz/browser + CR | −5 envios elegíveis | **usuário** |
| 3 | URL do post vivo + views no ledger | **vazio 18/18** | `documentos/tracking.md`: URL Post/Cloud URL vazios, status `scheduled`, views 0 em C001–C007 | preencher URL real por plataforma (YT C001 `Ay5X9bWvgks` já está em `tempos.md`, falta no tracking); status→published | `tracking.md` | sem prova = sem defesa em disputa | eu (c/ links do usuário/Postiz) |
| 4 | Payout/CPM por plataforma | **sem prova** (zerado) | `REGRAS.md`/`campanha.yaml`: `US$ 0.00`, `cpm_cents: 0`; snapshot: `fee=800` sem semântica, `payoutModel` só lista plataformas, budget `1050000`¢, gasto 0 na coleta; página: “Dividido por visualizações” | confirmar taxa com Clipping Culture/gdoc; não chutar CPM | `REGRAS.md` (manual) | não dá p/ calcular retorno/clipe | **plataforma/usuário** |
| 5 | Brief completo projetado no doc local | **vazio** | `REGRAS.md:27` “Brief externo não incluído”; brief real está em `snapshots/…json:briefs[0].text` (gdoc) | projetar resumo do brief (handles, ≥10s, 30 dias, likes visíveis, geo, engajamento, proibições) no `REGRAS.md` | `documentos/REGRAS.md` | operador quebra regra sem saber | eu (proposta) / usuário aprova |
| 6 | Descrição YT na casa 300–2000 | **abaixo: 211–297** (C002 257, C003 251, C004 211, C005 292, C006 252, C007 297; C001 `post.md` vazia) | `post-check --all` `[casa_descricao]` ×6; `post.yaml:descricao_yt` | descrição ~550 chars c/ gancho+handle+CTA+tópicos (§2) | `description_yt` do spec futuro | descoberta/SEO YT | eu (template) — retroativo = usuário |
| 7 | Legenda curta ≤150 (casa) | **acima em 5/7** (187–266) | `post-check`: C002 229, C003 215, C004 206, C005 266, C007 227 | 1ª linha gancho + @ + CTA; resto vai p/ descrição/comentário | `caption_short` futuro | legibilidade/clique | eu |
| 8 | Hashtags 3–5 (casa) | **2 em C006/C007**; molde tinha 2 | `post.yaml` C006/C007 `hashtags:[psychology,communication]`; `campanha.json.clip.hashtags` era `[psychology,communication]` | 3–5 reais do nicho por clip (§2/§3) — **trecho aplicado hoje: +`humanbehavior`** | `campanha.json.clip.hashtags` | alcance IG/TikTok | eu |
| 9 | Tags/keywords YT | 3 quando semeado pelo molde (C006/C007); 5 nos authored C002–C005 | `post.yaml:tags_yt` (3 vs 5) | 5–8: nome + tema + sinônimos naturais, sem spam — **aplicado: +`human behavior`** | `keywords`/`tags_yt` | busca YT | eu |
| 10 | `post.yaml` presente e fresco | **ERRO**: C001 `post_ausente`; C006 `post_stale` (`caption_short`) | `post-check --all` (exit≠0, 2 ERROs) | `clippia post-build` nos dois — **não rodei**: regra “não tocar C001–C007” | `cortes/C001|C006/_fontes/post.yaml` | artefato ≠ vivo | usuário decide |
| 11 | Episódio 2 utilizável | **divergência**: `fontes.yaml` declara `EeSQL7M7Ps0.mp4` (sem `tipo`); listagem de `bruto/` só mostra `raw.mp4`; workflow ep2 diz download `pronta` mas transcribe `[falta]` | `documentos/fontes.yaml`; ls `bruto/`; `workflow status --episode ep2` | confirmar onde está o mp4 do ep2; completar `tipo: download` se for download | `fontes.yaml`/`bruto/` (leitura) | clips só do ep1 | usuário (download é pedido explícito) |
| 12 | Conta vinculada OAuth no CR (puxar clipe <30min) | **sem prova p/ TikTok/IG** | snapshot `requirement.oauthRequired=true`; diálogo CR lista 6 contas (YT/FB/X) e **não** inclui TikTok/IG Menthality; YT `@mentalhity` = “não está carregando agora. Cole o link” | vincular TikTok/IG no CR (OAuth) ou operar sempre via “Colar link” | CR → contas vinculadas | janela de 30 min/importação | **usuário/plataforma** |
| 13 | Título YT pesquisável | preenchido C002–C007 (49–74/100, c/ nome); **C001 `post.md` = “Respect is a science” (21, sem nome)** — vivo foi outro (`tempos.md`: título elicitado) | `post.md` C001 vs spec-g; `post.yaml:titulo` C002–C007 | padrão “Dr. Guillaume Dulude on ⟨topic⟩” 50–70 chars, sem duplicar | `title` futuros | busca YT | eu |
| 14 | Comentário fixado (engajamento) | preenchido no papel (`cta.fixar:true` + pergunta ×7) | `post.yaml:cta` C001–C007 | **prova** de que foi fixado de verdade (link/tempo) — hoje é intenção, não evidência | tracking/`post.yaml` | engajamento ≥0,50% | usuário (Postiz não fixa) |
| 15 | Visibilidade declarada | **divergente**: `post.yaml` YT=`private` ×6 vs `.clippia/postiz/*.json` YT=`public` | `post.yaml:plataformas.youtube` × `.clippia/postiz/C00*.json:visibilidade` | alinhar seed ao `public` real ou registrar o porquê | `post.yaml` | post privado não conta | eu (código) |
| 16 | `phases` nos specs promovidos ≥4 trechos/≥40s | **ausente C004 (b) e C007 (h)**; presente nos demais promovidos | `_fontes/<v>/clip.yaml:phases=None` C004-b, C007-h | phases default do builder (já existe p/ build novo) | specs futuros | pré-voo/gates internos | eu |
| 17 | Guillaume em câmera/falando em todo clip | **sem prova de frame nesta auditoria** (não abri mp4s); specs têm `cameras`+eyebrow, durações via phases 27–65s (>10s ✓) | `clip.yaml` promovidos; `post.md` C001 “33.4 s” | manter refs de câmera; conferir frame do mp4 final (regra do projeto) | clips futuros | rejeição se ausente | eu |
| 18 | ≥10s / post vivo ≥30d / likes visíveis / sem logo / sem IA / inglês / sem promo paga / FTC | durações ✓ (17, 27–65s); resto **sem campo de prova local** | `campanha.json.marca_dagua="nenhuma"`, specs `watermark.file=null` ✓; likes visíveis = ajuste da plataforma; 30 dias = futuro | checklist CR no `REGRAS.md` (§1#5) + não apagar posts <30d; likes visíveis conferidos na conta | perfil/plataforma | **ban/rejeição** (promo paga, hidden likes) | usuário |
| 19 | `hashtags_base`, `handles`, `sinais`, `creditos`, `checklist` | **[]/ausentes** | `campanha.json` (sem `handles`/`sinais`); `post.yaml:creditos:[], checklist:[]` ×6 | `handles` do **criador por plataforma** (hoje o seed colocaria todos juntos — ver §2); sinais só se quiser gritos | `campanha.json` | seed de legenda | usuário decide grafia |
| 20 | Grafia/bio das contas próprias | **divergente**: Postiz `@mentalhity` (YT) / `menthalithy` (TikTok+IG) / FB `mentalhity`; `repurpose-instagram.md` registrou IG=`groufy.aceleradora` mantido + link `groufy.com.br` + localização BR (pendente trocar link no app) | `postiz-accounts` × `repurpose-instagram.md` | confirmar @ final do IG (Postiz já mostra `menthalithy`), bio EN c/ link YT, remover localização BR | IG/TikTok/YT (conta) | confiança/audiência errada | **usuário** |

### O que a página/formulário do CR realmente pede (ao vivo, sem submeter)
- Página: título/brief curto, “Dividido por visualizações · 1K/clipe · 10K total p/ pool”,
  regras de caption por plataforma (as 3 frases de @), “183.9K visualizações” (campanha,
  todos os clips aprovados — **não** é o nosso número), “Aguardando revisão: 0”.
- Diálogo **Enviar clipe**: campos = **1 textbox “Link do clipe” + 1 checkbox de
  requisitos + botão Enviar** (desabilitado até link+checkbox). **Não existe campo de
  justificativa/descrição/caption no envio** — o que conta é o post vivo já publicado.
  Aviso na tela: “Poste seu clipe e depois volte. Você tem 30 minutos para enviá-lo” +
  lista “40 posts não podem ser enviados” (motivos: >30min, conta YT “não carregando →
  Colar link”, FB/X “não faz parte desta campanha”).
- Conclusão: **o “envio” se ganha na publicação** (caption/título/descrição vivos),
  não no formulário. O campo vazio é o post, não o submit.

## 2. SEO/envio por plataforma (evidência → melhoria com conta)

### YouTube Shorts
- **Título**: hoje bom em C002–C007 (nome + tópico, 49–74/100, sem duplicidade literal);
  fraco só no artefato C001. Melhorar: manter “Dr. Guillaume Dulude on ⟨tema pesquisável⟩”
  e trocar sufixos genéricos (“— Then This Happened”, C005) por tema+benefício
  (“…Saw a Crocodile and What It Taught Him About Reading People”) — sem inventar fato.
- **Descrição**: 211–297 → **~550 chars** com: 1 frase-gancho do clip, 1 frase “o que ele
  ensina” (psychology/human behavior/communication), “Follow @DrGuillaumeDulude…”,
  linha Topics (5 termos naturais), 3 hashtags do nicho no fim. Templates em §3.
  Copy pronta p/ clip-exemplo (C007, 297→~560): acrescentar após a 1ª frase —
  “In this clip, Dr. Guillaume Dulude explains how to find anyone with no vehicles and
  no phones, using only social skills: read faces, talk to everyone, and close the
  distance step by step. Topics: psychology, human behavior, communication, body
  language, reading people. #psychology #humanbehavior #communication”
- **Tags**: 3 (molde) → 5–8 sem repetição: `Dr. Guillaume Dulude` primeiro/fragmentos
  pesquisáveis (`Guillaume Dulude psychology`, tema do clip) + nicho. Contagem atual
  49–75/500 chars — sobra espaço, o limite é relevância, não tamanho.
- **Comentário fixado**: perguntas já boas (abertas, 1 por clip). Falta só a prova de fixação (#14).

### Instagram Reels / TikTok
- **1ª linha = hook pesquisável**: hoje `legenda_curta` abre com a frase do clip (bom),
  mas **sem o @per-plataforma** (#1) e com ≤150 estourado em 5/7. Formato-alvo (≤150):
  `⟨hook⟩ Follow @⟨handle-da-plataforma⟩ for more psychology that actually helps.`
  Ex.: C007 IG (227→149): “Finding anyone in the desert? Follow @guillaume.dulude for
  more psychology that actually helps. #psychology #humanbehavior #communication” (153 c/ hashtags — cabe no teto 2200 da plataforma; a casa 150 é nossa).
- **Hashtags reais**: base do nicho `psychology, humanbehavior, communication` +
  1–2 do tema (`bodylanguage`, `eyecontact`, `resilience`…). Tetos: a casa do projeto é
  3–5; IG/TikTok aceitam mais, mas 3–5 focadas > 15 genéricas. C006/C007 com 2 → 4.
- **Handle errado por plataforma** (C005/C007) se corrige **só na publicação** (legenda
  já viva) — retroativo B.
- **Texto alternativo (IG)**: não há campo no `post.yaml` hoje; IG sugere alt-text de
  acessibilidade. Proposta: 1 frase descritiva EN (“Dr. Guillaume Dulude speaking to
  camera about …”) — só vale se o fluxo Postiz expuser o campo; sem evidência, B.

### Envindo CR
- Preenchido por submissão: **só o link** (+checkbox). Vazio que importa: o post vivo
  (caption c/ @, título/descrição SEO) e a janela de 30 min/conta vinculada (#12).
- Retroativo IG C001–C005 (B): postar → legenda IG já com `@guillaume.dulude` →
  submeter por “Colar link” (caminho já aceito nesta campanha p/ YT C001).

## 3. Template proposto (NÃO aplicado além da linha indicada)

**Restrição real:** `app/core/policy.py:ClipTemplate` hoje só lê `eyebrow, watermark,
hashtags, keywords, caption_tpl` (1 legenda só, placeholders `{hook}{title}{name}{cta}`).
`title_tpl`/`description_yt_tpl`/caption por plataforma **são config morta** sem código —
proponho o texto pronto e **não** colei chaves inertes no `campanha.json`.

```json
{ /* PROPOSTO — requer extensão do ClipTemplate/post-seed p/ valer */
  "title_tpl": "Dr. Guillaume Dulude on {topic}",
  "description_yt_tpl": "Dr. Guillaume Dulude explains {resumo} — a practical lesson in psychology, human behavior and communication you can use in your next conversation.\n\nIn this clip: {topico_detalhe}.\n\nFollow @DrGuillaumeDulude for more psychology clips on human behavior, communication, body language and how people really connect.\n\nTopics: psychology, human behavior, communication, body language, Dr. Guillaume Dulude\n\n#psychology #humanbehavior #communication",
  "caption_by_platform": {
    "tiktok":    "{hook} Follow @dr.guillaume.dulude for more psychology that actually helps.",
    "instagram": "{hook} Follow @guillaume.dulude for more psychology that actually helps.",
    "youtube":   "{hook} Follow @DrGuillaumeDulude for more psychology that actually helps."
  },
  "hashtags": ["psychology", "communication", "humanbehavior"],
  "keywords": ["nunca-repetir-o-nome", "tema-do-clip", "sinonimo-natural"]
}
```
Contas: descrição-modelo medida = **554 chars** (c/ placeholders; dentro da casa 300–2000);
legenda-modelo IG medida = **153 chars** c/ 3 hashtags (casa 150 sem hashtags ≈ 118).

## 4. Separação A / B / C

### (A) Feito agora — 1 diff inequívoco/reversível, clips publicados intocados
Arquivo: `…\dr-guillaume-dulude\.clippia\campanha.json` (validado: JSON íntegro;
template só preenche campo ausente em spec futuro — `policy.ClipTemplate.aplicar`):
```diff
-    "hashtags": ["psychology", "communication"],
-    "keywords": ["psychology", "communication", "Dr. Guillaume Dulude"],
+    "hashtags": ["psychology", "communication", "humanbehavior"],
+    "keywords": ["psychology", "communication", "human behavior", "Dr. Guillaume Dulude"],
```
Motivo: `human behavior` é o tema literal do brief (“psychology and human behavior”);
sobe hashtags 2→3 (casa 3–5) e keywords 3→4 nos clips **futuros** semeados pelo molde.
Nada mais apliquei: caption por plataforma/título/descrição exigem código (B).

### (B) Precisa de decisão do usuário
1. Caption por plataforma no pipeline (estender `ClipTemplate`/`post.py`) — sem isso todo clip nasce c/ @ errado/ausente e depende da mão no TikTok Studio.
2. IG retroativo C001–C005: postar+submeter (colar link) e/ou editar legendas YT/IG já vivas (descrição/título) — edição em post publicado é decisão dele.
3. `post-build` em C001/C006 p/ zerar os 2 ERROs do `post-check` (toca artefato de clip publicado).
4. Preencher `tracking.md` c/ URLs reais; confirmar @ final/bio/link do IG (§1#20); vincular TikTok/IG OAuth no CR (#12); baixar/confirmar ep2 (#11).
5. Projetar o brief no `REGRAS.md` (#5) com o resumo do §1.

### (C) Impossível de comprovar/controlar — só monitorar
Geo ≥50% US/UK/AU; engajamento ≥0,50% (≥5 likes/1K); 1K/clipe e 10K total do pool;
taxa CPM/payout (página só diz “dividido por visualizações”). Nenhum número local
prova/aprova isso hoje — `tracking.md` tem views `0`/vazio em tudo.

## 5. Pendências desta auditoria
- Aba do CR ficou aberta (fechar falhou: usuário arrastando aba) — fechar pela mão.
- Não conferi: frames dos mp4 (Guillaume em câmera), comentários fixados de verdade,
  likes visíveis nas contas, status de cada envio nosso na lista “Envios” do CR.
- `clippia --json workflow status` ep1: próximo = `gatilhos-approve` (manual do
  usuário, não rodado) — gates `clip-review`/`gatilhos-approve` seguem pendentes.

## 6. Status da implementação (2026-12-15 — itens 1–4 aprovados, clips C001–C007 intocados)

| Item | Estado | Onde |
|---|---|---|
| 1. Caption por plataforma | **implementado** | `app/core/policy.py` (`ClipTemplate.caption_by_platform`/`caption_tpl_for`/`caption_for`) + `app/factories/edit/post.py::seed`/`to_post` gravam `plataformas.{instagram,tiktok}.legenda` só p/ plataforma declarada; sem chave → genérico → comportamento atual. Teste `CaptionPorPlataformaTests` em `test_campaign_policy.py` |
| 2. Tracking URLs | **preenchido (17/20 linhas)** | `clippia campaign-tracking update` com `releaseURL` do `postiz posts:list` (YT/FB/IG) + link TikTok Studio do `tempos.md` (C001); 3 linhas sem prova no Postiz (YT C002 seq1, IG C006 seq1/2) seguem `scheduled` sem URL inventada. `campaign-tracking validate` = OK |
| 2. REGRAS/payout | **projetor corrigido + regenerado** | `scraper project` agora passa `brief_text` do snapshot ao projetor (`_brief_text_do_snapshot`) — o REGRAS.md da guillaume traz o brief completo do gdoc; linha de payout zerada virou “taxa não confirmada no snapshot” (`app/scraper/writers/regras_md.py`), sem inventar CPM/`fee` |
| 3. Fixes rápidos | **feitos** | `clippia transcribe --help` exit 0 (`%%` escapado em `app/factories/transcribe/cli.py`); `docs/planejamento/AGENTS.md` 68→54 linhas (todas as linhas de tarefa preservadas), `indice_check.py` + `links.py --graph` exit 0 |
| 4. SEO no suportado | **config aplicada** | `.clippia/campanha.json` da guillaume: `caption_by_platform` (IG `@guillaume.dulude`, TikTok `@dr.guillaume.dulude`), `description_yt_tpl` com `{hook}`, keyword `body language` (sem duplicar); hashtags seguem 3 |

**Meta de formato por clip futuro** (registrada aqui; retroativo em C001–C007 só com decisão do usuário):
descrição YT **300–2000 chars** (gancho + `@DrGuillaumeDulude` + tópicos), legenda IG/TikTok **≤150**
com o @ da plataforma, hashtags **3–5**.
