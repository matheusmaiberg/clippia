# PRD — Campaign Clip Tracking & Publishing Registry

**Arquivo:** `docs/prds/campaign-tracking-prd.md`  
**Status:** aprovado — pronto para implementação  
**Objetivo:** Rastrear por campanha onde cada clipe foi postado, métricas de performance, e gerar visão geral (ICS) da campanha.

---

## 1. Contexto

Hoje não há registro centralizado de:
- Onde cada clipe (C##) foi publicado (TikTok, Reels, Shorts, X, Facebook)
- Métricas por plataforma (views, earnings, RPM)
- Links para os arquivos editados/pastas
- Visão geral consolidada da campanha

Precisa de: **arquivo markdown por campanha** (fonte única), referenciado no `AGENTS.md`, que:
- Seja legível por humano e parseável por IA
- Tenha links para `_fontes/`, MP4s, pastas
- Gere **ICS (iCalendar)** com visão geral da campanha (datas de post, métricas)
- Suporte atualização incremental (append-only)

---

## 2. Estrutura do Arquivo de Tracking

**Local:** `C:/Users/mathe/Videos/Cortes/<influenciador>/<campanha>/documentos/tracking.md`

**Formato:** Markdown + YAML front-matter global + seções por clipe (C##) com tabelas de métricas por plataforma.

### 2.1 Front-matter Global (topo do arquivo)
```yaml
---
campanha: "shannon-briggs"
influenciador: "Double Coverage"
criado_em: "2026-12-05"
atualizado_em: "2026-12-05"
versao: 1
pasta_base: "C:/Users/mathe/Videos/Cortes/Double Coverage/shannon-briggs"
cortes_pasta: "cortes"
fontes_pasta: "documentos/_fontes"
rpm_defaults:
  tiktok: 2.0
  instagram: 2.0
  youtube: 2.0
  x: 2.0
  facebook: 2.0
earnings_min: 20
earnings_max: 500
timezone_default: "America/Sao_Paulo"
---
```

### 2.2 Entrada por Clipe (uma seção por C##)
```markdown
## C14 — "Don't Steal My Egg" (split-cards-a)

**Momento:** m001 (run 2026-12-01_swarm)  
**Descrição:** Briggs reage a roubo de ovo, gancho "DON'T STEAL MY EGG", 24.2s  
**Arquivos:**
- MP4: `cortes/C14/split-cards-a.mp4`
- MD: `cortes/C14/split-cards-a.md`
- Fontes: `cortes/C14/_fontes/clip-a.json`, `clip-a.recipe.json`, `preflight.md`, `split-cards.score.json`
- Clip JSON: `cortes/C14/_fontes/clip-a.json`

**Publicações:**

| Plataforma | Status | URL Post | Data/Hora Post (ISO 8601) | Views | Earnings (USD) | Seq | Cloud URL | Obs |
|---|---|---|---|---|---|---|---|---|
| TikTok | posted | https://tiktok.com/@user/video/123 | 2026-12-03T22:00-03:00 | 15400 | 30.80 | 1 | https://drive.google.com/... | |
| Instagram Reels | scheduled | https://instagram.com/reel/abc | 2026-12-05T10:00-03:00 | 0 | 0.00 | 1 | | Agendado 10h |
| YouTube Shorts | planned | — | — | 0 | 0.00 | 0 | | |
| X (Twitter) | planned | — | — | 0 | 0.00 | 0 | | |
| Facebook Reels | planned | — | — | 0 | 0.00 | 0 | | Aguardando aprovação |

**Métricas Agregadas:**
- Total Views: 15,400
- Total Earnings: $30.80
- Melhor Plataforma: TikTok (15.4K views)
- Última atualização: 2026-12-05T14:30:00-03:00
```

**Colunas da tabela (ordem fixa):**
1. `Plataforma` — `tiktok`, `instagram`, `youtube`, `x`, `facebook`
2. `Status` — `posted`, `scheduled`, `planned` (apenas 3 valores)
3. `URL Post` — link do post (obrigatório se `posted`/`scheduled`)
4. `Data/Hora Post (ISO 8601)` — ex: `2026-12-03T22:00-03:00` (com offset TZ)
5. `Views` — inteiro
6. `Earnings (USD)` — float com 2 casas
7. `Seq` — inteiro (sequence para UID único; 1 = primeiro post, 2+ = repost)
8. `Cloud URL` — opcional (Google Drive, Dropbox, etc.); substitui `file://`
9. `Obs` — texto livre

### 2.3 Status Possíveis (apenas 3)
- `posted` — link vivo, métricas reais, `Seq >= 1`
- `scheduled` — data/hora definida, ainda não publicado, `Seq >= 1`
- `planned` — planejado, sem data/hora, `Seq = 0`

> `repost` e `removed` são tratados via `Seq > 1` e status `planned` com `Obs: "removed"`. Não há status separados.

---

## 3. Comandos CLI (factory `campaign`)

```bash
# Inicializar tracking da campanha (cria tracking.md se não existe)
clippia campaign-tracking init --campaign shannon-briggs

# Adicionar publicação (requer --time e --tz para posted/scheduled)
clippia campaign-tracking add --campaign shannon-briggs --clip C14 \
  --platform tiktok --status posted \
  --url "https://tiktok.com/@user/video/123" \
  --datetime "2026-12-03T22:00" --tz "America/Sao_Paulo" \
  --views 15400 --earnings 30.80 \
  --cloud-url "https://drive.google.com/..."

# Atualizar métricas (incrementa SEQUENCE no ICS)
clippia campaign-tracking update --campaign shannon-briggs --clip C14 \
  --platform tiktok --views 18200 --earnings 36.40

# Repost (nova linha com Seq+1)
clippia campaign-tracking add --campaign shannon-briggs --clip C14 \
  --platform tiktok --status posted \
  --url "https://tiktok.com/@user/video/456" \
  --datetime "2026-12-10T20:00" --tz "America/Sao_Paulo" \
  --views 5200 --earnings 10.40

# Gerar visão geral ICS (calendário + métricas) — valida com icalendar
clippia campaign-tracking ics --campaign shannon-briggs --output campaign.ics

# Validar tracking.md + ICS gerado
clippia campaign-tracking validate --campaign shannon-briggs

# Resumo da campanha no terminal
clippia campaign-tracking summary --campaign shannon-briggs

# Listar clipes sem postagem em alguma plataforma (varre cortes/C##/)
clippia campaign-tracking missing --campaign shannon-briggs --platform tiktok
```

---

## 4. Geração de ICS (iCalendar)

**Saída:** `campaign.ics` — importa no Google Calendar, Outlook, Apple Calendar.

**Regras de Geração (RFC 5545 compliant):**

| Campo | Valor | Notas |
|---|---|---|
| `UID` | `C{clip}-{platform}-{date}-{seq}@clippia` | Ex: `C14-tiktok-20261203-1@clippia`; `date` = data local (YYYYMMDD) |
| `DTSTAMP` | Agora (UTC) | Momento da geração do ICS |
| `DTSTART` | Data/hora do post (UTC convertido do ISO 8601 local) | Ex: `20261204T010000Z` (22:00 BRT = 01:00 UTC) |
| `DTEND` | `DTSTART + 15 minutos` | Bloco curto de postagem |
| `TRANSP` | `TRANSPARENT` | Evento instantâneo, não ocupa horário |
| `SEQUENCE` | `Seq - 1` | 0 = primeiro post, 1+ = repost/update; **incrementa no `update`** |
| `SUMMARY` | `[C14] TikTok — 15.4K views — $30.80` | Clip + plataforma + views + earnings |
| `DESCRIPTION` | Multi-linha: clip, momento, plataforma, views, earnings, RPM, cloud_url, post_url | Sem `file://`; usa `cloud_url` se houver |
| `URL` | Link do post | Obrigatório se `posted`/`scheduled` |
| `CATEGORIES` | Plataforma (TIKTOK, INSTAGRAM, YOUTUBE, X, FACEBOOK) | Padrão RFC; calendários podem ignorar |
| `STATUS` | `CONFIRMED` (posted/scheduled) ou `TENTATIVE` (planned) | |

**Exemplo evento completo:**
```ics
BEGIN:VEVENT
UID:C14-tiktok-20261203-1@clippia
DTSTAMP:20261205T173000Z
DTSTART:20261204T010000Z
DTEND:20261204T011500Z
TRANSP:TRANSPARENT
SEQUENCE:0
SUMMARY:[C14] TikTok — 15.4K views — $30.80
DESCRIPTION:Clipe: C14 (split-cards-a)\nMomento: m001\nPlataforma: TikTok\nViews: 15,400\nEarnings: $30.80\nRPM: $2.00/1K\nCloud URL: https://drive.google.com/...\nPost: https://tiktok.com/@user/video/123
URL:https://tiktok.com/@user/video/123
CATEGORIES:TIKTOK
STATUS:CONFIRMED
END:VEVENT
```

**Eventos extras:**
- `Campanha Iniciada` — no primeiro post de qualquer plataforma (`DTSTART` = data do post)
- `Meta Mensal` — **pós-MVP** (configurável em `campaign.json`: `monthly_goal: { day: 1, views: 100000 }`)

---

## 5. Integração com AGENTS.md

Adicionar no `AGENTS.md` (raiz do projeto):
```markdown
## Campanha Tracking
| Ação | Comando |
|---|---|
| Ver tracking de campanha | `clippia campaign-tracking summary --campaign <nome>` |
| Adicionar postagem | `clippia campaign-tracking add --campaign <nome> --clip C## --platform tiktok --status posted --datetime "2026-12-03T22:00" --tz "America/Sao_Paulo" --views 15400 --earnings 30.80` |
| Atualizar métricas | `clippia campaign-tracking update --campaign <nome> --clip C## --platform tiktok --views 18200` |
| Gerar ICS (validado) | `clippia campaign-tracking ics --campaign <nome> --output campaign.ics` |
| Validar tracking + ICS | `clippia campaign-tracking validate --campaign <nome>` |
| Ver clipes faltando | `clippia campaign-tracking missing --campaign <nome> --platform tiktok` |
| Arquivo tracking | `<campanha>/documentos/tracking.md` |
```

---

## 6. Factory Nova: `app/factories/campaign/`

```
app/factories/campaign/
├── factory.json          # schema factory/1, comandos: tracking, ics, summary, missing, validate
├── cli.py                # register(sub) + cmd_init, cmd_add, cmd_update, cmd_ics, cmd_summary, cmd_missing, cmd_validate
├── tracking.py           # TrackingFile (load/save/add/update/validate), parse markdown, atomic write
├── ics_generator.py      # generate_ics(tracking_data) -> str (valida com icalendar)
├── models.py             # ClipEntry, PlatformPost, CampaignSummary (dataclasses)
└── clip_registry.py      # scan_cortes() -> list[C##] para comando missing
```

**Contratos:**
- `tracking/1` — estrutura do tracking.md (front-matter + seções C## + tabelas)
- `ics/1` — saída ICS válida (RFC 5545)

---

## 7. Regras de Negócio

1. **Append-only**: tracking.md nunca apaga histórico; atualiza métricas in-place; repost = nova linha com `Seq+1`
2. **Uma fonte única**: tracking.md é a verdade; ICS é derivado (gerado sob demanda)
3. **Paths relativos**: links para MP4/MD/_fontes usam paths relativos à pasta da campanha
4. **Timezone**: `--tz` obrigatório no `add` para `posted`/`scheduled`; default vem do `timezone_default` no front-matter global (`America/Sao_Paulo`)
5. **RPM padrão por plataforma** (single source: front-matter global `rpm_defaults`):
   - TikTok: $2/1K (min $20, max $500)
   - Instagram: $2/1K (min $20, max $500)
   - YouTube: $2/1K (min $20, max $500)
   - X: $2/1K (min $20, max $500)
   - Facebook: $2/1K (min $20, max $500)
6. **Validação** (`validate` command):
   - Front-matter global presente e schema válido
   - Todas as seções C## têm pelo menos uma plataforma com status
   - URLs válidas (se status `posted`/`scheduled`)
   - Data/hora ISO 8601 com offset (ex: `2026-12-03T22:00-03:00`)
   - Métricas numéricas coerentes (views >= 0, earnings >= 0)
   - `Seq` consistente (1 para primeiro post, +1 por repost)
   - ICS gerado passa validação `icalendar` (RFC 5545)
7. **Atomic write**: `TrackingFile.save()` usa `core.atomicio.write_text` (`.tmp` + rename)
8. **Clip registry para `missing`**: varre `cortes/C##/` (padrão `C\d+`) — não depende de tracking.md

---

## 8. Critérios de Aceitação

- [ ] `clippia campaign-tracking init` cria tracking.md com front-matter correto (inclui `rpm_defaults`, `timezone_default`)
- [ ] `add` exige `--datetime` e `--tz` para `posted`/`scheduled`; armazena ISO 8601 com offset
- [ ] `add` para `planned` não exige `--datetime`/`--tz`; `Seq = 0`
- [ ] `update` modifica métricas e **incrementa SEQUENCE** no ICS gerado
- [ ] `summary` mostra totais por plataforma e campanha (views, earnings, melhor plataforma)
- [ ] `ics` gera arquivo .ics válido (importa no Google Calendar sem erro; valida com `icalendar`)
- [ ] `validate` checa tracking.md + ICS gerado; exit 0 se tudo ok
- [ ] `missing` lista clipes (varrendo `cortes/C##/`) sem postagem na plataforma
- [ ] Tracking.md é legível por humano e parseável por script (markdown-it-py + table extension)
- [ ] Links para arquivos locais usam paths relativos; `cloud_url` opcional substitui `file://`
- [ ] Integração com `Campaign.find` (usa `settings/campaigns.yaml` aliases) + `Campaign.tracking_path` property
- [ ] Atomic write confirmado (`.tmp` + rename via `core.atomicio`)

---

## 9. Próximos Passos (Implementação)

### Fase CMP-1A: Core Tracking
1. `app/factories/campaign/models.py` — dataclasses `ClipEntry`, `PlatformPost`, `CampaignSummary`, `GlobalConfig`
2. `app/factories/campaign/tracking.py` — `TrackingFile` class: load/save/add/update/validate, parse markdown (markdown-it-py), atomic write
3. `app/core/paths.py` — add `Campaign.tracking_path` property
4. `app/factories/campaign/factory.json` — schema `factory/1`, comandos declarados

### Fase CMP-1B: CLI MVP
5. `app/factories/campaign/cli.py` — `register(sub)` + `cmd_init`, `cmd_add`, `cmd_update`, `cmd_validate`
6. Testes: `init` → `add` C14 TikTok posted → `validate` → `summary`

### Fase CMP-1C: ICS Generator
7. `app/factories/campaign/ics_generator.py` — `generate_ics()` com UID+seq, DTSTART/DTEND(15min), TRANSPARENT, SEQUENCE, TZ-aware, validação `icalendar.Calendar.from_ical()`
8. `cli.py` — `cmd_ics`, `cmd_summary`, `cmd_missing` (usa `clip_registry.scan_cortes()`)
9. Teste: `ics` → import Google Calendar → verifica tempo, métricas, SEQUENCE

### Fase CMP-1D: Integração & Docs
10. `settings/campaigns.yaml` — já existe, apenas usa
11. `AGENTS.md` (raiz) — adiciona seção Campaign Tracking
12. `docs/prds/campaign-tracking-prd.md` — já atualizado (este arquivo)
13. Teste E2E: campanha `shannon-briggs` completa (C01-C14+)

---

## 10. YAGNI (Fora do MVP)

| Item | Por Quê |
|------|---------|
| Status `repost`, `removed` | Tratados via `Seq > 1` e `Obs: "removed"` |
| Evento "Meta Mensal" no ICS | Pós-MVP; requer config em `campaign.json` |
| `CATEGORIES` customizadas | Não padrão RFC; calendários não filtram confiavelmente |
| `file://` links | Só funciona no mesmo Windows; usar `cloud_url` opcional |
| RPM min/max por linha na tabela | Duplicação; vem do front-matter global `rpm_defaults` |
| `versao` > 1 no front-matter | `versao: 1` basta; migração futura fará bump |
| Descrição + momento duplicados | Já existem em `cortes/C##/_fontes/clip-a.json` e `.md` |
| `cloud_url` obrigatório | Opcional; muitos clipes não têm cloud sync ainda |

---

**PRD Atualizado e Aprovado para Implementação.**  
Iniciando Fase CMP-1A com subagentes sequenciais.