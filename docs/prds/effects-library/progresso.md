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
| P4 consolidação de assets | pendente (dry-run + OK) | GP4 | — | — |
| F1 núcleo `effects/` | **concluída** | **G1.1–G1.4 PASSAM** | factory effects + core (contract, schema, slots, registry, timebase, expr); Registry imutável + overlay nova instância; slots.json = ordem graph.py; expr.py byte-idêntico; effects importa só core (GG3); CLI funcional | 12 arquivos + 3 testes |
| F2 loudnorm | **concluída** | **G2.1–G2.3 PASSAM** | loudnorm 3 modos byte-idêntico; _loudnorm_filter removido do graph.py; audio_plan intacto | 5 arquivos + 2 testes + 3 goldens |
| F3 zoom intro | **concluída** | **G3.1–G3.3 PASSAM** | video.zoom.intro-settle@1 modifier; `duration*speed` removido do graph.py; otimização split amount==0 mantida | ver git log F3 |
| F4 áudio + sons | **concluída** | **G4.1–G4.5 PASSAM** | segment-fade, sfx.cue (synth + asset:<id>), music.bed-ducked; fx_som_desconhecido = AVISO (D13); scan-sounds comando | ver git log F4 |
| F5 B-roll | **concluída** | **G5.1–G5.4 PASSAM** | video.broll.fullscreen@1 + transition.{slide-in,settle,fade-out}@1; B-roll via Registry; golden intacto | ver git log F5 |
| F6 CLI/índice/semântica | **concluída** | **G6.1–G6.9 PASSAM** | clippia list/show/validate/index/explain-order/eval; índice compacto 1364 chars; semântica completa; schemas effects[]/effects_lock | ver git log F6 |
| F7 macros/conflitos | **concluída** | **G7.1–G7.7 PASSAM** | compose.expand; 3 macros (broll.smooth stable, punch-hit lab, interlude.ducked lab); D13 fx_som_desconhecido=ERRO (varredura 0); D14 fx_overlay_duplo=ERRO | ver git log F7 |
| F8 restante + motion | **concluída** | **G8.1–G8.6 PASSAM** | 13 efeitos vídeo + 9 motion; graph.build 22 linhas (≤40); ponte motion coerente; catálogo não mutado | ver git log F8 |
| R1 registro de aprovação | **concluída** | **GR.1–GR.7 PASSAM** | clippia clip-review; review.json preso a mp4_sha1+clip_json_sha1; --reindex; status por saída; IA não aprova (GR.7) | ver git log R1 |
| F9 intenção | **concluída** | **G9.1–G9.11 PASSAM** | triggers.py (detetores sem dado embutido); gatilhos-draft/approve/show; fx_selector 2 passos :free; swarm-fx; broll_slots usa busca.* da campanha; broll_lexico.json NÃO apagado (aguarda OK usuário) | ver git log F9 |
| F10 avaliação | **concluída** | **G10.1–G10.9 PASSAM** | eval-effects --modelo :free; engine eval.py; métricas precisão/cobertura/F1; keep rate; 0 sobreposição cego×exemplos | ver git log F10 |
| P4 consolidação de assets | **pulada** (usuário) | GP4 — não executada | dry-run + --confirm não solicitados | — |
| P5 remoção do leitor legado | **bloqueada** | GP5 — depende de P4 | assets-migrate --check ≠ 0 (P4 pulada); não pode remover leitor legado | — |

## Pendências e riscos abertos

- ~~Falhas de base fora do escopo de efeitos (`critic.py`, hashes, `transcript_health`) serão corrigidas na F0; se alguma depender de dado que não existe nesta máquina, registrar exceção no gate.~~ **Todas corrigidas na F0 (7 commits).**
- A migração P3 mexe em `C:\Users\mathe\Videos\Cortes`; **nada roda sem dry-run mostrado e confirmação explícita**. Nada é apagado.
- docs/prds/effects-library/ está untracked — não usar git clean/checkout. docs/prd/ não existe.
- Não tocar em `bruto/`, `content/`, `.clippia/`, `.llc`; não editar `settings/*.yaml` sem OK.
- `test_transcript_health` depende de dados locais em `Cortes/`; se o dado mudar novamente, atualizar expectativas do teste (não pular silenciosamente).


## Correções pós-revisão (branch feat/f7-macros-conflitos)

Achados da revisão de código corrigidos um por commit (`fix(effects): ...`), cada um com teste que falhava antes.

| # | Correção | Teste |
|---|---|---|
| 1 | `sfx.cue`/`bed-ducked` aplicam a cadeia ao `[idx:a]` do som e misturam na voz (`amix`); a trilha usa `asplit` da voz como chave do sidechain (voz comprime a trilha); cada rótulo é consumido uma vez | `test_effects_audio_graph.py` (inclui validação de sintaxe no ffmpeg) |
| 2 | `_broll_inline` devolve 2 linhas (preparo e overlay) | `test_effects_broll_inline.py` |
| 3 | `Effect.conflicts`; ids sem @versão; só dispara com alvo ATIVO; `min_gap_s` só entre instâncias; `ativos_do_clip` + `helpers._fx_conflitos` no pré-voo | `test_effects_conflitos_ativos.py` |
| 4 | `people.registro_efetivo(c)` é a fonte única de pessoas de pré-voo e render | `test_edit_pessoas_campanha.py` |
| 5/6 | `curve`->`in_curve`, `volume_linear 0.7`->`gain_db -3.1`; som padrão `synth:thud`; `compose.expand` acusa param não declarado pelo filho | `test_effects_macros_params.py`, `test_effects_macros_som.py` |
| 7 | `validar_params_macro` (fx_param, fx_param_desconhecido); `when` fora do enum; `at` do pai composto nos aninhados; Registry passa a ler `minimum`/`maximum` | `test_effects_compose_validacao.py` |
| 8 | `Effect.cost`; `core/custo.pilha` (filhos de macro, pico de overlays simultâneos) | `test_effects_custo.py` |
| 9 | `mesclar_achados` por (codigo, campo, origem, assunto) | `test_effects_mesclar.py` |
| 10 | `get_registry()`/`reset_registry()`; código morto removido | `test_effects_registry_cache.py` |

Decisões de design (não estavam no PRD; opção conservadora):

- **Identidade de achado (#9):** `valor` (par de instâncias, em conflitos) ou, em `fx_som_desconhecido`, a mensagem. Mesmo código+campo+origem sem assunto continua sendo o mesmo achado (o mais severo vence), como no contrato antigo.
- **Conflito sem tempos (#3):** `sobreposicao_temporal` sem `t0/t1` em algum lado conta como coexistência (reporta); `min_gap_s` sem tempos não reporta (não há distância a medir). `min_gap_s` mede fim de uma ao início da outra (igual a `broll_slots.spacing_s`).
- **Famoso não declarado (#4):** a campanha manda em quem conta como pessoa (`gatilhos.yaml`): `hook_findings` e o plano usam o registro efetivo. O pré-voo emite AVISO `famoso_nao_declarado` quando um famoso do registro geral é nomeado e não está nos gatilhos (a regra "famoso nomeado ganha foto" não falha em silêncio).
- **Ganho do whoosh (#5):** 0,7 linear = 20*log10(0,7) = -3,098 dB, gravado como -3,1.
- **Obrigatório ausente (#7):** `fx_param` é reportado, mas a expansão continua para o bind do filho acusar também (`fx_when_invalido`, contrato do teste existente).
- **Limitação (#8):** nenhuma receita tem bloco `effects`; `explain-order --recipe podcasts/simple/plus` imprime custo 0 (pilha legada não é listada).
- **Pendente:** `sfx_cues`/`music_bed` ainda não são produzidos por nenhuma receita/render; o host precisa passar `assets=` (AssetView com `synth:<nome>`/`asset:<id>` resolvidos) a `build`/`audio_plan` quando for ligá-los.
