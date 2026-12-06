# PRD Unificado — Reformulação Completa Clippia (ICM + Multi-Campanha + Skills + Branch Control)

**Arquivo:** `docs/prds/unified-reformulation-prd.md`  
**Status:** proposto — aguarda aprovação  
**Origem:** diagnóstico do projeto + PRD existente (`nome-prd.md`) + icm-architect + skills ffmpeg-skill/remocn/hyperframes instaladas  
**Execução:** **não implementar ainda**. Este PRD é o contrato único. Após aprovação, orquestro subagentes sequenciais.

---

## 1. Contexto Geral

Clippia é fábrica de clipes verticais (Shorts/Reels/TikTok) a partir de podcasts/streams. Hoje:

- **Código:** `app/` (CLI `clippia`, factories auto-descobertas, core, prompts, tests) — **sólido, não reescrever**
- **Config:** `settings/*.yaml` (paths, naming, campaigns) — fonte única travada
- **Campanhas ativas:** `shannon-briggs`, `financial-audit`, `puffco`, `fortnite-creative` (Emiru/UEFN), `sledgehammer` — **todas ativas**, precisam suporte a **content rewards** (novas campanhas frequentes)
- **Estrutura saída:** `C:/Users/mathe/Videos/Cortes/<influenciador>/<campanha>/` com `bruto/`, `cortes/C##/`, `transcricao/`, `documentos/`, `.clippia/`
- **Docs:** `app/ARCHITECTURE.md` (contrato vivo), `docs/planejamento/` (20+ arquivos, muitos supersedidos), `docs/estilo/`, `docs/prds/`
- **Skills instaladas:** `ffmpeg-skill`, `remocn`, `hyperframes-cli`, `hyperframes-registry`, `clip-preflight`, `clippia`, `elicitacao`, `graphify` — **subutilizadas**
- **Branches soltas:** `feat/paths-yaml-config` (HEAD mais novo), `feat/c2-naming-compliance-schemas`, `feat/llm-prepare-batch-min`, `feat/mining-coverage-variety` — **precisam merge/integração controlada**
- **Workflow:** desenvolvimento + uso simultâneo — **precisa estabilidade contínua**

---

## 2. Problemas a Resolver (consolidado)

| # | Problema | Onde dói |
|---|---|---|
| P1 | **Docs drift**: 20+ arquivos em `docs/planejamento/` supersedidos, sem estrutura navegável por agente | Onboarding, manutenção, IA não acha o que precisa |
| P2 | **Código duplicado com skills**: `app/factories/edit/` reimplementa `cut`, `caption`, `overlay`, `loudness`, `audio`, `motion/elements`, `interludes`, `advanced-papel` (HyperFrames), `sfx_bus` — que ffmpeg-skill/remocn/hyperframes já dão pronto | Manutenção, bugs, reinvenção |
| P3 | **Branches soltas sem integração**: 4 feature branches com trabalho valioso não mergiado, HEAD detached | Perda de trabalho, conflitos, incerteza |
| P4 | **Multi-campanha frágil**: `CampaignPolicy` espalhado, `GUEST_NAMES`/`DEFAULT_SPEAKERS` hardcoded (Briggs/Zach), `DoubleCoverage` vazando pra outras campanhas | Bugs cross-campanha, content rewards impossível |
| P5 | **Arquitetura reparo pendente**: PRD `nome-prd.md` fases F0-F5 não executadas | Dívida técnica, inconsistências |
| P6 | **ICM ausente**: docs não são workspace navegável (pastas numeradas, contratos, catálogos, walk test) | Agentes não operam sozinhos, humano gasta tempo caçando |
| P7 | **Dev + Use simultâneo sem guarda**: mudança no core quebra produção | Risco de quebrar clipes em andamento |

---

## 3. Objetivos (Single Source of Truth)

### 3.1 ICM Workspace para Documentação
Transformar `docs/planejamento/` em **ICM workspace** (pasta como arquitetura de agente):
- Pastas numeradas = sequência executável
- Prateleiras (shelves) = arquivos mesmo formato
- Catálogos = roteamento (`AGENTS.md`, `CONTEXT.md`, índices)
- Walk test passa: agente frio orienta, age, reporta status só lendo arquivos

### 3.2 Adapters para Skills (elimina código próprio)
Criar `app/factories/edit/adapters/` que **delegam para skills instaladas** via subprocess/MCP:
| Hoje (próprio) | Adapter → Skill |
|---|---|
| `graph.py` (filter_complex) | `render.py` ffmpeg-skill `--template`/project JSON |
| `caption.py` (ASS) | `caption.py` ffmpeg-skill (`--srt`, `--transcribe`, `--animate`) |
| `overlay.py` (logo, PIP, chromakey) | `overlay.py` ffmpeg-skill |
| `loudness.py` / `audio.py` | `loudness.py` / `audio.py` ffmpeg-skill |
| `motion/elements.py` (22 geradores papel) | remocn: Typography, Numbers, Logo Stings, Transitions, Media & Collage, Social |
| `advanced.py` (HyperFrames build) | `hyperframes-cli` (`hf render`, `hf check`, `hf preview`) + `hyperframes-registry` |
| `interludes/` (title-slam, map-hop, stat-counter, quote-torn, photo-collage) | remocn components mapeados 1:1 |
| `sfx_bus.py` | `audio.py --effects` ffmpeg-skill |
| `camera.py` | `fit.py --aspect 9:16 --fit crop` + `overlay.py --video` ffmpeg-skill |

**Regra:** Não apagar o que funciona. Adapter chama skill, `recipe.json` referencia qual tool faz cada etapa.

### 3.3 Branch Control via ICM
Estruturar branches como **ICM System Map** (nouns + verbs + impact index):
- Cada branch = `object.md` + `process.md` no System Map
- Impact index mapeia o que cada branch toca (arquivos, contratos, schemas)
- Merge gate = check automatizado (`clippia test`, `graphify update`, preflight)
- Main = pipeline estável; feature branches = stages do System Map

### 3.4 Multi-Campanha Robusta (Content Rewards)
- `CampaignPolicy` **fonte única** (centraliza F2 do PRD existente)
- `GUEST_NAMES`/`DEFAULT_SPEAKERS` **por campanha**, default vazio
- `hashtags_base`, `marcas_bloqueadas`, `falantes`, `speaker_aliases`, `cameras`, `checklist`, `marca_dagua`, `t_min`, `perfil`, `episodio_url`, `seo_foco`, `imagem_negativa_criterio`, `exige_apresentador`, `apresentador_min_share`, `peso_60s`, `sinais`, `swarm` — tudo em `.clippia/campanha.json` + `documentos/fontes.yaml` + `cameras.json`
- Nova campanha = copiar template + editar YAMLs, **sem tocar código**
- `Campaign.find` resolve por alias (`settings/campaigns.yaml`) ou sufixo, erro se ambíguo

### 3.5 Reparo Arquitetura (Fases F0-F5 do PRD existente)
Executar fases sequenciais do `nome-prd.md` **após** ICM + adapters prontos (ordem ajustada):
- F0: Baseline + validação
- F1: Reparo R1 (80/20)
- F2: Centralização C1 `CampaignPolicy` + `Campaign.config`
- F3: Centralização C2 `core.naming` + `core.compliance` + `core.schemas`
- F4: Centralização C3 `core.paths` + `settings` + CLI + factory discovery
- F5: Centralização C4 Docs + `graphify update` + `clippia test` + preflight

### 3.6 Workflow Dev + Use Estável
- **Main branch** = sempre renderizável (protegido por CI: `clippia test` + `graphify update` + preflight)
- **Feature branches** = ICM stages, merge via PR com checks obrigatórios
- **Hotfix** = branch direto de main, merge rápido
- **Experimentos** = worktree isolado (`opencode worktree_create`), não suja main
- **Produção** = clipes em andamento usam versão travada (tag/release), dev continua em main

---

## 4. Não-Objetivos

- Não reescrever `app/factories/edit`, `motion`, `agents`, `swarm`, `core`, CLI do zero
- Não novo framework / schema migration automática / pacote / cache / Campaign
- Não mover `cuts→cortes`, `.cache→.clippia`, `content`, `bruto`, `raw→bruto`, `documentos`, `identidade` (já decidido em `settings/paths.yaml`)
- Não remover `app/run.py` imediatamente (wrapper interno)
- Não renomear `app/factories/sources` sem decisão
- Não migrar `moments_v1`, GSAP sha1 congelados
- Não mudar output salvo bug
- Não sobrescrever versões `-a/-b` na raiz do clipe
- Não 100% cobertura de teste
- Não tratar regra dura documentada como problema
- Não escrever em `bruto`, `content`, `.llc`, `.clippia`, `graphify-out`
- Não flag de output CLI (`--out`, `--dir`)
- Não `--campaign` caminho absoluto ou `..`
- Não apagar arquivos sem confirmação
- Não assumir campanha silenciosamente
- Não implementar proposta `momento`/`moments.json` base (§11 PRD antigo) sem OK explícito

---

## 5. Requisitos Funcionais (RF)

| ID | Requisito | Fase | Origem |
|---|---|---|---|
| RF-ICM-01 | `docs/planejamento/` reestruturado como ICM workspace: `00_contexto/`, `01_extracao/`, `02_exportacao/`, `03_estilo/`, `04_edicao/`, `05_interludios/`, `06_swarm/`, `07_avancado/`, `08_ferramentas/`, `_archive/`, `_tools/` | ICM-1 | Novo |
| RF-ICM-02 | Cada pasta `0X_` tem `CONTEXT.md` (inputs, processo, outputs, check); `AGENTS.md` raiz roteia; `links.py`/`viz.py` passam | ICM-1 | icm-architect |
| RF-ICM-03 | System Map para branches: `objects/`, `verbs/`, `impact-index.md`; cada branch mapeado; merge gate automatizado | ICM-2 | Novo |
| RF-ADP-01 | `app/factories/edit/adapters/` com wrappers para ffmpeg-skill (`cut`, `caption`, `overlay`, `loudness`, `audio`, `fit`, `render`, `export`, `sync`, `seams`) | ADPT-1 | Novo |
| RF-ADP-02 | `app/factories/edit/adapters/remocn/` mapeia interludes/motion → componentes remocn (Typography, Numbers, Logo Stings, Transitions, Media & Collage, Social, Product Scenes) | ADPT-2 | Novo |
| RF-ADP-03 | `app/factories/edit/adapters/hyperframes/` delega `hf render/check/preview` + registry blocks | ADPT-3 | Novo |
| RF-ADP-04 | `recipe.json` ganha campo `engine: "ffmpeg-skill" | "remocn" | "hyperframes" | "internal"` por etapa; motor interno só para legacy | ADPT-1..3 | Novo |
| RF-CMP-01 | `CampaignPolicy` classe única em `app/core/policy.py`; `campaign_cfg.py` vira casca compat; `FilePolicy` lê `.clippia/campanha.json` + `documentos/` + `cameras.json` | F2 | PRD existente |
| RF-CMP-02 | `GUEST_NAMES`/`DEFAULT_SPEAKERS` removidos do código; `CampaignPolicy.falantes`/`speaker_aliases`/`cameras` dão identidade; `gancho_sem_sujeito` só AVISO | F2/F3 | PRD existente §15 |
| RF-CMP-03 | `hashtags_base`, `marcas_bloqueadas`, `checklist`, `marca_dagua`, `t_min`, `perfil`, `episodio_url`, `seo_foco`, `imagem_negativa_criterio`, `exige_apresentador`, `apresentador_min_share`, `peso_60s`, `sinais`, `swarm` — tudo em `CampaignPolicy` | F2 | PRD existente |
| RF-CMP-04 | Nova campanha = `clippia campaign-new <alias> --influenciador <nome>` cria pasta + templates YAML/JSON; sem tocar código | CMP-1 | Novo |
| RF-BRN-01 | Branches atuais (`feat/paths-yaml-config`, `feat/c2-naming-compliance-schemas`, `feat/llm-prepare-batch-min`, `feat/mining-coverage-variety`) integradas via System Map ICM; merge sequencial com checks | BRN-1 | Novo |
| RF-BRN-02 | `main` protegido: CI roda `clippia test`, `graphify update .`, `clippia render --preflight-only` em clipe smoke; falha = block merge | BRN-2 | Novo |
| RF-DEV-01 | Worktree para experimentos (`opencode worktree_create`); `main` sempre estável; tags de release para produção | DEV-1 | Novo |
| RF-ARC-01..24 | Fases F0-F5 do PRD `nome-prd.md` executadas **após** ICM + Adapters (ordem: F0→F1→F2→F3→F4→F5) | ARC-1..5 | PRD existente |

---

## 6. Requisitos Não-Funcionais

| Categoria | Requisito |
|---|---|
| **Segurança** | `bruto/`, `content/`, `.llc`, `.clippia/`, `graphify-out/` — só leitura; escrita atômica (`.tmp`+rename); segredos só env var (`.env`, `OPENROUTER_API_KEY`), nunca log/cache |
| **Determinismo** | Contratos versionados (`units/1`, `moments/1`, `clip/1`, `recipe/1`, `clipscore/1`, `errors/1`, `split_cards/1`, `interludes/1`, `fit/1`, `creator/1`, `swarm/1`, `routing/1`, `visual_plan/1`, `motion/1`, `overlay/1`); cache por sha1; `moments_v1.md` sha1 congelado |
| **Performance** | `lru_cache` + `reload()` em `core.settings`/`core.paths`; `core.stage` cache; `llm_cache`/`prompt_store`; `CATALOG` motion; `--compact`/`--json` CLI; ffmpeg-skill `cut`/`render` otimizados |
| **Manutenibilidade** | Camadas `cli → factories → core` (guardado por `test_arquitetura.py`); factory = pasta com `factory.json` + `cli.py` + código; adapters isolam skills externas |
| **UX** | `clippia` comando único; `--help` descobre tudo; `--compact`/`--json`; `/clip-preflight` obrigatório antes de render; `clip-audit`/`clip-score` pós-render |
| **Compatibilidade** | `app/run.py` wrapper interno mantido; `moments/1` + `moments/2` coexistem; `C##` id julgamento cego intacto; `naming` via `core.naming` + `settings/naming.yaml`; legacy `content/` read-only |
| **Honestidade** | Não dizer `clippia test`/`graphify update` sem rodar; pendências explicitas; `/clip-preflight` roda de verdade; `graphify query` antes de grep |

---

## 7. Fases de Execução (Sequenciais, Subagentes)

> **Regra:** Eu (orquestrador) **não toco no código**. Cada fase = subagente `general` com prompt completo. Fase N só inicia após Fase N-1 **verificada** (`clippia test`, checks específicos, walk test ICM).

### Fase ICM-1: Documentação → ICM Workspace (2-3 subagentes)
1. **Subagente A**: Inventário completo `docs/planejamento/` + `docs/estilo/` + `docs/prds/` → classifica cada arquivo (Catalog/Contract/Factory/Product/Dead) — **só leitura**
2. **Subagente B**: Propõe árvore ICM target + migration map (old→new, role, referrers) — **apresenta para aprovação**
3. **Subagente C** (após aprovação): Migra (copy→verify→remove), escreve `CONTEXT.md` por stage, `AGENTS.md` raiz, `_tools/links.py`/`viz.py`/`index.py`, roda walk test

### Fase ICM-2: Branch Control → System Map (1-2 subagentes)
1. **Subagente D**: Analisa 4 branches (`git diff main..branch`, arquivos tocados, contratos afetados) → cria `docs/planejamento/09_branches/System Map/` com `objects/`, `verbs/`, `impact-index.md`
2. **Subagente E**: Define merge sequence + gates; cria CI workflow (GitHub Actions) com `clippia test`, `graphify update`, preflight smoke

### Fase ADPT-1: Adapters ffmpeg-skill (2-3 subagentes)
1. **Subagente F**: Cria `app/factories/edit/adapters/ffmpeg_skill.py` wrappers (`cut`, `caption`, `overlay`, `loudness`, `audio`, `fit`, `render`, `export`, `sync`, `seams`) — usa `subprocess` para `~/.claude/skills/ffmpeg-skill/scripts/*.py`
2. **Subagente G**: Atualiza `recipe.json` das receitas existentes (`podcasts/standard`, `split`, `split-cards`, `split-video`, `standard-interludes`, `gaming/split-uefn`) para usar `engine: "ffmpeg-skill"` nas etapas correspondentes
3. **Subagente H**: Testes de paridade — roda `clippia render` em clipes golden (C14, C23, C02) com adapters; compara MP4 (SSIM), loudness, duração; **não sobrescreve originais**

### Fase ADPT-2: Adapters remocn (2-3 subagentes)
1. **Subagente I**: Mapeia cada tipo interlude/motion → componente remocn (lê `https://remocn.dev/llms-components.txt` + docs `.md` por componente)
2. **Subagente J**: Cria `app/factories/edit/adapters/remocn/` com factories que geram componente Remotion (`.tsx`) a partir de `interludes/1` + `motion/elements` params
3. **Subagente K**: Integra no `render.py` via `hyperframes-cli` (remocn compila para Remotion → HyperFrames → WebM); testa C14 `split-cards`, C23 `advanced-papel`

### Fase ADPT-3: Adapters hyperframes (1 subagente)
1. **Subagente L**: `app/factories/edit/adapters/hyperframes.py` delega `hf render/check/preview` + usa `hyperframes-registry` blocks; atualiza `advanced.py` para usar adapter

### Fase CMP-1: Multi-Campanha Template + CLI (1 subagente)
1. **Subagente M**: `clippia campaign-new` command (factory nova `app/factories/campaign/`); templates: `.clippia/campanha.json`, `documentos/REGRAS.md`, `documentos/fontes.yaml`, `cameras/cameras.json`, `settings/campaigns.yaml` entry; validação `Campaign.find` único

### Fase BRN-1: Branch Integration (sequencial, 1 subagente por branch)
1. **Subagente N1**: `feat/paths-yaml-config` → merge (já tem `ea1aabc` mais novo que main)
2. **Subagente N2**: `feat/c2-naming-compliance-schemas`
3. **Subagente N3**: `feat/llm-prepare-batch-min`
4. **Subagente N4**: `feat/mining-coverage-variety`
> Cada: aplica patches, roda `clippia test`, `graphify update`, preflight smoke, merge se passa

### Fase ARC-1..5: Reparo Arquitetura (F0-F5 PRD existente)
> **Ordem ajustada:** Executar **após** ICM + Adapters + Branches + Multi-Campanha prontos (base estável)
1. **Subagente O0**: F0 — Baseline `clippia test`, `/clip-preflight`, revisor só-leitura
2. **Subagente O1**: F1 — Reparo R1 (80/20)
3. **Subagente O2**: F2 — Centralização C1 `CampaignPolicy` + `Campaign.config`
4. **Subagente O3**: F3 — Centralização C2 `core.naming` + `core.compliance` + `core.schemas`
5. **Subagente O4**: F4 — Centralização C3 `core.paths` + `settings` + CLI + factory discovery
6. **Subagente O5**: F5 — Centralização C4 Docs + `graphify update` + `clippia test` + preflight

### Fase DEV-1: Workflow Dev+Use (1 subagente)
1. **Subagente P**: Configura GitHub Actions CI (main protection), worktree script, release tags, documenta em `docs/planejamento/10_workflow/CONTEXT.md`

---

## 8. Critérios de Aceitação (Definition of Done)

### ICM Docs
- [ ] `docs/planejamento/` passa `python _tools/links.py --graph` (0 broken links)
- [ ] `viz.html` mostra grafo navegável; `AGENTS.md` raiz responde "onde vou para X" em ≤2 reads
- [ ] Cada `0X_/CONTEXT.md` nomeia inputs/outputs/check exatos; walk test passa
- [ ] `_archive/` contém só supersedidos; `_tools/` tem scripts icm-architect

### Adapters
- [ ] `clippia render --spec cuts/C14/_fontes/clip-a.json --recipe podcasts/split-cards --version a` via adapters produz MP4 **idêntico (SSIM 1.0)** ao golden atual
- [ ] `clippia render --spec cuts/C23/_fontes/clip-a.json --recipe podcasts/advanced-papel --version a` via adapters produz MP4 SSIM ≥0.99 vs golden
- [ ] `clippia render --spec cuts/C02/_fontes/clip-a.json --recipe gaming/split-uefn --version a` via adapters passa preflight (0 ERRO)
- [ ] Nenhum código em `app/factories/edit/` chama `ffmpeg` direto para etapas cobertas por adapters (grep `ffmpeg`/`filter_complex` só em adapters)

### Branch Control
- [ ] System Map em `docs/planejamento/09_branches/` mapeia 4 branches atuais
- [ ] CI workflow roda em PR: `clippia test` (202+ testes), `graphify update .`, `clippia render --preflight-only` smoke
- [ ] Branches integradas sequencialmente; main limpo

### Multi-Campanha
- [ ] `clippia campaign-new content-rewards --influenciador "NovoCriador"` cria estrutura completa válida
- [ ] `CampaignPolicy` carrega `falantes`, `speaker_aliases`, `hashtags_base`, `marcas_bloqueadas`, `t_min`, `perfil`, `episodio_url`, `seo_foco`, `imagem_negativa_criterio`, `exige_apresentador`, `apresentador_min_share`, `peso_60s`, `sinais`, `swarm` — **zero hardcoded**
- [ ] `GUEST_NAMES`/`DEFAULT_SPEAKERS` removidos de `preflight.py`/`scorecard.py`; testes passam
- [ ] 5 campanhas atuais + 1 nova funcionam sem tocar código

### Reparo Arquitetura (F0-F5)
- [ ] `clippia test` 202+ verdes
- [ ] `graphify update .` roda sem erro; `graphify-out/graph.json` atualizado
- [ ] `clippia render --preflight-only` em clipes de 3 campanhas: 0 ERRO
- [ ] `/clip-preflight` roda e valida 7 perguntas espectador frio
- [ ] `clip-audit`/`clip-score` geram relatórios válidos
- [ ] `app/ARCHITECTURE.md` reflete contrato atual (sem histórico, sem `Ainda não feito`)
- [ ] `AGENTS.md`/`CLAUDE.md` enxutos, roteiam corretamente

### Workflow Dev+Use
- [ ] Main branch protegido (CI required)
- [ ] `opencode worktree_create experimento` isola dev
- [ ] Release tags (`v1.0.0-clippia`) travam versão para produção
- [ ] Documentado em `docs/planejamento/10_workflow/`

---

## 9. Riscos + Mitigação

| Risco | Probabilidade | Impacto | Mitigação |
|---|---|---|---|
| Adapters quebram paridade (SSIM < 0.99) | Média | Alto | Testes de paridade obrigatórios por clipe golden; fallback `engine: "internal"` no recipe se falhar |
| Branch merge conflita com adapters/ICM | Alta | Médio | Merge branches **antes** de adapters (Fase BRN-1 antes de ADPT-*) ou rebase em main pós-ICM |
| `CampaignPolicy` quebra swarm/motion/preflight | Média | Alto | F2 do PRD existente já mapeia todos consumidores; testes `test_campaign_policy`, `test_parts`, `test_scorecard_cards`, `test_editing` |
| ICM walk test falha (links quebrados) | Baixa | Médio | `links.py --graph` roda em cada subagente ICM; corrige antes de avançar |
| Dev+Use: main instável durante reparo | Média | Alto | Fases ARC só **após** ICM+Adapters+Branches+CMP prontos; main protegido por CI desde Fase BRN-2 |
| Content rewards: campanha nova expõe bug | Baixa | Médio | Template `campaign-new` valida campos obrigatórios; `Campaign.find` erro se ambíguo |
| Skills externas mudam API | Baixa | Médio | Adapters isolam; `recipe.json` versiona `engine`; skills em `~/.claude/skills/` versionadas |

---

## 10. Comandos Envolvidos (Referência)

```bash
# ICM
python docs/planejamento/_tools/links.py --graph
python docs/planejamento/_tools/viz.py
python docs/planejamento/_tools/index.py

# Adapters (exemplos)
python ~/.claude/skills/ffmpeg-skill/scripts/cut.py in.mp4 --start 1:20 --end 2:05 -o out.mp4
python ~/.claude/skills/ffmpeg-skill/scripts/caption.py in.mp4 --transcribe --animate pop --karaoke -o out.mp4
python ~/.claude/skills/ffmpeg-skill/scripts/render.py --template reels in.mp4 --cues cues.txt -o out.mp4
python ~/.claude/skills/hyperframes-cli/scripts/hf.py render project.hf --format webm
python ~/.claude/skills/remocn/scripts/remocn.py add @remocn/title-slam

# Clippia
clippia test
clippia transcribe --campaign shannon-briggs --episode ep1
clippia units --campaign shannon-briggs --episode ep1
clippia find --campaign shannon-briggs --episode ep1 --method heuristic
clippia clip --campaign shannon-briggs --moment m001 --run 2026-12-01_swarm --recipe podcasts/split-cards --version a
clippia render --spec cuts/C14/_fontes/clip-a.json --recipe podcasts/split-cards --version a --preflight-only
clippia clip-audit --campaign shannon-briggs --clip C14
clippia clip-score --campaign shannon-briggs --clip C14 --recipe split-cards
clippia campaign-new content-rewards --influenciador "NovoCriador"
clippia swarm-run --campaign shannon-briggs --episode ep1
clippia graphify update .
```

---

## 11. Aprovação e Início

**Próximo passo:** Você aprova este PRD (ou pede ajustes). Após aprovação, eu **orquestro subagentes sequenciais** começando pela **Fase ICM-1 (Subagente A: inventário docs)**.

Cada subagente recebe:
- Este PRD completo
- Contexto do projeto (já carregado)
- Prompt específico da fase
- Critério de parada (verificação obrigatória antes de passar à próxima)

**Eu não toco no código.** Só orquestro, valido checks, reporto status.

---

**Aprova este PRD para iniciar Fase ICM-1?**