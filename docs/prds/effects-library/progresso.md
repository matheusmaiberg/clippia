# Progresso — Biblioteca de efeitos (`effects/1`)

**Início:** 2026-12-07
**PRD canônico:** `docs/prds/effects-library/prd.md` (revisão 3)
**Plano/gates:** docs/prds/effects-library/{plano-implementacao,gates}.md (revisão 3; alinhados na F-1).
**Regra de execução:** uma fase por vez; Opus planeja (só leitura) → Sonnet executa → Opus revisa (só leitura) → orquestrador roda os gates. Commits semânticos por subetapa; gate da fase fecha no fim.

## Decisões do usuário (2026-12-07)

- Consolidado em docs/prds/effects-library/; docs/prd/ não existe (verificado na F-1).
- Layout de clipe **sem hífen**: `cortes/001 Título/`.
- Trilha P (layout + assets por episódio) entra depois da F0 e antes da F1; P3/P4 só com dry-run e confirmação explícita.
- Corrigir as 6 falhas de base dentro da F0, com commits separados.
- Versionar `podcasts/simple/plus-hook-first` com golden revisado.
- Commits graduais e semânticos (feat/fix/test/docs), vários por fase.

## Linha de base (antes da F-1)

`clippia --compact test` em 2026-12-07 23:00:

- 373 testes, **4 falhas + 2 erros** (exit 1).
- `test_recipe_families`: `podcasts/simple/plus-hook-first` sem `extends`.
- `test_render_snapshots`: golden de `plus-hook-first` ausente.
- `test_arquitetura`: hash de `app/prompts/moments_v1.md` desatualizado.
- `test_arquitetura`: hash de `motion/styles/_vendor/gsap.min.js` desatualizado.
- `test_swarm_replay`: `critic.aggravate` → `KeyError '-'`.
- `test_transcript_health`: episódio real `benavidez` dá `ok`, teste espera `erro` (dado local).
- Log: `.cache/clippia/test-20261207-230010.log`.

## Quadro de fases

| Fase | Status | Gate | Evidência | Commit |
|---|---|---|---|---|
| F-1 alinhamento docs | concluída | 25 checks da F-1; diff do PRD só no hífen do layout | 15db743, 6307540 |
| F0 rede de proteção | **concluída** | **G0 + G0.6 PASSAM** | 386 testes OK; golden `plus-hook-first` criado; 4 fixtures `_stress__*`; goldens `audio_plan`/`loudnorm_measured`; determinismo `graph.build`; `fortnitecreative` removido da raiz + `campanha` declarada nas de jogo; `test_recipes_sem_campanha.py` passa; `critic.aggravate` + `replay` fixtures corrigidos | a593432, 2253bd4, b5c9f1c, 0be9a56, 02ab716, 55bd148, 91e374c, d618dd1 |
| P1 porta `core.cliplayout` (leitura dupla) | **concluída** | **GP1.1-GP1.6 PASSAM** | 420 testes OK (33 novos); parser casos C01/c1/1/001/"001 Título"/abs/legado; `clipe_ambiguo` ERRO; `safe_title` edge cases; zero `c.cortes /` e `re.fullmatch C\d+` fora cliplayout (GP1.2); fixture 2 layouts nos 8 comandos; GG2 intacto | ver git log (18 arquivos + 2 novos) |
| P2 escrita nova (layout + assets) | **concluída** | **GP2.1-GP2.6 PASSAM** | 451 testes OK (30 novos: cliplayout_write, assets, download); layout novo `NNN Título/_fontes/<v>/` + `saida.json`; promoção raiz; letra única por clipe; pasta congela; asset/ep em `assets/<ep>/broll/` + manifesto + `usado_em`; 19 sons media-use + `synth:` importados; `ia_gerado: null` bloqueia | ver git log (21 arquivos + 2 novos testes) |
| P3 migração de clipes | **concluída** (3/3 campanhas) | GP3.1-GP3.10 PASSAM | david-benavidez (15 clipes, 269 arq, 32 JSONs, 12 órfãos) + Emiru/Fortnite (67 clipes, 755 arq, 0 JSONs, 68 órfãos) + shannon-briggs (0 clipes em Cortes); dry-run → --confirm por campanha; diário + rollback; nada apagado | 5c9c03c + migrações aplicadas |
| P4 consolidação de assets | **dry-run concluído (david-benavidez: 12 assets, 8 originais + 4 duplicatas; Emiru/Fortnite: 0)** | GP4 | — | — |
| F1 núcleo `effects/` | pendente | G1 | — | — |
| F2 loudnorm | pendente | G2 | — | — |
| F3 zoom intro | pendente | G3 | — | — |
| F4 áudio + sons | pendente | G4 | — | — |
| F5 B-roll | pendente | G5 | — | — |
| F6 CLI/índice/semântica | pendente | G6 | — | — |
| F7 macros/conflitos | pendente | G7 | — | — |
| F8 restante + motion | pendente | G8 | — | — |
| R1 registro de aprovação | pendente | GR | — | — |
| F9 intenção | pendente | G9 | — | — |
| F10 avaliação | pendente | G10 | — | — |
| P5 remoção do leitor legado | pendente | GP5 | — | — |

## Pendências e riscos abertos

- ~~Falhas de base fora do escopo de efeitos (`critic.py`, hashes, `transcript_health`) serão corrigidas na F0; se alguma depender de dado que não existe nesta máquina, registrar exceção no gate.~~ **Todas corrigidas na F0 (7 commits).**
- A migração P3 mexe em `C:\Users\mathe\Videos\Cortes`; **nada roda sem dry-run mostrado e confirmação explícita**. Nada é apagado.
- docs/prds/effects-library/ está untracked — não usar git clean/checkout. docs/prd/ não existe.
- Não tocar em `bruto/`, `content/`, `.clippia/`, `.llc`; não editar `settings/*.yaml` sem OK.
- `test_transcript_health` depende de dados locais em `Cortes/`; se o dado mudar novamente, atualizar expectativas do teste (não pular silenciosamente).
