# Velocidade até o post — Ryan Serhant em dark-motivation (arquivo vivo)

> Arquivo vivo: cada fase termina com um agente de elicitação acrescentando
> a sua seção aqui (sem reescrever as anteriores). Objetivo único:
> **lançar o clipe novo o mais rápido possível, sem furar regra dura.**
> Evidência antes de opinião; hipótese marcada como `hipótese`.

## Desenho aprovado (2026-12-14)

- **Entrega:** clipe NOVO do Ryan Serhant em `podcasts/dark-motivation`,
  momento ≠ `m761` (já feito no `001 m761`, versões a–g), escolhido pelo
  padrão viral das referências do scraping.
- **Campanha:** `inside-deal` → `C:\Users\mathe\Videos\Cortes\podcast\inside-deal\ryan-serhant`, episódio `ep1` (51 min, `bruto/raw.mp4`, só leitura).
- **Referências:** `referencias/top-clips/` (8 vídeos, 12–31 s) +
  `indice.yaml` + `legendas.md` (payload Content Rewards, 2026-12-14).
- **Destino:** Postiz, grupo **business** (`e4ad10b6-7a5b-48fe-bf4e-a250378c37d5`):
  YouTube Mentalhity `@mentalhity`, TikTok Menthalithy `menthalithy`,
  Facebook Mentalhity `mentalhity` (conferido com `clippia postiz-accounts`).
- **Fases:** 1 referência+momento · 2 spec/pré-voo (spec-only) ·
  3 pré-voo lido como espectador frio (`clip-preflight`) · 4 render+score ·
  5 post (rascunho + confirm). Um subagente por fase; após cada fase, um
  agente de elicitação (Red/Blue, Pre-mortem, Escape Room, YAGNI) julga
  como acelerar a próxima e grava abaixo.

## Regras duras que travam a autonomia (não contornar)

1. `clip-review` e `gatilhos-approve`: **só o usuário** — a IA nunca roda.
2. Render: OK do usuário no `preflight.md` antes; ERRO no pré-voo bloqueia
   (`--ignore-preflight` só com decisão explícita).
3. Post público: `post-send --confirm` só com confirm explícito do usuário.
4. `bruto/` e `.clippia/` somente leitura na mão; nenhuma flag muda output.
5. REGRAS da campanha: marca d'água por plataforma o clipe inteiro,
   `#TheInsideDeal` + `#SamSchneider` na caption, crédito, texto em inglês,
   sem IA/imagem negativa do convidado, CTA p/ episódio completo no YouTube.
6. `swarm make --ids` só monta `simple-plus` → dark-motivation vai por
   `clippia clip --moment/--units/--segs --recipe podcasts/dark-motivation`
   e `clippia render --spec … --recipe podcasts/dark-motivation`.

## Fases

- [ ] F1 Referências × momentos → candidato + segs (~20–30 s) + hook/título/CTA
- [ ] F2 Spec `--preflight-only` (clip.json persistido, sem render)
- [ ] F3 Pré-voo como espectador frio (`preflight.md` lido, ERROs zerados)
- [ ] F4 Render + `clip-score` + conferência de frames/LUFS → **OK do usuário**
- [ ] F5 `post-seo`/`swarm post` (rascunho) → `post-send` no business → **confirm do usuário**

## O que o log de 1000 linhas já denuncia (`.cache/clippia/ultimas-1000.log`)

- **Pré-voo repetido integral a cada render** (Sean C005 m315: o mesmo bloco
  de avisos reimpresso em 05:01, 05:15, 05:17, 05:59, 06:00) — custo de
  leitura/tempo sem ganho entre versões.
- **Renders em série a–j** do mesmo spec (54 s, 77 s, 93 s…): cada tentativa
  paga render completo em vez de still/prova barata antes.
- Warnings repetidos sem dono: `tracking_*`, `sem_janela_camera`,
  `lufs_fora_do_alvo -14.5`, `titulo_sem_lastro`, `gancho_fraco`, `sem_cta`.
- `workflow status` em `inside-deal` aponta `pool` como próximo mesmo com
  `moments` pronto e artefato mais novo — volta perdida de agente frio.
- Receita: nome curto `dark-motivation` não resolve; o nome real é
  `podcasts/dark-motivation` (1 volta perdida já neste setup).
- Referências vencem em duração: top-clips 12–31 s × momentos do swarm
  49–107 s — janela do swarm é longa demais para o padrão que viralizou.

## Registro de elicitações (preencher ao fim de cada fase)

## E1 — pós-F1 (2026-12-14)

> Métodos aplicados em sequência, um por vez: Red Team × Blue Team →
> Pre-mortem/Hindsight → Escape Room → Challenge/YAGNI. O que não acrescentou
> foi descartado (ex.: dimensionar download/caching de Whisper — ver YAGNI).
> Método: contagem executada sobre `.cache/clippia/ultimas-1000.log`
> (1000 linhas) + resumo F1 do orquestrador. Legenda: impacto/esforço
> `A` = alto/baixo, `B` = baixo/alto. Ganho = redução de volta de fase ou
> de ciclo render+pré-voo, não de relógio humano em gate.

### Julgamento por método (síntese)

- **Red × Blue:** o Blue vence nos gates — pré-voo com ERRO bloqueando,
  render só após OK, `clip-review`/`post-send --confirm` só do usuário são
  proteção real e não se tocam. O Red vence na repetição: o mesmo aviso é
  reimpresso e relido a cada render, o render completo é pago antes de
  prova barata, e descoberta (words/transcrição) é refeita por agente frio.
  Veredito: manter os gates, cortar a repetição entre eles.
- **Pre-mortem ("se este lançamento atrasou, foi porque…"):** (1) a spec da
  F2 nasceu sem `cta_question`/título com lastro e o pré-voo devolveu o
  trabalho; (2) a F2 tentou câmera/b-roll/pool e pagou tracking por nada —
  não há `cameras.json` na campanha (verificado pelo orquestrador);
  (3) a F2 refez descoberta já paga na F1 (transcrever refs, refazer
  `words` dos candidatos) em vez de herdar os segs; (4) gancho começou em
  `And@1284.23 so@1284.27` (meio de frase) em vez de `let's@1284.55`,
  reabrindo `comeca_no_meio`/`gancho_sem_sujeito`; (5) render sem checagem
  prévia virou série a–j.
- **Escape Room ("só ~15 min até o post: o mínimo que muda o resultado?"):**
  1 seg só (`m021`, `1284.55–1312.83`), sem b-roll, sem câmera, sem pool,
  spec com CTA+título já embutidos, 1 pré-voo, 1 render, 1 score. Tudo além
  disso não encurta o caminho até o post deste clipe.
- **Challenge/YAGNI:** cortado o que não encurta ESTE post (ver §3).

### 1. Problemas verificados × hipóteses

**Verificados (log = `.cache/clippia/ultimas-1000.log`, contagem executada):**

| # | Problema | Evidência |
|---|---|---|
| V1 | Pré-voo repetido integral por render, sem delta/dedupe | 19 `--- render`, 203 linhas `pré-voo AVISO` (~10,7/render); bloco idêntico de Sean C005 já registrado acima em 5 horários |
| V2 | Avisos sem dono reaparecem em (quase) todo render | `sem_janela_camera` 72, `tracking_*` 53, `corte_em_palavra_incerta` 38, `sem_cta` 19 (19/19 renders), `gancho_fraco` 18, `titulo_sem_lastro` 17, `lufs_fora_do_alvo` 7 |
| V3 | Render completo pago por tentativa, sem prova barata antes | 11 pares duração no log: mediana 31,5 s, média 44,7 s, máx. 93,5 s para clipe de ~23,6 s — cada volta custa esse ciclo + leitura de V1 |
| V4 | Descoberta refeita dentro da própria F1: `words` por candidato e fetch duplicado do vencedor | 9 cabeçalhos `--- words` entre 08:27:50 e 08:35:17; o intervalo `1284.55…profitable@1312.83` aparece folheado às 08:29:56 e de novo às 08:35:17 (`1284.55` ×3, `profitable` ×3 no log) — a reconferência do orquestrador repete fetch já pago |
| V5 | `workflow status` manda para trás: pede `pool` com `moments` pronto | log 08:26:54: `[falta] pool — desatualizada`, `próximo: clippia swarm run --until pool --campaign inside-deal --episode ep1` |
| V6 | Campanha sem `cameras.json` (orquestrador) ⇒ `sem_janela_camera` é ruído previsível aqui, não defeito a depurar | V2 (72 ocorrências) + ausência verificada do arquivo |

**Hipóteses (marcadas, sem número inventado):**

- H1 — `hipótese`: transcrever as 8 referências com `base` offline (tiny
  indisponível por HF 429, relato F1; `429`/`tiny`-modelo não constam do log
  — o único `tiny` é palavra da transcrição) custou mais que tiny/small
  cacheado. Ganho de baixar modelo = desconhecido até medir 1×.
- H2 — `hipótese`: reler ~10,7 AVISOs/render idênticos é o custo humano
  dominante entre renders, não o wall-clock de 31,5 s (mediana, V3). Sem
  cronômetro de leitura no log, ganho em minutos não é afirmável.
- H3 — `hipótese`: 1 exportação de `words` dos intervalos candidatos de uma
  vez reduziria as 9 chamadas de V4 para 1–2; não medido.

### 2. Soluções 80/20 priorizadas (para F2 e seguintes)

| # | Solução | I/E | Dono/arquivo provável | Ganho estimado (base) |
|---|---|---|---|---|
| S1 | **Spec nasce completa a partir da evidência F1 congelada:** seg único `1284.55–1312.83` (começa em `let's`, não em `And@1284.23`), texto de tela com sujeito (Ryan Serhant) nos 3 s iniciais, título só com palavras faladas (move fast / six states / $0 CAC / 3 months profitable), `cta_question` e crédito/`#TheInsideDeal`+`#SamSchneider` já no `clip.json`; sem tentativa de câmera/b-roll/pool | A/A | spec via `clippia clip --segs 1284.55-1312.83 --recipe podcasts/dark-motivation` (nome completo — elimina a volta já registrada) + `--preflight-only` | Evita ≥1 volta F2→F3 por `sem_cta`+`titulo_sem_lastro`+`gancho_sem_sujeito`: bases V2 — `sem_cta` 19/19 renders, `titulo_sem_lastro` 17, `gancho_*` 21 no log. Cada volta evitada = 1 ciclo pré-voo+render (mediana 31,5 s wall, máx. 93,5 s, V3) + 1 leitura de ~10,7 AVISOs (V1) + 1 espera de gate humano |
| S2 | **Herdar, não refazer, a descoberta da F1:** F2 não retranscreve referências nem refaz `words` dos 6 candidatos; usa os segs verificados, com no máximo 1 `words` de confirmação do intervalo vencedor se o pré-voo apontar erro de fronteira | A/A | prompt da F2 (input = segs F1); comando `clippia words` só sob demanda | Elimina a duplicação observada em V4 (fetch de `1284.55–1312.83` às 08:29:56 e 08:35:17) = −1 volta de agente frio; teto teórico −7 chamadas `words` se valer H3 (não afirmado) |
| S3 | **Pré-voo uma vez, corrigir tudo, depois só delta:** rodar `--preflight-only` 1× na F2, corrigir na spec todos os AVISOs sanáveis (CTA, título, sujeito do gancho, fronteiras) antes de qualquer render; em renders seguintes, ler só AVISO novo/alterado no `preflight.md` | A/A | prompt/spec F2–F3; leitura do `preflight.md` (não do exit code) | Base V1+V3: cada render repetido evitado poupa mediana 31,5 s wall (até 93,5 s) + releitura do bloco idêntico. Meta Escape Room: 1 render, não série a–j |
| S4 | **Prova barata antes do render completo:** frame t≈1 s / conferência de texto de tela e alvo LUFS da receita declarados na spec antes de `clippia render`; render só com pré-voo sem ERRO e OK do usuário (regra dura intacta) | B/B | spec F2 + checagem de frame existente do pipeline | `hipótese` de ganho: evita 1 ciclo V3 inteiro se um defeito visual/LUFS for pego no frame; `lufs_fora_do_alvo` aparece 7× (V2), mas o log não prova que o frame evitaria esses casos |
| S5 | **(Pós-post, não agora) matar a repetição no código:** dedupe/delta de AVISO no pré-voo, `workflow status` respeitando artefato mais novo que `pool`, cache local do modelo Whisper e exportação `words` em lote | A/B | `app/` comandos `workflow`/pré-voo/words; dono = decisão do usuário pós-post | Base V1/V4/V5: ataca 203 AVISOs/19 renders, 9 `words` e a volta de `pool` em clipes futuros. Esforço B+ — proibido antes deste post (ver §3) |

### 3. O que NÃO fazer (YAGNI) e por quê

- **Não criar `cameras.json` nem depurar `tracking_*`/`sem_janela_camera`
  (72+53 ocorrências, V2/V6) neste clipe:** campanha não tem o arquivo e o
  seg é fala contínua de 28 s; perseguir câmera não encurta o post.
- **Não rodar `swarm run --until pool`** que o `workflow status` sugere (V5):
  `moments` já está pronto; pool é volta perdida, não pré-requisito do seg.
- **Não baixar/corrigir modelo tiny nem retranscrever as 8 referências**
  (H1 não medida): custo certo agora, ganho só em trabalho futuro.
- **Não reavaliar os outros candidatos** (`m842/m391/m112/m432/m261`): F1 já
  conferiu os 6 com `words`; reabrir a disputa recria V4 sem mudar o vencedor.
- **Não corrigir `workflow`/pré-voo no código (S5) antes do post:** é a
  alavanca certa para os próximos clipes e o atraso garantido deste.
- **Não gerar mensagens/sign-off de IA além do gate humano existente:** os
  gates (`clip-review`, ERRO, `--confirm`) ficam; o corte é só na repetição
  entre eles (Red × Blue).

### 4. Única ação imediata recomendada para a F2 (spec) acelerar

**Gerar a spec `--preflight-only` direto dos segs congelados da F1 —
`clippia clip --segs 1284.55-1312.83 --recipe podcasts/dark-motivation`,
seg único, sem câmera/b-roll/pool e sem novo `words`/transcrição — já com
`cta_question`, título ancorado nas palavras faladas e sujeito (Ryan
Serhant) no texto dos 3 s iniciais; parar aí e entregar o `preflight.md`
para a F3.** Isso elimina de uma vez as três fontes dominantes de volta
observadas no log (`sem_cta` 19/19, título/gancho ~17–21, fetch duplicado
V4) sem tocar em nenhuma regra dura.

## E2 — pós-F2 (2026-12-14)

> Métodos em sequência: Red×Blue → Pre-mortem → Escape Room → YAGNI
> (descartados os que nada acrescentaram além do E1). Evidência nova:
> `clip.json` final do 002 (segments `1284.55–1313.39`, hook em array,
> título com `$0`), `preflight.md` final (0 ERRO; AVISOs
> `comeca_no_meio`/`sem_fases`/`titulo_sem_lastro`/`gancho_fraco`),
> log linhas 830–1000 e leitura de código (`recipe.json` do
> dark-motivation v6, `preflight.py`, `people.py`, `recipe.py`).
> Legenda I/E e bases como no E1.

### Julgamento por método (síntese)

- **Red × Blue:** Blue vence nos gates — `final_incompleto` (ERRO) barrou o
  fim errado e o scanner barrou a pasta inválida; a rodada final zerou
  ERROs. Red vence na autoria: as 3 falhas da rodada 1 são de superfície
  (fim herdado, hook, shell), não de receita — a spec foi reinventada em
  vez de montada de um molde conhecido, e o erro do fim veio do próprio
  desenho do E1 (ver V1). Manter os gates; cortar a reinvenção entre eles.
- **Pre-mortem ("o post do 002 atrasou/reprovou porque…"):** (1) renderizou
  com watermark default `logo-alpha.png` e a campanha reprovou por
  plataforma (REGRAS no `preflight.md` final, §3/§5) — descoberto só na
  revisão pós-render; (2) o `clip-score` da F4 sinalizou `visual_gap`
  grande num clipe sem B-roll e o time voltou para adicionar B-roll com o
  render já pago; (3) `titulo_sem_lastro` foi relitigado a cada fase como
  se o título estivesse sem lastro, quando os números são falados.
- **Escape Room ("mínimo até o post"):** nenhuma rodada nova de spec além
  de decidir watermark; F3 lê o roteiro como espectador frio e aceita ou
  rejeita os 4 AVISOs de uma vez; render único. B-roll, `phases` e fix de
  código ficam fora do caminho (ver §3).
- **YAGNI:** cortado o que não desbloqueia a F3/F4 deste clipe (ver §3).

### 1. Problemas verificados × hipóteses

**Verificados:**

| # | Problema | Evidência |
|---|---|---|
| V1 | Fim herdado do E1/F1 era **início** da última palavra, não fim: `profitable.@1312.83` no `words` (log l.839/975) é o timestamp de início; rodar com fim `1312.83` cortou "we were profitable" e o pré-voo deu ERRO `final_incompleto` «…Was three months and we were» (log l.979). Correção p/ `1313.39` (= fim de u0284 no `clip.json` final). O E1 (§4) recomendou usar `1312.83` direto dos segs — a recomendação propagou o erro | log l.839, 975, 979; `clip.json` final l.8-13 |
| V2 | **5 voltas na F2** antes do sucesso: 6 invocações de `clip` entre 08:36:56 e 08:40:11 — 1 ERRO de fronteira, 1 `units` (690, cache 0,00 s) e 4 rejeições do scanner à pasta nua `002` («padrão não reconhecido») a 5–10 s entre si, até o rename p/ `002 Move so fast too busy to fail` | log l.976–1000 (l.987–993 as 4 rejeições) |
| V3 | PowerShell interpolou `$0` do título na rodada 1: o 1º `preflight` cita só `6, 3` no título (log l.981); o final cita `6, 3, 0` (log l.998) e o `clip.json` final traz `$0` restaurado via aspas simples (fato do orquestrador, coerente com o delta l.981→998). Hook com `<br>` literal idem (relato do orquestrador; formato correto confirmado no `clip.json` final l.15-18: array de 2 strings) | log l.981 vs l.998; `clip.json` l.15-19 |
| V4 | **`titulo_sem_lastro` é falso-positivo verificado, não hipótese:** o título cita dígitos `6, 3, 0` (`clip.json` l.19), o roteiro fala `six`/`three`/`zero` (`preflight.md` l.57/62/64), e o código compara o dígito literal contra tokens falados sem normalizar número↔palavra (`preflight.py` l.570-576; `people.tok` l.53-60 só remove pontuação/possessivo). O AVISO vai reaparecer em todo título numerado | `preflight.py` l.559-586; `people.py` l.53-60 |
| V5 | **B-roll NÃO é discrepância pendente — está resolvido no código:** a receita v6 declara `broll.enabled: false` (`recipe.json` l.157-159) e `broll_findings` retorna `[]` sem itens quando a receita não liga B-roll (`preflight.py` l.623-627). O `clip.json` do 002 não tem `overrides` → herda `false` → 0 ERRO coerente com «Fotos que deslizam: nenhum». A afirmação da skill (`dark-motivation` sem broll = ERRO `broll_obrigatorio`) só vale com `overrides.broll.enabled=true` — como a própria descrição da receita condiciona (l.5), apesar da frase solta "sem nenhum broll o pré-voo cobra" | `recipe.json` l.5, l.157-159; `preflight.py` l.619-633 |
| V6 | **Watermark: 1 spec → 1 MP4, sem fan-out por plataforma.** Default da receita é `{identity}/logo-alpha.png` w318 bottom-center (`recipe.json` l.72-79), mas a campanha exige `watermark-{instagram,youtube,tiktok}.png` por plataforma, visível o clipe inteiro (§3 do `preflight.md` final). O pipeline resolve por `deep_merge` de `overrides` sobre a receita (`recipe.py` l.77; `render.py` l.792) — não há geração automática das 3 variantes (nenhuma ocorrência de `watermark-youtube` etc. em `app/`). Precedente 001: `overrides.watermark` = `{identity}/watermark-youtube.png`, w560, `margin_bottom` 150 (`001 m761/_fontes/a|g/clip.json` l.43-49). O 002 hoje herdaria o default errado p/ qualquer plataforma | REGRAS §3/§5 no `preflight.md`; `recipe.py` l.58-77; `clip.json` do 001 l.43-49 |
| V7 | AVISOs residuais (0 ERRO) são todos de leitura, não de bloqueio: `comeca_no_meio` (3,3 s), `sem_fases`, `gancho_fraco` com traços positivos `sujeito_falado`+`sujeito_tela`. `sem_fases` só vira ERRO em corte ≥4 segs e ≥40 s (`preflight.py` l.546-551) — aqui 1 seg/28,8 s, AVISO por desenho | `preflight.md` final l.78-82; `preflight.py` l.538-554 |

**Hipóteses (marcadas):**

- H1 — `hipótese`: no `clip-score` da F4, os 28,8 s sem B-roll gerem AVISO
  `visual_gap_max_s` (meta ≤4,5 s; precedentes no log l.76-78 com gap
  22,01 s e l.149-151 com 14,9 s, ambos sem B-roll efetivo). Não bloqueia
  render (é score, não pré-voo), mas pode virar volta se a janela 4:5 com
  Ken Burns não contar como movimento. Decidir na F3, não depois do render.
- H2 — `hipótese`: publicar o mesmo MP4 nas 3 plataformas do grupo business
  com uma só watermark (p.ex. a do YouTube, como no 001) seja aceito na
  prática. Contra: REGRAS §3/§5 do `preflight.md` reprovam watermark
  errada/ausente por plataforma. Sem aceite explícito do usuário, tratar
  como reprovação provável, não como caminho.

### 2. Soluções 80/20 priorizadas (F3/F4 e pós-post)

| # | Solução | I/E | Dono/arquivo provável | Ganho estimado (base) |
|---|---|---|---|---|
| S1 | **Decidir watermark ANTES do render (F3):** ou (a) 3 variantes — clonar a spec com `overrides.watermark` por plataforma espelhando o 001 (arquivo `{identity}/watermark-<plataforma>.png`, w560/m150 p/ YouTube; TikTok/Instagram com dimensões conferidas no arquivo), ou (b) aceite explícito do usuário por 1 watermark para as 3. Sem decisão, não renderizar | A/A | `clip.json` do 002 (campo `overrides.watermark`); decisão = usuário/orquestrador | Evita ≥1 ciclo completo de re-render+repost se a watermark default for reprovada (REGRAS §5): base E1-V3, mediana 31,5 s/render (máx. 93,5 s) + gate humano. Custo de (a) = até +2 renders na mesma faixa (estimativa derivada da mediana, não medida neste clipe) — ainda menor que reprovar pós-post |
| S2 | **Molde de autoria de spec (pós-F2, antes da próxima spec):** checklist no prompt do agente de spec — pasta `NNN Título` desde a criação, hook como array de strings (nunca `<br>`), fim/delimitação de seg = **fim** da palavra/unidade (não o `@início` do `words`), título com `$`/aspas sempre em aspas simples no PowerShell | A/A | prompt do subagente de spec (orquestrador) | Elimina a classe das 5 voltas observadas (V2/V3): 4 rejeições de scanner (log l.987-993) + 1 fronteira (l.979) + interpolações do shell. Base: 6 invocações `clip` em 08:36:56–08:40:11 p/ 1 sucesso |
| S3 | **F3 fecha os 4 AVISOs numa leitura só:** espectador frio sobre o roteiro (perguntas do `preflight.md` l.89-92) + aceite registrado de `titulo_sem_lastro` como falso-positivo (V4) — não reabrir título por causa dele. Só voltar à spec se a leitura fria falhar em sujeito/pronome/gancho | A/A | F3 (`clip-preflight`); leitura do `preflight.md`, não do exit code | Evita ≥1 volta F3→F2 por AVISO já explicado: `titulo_sem_lastro` tem 17 ocorrências no log (E1-V2) e, por V4, reaparece em todo título com dígito |
| S4 | **(Pós-post) Normalizar número↔palavra no `titulo_sem_lastro`:** mapear `six→6` etc. ou comparar por extenso na checagem | B/A | `app/factories/edit/preflight.py` l.559-586 (+ `people.tok` l.53-60 se o mapa for compartilhado) | Zera o falso-positivo da classe inteira (17× no log, E1-V2). Esforço baixo, proibido antes deste post (§3) |
| S5 | **(Pós-post) Corrigir a descrição da receita/skill do B-roll:** alinhar o texto (receita l.5 e skill clippia) ao comportamento real — cobrança só com `overrides.broll.enabled=true` | B/A | `recipe.json` l.5 (campo `descricao`) + skill clippia | Elimina investigação falsa em clipes futuros (esta elicitação gastou a leitura V5 p/ provar o que a descrição devia dizer). Não muda o 002 |

### 3. O que NÃO fazer agora (YAGNI)

- **Não adicionar B-roll ao 002 p/ "cumprir a skill":** verificado (V5) que
  a receita não cobra; B-roll forçado em clipe de 28,8 s de fala contínua
  cria slots, downloads e manifesto novos sem encurtar o post. O risco real
  é o `visual_gap` do score (H1) — julgar na F3, não por reflexo.
- **Não declarar `phases` só p/ zerar `sem_fases`:** AVISO por desenho em
  clipe curto de 1 seg (V7); só vale se a F3 precisar provar gancho→payoff
  e mesmo assim é adição de ~6 linhas à spec, não pré-requisito.
- **Não corrigir `titulo_sem_lastro` (S4) nem a descrição do B-roll (S5)
  antes do post:** correções certas, custo certo agora, ganho só em clipes
  futuros classificados como pós-post no E1.
- **Não criar `cameras.json`/tracking nem reabrir candidatos:** herdado do
  E1 (§3), continua valendo — nada na F2 mudou essa conta.
- **Não renderizar p/ "ver se o B-roll bloqueia":** gastar um ciclo
  inteiro (mediana 31,5 s, E1-V3) p/ confirmar o que `preflight.py`
  l.623-627 já responde de graça.

### 4. Única ação imediata recomendada para a F3

**Antes de qualquer render: leitura fria do roteiro (`preflight.md` l.53-92,
5 perguntas) + decisão de watermark registrada.** Ler só o roteiro como
quem nunca viu o podcast — sobre quem é o vídeo (hook nomeia Ryan Serhant),
a quem `we/I` se referem, que contexto externo é exigido, se o gancho
"too busy to fail" se cumpre no payoff de 25,6 s, e se algo expõe mal o
convidado — aceitando explicitamente os 4 AVISOs (com `titulo_sem_lastro`
marcado como falso-positivo V4); **e decidir, com o usuário, watermark
(S1): 3 variantes por plataforma ou 1 aceita** — espelhando o override do
001 (`watermark-youtube.png` w560/m150) se for YouTube, nunca o default
`logo-alpha.png` da receita. As duas decisões juntas são o gate da F3:
roteiro aprovado + watermark definida → F4 renderiza uma vez; qualquer
dúvida → volta à spec agora, quando custa uma edição de JSON, e não depois
do render, quando custa um ciclo inteiro.

## E3 — pós-F3 (2026-12-14)

> Métodos em sequência: Red×Blue → Pre-mortem → Escape Room → YAGNI
> (Round Table descartado: nada acrescentou além do Red×Blue). Evidência:
> `_fontes/a/clip.json` final do 002 (952→1221 bytes ao ganhar `phases`
> manuais, l.48-69), `preflight.md` final (0 ERRO; 3 AVISOs; frase
> 6,7–11,6 s em l.58), log parcial (1000 linhas, contagem refeita:
> 17 `--- render`, 193 `pré-voo AVISO` — arquivo rotativo, difere do
> 19/203 do E1), código (`montar.py`, `cli.py`, `helpers.py`, `core/phases.py`).
> Bases de render reutilizadas do E1 (mediana 31,5 s, máx. 93,5 s) e
> confirmadas no log atual: 29,0 s/30,4 s/31,5 s em clipes de ~24 s
> (l.6, 23, 73). Nada além disso é afirmado como número.

### Julgamento por método (síntese)

- **Red × Blue:** Blue vence no conteúdo — F3 zerou o que bloqueava
  (`final_incompleto`, `sem_fases`) e os 3 AVISOs restantes são aceitos com
  lastro (E2-V4 prova `titulo_sem_lastro`; `gancho_fraco` traz
  `sujeito_falado`+`sujeito_tela`). Red vence na forma: a autoria manual
  mora numa única cópia versionada (`_fontes/a/clip.json`) sem preservação
  no código — qualquer rerun de montagem a apaga (V2 abaixo).
- **Pre-mortem ("o post do 002 falhou porque…"):** (1) publicou com
  legenda "be with an emergency driving or flying distance" queimada por
  4,9 s (17% dos 28,84 s) — erro Whisper não ouvido por ninguém;
  (2) renderizou 1 watermark e as outras 2 plataformas reprovaram
  (REGRAS §3/§5) — retrabalho pós-post, o mais caro; (3) alguém re-rodou
  `clip --units` p/ "ajustar" e perdeu `phases`+hook corrigidos, pagando
  volta à F3.
- **Escape Room ("mínimo até o post"):** freeze do spec `a`, decisão de
  watermark no gate, escuta dos 5 s na revisão que o usuário já faz,
  render por variante. Zero código novo neste clipe.
- **YAGNI:** cortados fan-out no código, correção de palavra e geração
  automática de `phases` — todos pós-post (ver §3).

### 1. Problemas verificados × hipóteses

**Verificados:**

| # | Problema | Evidência |
|---|---|---|
| V1 | Frase 6,7–11,6 s é agramatical como transcrita: «be with an emergency driving or flying distance» — "within" daria sentido ("within … distance"); a dúvida é de 1 palavra (~0,34 s: `be@1292.63 … an@1292.87 emergency@1292.97`) dentro de 4,9 s de fala | `preflight.md` l.58; log l.833/919/969 traz a mesma linha `words` 3× — mesma transcrição cacheada reimpressa, **não** 3 audições independentes |
| V2 | `phases` manual vive só no spec versionado e **não é preservado** ao remontar: `montar.py:199-201` só gera `phases` a partir de `parts` do swarm (montagem `--segs`/`--units` não tem `parts`); o bloco de preservação existente (`montar.py:229-233`) cobre só `broll`. Rerun de `clip` regenera o spec sem `phases` — foi o desvio que a F3 registrou (delta só via `render --spec --preflight-only`) | `montar.py` l.199-201, 226-233; `_fontes/a/clip.json` l.48-69 vs `_fontes/clip.json` (rodada 1) sem `phases`; `app/core/phases.py` l.4-5 (formato manual = segundos do clipe final) |
| V3 | Não há fan-out de watermark: `--version` (`cli.py:694`) só muda o sufixo do nome do MP4; quem decide a watermark é `overrides.watermark` dentro do spec, via `deep_merge` (`recipe.py:77`, `cmd_render` l.125). Logo, 3 plataformas = 3 specs persistidos + 3 renders, hoje montados à mão | `cli.py` l.100-125, 694; precedente 001 com `watermark-youtube.png` w560/m150 (E2-V6); os 3 arquivos existem em `identidade/` (instagram 54.866 B, tiktok 37.307 B, youtube 42.544 B — conferidos) |
| V4 | REGRAS manda arquivo por plataforma e **não** cita Facebook (§3 do `preflight.md` l.22-25: só instagram/youtube/tiktok), mas o grupo business do desenho aprovado inclui Facebook — destino sem watermark definida | `preflight.md` l.20-26, 34 («rejeição se faltar») |
| V5 | Nenhum caminho de correção de palavra transcrita foi encontrado em `app/factories/edit/` (grep `correç|override.*word` = 0 útil): a legenda deriva das `words` do episódio; ouvir "within" não dá, por si, um botão de corrigir no spec | grep executado; `cmd_render` l.127 (`load_words`) alimenta roteiro/preflight |

**Hipóteses (marcadas):**

- H1 — `hipótese`: `with an emergency` é erro Whisper por `within an/a emergency` (leitura semântica; só audição confirma). Se for o que Serhant disse, a legenda está certa e "corrigir" quebraria a fidelidade.
- H2 — `hipótese`: publicar a variante YouTube também no Facebook é aceito (Facebook está fora do REGRAS). Sem aceite, é watermark errada por omissão — decidir no gate, não presumir.
- H3 — `hipótese`: reutilizar o override do 001 (w560/bottom-center/m150) serve p/ TikTok/Instagram. Dimensões/posições seguras por plataforma não foram conferidas aqui — conferir no arquivo antes de clonar.

### 2. Soluções 80/20 (F4 agora × pós-post)

| # | Solução | I/E | Dono/arquivo provável | Ganho estimado (base) |
|---|---|---|---|---|
| S1 | **(a) Ouvir antes de aceitar, não antes de renderizar:** extrair 1291,2–1296,2 s do bruto (leitura) e tocar no gate de revisão do render da F4 — custo marginal ≈ 0 (o usuário já assiste p/ `clip-review`); bloquear a F4 p/ isso trocaria 1 audição de 5 s por 1 ciclo de render (mediana 31,5 s, E1-V3). Se confirmar "within": decidir aceitar os 4,9 s (17% do clipe, frase de setup, sem regra furada) ou pagar 1 re-render após correção — a correção em si é pós-post (V5) | A/A | gate F4 (usuário escuta); trecho = `bruto/raw.mp4` ~1291–1296 s | Evita publicar frase sem sentido **se** houver correção viável; custo certo = 1 audição já embutida na revisão. Não bloqueia o caminho crítico |
| S2 | **(b) F4 com 3 clones de spec, loop manual barato:** clonar `_fontes/a/clip.json` → versões seguintes, mudando só `overrides.watermark.file` (`watermark-{youtube,tiktok,instagram}.png`, espelhar w560/m150 do 001 após conferir H3; Facebook = variante youtube só com aceite, H2); render `--spec <clone> --version <letra>` por plataforma. `--version` nomeia a saída, o clone é quem muda a watermark (V3) | A/B | `_fontes/<v>/clip.json` do 002 (orquestrador/F4); decisão = usuário no gate | Custo = 3 renders ≈ 3 × 31,5 s ≈ 95 s de wall (mediana E1; recentes 29,0–31,5 s no log) + 2 edições de JSON. Contra-custo evitado: reprovação §5 pós-post = re-render + repost + gate de novo. Pagável uma vez |
| S3 | **(b, pós-post) Fan-out de 1 comando em `render`:** `--platforms youtube,tiktok,instagram` em `cmd_render` (`cli.py:690-695`) que, por plataforma, clona o spec em memória, `deep_merge` de `overrides.watermark.file` a partir dos 3 nomes do REGRAS, persiste via `_persistir_spec` (`helpers.py:73`, já trata versão livre) e chama `RD.render` com `--version` derivada. Reusa 100% da infra existente — nenhum caminho novo de output (regra dura intacta) | A/B | `app/factories/edit/cli.py` (`cmd_render`/`register`) + `recipe.py:77` | Por clipe futuro: elimina 2 clones manuais + 2 decisões de versão (classe de erro E2-V2/V3: 5 voltas numa spec) e padroniza os 3 renders. Ganho por clipe ≈ 2 ciclos de edição/validação; não quantifico minutos sem medir |
| S4 | **(c) Agora: molde de autoria grava `phases` ANTES da 1ª spec; pós-post: preservação no código.** Imediato (só prompt): E2-S2 ganha item "declarar `phases` (segundos do clipe final, `core/phases.py` l.5) já na criação da spec; correção pós-spec só editando `_fontes/<v>/clip.json` ativo + `render --preflight-only`, nunca `clip --units`". Pós-post (código): espelhar o precedente do `broll` (`montar.py:229-233`) — ao remontar clipe existente sem `phases` novas, herdar `phases` (e, por extensão, `overrides`) do `clip.json` mais recente em `_fontes/*/` | A/A (prompt) · B/A (código) | prompt do agente de spec (orquestrador); `app/factories/edit/montar.py` l.199-233 | Elimina a classe "edição manual perdida em rerun" (1× observada neste clipe: desvio F3) e a volta F3 inteira que ela custaria se `sem_fases` virasse ERRO (corte ≥40 s, `preflight.py` l.546-551). Prompt = esforço ~0, efeito imediato |
| S5 | **(pós-post) Override de palavra na legenda** (ex.: campo no spec `caption_fixes: {"1292.63": "within"}` aplicado onde as `words` viram texto) — só se S1 confirmar erro e o usuário quiser corrigir este/no próximos clipes | B/B | `app/factories/edit/` (onde `words`→texto; `recipe.py`/`montar.py`) | Corrige a classe sem tocar estado interno (`.clippia/` somente leitura na mão). Hoje: não existe caminho (V5) — construir só com demanda confirmada |

### 3. O que NÃO fazer (YAGNI)

- **Não re-rodar `clip --units/--segs` a partir de agora** (V2): regenera o
  spec sem `phases` manuais e sem o hook corrigido — apaga a autoria da F2/F3.
  Delta só via `render --spec … --preflight-only` (desvio já registrado).
- **Não construir o fan-out (S3) nem o override de palavra (S5) antes deste
  post:** corretos, mas cada um é um ciclo de código+teste trocado por ~95 s
  de renders manuais (S2) e 1 audição (S1) neste clipe. Pós-post, com o
  próximo clipe como primeiro cliente.
- **Não "corrigir" a legenda no texto sem ouvir** (H1): trocar `with`→`within`
  no escuro pode introduzir o erro em vez de removê-lo.
- **Não gerar `phases` automaticamente p/ `--segs`:** sem `parts`, os papéis
  hook/setup/tension/payoff seriam chute — `core/phases.py` aceita declaração
  manual justamente p/ autoria humana/agente sobre o roteiro lido.
- **Não presumir Facebook** (H2): fora do REGRAS; ou o usuário aceita a
  variante YouTube nela, ou o/vê como 4º destino sem watermark definida —
  não inventar arquivo novo.

### 4. Única ação imediata recomendada para a F4

**Congelar `_fontes/a/clip.json` como fonte única e levar ao gate, juntas, as
duas decisões que custam barato agora e caro depois: (i) watermark — 3 clones
por plataforma (S2; Facebook só com aceite explícito, H2) ou 1 aceita;
(ii) audição dos 5 s de 1291–1296 s na revisão do render (S1).** Aprovado no
gate → F4 renderiza por variante via `render --spec <clone>` (mediana
31,5 s/variante, E1-V3) e confere frame/LUFS; qualquer "ajuste" de spec entre
gate e render volta à cópia congelada — nunca a `clip --units` (V2). As
emendas de código S3/S4/S5 são pós-post, na ordem S4-prompt (já) → S3 → S5.

## E4 — pós-F4 (2026-12-14)

> Métodos em sequência: Red×Blue → Pre-mortem → Escape Room → YAGNI.
> Evidência nova: log parcial l.956-1000 (3 renders b/c/d + clip-score +
> «nenhum clipe encontrado» ×2), QA de frames 9/9 e LUFS −14,3 idêntico
> das 3 variantes (relato + conferência do orquestrador), código
> (`render.py:618-663`, `cliplayout.py:176-214`, `post.py:76-121,224-273,399-459`,
> `seo.py:52-126`, `cli.py:230-278`). Nada além disso é afirmado como número;
> onde o log contradiz a premissa do E3, o log manda (V1).

### Julgamento por método (síntese)

- **Red × Blue:** Blue vence no conteúdo renderizado — mesmo spec, só muda
  `overrides.watermark.file`, phases preservadas, frames 9/9 (Ryan
  enquadrado, watermark bottom-center por plataforma, hook legível, sem
  logo indevido), LUFS −14,3 idêntico, 28,9 s 1080×1920 nas 3. Red vence
  na entrega: a promoção foi desenhada p/ existir **1** MP4 promovido na
  raiz (`render.py:640-645`) — invariante certa p/ versão iterativa,
  errada p/ variante por plataforma. O render produziu as 3; o layout
  escondeu 2.
- **Pre-mortem ("o F5 atrasou porque…"):** (1) o agente procurou b/c na
  raiz, achou só d, e gastou a volta caçando hash na mão (c está em
  `.clippia/cache/mp4/<sha1>.mp4`); (2) postou com título 108/100 e sem o
  CTA de episódio completo do REGRAS §4 — defeito nascido na geração da
  caption, descoberto só olhando o `.md` pós-render; (3) alguém re-renderizou
  p/ "corrigir" `visual_gap`/pausas que são AVISO de score, não ERRO.
- **Escape Room ("mínimo até o postar"):** copiar b/c p/ a raiz pelos
  caminhos já registrados nos `saida.json`, corrigir título+CTA na fonte
  do texto e regenerar a caption, parar no confirm. Zero código novo,
  zero re-render neste clipe.
- **YAGNI:** cortados fan-out no código, exemption de `visual_gap` no
  score e correção da dúvida Whisper antes deste post (ver §3).

### 1. Problemas verificados × hipóteses

**Verificados:**

| # | Problema | Evidência |
|---|---|---|
| V1 | **Premissa de custo do E3 refutada pelo log:** os 3 renders custaram 59,0 s + 61,6 s + 67,5 s = **188,1 s**, não ~95 s (3 × mediana 31,5 s do E1). O E3-S2 subestimou ~2× p/ este clipe de 28,8 s | log l.963, 971, 979 |
| V2 | **Promoção quebra o passo seguinte por desenho:** `demote_previous` move o MP4 anterior p/ `.clippia/cache/mp4/<sha1>.mp4` «para ficar exatamente 1 MP4 promovido visível na raiz» e o `.md` p/ `_fontes/<v>/`; `promoted_clip` devolve **uma** versão só (a mais recente). Resultado no 002: só `d` na raiz; `b` em `_fontes/b\`, `c` no cache por sha1. `clip-score --recipe b/c` → «nenhum clipe encontrado» (log l.997-1000, 2×) | `render.py:640-663`; `cliplayout.py:176-214`; log l.963/971/979 (nomes impressos na raiz ao renderizar) + l.998/1000; conferência do orquestrador |
| V3 | **Caption nasce fora do limite sem ERRO em lugar nenhum do caminho do render:** o título YT sai 108/100 (conta título + 1ª hashtag, `post.py:94`). `seo.compose` trunca p/ ≤100 e gera ERRO `titulo_longo` (`seo.py:61-62,125-126`) e `cmd_post_seo` bloqueia em ERRO (`cli.py:271-273`) — mas o caminho do render **prefere o texto do spec** (`post.py:241,249-252`: `spec.title`/`description_yt` direto, sem truncar nem validar) e o `validate` do `post/1` checa tags/X/hashtag-IG (`post.py:438-446`) porém **não** o comprimento do título YT, apesar de `LIMITES.yt_titulo=100` existir (`post.py:128`) e ser exibido no `.md` (`post.py:299`) | `post.py:76-94,127-135,241-252,299,399-459`; `seo.py:52-63,111-130`; `cli.py:230-278`; caption `dark-motivation-d.md`/`post.md` (orquestrador) |
| V4 | **CTA de episódio completo ausente por construção do gerador genérico:** a descrição YT sai de `description_yt` do spec ou de `seo._desc` (frases do trecho + pergunta fixada, `seo.py:66-78`) — nenhum dos dois injeta a frase do REGRAS §4 («assistir ao episódio completo do Ryan Serhant no canal do Inside Deal»). A config de campanha só declara `episodio_url` (URL única permitida, `campaign_cfg.py:7,29`), não a frase de CTA. Hashtags `#TheInsideDeal`/`#SamSchneider` e CTA de comentário presentes (orquestrador) — o buraco é só o CTA de episódio | `post.py:249-252`; `seo.py:66-78`; `campaign_cfg.py:7,29`; REGRAS §4 via orquestrador |
| V5 | **`visual_gap_max_s=28,84` é estrutural, não defeito novo:** o clipe é 1 janela contínua (receita v6 com `broll.enabled=false` por default, E2-V5) — o gap = a duração inteira por construção. Precedente idêntico no log: 001 c com gap 56,4 s num clipe de 56,4 s (l.987-989). O score é AVISO; o pré-voo passou com 0 ERRO e a QA de frames (9/9) aprovou enquadramento/movimento da janela | log l.982-984, 987-996; `clip.json`/receita (E2-V5); QA do orquestrador |
| V6 | **`pauses_ge_350ms=4` (meta ≤3) e LUFS −14,3 no limite:** 1 pausa acima da meta; os silêncios removíveis somam ~2 s no `parts_map` (orquestrador). LUFS −14,3 = alvo −14 ±0,3 no limite, idêntico nas 3 variantes (determinístico do loudnorm, não da watermark) — log l.962/970/978: `lufs_fora_do_alvo -14.3` nos 3 renders | log l.982-984, 962; orquestrador |

**Hipóteses (marcadas):**

- H1 — `hipótese`: `visual_gap` num dark-motivation sem B-roll prejudica
  retenção. Sem evidência de audiência neste clipe e com QA 9/9 na
  janela com Ken Burns, não é afirmável — tratar como ruído da métrica
  até haver dado, não como defeito a pagar re-render.
- H2 — `hipótese`: a frase Whisper dos ~6,7 s finais («be with an
  emergency…») está errada no áudio transcrito. Não corrigida — audição
  é revisão do usuário (E3-H1 segue aberta); corrigir no chute pode
  introduzir o erro.
- H3 — `hipótese`: o dono certo do CTA de campanha no código é um campo
  novo na policy consumido por `post.seed`/`validate`. O fato verificado
  é a ausência (V4); o desenho do campo não foi provado aqui.

### 2. Soluções 80/20 (F5 agora × pós-post)

| # | Solução | I/E | Dono/arquivo provável | Ganho estimado (base) |
|---|---|---|---|---|
| S1 | **(F5, agora) Promover b/c p/ a raiz copiando dos caminhos já registrados:** copiar `_fontes/b/dark-motivation-b.mp4` e o MP4 do cache cujo sha1 está no `saida.json` da versão que rebaixou c (cadeia `previous_mp4_cache`, `render.py:652-656,1149-1160`) p/ a raiz como `dark-motivation-b.mp4`/`-c.mp4`, conferindo nome/sha1 contra o `d` já promovido. Sem mover hash à mão nem re-renderizar | A/A | F5 (cópia manual orientada pelo `saida.json`); nenhum código | Destrava o F5: elimina a volta «nenhum clipe encontrado» (log l.998/1000, 2×) e a busca por sha1. Custo = 2 cópias |
| S2 | **(pós-post) Promoção multi-variante:** variantes por plataforma saem da regra de 1-promovido — sufixo de plataforma isenta o arquivo do `demote_previous` (ou demote só entre versões da **mesma** plataforma), e `promoted_clip`/`clip-score` resolvem por plataforma em vez de «a mais recente» | A/B | `app/factories/edit/render.py:618-663` (+ testes `test_render_naming.py`/`test_cliplayout_write.py`) e `app/core/cliplayout.py:176-214` | Elimina a classe inteira do V2 em todo clipe multi-plataforma futuro: cada um hoje paga a caça ao hash de S1. Esforço B: toca invariante com testes existentes dos dois lados |
| S3 | **(F5, agora) Corrigir a caption na fonte e regenerar:** encurtar o título p/ ≤100 **já contando** a 1ª hashtag (é assim que `post.py:94` conta) e acrescentar a frase-CTA do REGRAS §4 à descrição YT — editando o texto-fonte (`description_yt`/`title` do spec promovido ou o override `plataformas.youtube` do `post.json`, `post.py:178-189`) e regenerando `post.md`/`seo.md` (`post-build`/`post-seo`), conferindo «Título n/100» e a frase presente antes de qualquer envio. Rodar só `post-seo` **não** basta: ele escreve `seo.md` novo sem a frase de campanha (V4) e sem tocar o `post.md` já gerado | A/A | F5 sobre `_fontes/d/clip.json` ou `post.json`; pós-post: `app/factories/edit/post.py` | Evita a volta pós-render inteira (caption errada descoberta no F5 = regenerar texto, não re-renderizar 188,1 s — V1). Base V3/V4 |
| S4 | **(pós-post) Travar na geração:** (a) `seed` trunca/valida título YT contra `LIMITES.yt_titulo` **incluindo** a hashtag anexada, e `validate` ganha o ERRO de título >100 que hoje falta (V3); (b) frase de CTA de episódio vira exigência declarada na policy e checada em `validate` (conteúdo exato = decisão do usuário, H3) — nos dois casos o defeito vira ERRO **antes** do post, nos caminhos de render e de `post-seo` | A/B | `app/factories/edit/post.py` (`seed:224-273`, `validate:399-459`); `seo.py:61-62,125-126` já faz a parte dele | Por clipe futuro: elimina V3+V4 como volta pós-render. Base: 108/100 + CTA ausente nasceram sem nenhum ERRO no caminho |
| S5 | **(pós-post, junto de S2) Fan-out `--platforms` no render:** 1 comando clona o spec por plataforma trocando só `overrides.watermark.file` (E3-S3, infra de persistência já existe) — **depois** de S2, senão o fan-out produz 3 variantes que a promoção volta a esconder | B/B | `app/factories/edit/cli.py` (`cmd_render`) + `render.py` | Na base real (V1): poupa ~188,1 s de wall de 3 invocações + 2 clones manuais por clipe futuro, e padroniza a troca de watermark. Não poupa gate humano nenhum |
| S6 | **Pré-voo prever o score? Só a parte grátis:** pausas ≥350 ms são computáveis dos `words`/`parts_map` antes do render (custo ~0, já pagos) — pode virar AVISO no pré-voo. `visual_gap` **não**: com B-roll desligado ele é a duração por construção (V5), prever é reimprimir um número óbvio; o conserto certo é isentar/ajustar a métrica quando `broll.enabled=false` (pós-post, dono = config do score) | B/A | pré-voo (`preflight.py`, sobre `parts_map`); métrica em `cli.py` score | Evita só a surpresa das pausas (1 AVISO, V6). `hipótese` H1: ganho de retenção de cobrar gap/B-roll = não provado |

### 3. O que NÃO fazer (YAGNI)

- **Não re-renderizar p/ corrigir caption, `visual_gap` ou LUFS:** caption
  é texto (S3, custo de edição); `visual_gap` é estrutural (V5/H1) e
  LUFS −14,3 está no limite ±0,3 idêntico nas 3 (V6). Cada re-render
  republica o ciclo medido: 59,0–67,5 s (V1) + gate de novo.
- **Não construir fan-out (S5) nem promoção multi-variante (S2) antes
  deste post:** corretos e agora com dono/base medidos, mas são código+
  teste trocados por 2 cópias (S1) neste clipe. Fan-out antes de S2
  ainda gera o V2 — ordem importa: S2 → S5.
- **Não rodar só `post-seo` e dar por corrigida a caption:** ele não
  injeta o CTA de campanha e não regenera o `post.md` do render (V3/V4);
  o `post-send` lê o `post.json`/`post.md`, não o `seo.md`.
- **Não «corrigir» a frase Whisper dos ~6,7 s finais sem audição**
  (H2/E3-H1): a revisão é do usuário no gate; chute troca erro por erro.
- **Não adicionar B-roll p/ zerar `visual_gap`:** receita desliga por
  default (E2-V5), precedência idêntica no log (V5) e H1 sem prova —
  custo certo agora, ganho só hipotético.

### 4. Única ação imediata recomendada para a F5 (preparar o post, sem postar)

**Preparar, não enviar: (1) copiar b/c p/ a raiz do clipe como
`dark-motivation-b.mp4`/`-c.mp4` pelos caminhos dos `saida.json` (S1),
conferindo sha1/tamanho contra o `d` promovido; (2) corrigir título
(≤100 com a 1ª hashtag) e CTA de episódio completo do REGRAS §4 na
fonte do texto e regenerar `post.md`/`seo.md`, conferindo «Título n/100»
e a frase na descrição YT; (3) parar aí e entregar p/ o confirm do
usuário.** As 3 variantes já estão renderizadas e aprovadas em QA
(9/9, LUFS −14,3 idêntico — V1/V6); o que falta p/ postar é só layout
(V2) e texto (V3/V4), ambos corrigíveis sem pagar um quarto render de
59–68 s. Pós-post, na ordem: S4 (travar caption) → S2 (promoção
multi-variante) → S5 (fan-out) → S6 (isentar gap/pausas no pré-voo).

## E5 — modelo elegant (2026-12-14)

> Métodos em sequência: Red×Blue → Pre-mortem → Escape Room → YAGNI (o que
> nada acrescentou além do E4 foi descartado). Evidência: fatos verificados
> do subagente modelo + orquestrador (git status/grep) e conferência local
> nesta elicitação — `git status` com 66 arquivos modificados (47 em
> `app/tests/golden/recipes/`), fator global 0,9 da watermark em
> `graph.py:1019-1025`. Prova: `elegant-j.mp4` bateu nas medidas do ref
> (±px em janela/eyebrow/L1; L2 −14px com Georgia aproximada).

### Julgamento por método (síntese)

- **Red × Blue:** Blue vence no método de prova — derivar de
  dark-motivation, trocar só o visual e medir contra o ref fechou a receita
  raiz v3. Red vence na guarda do terreno: o schema foi regenerado por
  outro processo e apagou campos novos, e `graph.py` recebeu edição
  concorrente durante a construção — o diff do modelo ficou indistinguível
  do entorno sem trabalho extra de atribuição.
- **Pre-mortem ("o próximo modelo atrasou porque…"):** (1) schema
  regenerado às 13:27 de novo, apagando campo novo na 1ª prova;
  (2) goldens/broll de outro agente misturados ao diff e o ERROR de teste
  atribuído à receita errada; (3) perseguição ao 1:1 (fonte exata, ponto
  final) consumindo a tarde em vez do post.
- **Escape Room ("mínimo antes deste post"):** aceitar elegant v3 como
  está (L2 −14px, ponto final fora) e gastar só a leitura de 1 página —
  manifest da fase com dono do schema + tabela de medidas (§4). Nenhum
  código novo neste clipe.
- **YAGNI:** cortados antes do post: fontes exatas Playfair/Inter, flag
  por receita no `clean()` (~1 tarde, só pelo ponto final), `extends` na
  raiz (motor só permite em variante — elegant é raiz v3 por desenho) e
  refatoração do `graph.py` concorrente.

### 1. Problemas verificados × hipóteses

**Verificados:**

| # | Problema | Evidência |
|---|---|---|
| V1 | **Schema sem dono:** `recipe-1.schema.json` regenerado por outro processo às 13:27 apagou 1× os campos novos do elegant (reaplicados depois); fonte canônica (gerador × edição à mão) desconhecida | relato verificado modelo+orquestrador; nenhum gerador localizado por grep em `app/` nesta conferência |
| V2 | **Edição concorrente na mesma árvore:** `graph.py` editado por outro agente durante a construção (broll fit + fator global 0,9 na watermark); dezenas de goldens modificados junto | `graph.py:1019-1025` conferido hoje; `git status` = 66 arquivos, 47 só em `app/tests/golden/recipes/` |
| V3 | **Atribuição de falha poluída:** 1 ERROR em `GraphTests.test_graph_order_and_speed_at_the_end` atribuído à edição concorrente, não ao diff do modelo | relato verificado modelo+orquestrador |
| V4 | **Identidade cobra pedágio:** bump de `version` necessário a cada delta de config (hash de identidade = nome+versão) | fato verificado da construção |
| V5 | **Prova boa, template ausente:** `elegant-j.mp4` bateu ±px janela/eyebrow/L1 e L2 −14px (Georgia aproximada), mas não há tabela ref→receita reutilizável localizada — a próxima receita repetiria a descoberta de medidas do zero | grep `elegant\|medid` em `docs/prds/workflow-eficiencia/` = 0; medidas do relato modelo |
| V6 | **Desvio de legenda aceito sem virar regra:** ref usa frases ≤3 palavras (não palavra-a-palavra) e o ponto final some no `clean()` global; flag por receita = ~1 tarde, não feita | fato verificado da construção |

**Hipóteses (marcadas):**

- H1 — `hipótese`: a regeneração das 13:27 veio de rotina/teste de outro
  agente (o processo não foi identificado), não de comando manual do
  modelo. Sem identificar o dono, o próximo modelo não sabe onde escrever
  o campo novo.
- H2 — `hipótese`: sem tabela de medidas (V5), o próximo modelo paga as
  mesmas voltas de prova (a→j) só para redescobrir janela/eyebrow/L1/L2.
  O ganho em voltas não foi medido — só a existência da prova final.

### 2. Soluções 80/20 priorizadas

| # | Solução | I/E | Dono/arquivo provável | Ganho estimado (base) |
|---|---|---|---|---|
| S1 | **(a) Um dono só para o schema, decidido antes do próximo modelo:** ou schema editado à mão = fonte única (teste falha se campo lido por código/receita não estiver no schema), ou gerador com entrada versionada e saída idempotente — campo novo entra na entrada, nunca na saída. Nunca os dois. Escape Room já: identificar o processo das 13:27 (log/histórico) e registrar o dono em 1 linha no manifest (§4) | A/A (decisão+teste) · B/B (gerador) | decisão = orquestrador; `app/factories/edit/schemas/recipe-1.schema.json` + gerador quando identificado (V1/H1) | Elimina a classe do apagamento: 1× observado (V1) vira 0 por construção — campo novo não tem como sumir em silêncio na próxima receita |
| S2 | **(b) Trilhos por fase, não por agente:** snapshot `git status --short` filtrado pelos arquivos da fase **antes** de rodar testes/prova + manifest de arquivos tocados (modelo × concorrente separados). Pós-post: worktree dedicado por modelo (infra já existe em `.claude/worktrees/`) ou commit por fase antes de agente paralelo tocar `graph.py`/goldens | A/A (manifest) · A/B (worktree) | prompt do orquestrador; `graph.py`, goldens e recipes da fase | Atribuição imediata: os 47 goldens e o fator 0,9 (`graph.py:1019-1025`) saem da conta do modelo (V2) e o ERROR de V3 nasce já carimbado como concorrente, sem investigação |
| S3 | **(c) Tabela ref→receita reutilizável (1 página), popular do elegant:** colunas elemento (janela, eyebrow, L1, L2, watermark, mask `offset_y`) × medida no ref (px, frame t) × campo/valor na receita × tolerância aceita. Base: janela/eyebrow/L1 ±px, L2 −14px aceito | A/A | `docs/prds/workflow-eficiencia/medidas-ref-receita.md` (novo) ou seção no manifest da receita | `hipótese` H2: próximo modelo nasce com as medidas prontas em vez de redescobrir — teto = as voltas a→j observadas nesta prova |
| S4 | **(b, pós-post) Separar goldens por dono:** regeneração de golden de outra frente entra no commit dela, nunca junto do diff de receita; suíte de receita roda com `git status` limpo nos goldens dela | B/A | orquestrador (commit por fase); `app/tests/golden/recipes/` | 47 arquivos de golden fora do diff = revisão do modelo lê só os arquivos dela (captions/graph/schema/recipe) |
| S5 | **Agrupar deltas de config antes da prova** p/ pagar menos bumps de `version` (identidade = nome+versão, V4): 1 prova por lote de config, não por ajuste fino | B/A | subagente modelo (prompt) | `hipótese`: reduz bumps/volta de prova; cada bump evitado = −1 ciclo de prova. Não medido |

### 3. O que NÃO fazer antes do post (YAGNI)

- **Não perseguir 1:1 de fonte** (Playfair/Inter exatas): L2 já está a
  −14px com Georgia aproximada e janela/eyebrow/L1 ±px (V5) — o desvio
  restante é tipográfico, não estrutural, e não bloqueia o post.
- **Não implementar a flag por receita no `clean()`** (~1 tarde) só para
  preservar o ponto final (V6): desvio cosmético da legenda, post não
  depende dele. Pós-post, se outra receita cobrar a mesma flag.
- **Não regenerar o schema "para conferir"** antes de S1 decidir o dono:
  é exatamente o gesto que apagou os campos às 13:27 (V1).
- **Não corrigir o fator 0,9/broll fit concorrente no `graph.py` nem
  reverter goldens de outra frente:** fora do diff do modelo (V2/V3);
  tocar agora mistura de novo o que S2 separa.
- **Não trocar elegant para `extends`:** motor só permite extends em
  variante de raiz; elegant é raiz v3 não-extends por desenho — conteúdo
  derivado da dark-motivation com visual trocado, como construído.

### 4. Única ação imediata recomendada

**Antes de fechar esta fase (custo = 1 página, zero código): escrever o
manifest do elegant — (i) dono do schema em 1 linha (S1: identificar o
processo das 13:27 ou declarar "editado à mão" como fonte única),
(ii) arquivos tocados pelo modelo × concorrente (S2, a partir do
`git status` de V2), (iii) tabela de medidas ref→receita do elegant-j
(S3).** É o Escape Room inteiro: o próximo modelo nasce em 1 volta com
dono, trilhos e medidas herdados — e este post anda sem pagar fonte
exata (V5), flag de `clean()` (V6) nem schema regenerado (V1).

## E6 — remontagem elegant + caminho ao post (2026-12-14)

> Métodos: Red×Blue → Escape Room → YAGNI (só o resto até o post e a
> repetição no próximo elegant). Evidência: remontagem k/l/m 27,7 s,
> LUFS −14,0 nas 3 (alvo calibrado v4 −13,7; rerun só de k), QA ok;
> sessões anteriores neste arquivo (E4: 3 renders 188,1 s).

### 1. Problemas verificados × hipóteses

**Verificados:**

| # | Problema | Evidência |
|---|---|---|
| V1 | **Promoção manual repetiu 2/2 remontagens:** render promove só a última à raiz; k/l copiados do cache `.clippia/cache/mp4/` com sha conferido (antes: b/c invisíveis, 2× «nenhum clipe encontrado» no score, E4-V2) | fato E6 + E4-V2 (`render.py` demote/promoted, 1 MP4) |
| V2 | **Caption/CTA ainda é o gargalo do F5, não o MP4:** título 71 chars já no spec (≤100 ok), mas CTA «episódio completo» (REGRAS §4) não é injetado pelo gerador genérico e `post-seo` sozinho não regenera o `post.md` do render (E4-V3/V4) — sem editar a fonte, nasce faltando de novo | spec (71) + `post.py`/`seo.py` (E4-V3/V4); dono provável `post.py:seed/validate`, `seo.py` |
| V3 | **Avisos de score residuais são artefato/desenho, não defeito:** `lufs_fora_do_alvo` vs alvo −14 antigo (calibrado −13,7 na v4; medido −14,0 = dentro de ±0,3); `visual_gap_max_s=27,65` > meta ≤4,5 **por desenho** elegant sem b-roll (como o ref 299k); `pauses_ge_350ms` não sinalizado (≤3, corte seco ok) | fato E6; calibração `loudnorm.I −14→−13,7`, 1 rerun (k) |
| V4 | Delta visual único aceito: ken-burns leva o topo do cabelo sob a pílula em t14/26, handle legível; pílula top-center e handles certos nas 3 | QA frames E6 |

**Hipóteses:** H1 — `hipótese`: confundir dry-run (grupo business) com
confirm explícito atrasa ou publica sem gate; separação é só de
processo (F5), sem evidência de ocorrência. H2 — `hipótese`: cabelo
sob a pílula (V4) afetar retenção — sem dado de audiência, não pagar
volta por isso.

### 2. Recomendação única priorizada (próximo elegant)

**Promoção multi-arquivo por plataforma** (`render.py:618-663` +
`cliplayout.py`, E4-S2): variante com sufixo de plataforma isenta do
`demote_previous`; `promoted_clip`/`clip-score` resolvem por
plataforma, não «a mais recente». Justificativa: ≥7 renders nesta
sessão (3 dark-motivation + k, rerun-k, l, m elegant) e **100% das
entregas multi-plataforma (2/2)** pagaram caça/cópia manual por sha —
é a única volta garantida em todo clipe futuro, e pré-requisito
qualquer fan-out. Caption trata-se já no F5 com checklist (§4,
zero código); o rerun de LUFS foi calibração única, não recorrência.

### 3. NÃO fazer (YAGNI)

- **Não** fan-out `--platforms` antes da promoção: produz 3 variantes
  e volta a esconder 2 (E4-S5, ordem S2→fan-out).
- **Não** re-renderizar por `visual_gap` (V3, desenho), `lufs_fora_do_alvo`
  residual (alvo velho) nem cabelo sob a pílula (V4): zero volta.
- **Não** fontes exatas Playfair/Inter nem flag de ponto final no
  `clean()` (E5, ~1 tarde): desvio cosmético, post não depende.
- **Não** dar `post-seo` por caption pronta: não injeta CTA §4 nem
  toca o `post.md` (V2). **Não** adicionar b-roll p/ zerar gap.

### 4. Checklist mínimo F5 (caption → dry-run → confirm)

1. **Caption na fonte:** conferir título 71/100 no `post.md` gerado,
   inserir CTA «episódio completo» (REGRAS §4) na descrição YT e
   hashtags/crédito; regenerar e reler o `.md` (não o exit code).
2. **Dry-run:** `post-send` DRY-RUN no grupo business (k=YT+FB,
   l=TikTok, m=IG) — dry-run **não** é confirm (H1).
3. **Confirm:** parar e esperar confirm explícito do usuário;
   `post-send --confirm` e `clip-review` só do usuário.

## E7 — pós-rascunhos, fechamento (2026-12-14)

> Métodos (curtos): Escape Room + YAGNI + Pre-mortem dos próximos 10 clipes.
> Evidência: fatos verificados da sessão inteira (abaixo); contagens de
> render por letra (b–p) e E1–E6. Nada publicado, nada re-renderizado aqui.

**Entrega e estado:** C002 elegant v5 (sombra só na legenda) —
`elegant-n/o/p.mp4` na raiz de `cortes\002 Move so fast too busy to fail\`,
27,7 s, −14,0 LUFS, corte seco (4 segs), título 71 chars. Drafts Postiz
grupo business, **todos DRAFT, nada publicado**: YT
`cmxnl5cn50011qpb284dt0aan` (n), TikTok `cmxnl5jvo0013qpb200008cki` (o),
FB `cmxnl5lpv0014qpb2k3zru2yr` (n); registro `.clippia/postiz/002.json`
estado draft, reenvio bloqueado sem `--again`. Código novo **não
commitado** (árvore com agente paralelo ativo): receita
`podcasts/elegant` (`captions.py` hook bypass, `graph.py`
top-center+`offset_y`+0,9 concorrente, watermark/mask effects, schema
editado à mão 2×), correção F5 do post-send (`--versions` por plataforma,
texto derivado, grupo via `settings/campaigns.yaml:postiz_groups`) e flag
`--draft`; TDD RED→GREEN nas duas correções (relatórios dos agentes).
Falhas pré-existentes ligadas à elegant: `test_recipe_families` KeyError
`'extends'` (raiz sem extends) e golden loudnorm −14 vs −13,7 (calibração
não regenerou o golden).

### 1. Balanço de velocidade — onde as voltas foram

| # | Volta | Marca | Evidência |
|---|---|---|---|
| V1 | **Renders em série ≈12+**: b–d dark-motivation (3), e/f/g specs, h/i/j prova do modelo, k/l/m remontagem, n/o/p elegant final | verificado | letras b–p nesta sessão; E4-V1: b–d sozinhos = 188,1 s |
| V2 | **Discovery refeita**: words/transcrição de candidatos e referências rebuscados por agente frio em vez de herdados | verificado | E1-V4 (9 `words`, fetch duplicado) |
| V3 | **Schema 2×**: campos novos apagados por regeneração e reaplicados à mão; dono único ainda não decidido | verificado | E5-V1; schema editado à mão 2× nesta sessão |
| V4 | **Promoção manual 2×**: render promove 1 MP4; as outras variantes caçadas/copiadas do cache por sha1 em 2/2 entregas | verificado | E4-V2, E6-V1 |
| V5 | **Builder de receita do zero**: elegant derivada por tentativa (prova a→j, medidas redescobertas), sem molde/tabela reutilizável | verificado | E5-V5/H2, E6 |
| H1 | `hipótese`: metade do tempo no próximo clipe = cortar V1 (prova barata antes do render) + V4/V5 (molde) — teto plausível, **não medido** | hipótese | sem cronômetro por fase nesta sessão |

Pre-mortem (próximos 10): se repetirem V1+V4+V5, cada clipe paga ≈12
renders + caça a sha1 + spec reinventada — o gargalo deixa de ser
render e vira repetição entre gates (E1). Escape Room: molde + promoção
correta + 1 prova barata = o mínimo que muda a curva.

### 2. Top 3 para o próximo clipe lançar em ~metade do tempo

| # | Melhoria | Dono/arquivo | Esforço |
|---|---|---|---|
| S1 | **Promoção/render semear `post.json` por plataforma:** variante de plataforma isenta de `demote_previous`; `promoted_clip`/`clip-score` por plataforma; render já grava `post.json` com `--versions`, texto derivado e grupo `postiz_groups` (corrigido no F5, falta o lado render) — fim da cópia manual 2× (V4) e do F5 refeito na mão | `app/factories/edit/render.py:618-663`, `app/core/cliplayout.py`; `post.py` | M (código+teste) |
| S2 | **Molde de spec elegant versionado:** JSON-template com hook array, `phases`, fim = fim da palavra, watermark por plataforma, título ≤100 já contando a 1ª hashtag, CTA episódio completo (REGRAS §4), crédito/hashtags — próximo clipe só troca segs/texto (zera V5 e a classe E2-V2/V3) | template ao lado de `podcasts/elegant` (receita) + prompt do agente de spec | P (1 arquivo) |
| S3 | **Prova barata antes do render completo:** still t≈1 s + medidas ref→receita (tabela E5-S3) conferidas antes de pagar render; render só com prova aceita — meta: ≤3 renders/clipe em vez de ≈12 (V1) | pipeline existente (frame do render) + tabela em `docs/prds/workflow-eficiencia/` | P |

### 3. NÃO fazer (YAGNI)

- Não perseguir fontes exatas Playfair/Inter nem flag de ponto final no
  `clean()` (~1 tarde, E5): desvio cosmético, post não depende.
- Não colorir de novo `graph.py`/goldens de outro agente nem misturar
  arregos concorrentes ao diff do elegant (E5-V2/V3): commit por fase.
- Não re-renderizar por `visual_gap`/LUFS residual aceito (E6-V3) nem sem
  prova barata (S3): cada volta republica 59–68 s/render (E4-V1).
- Não dar `post-seo` por caption pronta: não injeta CTA §4 (E4-V4/E6-V2).

### 4. Pendências pós-post

| Pendência | Tipo | Dono/ação |
|---|---|---|
| `clip-review` do C002 | humano | só o usuário (regra dura) |
| Publicar os 3 drafts Postiz (YT/TikTok/FB) | humano | usuário, quando quiser; nada publicado ainda |
| Instagram manual | humano | `elegant-p.mp4` pronta; grupo business não tem IG |
| Links no Content Rewards pós-publicação | humano | usuário, REGRAS §7 |
| Commit do código novo (elegant + F5 + `--draft`) | código | separar diff próprio × agente paralelo antes |
| `test_recipe_families` KeyError `extends` + golden loudnorm −14 vs −13,7 | código | corrigir/regen. golden na frente dona (pré-existente) |
| Dono único do schema (S1/E5) | código | decidir antes da próxima receita: à mão = fonte única ou gerador idempotente |

## C003 — novo clipe m842 “fallback plan” (2026-12-14, desenho aprovado)

- **Momento:** `m842` (score 0.703, maior dos 6 da F1), miolo seco
  `2254.96–2287.82` fatiado em **todos** os respiros (gap ≥0,35 s =
  corte novo), cold open no hook. Ordem final dos segs (início–fim do
  `ep1.json`, palavra = `s`/`e`):
  1. `2261.22–2262.50` “The fallback plan was me.” (hook, 1,28 s)
  2. `2254.96–2257.12` “I think I didn't have a choice.” (~2,2 s; sem o
     “I don't know” repetido de 2254.00)
  3. `2258.00–2260.36` “It's like starting the company without raising money.”
  4. `2264.54–2265.54` “There's no backup plan.”
  5. `2267.48–2269.28` “my parents weren't going to support me.”
  6. `2270.24–2272.36` “I didn't have friends offering me jobs.”
  7. `2273.20–2276.26` “I didn't go to schools here. I'm not from New York.”
  8. `2276.64–2279.14` “There's no backup plan. I didn't have a survival job.”
  9. `2279.70–2283.04` “I had no choice. I have a shirt that says
     burn your boats.”
  10. `2284.24–2287.82` “the only way out is through” (fecha; palavrão
      final `2291+` fica fora)
  Soma de fala ≈23 s + respiros de emenda ≈24 s ≤ 30 s. Fora: host
  `2263.28` “So you have a choice”, fragmento `2266.08`, pergunta
  inicial e fecho com palavrão.
- **Receita:** `podcasts/elegant` v5 (sombra só na legenda, LUFS −14),
  molde dos specs do C002 (`_fontes/n|o|p/clip.json`): headline com
  sujeito (“Ryan Serhant” nos 3 s iniciais), hook fatiado em frases
  ≤3 palavras, título ≤100 com lastro nas palavras faladas
  (fallback plan / no backup plan / burn your boats), CTA episódio
  completo (YouTube) + `cta_question` curta, crédito
  `#TheInsideDeal #SamSchneider`, fases manuais recalculadas sobre o
  clipe seco.
- **Abordagens descartadas:** m112 “master and commander” (1153.5–1175,
  ~19 s seco; bom, mas nicho finanças/fundador, score 0.663 < 0.703);
  m391 “fame doesn't pay the bills” (gancho-spoiler entrega a resposta,
  score 0.438). m021 já usado no C002; m761 no C001.
- **Fases (1 subagente/fase, como no C002):** F1 spec
  `--preflight-only` (C003) → F2 pré-voo frio (`/clip-preflight`) →
  gate OK do usuário → F3 render 3 variantes (YT/TT/IG) + QA/LUFS →
  F4 post prep/dry-run → gate `--confirm` do usuário. TikTok via
  Postiz continua barrado (app não aprovado) ⇒ publicar manual no
  Studio como no C002, se o usuário mandar.

