# Parecer — ICS do Campaign Tracking ("está funcionando bem?")

**Revisor:** Opus (somente leitura) · **Data:** 2026-12-06 · **PRD:** `docs/prds/campaign-tracking-prd.md`
**Código:** `app/factories/campaign/{cli,tracking,ics_generator,models,clip_registry}.py`, `app/core/paths.py:177`
Legenda: [V] verificado (comando/arquivo:linha) · [H] hipótese não testada.
Testes rodados numa **cópia** do `tracking.md` real no scratchpad (`ics_eval.py`); nada foi escrito em `Cortes/`, `content/` ou `bruto/`.

## Veredito: **parcialmente**

O arquivo `.ics` que sai é RFC 5545 válido e importável, mas o fluxo em volta dele não funciona como o PRD promete:
o apelido `shannon-briggs` não acha mais a campanha, `update` não mexe no SEQUENCE, repost apaga o histórico (não é append-only),
o que o calendário mostra é uma foto parada de métricas que nunca se atualiza depois de importada, e não existe **nenhum teste**.
Os dados que estão hoje no ICS real da shannon-briggs parecem ser de teste (URLs `tiktok.com/test`, `C14repost`, posts "posted" com data futura).

---

## 1. Funciona de ponta a ponta?

| Passo | Resultado | Evidência |
|---|---|---|
| `clippia campaign-tracking --help` | OK, 8 subcomandos (`init, add, update, validate, ics-validate, summary, ics, missing`) | [V] saída do comando |
| `validate --campaign shannon-briggs` (apelido do PRD) | **FALHA**: `FileNotFoundError ... clipping\content\podcast\double-coverage\campanhas\shannon-briggs\tracking.md` | [V] o apelido em `settings/campaigns.yaml` aponta para `podcast/double-coverage/campanhas/shannon-briggs`; em `Cortes/` a pasta hoje é `podcast/double-coverage/shannon-briggs` (sem `campanhas/`), então `Campaign.find` (`app/core/paths.py:57-80`) cai na raiz **legada `content/`** |
| `validate --campaign puffco` | **FALHA**: mesma coisa, resolve para `content\streams\BenDaDonnn\campanhas\puffco` | [V] |
| `validate` / `ics-validate` / `missing` com sufixo `double-coverage/shannon-briggs` | OK (exit 0) | [V] |
| `validate --campaign david-benavidez` | OK (tracking.md só com front-matter) | [V] |
| Geração do ICS (cópia no scratchpad) | OK: 18 VEVENTs, UIDs únicos | [V] `ics_eval.py` |
| Testes automatizados | **Nenhum.** `app/tests/` não tem nada de `TrackingFile`, `ics_generator` ou `campaign-tracking` (só `test_campaign_policy.py`, que é de outro assunto) | [V] grep em `app/tests/*.py` |

`tracking.md` reais encontrados: `Emiru/Fortnite`, `podcast/caleb-hammer/campanhas/financial-audit`, `podcast/double-coverage/david-benavidez` (os três só com front-matter) e `podcast/double-coverage/shannon-briggs` (C14–C17, 18 linhas). ICS real só existe em `...\double-coverage\shannon-briggs\documentos\campaign.ics` (8,3 KB, gerado em 06/12 03:01Z). [V]

**Risco grave que vem disso** [V pelo código, H pelo efeito]: rodar hoje `init/add/update/ics --campaign shannon-briggs` (exatamente como o PRD e o futuro AGENTS.md ensinam) **grava dentro de `content/`**, que por regra é legado e só leitura. `Campaign.documentos` cai para a raiz da campanha quando `documentos/` não existe (`paths.py:121-123`), e `atomicio.write_text` cria a pasta. Isso é problema da camada de caminhos (`settings/campaigns.yaml` desatualizado), mas quebra o ICS de ponta a ponta.

## 2. Conformidade RFC 5545 (ICS real e gerado)

| Item | Status | Nota |
|---|---|---|
| `VERSION:2.0`, `PRODID`, `CALSCALE`, `METHOD:PUBLISH` | OK | `ics_generator.py:12-15` |
| CRLF | OK: 269 CRLF, 0 LF sozinho, 0 `\r\r\n` | [V]. `atomicio.write_text` usa `newline="\n"` (`atomicio.py:16`) e não converte CRLF |
| Dobra em 75 octetos | OK: 0 linhas > 75 octetos, inclusive com emoji/acentos | [V] |
| Escape `,` `;` `\n` | OK: `Briggs\; "DON'T\, STEAL" 🥚` | [V] teste com título especial |
| UTF-8 sem BOM | OK | [V] |
| UID único e estável entre execuções | OK: rodar 2x dá saída idêntica tirando o DTSTAMP | [V] |
| DTSTAMP | OK (agora, UTC) | |
| Fuso | Tudo em UTC (`...Z`), sem VTIMEZONE. Correto e é a forma mais portável | `ics_generator.py:120,134` |
| `X-WR-TIMEZONE` | Inofensivo (só o Google lê; os horários já estão em Z) | |
| DTEND/DURATION | O evento "Campanha Iniciada" não tem DTEND nem TRANSP: duração zero e, pela RFC, OPAQUE por padrão | [V] `ics_generator.py:121-128` |
| VALARM | Não existe | [V] |
| `STATUS:TENTATIVE` para `planned` | Nunca acontece: `planned` é filtrado antes (`ics_generator.py:28`), então o ramo da linha 149 nunca roda | [V] |

**Importa no Google/Outlook/Apple?** [H, pelos campos] Sim, o arquivo é limpo. O problema é **re-importar**. O Google Calendar, quando importa um arquivo com UID que já existe, em geral ignora o evento ou só atualiza se o SEQUENCE subir, e o SEQUENCE nunca sobe (ver §3). Resultado: depois do primeiro import, métricas novas não aparecem no calendário.

## 3. Utilidade para o criador (campanhas Reach)

O que o ICS mostra hoje: um evento de 15 min por post `posted`/`scheduled`, com `SUMMARY` `[C14] Tiktok — 8,900 views — $17.80`, DESCRIPTION com clipe, momento, views, earnings, RPM e URL, mais um evento "🎬 Campanha Iniciada".

Problemas de utilidade:
1. **Métrica congelada.** Views/earnings no título são a foto do momento da geração. O ICS é um arquivo local, sem URL de assinatura, então o calendário importado não acompanha a evolução. Para métrica, o lugar certo é o `summary`; o calendário serve para **datas e prazos**.
2. **Nenhum prazo operacional.** Não há evento nem alarme para o que dá dinheiro ou faz perder dinheiro na Reach: enviar o link X min depois de postar, checar quando o post bate o MVR (10k views), janela de pagamento ou fim da campanha. O PRD também não pede isso. É o maior buraco de valor: o ICS mostra o passado e não ajuda a agir.
3. **`scheduled` sem VALARM.** O único evento olhando para frente (post agendado) não tem lembrete.
4. **Cosmético:** `Tiktok`/`Youtube` vêm de `.title()` (`ics_generator.py:146`); o PRD pede `15.4K views` e o código gera `8,900 views`; `Momento:` sai vazio quando não há momento; o título do clipe vira só `C14` porque o `add` infere de `f.stem` (`cli.py:127-130`), então o heading fica `## C14 — C14`.

**Idempotência / incremental:**
- Bytes iguais a cada run: não (o DTSTAMP muda), e isso é aceitável. Conteúdo igual: **sim** [V].
- **`update` não incrementa SEQUENCE** [V]: depois de `update_metricas(C15, tiktok, views=99999)` o UID continua `C15-tiktok-20261203-1`, SEQUENCE 0. O PRD manda incrementar (§4 tabela e §8 critério 4). `update_metricas` (`tracking.py:281-295`) não toca em `seq`, e o SEQUENCE é derivado de `seq` (`ics_generator.py:145`).
- **Repost não é append-only** [V]: `add_publicacao` **substitui** a linha da plataforma (`tracking.py:266-274`). Teste: C15 tinha 5 linhas, continuou com 5, e a linha TikTok original (`tiktok.com/test`, seq 1) sumiu, ficando só `('https://tiktok.com/new', 2)`. O PRD §7.1 diz "nunca apaga histórico; repost = nova linha com Seq+1". O dado real já mostra isso: C14 tiktok com `Seq 3` e as linhas 1–2 perdidas.
- **UID muda no repost** porque o UID contém data e seq. Somado ao item acima, o evento antigo some do ICS mas continua no calendário importado: os dois divergem.
- `update` também mira "a primeira linha da plataforma" (`tracking.py:288`). Quando houver de fato várias linhas por plataforma (append-only correto), ele vai atualizar a errada.

## 4. Aderência ao PRD

| Requisito | Status |
|---|---|
| tracking.md em `<campanha>/documentos/tracking.md` | Cumprido (`paths.py:177-179`), mas só se a campanha resolver para a raiz nova (ver §1) |
| Front-matter com `rpm_defaults`, `timezone_default` etc. | Cumprido (`models.py:10-25`) |
| Links para `_fontes/`, MP4, MD (seção "Arquivos") | **Faltando na prática**: o parser lê, mas `init`/`add` nunca preenchem `arquivos`. No tracking real nenhum clipe tem links |
| Paths relativos | Parcial: `pasta_base` é absoluto e **já está errado** (`...\campanhas\shannon-briggs`, pasta que não existe mais) |
| Append-only, repost = nova linha | **Faltando** (§3) |
| `update` incrementa SEQUENCE | **Faltando** |
| UID `C{clip}-{platform}-{date}-{seq}@clippia`, DTSTART UTC, DTEND +15min, TRANSP, CATEGORIES, URL | Cumprido |
| SUMMARY no formato `15.4K views` | Parcial (gera `8,900`) |
| STATUS TENTATIVE para planned | Faltando (código morto) |
| Evento "Campanha Iniciada" | Cumprido (sem DTEND/TRANSP) |
| `ics` valida com icalendar | Cumprido (`ics_generator.py:36-42`) |
| `validate` checa tracking **+ ICS gerado** | **Faltando**: `cmd_validate` (`cli.py:172-182`) só valida o tracking; o ICS ficou num subcomando separado, `ics-validate` |
| `validate`: datetime com offset | **Faltando**: `2026-12-20T20:00` sem offset passa no `validate` [V] e depois **derruba o `ics`** com `can't compare offset-naive and offset-aware datetimes` (`_find_first_post`, `ics_generator.py:107-110`) |
| `validate`: Seq consistente | Faltando |
| `missing` varre `cortes/C##/` | Cumprido [V] |
| Integração AGENTS.md (§5) e skill clippia | **Faltando**: nenhuma menção a `campaign-tracking` em `AGENTS.md`, `ARCHITECTURE.md` ou na skill |
| Atomic write | Cumprido (`atomicio.write_text`) |
| Testes (§9 itens 6, 9, 13) | **Faltando** |

## 5. Bugs e riscos (ordem de gravidade)

1. **Escrita em `content/` legado** quando se usa o apelido (§1). Viola AGENTS.md §2/§3.
2. **`--output` muda o diretório de saída** (`cli.py:279-284`): qualquer valor diferente de `campaign.ics` é gravado relativo ao cwd. Viola a regra dura "nenhuma flag de CLI muda diretório de output". Também tem o caso estranho: `--output documentos/campaign.ics` grava em `<cwd>/documentos/`.
3. **Repost apaga histórico** e `update` não versiona (§3).
4. **ICS quebra com tracking vazio ou só com `planned`**: `ValueError: ICS deve conter pelo menos um VEVENT` (`ics_generator.py:54-55`) [V]. Logo depois do `init` o `ics` dá traceback.
5. **Datetime sem offset** passa no validate e quebra o `ics` (§4). Se o valor sem offset fosse o único, `astimezone()` usaria o fuso da máquina (hoje -03:00, certo por coincidência), não o `timezone_default`.
6. **BOM quebra o parse**: um tracking.md salvo com BOM (Notepad/PowerShell 5.1 `Out-File`) dá `Front-matter YAML obrigatório` (`tracking.py:51`, regex `^---\n`; `read_text` usa `utf-8`, não `utf-8-sig`) [V]. CRLF passa [V].
7. **`|` em Obs ou título corrompe a tabela**: `obs="repost | agendado"` volta do round-trip como `"repost"` [V] (`tracking.py:240` não escapa). Um travessão `—` no título também confunde o regex do heading só se vier antes do ID, então é baixo.
8. **Dados de teste dentro da campanha real**: `shannon-briggs/documentos/tracking.md` tem `https://tiktok.com/test`, `.../C14repost`, `C17future`, e posts `posted` com data 10–12/12 (no futuro em 06/12). O `campaign.ics` real foi gerado a partir disso. Se o usuário importar, suja o calendário. `validate` não pega `posted` com data futura.
9. **`init` infere influenciador errado** fora do layout `.../campanhas/...` (`cli.py:88-93`): na raiz nova `Cortes/<influenciador>/<campanha>` sai `unknown`. Hoje funcionou por causa do `campanhas/` que existia antes.
10. **2+ lives**: sem impacto direto (C## é por campanha) [H]. Só fica sem como registrar de qual episódio veio o clipe.
11. **Caminhos com espaço no Windows**: sem problema, já que só `pathlib` é usado [H].
12. **Onde mora o arquivo**: o AGENTS.md diz que `documentos/` tem `REGRAS.md` + `fontes.yaml` e "todo o resto" vai para `.clippia/`. `tracking.md` (editado por humano) em `documentos/` faz sentido; `campaign.ics` (derivado, importado pelo usuário) também pode ficar lá. Mas falta escrever isso no AGENTS.md e no `settings/naming.yaml`, senão é a única saída da ferramenta com nome fixo no código (`"tracking.md"`, `"campaign.ics"` em `paths.py:179` e `cli.py:282`) em vez de vir do YAML.

## 6. Correções priorizadas

| # | Correção | Esforço |
|---|---|---|
| 1 | Corrigir os apelidos em `settings/campaigns.yaml` (shannon-briggs, puffco) para a raiz atual e fazer `campaign-tracking` recusar campanha resolvida em `content/` (legado = só leitura) | P |
| 2 | Tirar `--output` (ou aceitar só nome de arquivo, sem diretório) e mover os nomes `tracking.md`/`campaign.ics` para `settings/naming.yaml` | P |
| 3 | Append-only de verdade: repost = nova linha (`seq` = máx da plataforma + 1); `update` mira a linha de maior `seq` (ou `--seq`) e incrementa um contador de revisão que vira SEQUENCE; UID sem a data (ex.: `C14-tiktok-1@clippia`) para o repost não mudar a identidade de eventos antigos | M |
| 4 | `ics` com tracking vazio gera um VCALENDAR válido sem eventos (ou só um aviso), sem traceback | P |
| 5 | `validate`: offset obrigatório, `posted` não pode ter data futura, Seq consistente, rodar `generate_ics` no fim (o PRD pede); ler com `utf-8-sig`; escapar `\|` nas células | P |
| 6 | Testes em `app/tests/test_campaign_tracking.py`: round-trip do parse, add/repost/update, ICS (CRLF, 75 octetos, escape, UIDs, SEQUENCE), tracking vazio, naive datetime, BOM | M |
| 7 | Valor para a Reach: eventos derivados com VALARM ("enviar link do C14 TikTok", "checar MVR 10k em 48h", fim da campanha/pagamento), com prazos vindos de `REGRAS.md`/`campanha.json` da campanha e não fixos no código | M |
| 8 | `add` preencher `arquivos` (MP4/MD/`_fontes/`) a partir de `cortes/C##/` e título real do `.md`; documentar no AGENTS.md (§5 do PRD) e na skill clippia | P |
| 9 | Limpar os dados de teste do tracking.md/ICS da shannon-briggs (**só com OK do usuário**) | P |

**Vale um PRD próprio?** Para 1–6 e 8–9, não: são correções do PRD existente, que já especifica o comportamento certo. O item 7 (prazos e alarmes da Reach, ICS orientado a ação) **sim**, um PRD curto. Ele muda o propósito do ICS de "histórico de métricas" para "agenda de obrigações", e depende de regras que variam por campanha.

## O que depende do usuário

- Confirmar se as 18 publicações da shannon-briggs são de teste e autorizar limpar `documentos/tracking.md` e `campaign.ics` (pasta real; não mexi).
- Confirmar o layout atual das pastas para corrigir `settings/campaigns.yaml` (shannon-briggs perdeu o `campanhas/`; o puffco resolve para `content/`).
- Dizer quais prazos da Reach importam (janela para enviar o link, MVR, ciclo de pagamento) antes de virarem eventos/alarmes.
- Decidir se métricas devem continuar no SUMMARY do evento (ficam congeladas no calendário) ou só no `summary` da CLI.
