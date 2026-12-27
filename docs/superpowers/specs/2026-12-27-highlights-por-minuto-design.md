# Design — highlights por minuto (densidade configurável)

## Contexto

A `highlights_sheet` atual seleciona top-24 global por score de mudança
visual. Nos EPs do Kazlic (ep1 23,5 min, ep2 25,5 min) isso dá ~1 frame/min
na sheet — pouco para garimpar momento visual. Os candidatos já são densos
(253/303 picks, ~11/min, todos com `t`/`shot`/`score` no manifesto); o
problema é só a seleção, não a extração.

## Objetivo

Testar densidade de 2 frames/min com cobertura do EP inteiro, de um jeito
fácil de mudar depois (1, 2, 4 por minuto) sem tocar na lógica.

## Abordagem escolhida: melhor frame por bucket

- Dividir `[0, duration]` em janelas de `60 / per_minute` segundos.
- Em cada janela, selecionar o frame de maior `score` (empate desempata por
  `t`; score `None`/NaN ranqueia por último).
- Frames selecionados reordenados cronologicamente na grade, como hoje.
- Manifesto continua listando TODOS os picks com `selected: bool`.

Alternativas descartadas: uniforme cronológico (pode cair em quadro parado)
e top-K global maior (concentra picos, deixa minutos sem tile).

## Mudança de código

- `highlights_sheet(video, out_dir, top_k=24, *, per_minute=None)` em
  `app/factories/reference/reference.py`.
- `per_minute=None` (default) mantém o comportamento atual top-K — nenhuma
  regressão para chamadores existentes.
- `per_minute` válido (número > 0): seleção por bucket; `top_k` ignorado
  nesse modo. Valor inválido (0, negativo, NaN/inf, não-numérico) →
  `SystemExit` nomeado, no padrão das validações já existentes na função.
- Retorno ganha só o que ajuda a conferir a densidade (ex.: `per_minute`
  efetivo), sem quebrar as chaves atuais.

## Teste

- Unitário (padrão de `app/tests/test_reference_sheets.py`, com
  `scene_cuts`/`shot_scores`/`make_sheet` monkeypatchados):
  - `per_minute=2` seleciona o melhor score de cada bucket de 30s, sem
    bucket vazio quando há candidato;
  - ordem cronológica na sheet e `selected` certo no manifesto;
  - `per_minute=None` continua top-K (regressão);
  - `per_minute` inválido levanta `SystemExit` nomeado.
- Rodar da raiz da worktree: `python -m pytest app/tests/test_reference_sheets.py -q`.

## Geração do teste nos EPs

- Usar o código da worktree (nunca o binário `clippia`, que aponta para o
  checkout principal — regra do PRD `sheets-avancadas`).
- Saída sufixada, sem sobrescrever as sheets atuais:
  `highlights-ep1-2min.jpg/.json` e `highlights-ep2-2min.jpg/.json` em
  `transcricao/audio/` da campanha Kazlic.
- Esperado: ~47 tiles (ep1) e ~51 tiles (ep2).

## Fora de escopo

- CLI nova para highlights (continua API interna).
- Mudar `contact_sheets` (janelas de 30s da referência de estilo).
- Push/PR/merge da branch — decisão separada do usuário.
