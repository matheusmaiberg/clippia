# Revisão independente das correções pós-revisão (2026-12-08)

Revisor: Opus, só leitura, sobre o HEAD 3381e5e da branch `feat/f7-macros-conflitos` (agora integrada em `main`, merge 48b7df6). Medições com ffmpeg em sinal sintético; scripts em `scratchpad/rev/` (`audio_check.py`, `conf_check.py`, `real_specs.py`; não versionados).

Nada abaixo afeta clipes reais hoje: nenhuma receita usa `effects`, `sfx_cues` ou `music_bed`. Os golden não mudaram e a revisão rodou 287 testes com `Effect.build` instrumentado: 0 achados de min/max.

## Veredito por ponto
| # | Veredito | Resumo |
|---|---|---|
| 1 | OK no grafo; bug de unidade no ducking | Cue entra em 2,50 s com 0,5×10^(−6/20); voz intacta; a voz comprime a trilha. Mas `sidechaincompress` recebe `attack=0.150:release=0.300` e o ffmpeg lê em **ms**: distorção medida. Legado usa `attack=15:release=450`. `duck_db` é ignorado. |
| 2 | OK | Fallback devolve 2 linhas; ffmpeg real OK. |
| 3 | Resolve em parte | Falsos negativos: punch-hit sob `macro.broll.smooth` (caso C) e `video.zoom.punch-in` atômico em t0 dentro do B-roll (caso D). Provável falso positivo: interlúdio + `motion.title-slam` avulso (`fx_overlay_duplo`, caso G). |
| 4 | OK com ressalva | Fonte única OK. Risco: `gatilhos.yaml` só com o convidado faz famosos não declarados perderem a foto, e vira só AVISO (contraria AGENTS.md). |
| 5/6 | OK com ressalva | Conta de −3,1 dB confere. `synth:thud` só passa na checagem estática: nenhum caminho de produção resolve `synth:<nome>` em arquivo; `build()` real não passa `assets`, então `sfx_cues` hoje dá SystemExit. Default de `whoosh_sound` é um *thud*. |
| 7 | OK com ressalva | Varredura de 295 receitas/clips: 0 violações dos limites agora estritos. Lacuna: `type` de interlúdio (`x-enum-from`) não é validado. |
| 8 | Dobro corrigido; janela pontual falha | Efeito só com `t0` gera janela (t0,t0): 4 B-rolls no mesmo t0 dão pico 0, sem AVISO. |
| 9 | OK | ERRO ainda vence AVISO. n instâncias geram n(n−1)/2 pares (ruído). |
| 10 | OK | Cache por processo; remoções eram mesmo código morto. |

## Achados novos (fase H0)
1. **ALTA (latente)** — unidade do ducking: `lib/audio/music/bed-ducked/build.py` e o bloco `music_bed` de `graph.py::_audio_tail` passam segundos onde o ffmpeg espera ms (`attack_s*1000`); ligar `duck_db`; `start_s` declarado `x-tempo: final` mas usa `atrim`.
2. **ALTA (latente)** — `conflicts.ativos_do_clip` engole falha de expansão: monta o schema só com params que têm default e descarta os achados; macro com param obrigatório (`broll.smooth.asset`, `interlude.type`) expande para `[]`. Passar o schema completo (como `expand_effect`) e repassar os achados.
3. **MÉDIA** — corrigido o 2, dois interlúdios no mesmo clipe passam a dar `fx_overlay_duplo`: `fonte_unica` com slot `V30.overlay` casa por prefixo com todo `motion.*` de slot V30. O `min_gap_s 3` da macro pressupõe vários interlúdios.
4. **MÉDIA** — intervalos pontuais nunca sobrepõem (`conflicts._viola`/`_intervalo`, `custo.pilha`): usar `dur`/`typical_dur_s` ou intervalo fechado.
5. **MÉDIA** — regra do famoso vira AVISO quando há `gatilhos.yaml` parcial: decidir ERRO ou famosos fora do filtro.
6. **BAIXA** — pré-voo conta `spec.broll` com `broll.enabled=false` (o render ignora): `fx_punch_sob_broll` falso.
7. **BAIXA** — `type` de interlúdio não validado; `synth:` sem resolvedor de produção; `build()` sem `assets`.
8. **BAIXA** — `test_params.json` UTF-16 solto no worktree antigo (apagar).

## Não verificado
- Se a falha de `test_assets_migrate::test_check_asset_in_other_campaigns` já existia no commit-base.
- Render de ponta a ponta com `sfx_cues`/`music_bed` (nenhuma receita os produz; o host não passa `assets`).
- Offset em macro aninhada no mundo real (não há nenhuma na lib).
- `resolve_sounds_from_manifest('synth:thud')` (escreveria em `ASSETS_ROOT/sons/_synth_cache`; conclusão só por leitura).
