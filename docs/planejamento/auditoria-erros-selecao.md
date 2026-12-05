# Auditoria de erros → seleção determinística de momentos (2026-12-02)

Campanha: `fortnite-creative` (Emiru + ExtraEmily, VODs 2944650569 / 2944718982, Reach/Whop Content Rewards).
Regra soberana: o briefing proíbe **vídeo/imagem/voz gerados por IA** (item 12); não proíbe usar modelos para escolher trechos. A seleção pode combinar `find --method heuristic` com decisão por subagente, com portão humano antes de render/postar. (A regra antiga "IA proibida na seleção" era invenção de projeto e foi removida em 2026-12-02.)

## 1. Diagnóstico do C01 (`extraemily-fortnite-modes`)

| Fato | Evidência | Por que aconteceu |
|---|---|---|
| Momento `u0056-u0060` (441,37–475,1 s; 29,4 s finais) | `runs/20261202-190530_llm/llm_raw_01.json` e `moments.json` (`method.name = llm`, `executor = subagente`) | O corte **não veio da heurística**. Veio de um run `llm`; hoje isso é permitido, mas o critério ficou fora do pipeline determinístico e do portão. |
| Gancho "sleigh" (u0058, 2,32 s) | `llm_raw_01.json` → `parts[0]` | A "frase gancho" é uma palavra solta, sem sujeito; u0056 abre com "them" (resto de frase) e u0059 tem palavrão. |
| "Monica"/"Yuri" | transcrição e `RE_NAME` da heurística | Nomes próprios genéricos pontuavam como `name`, mas não existem no registro de pessoas → nenhuma foto de gameplay. |
| Fotos de boxe, gap visual 14,7 s | `_fontes/split.clip.json` (`person=generica`, `why=fallback`), `split.score.json` | Receita errada: `podcasts/split` (`auto_photos=true`, `fallback_q=[fight,ring,boxing]`) em vez de `gaming/split-uefn` (`auto_photos=false`, `fallback_q=[]`). |
| `wpm=86`, `pauses_ge_350ms=4` | `split.score.json` | A heurística antiga não media ritmo; densidade de exclamação/número não bastava. |
| `hook: "sleigh"` virou `s / l / e / i / g / h` na tela | `preflight.md` e `split.clip.json` | `hook` deve ser **lista de 2 linhas**; string é iterada caractere a caractere. |

Constatação: o problema não era "escolher o melhor entre 10"; era **a origem do momento e a ausência de critérios de corte
e de um canal de erro de volta para a seleção**.

## 2. O que mudou no código

### `moments/heuristic.py` — versão 2 (sem IA)
- `window_quality()` pontua, por janela contígua: gancho literal que começa e cabe em 3,5 s (`features.hook_score`),
  sujeito da campanha nos 3 s iniciais, payoff na última unidade (`features.payoff_score`), palavrão, pausas >= 350 ms
  e WPM abaixo de 180. `flags` ajuda o humano a ver por que o trecho foi penalizado.
- `find_moments(..., subjects=..., feedback=..., quality=...)`: nomes vêm de `falantes` + `speaker_aliases` de
  `campanha.json`; pesos novos em `WEIGHTS`. `VERSION = "2"` e tudo entra em `method.params`/`registro.jsonl`.
- `normalize_feedback()` entende registros `errors/1` (ou um feedback direto): `bloqueio=true` **remove** janelas que
  tocam uids/trechos reprovados; sem bloqueio, só desconta pontos pelos códigos sobrepostos.
- Contratos preservados: `units/1`, `moments/1`, IDs de unidade entram, segundos calculados pelo código, `clip/1`
  inalterado. Nenhuma chamada de rede, nenhuma chave lida.

### `factories/audit` — comando `clip-audit`, contrato `errors/1`
- Agrega três origens: `preflight.md` (ERRO/AVISO do `render --preflight-only`), `<receita>.score.json` (`clipscore/1`)
  e auditoria do `clip.json` + `recipe.json` + `post.md`.
- Auditoria do spec detecta: receita divergente da campanha, fonte fora dos VODs declarados, `hook` como string,
  overlay sem nome da criadora, ausência de hashtags obrigatórias, `foto_generica_receita`, `split_sem_plano_fotos`,
  `fases_obrigatorias` e portão humano pendente. A proveniência do momento (`method.name`/`executor`) continua em `moments/1`, mas não é mais um ERRO de auditoria.
- Saídas: `cuts/C##/_fontes/erros.json`, `erros.md`, e uma linha compacta em `<campanha>/runs/erros.jsonl`
  (dedupe por `sha1`). `--refresh-preflight` roda o mesmo pré-voo do render, sem renderizar.
- `campanha.json` ganhou `receita_padrao: "gaming/split-uefn"` — a política continua por campanha, não herdada de boxe/podcast.

## 3. Uso

```powershell
# 1) pré-voo (obrigatório; exit 0 mesmo com ERRO — ler o arquivo)
clippia render --campaign fortnite-creative --spec cuts/C01_extraemily/clip.json --recipe podcasts/split --preflight-only

# 2) medir o clipe pronto e agregar tudo
clippia clip-score --campaign fortnite-creative --clip C01_extraemily --recipe split
clippia --json clip-audit --campaign fortnite-creative --clip C01_extraemily

# 3) descobrir de novo: erros entram automaticamente pelo runs/erros.jsonl
clippia --json find --method heuristic --campaign fortnite-creative --episode extraemily_corte --top 10
# comparar sem feedback: acrescentar --no-feedback; arquivo explícito: --feedback <erros.jsonl>
```

Resultado medido no C01: `errors/1` com **7 ERROs e 16 AVISOS** (9 do pré-voo, 3 do score, 11 do spec), incluindo
`receita_divergente`, `hook_tipo_invalido`, `overlay_sem_sujeito`, `foto_generica_receita`,
`hashtags_da_receita`, `fonte_fora_da_campanha`; `feedback.bloqueio=true` para `u0056-u0060`. O `find` subsequente
devolveu 10 momentos sem aquele trecho, com ganchos literais ("Thanks, Emi, for playing with me!", "30 minute egg! What?").

## 4. Critérios de pronto (definition of done)

- [x] `clippia test` verde (170 testes), incluindo guardas de arquitetura e registro de comandos.
- [x] `clippia --json clip-audit --campaign fortnite-creative --clip C01_extraemily` gera `errors/1` com as três
      origens e o diagnóstico do C01 (7 ERROs/16 AVISOS), sem tocar em `raw/`.
- [x] `clippia --json find --method heuristic --campaign fortnite-creative --episode extraemily_corte` lê o feedback,
      não devolve `u0056-u0060`, registra `method.version = 2`, `subjects` e `feedback` em `params`.
- [x] Contratos `clip/1`, `moments/1`, `recipe/1`, `clipscore/1` inalterados; novo contrato `errors/1` validado por
      construção e teste; a seleção por subagente é permitida, mas versionada e com portão humano (ver `selecao-heuristica-ia.md`).
- [x] Portão humano preservado: auditoria é diagnóstico; `--ignore-preflight` continua exigindo decisão explícita do
      usuário e nenhum comando novo renderiza ou aprova clipe.
- [ ] Revisão humana dos 10 momentos do run `20261202-222727_heuristic` (escolher IDs, nunca segundos) e reconstrução
      do C01 com `gaming/split-uefn` + fotos de gameplay + `hook` em 2 linhas + hashtags da campanha. **Pendente:**
      depende do usuário.

## 5. Riscos e limites

- O `extraemily_corte.mp4` usado no C01 não é um dos VODs declarados em `campanha.json`; a auditoria acusa isso, mas
  **não reescreve fonte nem offset** — é decisão humana (REGRAS.md, item 1).
- O feedback bloqueia por uid/trecho; se a campanha tiver vários clipes reprovados, muitos trechos ficam fora. Use
  `--no-feedback` para comparação e revise o log antes de aceitar o ranking.
- `window_quality` usa nomes do `campanha.json`; transcrição que repete o overlay como fala ("EMIRU ,EXTRAEMILY")
  pode inflar `subject_ok`. A checagem de gancho fraco e a revisão humana continuam necessárias.
- `clip-audit` lê o `preflight.md` gravado; se o spec mudou, rode `--refresh-preflight` (ou o `render --preflight-only`)
  antes de auditar. Nada é apagado e `raw/` é somente leitura.
