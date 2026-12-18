# PRD — Qualidade de corte: dead-air/fillers (determinístico, sem cortar fala)

- **Status:** em andamento (Fase 1 implementada em 2026-12-18; Fase 2/3 pendentes)
- **Data:** 2026-12-18
- **Prioridade:** média (qualidade do corte; menos falso positivo)
- **Escopo:** dead-air (silêncio/pausa) e fillers. Não muda conteúdo narrativo, não muda seleção de momentos.

## 1. Contexto e problema

Dead-air e fillers geram cortes ruins e falsos positivos de "tempo morto".

Evidência atual:
- **Config existe.** `recipe.dead_air` controla o corte (`enabled`, `min_gap_s`, `keep_s`; defaults no código: `min_gap_s=0.45`, `keep_s=0.25`). O spec/recipe já carregam esse bloco (`montar.py`, `helpers._preflight`).
- **Corte (montagem).** `montar.py` aplica `seams.trim_dead_air(words, segs, au=..., keep_s, min_gap_s)` quando `dead_air.enabled`. Guarda `dead_air_report` no spec e emite aviso "tempo morto cortado".
- **Detector/trim real (`app/factories/edit/seams.py`).** `dead_air_gaps()` detecta gaps por **palavra** (word timestamps): intervalos sem palavra na cabeça/entre falas/cauda acima de `min_gap_s`. `trim_dead_air()` usa esses gaps e, quando recebe `Audio` (`au`), tenta `snap()` das bordas ao vale de silêncio; **sem vale, mantém corte por margem de palavra** (`keep_s/2`) em vez de pular o gap (fallback). Nunca corta o interior de palavra pelo snap (`_inside_word`).
- **Preflight diverge.** `helpers._preflight` lista silêncios com `dead_air_gaps()` por palavra (`recipe.dead_air.min_gap_s`) e converte para tempo final no `preflight.md` ("silêncio removível"). Não usa `au`/snap nem o resultado real de `trim_dead_air()`. Logo o preflight pode listar gaps que o trim tratou diferente (ou vice-versa) — especialmente quando o snap por áudio move a borda ou quando o fallback por margem de palavra foi aplicado.
- **Fillers.** Existe configuração de filler em receita de corte (`cut_rules.filler_regex` / `filler_max_words`, ex.: `app/factories/edit/recipes/gaming/gameplay/recipe.yaml`), mas não há detector determinístico unificado de fillers/pausas reportado como AVISO no preflight do fluxo de podcast.

## 2. Objetivo

Tornar dead-air/filler previsível: mesma fonte de verdade para "o que é pausa removível", e detector de filler/pausa como **AVISO determinístico** antes de qualquer corte automático.

## 3. Não-objetivos

- Não cortar fala (palavra/phonema) por heurística agressiva.
- Não introduzir modelo/LLM para decidir corte.
- Não ativar corte de filler por padrão; primeiro AVISO/medição.
- Não mudar defaults de receita/campanha sem evidência.

## 4. Solução proposta

### 4.1 Alinhar preflight e trimmer (dead-air)

Escolha A (preferida, menor ambiguidade): o preflight reporta **duas visões nomeadas** quando `dead_air.enabled`:
- `gap_palavra`: o que `dead_air_gaps()` viu (word timestamps) — diagnóstico.
- `corte_aplicado`: o que `trim_dead_air()` efetivamente removeria/aplicou (considerando snap/fallback por margem), com origem `snap`/`margem_palavra`.

Escolha B (mínima): manter listagem por palavra, mas rotular explicitamente "gap por palavra (pré-snap)" e mostrar quando o trim usaria fallback por margem; sem fingir precisão de áudio.

Em ambos os casos:
- mesma `min_gap_s`/`keep_s` da receita;
- nunca reportar como "removível" um intervalo que cruzaria palavra (o detector já é por gap entre palavras; manter essa invariante);
- saída determinística no preflight.md/achado estruturado.

### 4.2 Detector determinístico de fillers/pausas (AVISO primeiro)

- Detectar candidatos a filler por regra explícita (lista/regex configurável por receita; reaproveitar conceito de `cut_rules.filler_regex/filler_max_words` onde couber) e pausas por gap (dead_air).
- Reportar como **AVISO** com tempo, trecho, texto/razão (`filler_candidato`, `pausa_longa`) — sem alterar `segments`.
- Corte de filler só em fase opt-in, por config/flag explícita, e apenas quando a remoção cair em fronteira segura (gap/pausa), nunca no meio de fala.
- "Sem cortar fala" = invariante: palavra tocada não perde fonema; validação pelo mesmo modelo de fronteira de `seams` (snap/word boundary).

### 4.3 Contrato de segurança

- Detector/aviso = sempre ok.
- Mutação de segmentos = opt-in, auditável (`dead_air_report`/relatório de filler), reversível (spec original preservado por versão).

## 5. Fases

### Fase 1 — Observabilidade/alinhamento
- Rotular no preflight a origem do gap (palavra) e, quando houver, o resultado do trim (snap vs fallback margem).
- Adicionar teste de divergência conhecida (gap sem vale de áudio => fallback por margem).
- **Aceite:** preflight deixa claro por que o número difere do corte.

### Fase 2 — AVISO de fillers/pausas
- Detector determinístico (regex/lista + word boundaries) emitindo AVISO; sem mutar spec.
- **Aceite:** acha "uh/é/you know" configurados como candidato, sem falsos positivos em palavras normais; não corta nada.

### Fase 3 — Corte opt-in
- Flag/config por receita para remover filler só em fronteira segura.
- **Aceite:** relatório antes/depois; nenhum fonema cortado; rollback por não habilitar config.

## 6. Riscos e mitigação

| Risco | Impacto | Mitigação |
|---|---|---|
| Cortar fala por timestamp impreciso | clipe "comido" | invariante de fronteira de palavra + snap só em vale; fallback por margem mantém `keep_s` |
| Filler regex agressivo (ex.: "yeah") | remove ênfase válida | AVISO primeiro; lista por receita; opt-in; max_words/ancoragem |
| Preflight e trim discordam | operador não confia | rotular origem (palavra/snap/margem) e mostrar os dois valores |
| Diferença de idioma (PT/EN) | regex não cobre | regras por receita/campanha; sem default global agressivo |

## 7. Critérios de aceite

- Preflight deixa explícito se o gap é por palavra e se o trim usou snap ou fallback por margem de palavra.
- `trim_dead_air` continua sem cortar interior de palavra; fallback sem vale não "engole" fala.
- Detector de filler/pausa existe como AVISO determinístico (sem LLM) e não muta `segments` na Fase 2.
- Qualquer corte automático de filler é opt-in e auditável.
- Casos de teste: gap com vale, gap sem vale (fallback), filler candidato, falso positivo evitado.

## 8. Relação com outros PRDs

- `docs/prds/avisos-regras-desacoplamento/prd.md`: classificar avisos de dead-air/filler (nível/canal) sem duplicar regra.
- `docs/prds/workflow-pendencias-pos-make/prd.md`: pendências podem incluir "pausas/fillers detectados (aviso)" como item informativo.
- `docs/prds/momentos-promessa-viewer/prd.md`: qualidade de momento é upstream; este PRD trata de qualidade de corte.