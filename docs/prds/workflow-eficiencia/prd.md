# PRD — Eficiência do workflow: menos re-render, menos comandos, menos trabalho repetido

**Arquivo:** `docs/prds/workflow-eficiencia/prd.md`
**Status:** proposto, aguardando OK (elicitado em 2026-12-13)
**Data:** 2026-12-13
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`, `elicitacao-log.md`
**Relação com PRDs anteriores:** continua `workflow-desacoplado` (que criou o orquestrador `workflow`). Não substitui nenhum. O foco aqui é **tempo de máquina e número de ciclos de revisão**, não contrato de fase.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar · **[E]** estimativa a partir dos logs do C003.

---

## 1. Problema

O usuário declarou: *"Estamos demorando muito pra lancar um clipe"* e *"workflow pode ser mais automatizado"*. No C003 (003 TOMMY), do primeiro render ao aprovado foram **1h45**, sendo apenas **~6,5 min** de processamento real. O resto foi busca, inspeção, conversa, correções e espera. O gargalo é o **ciclo de edição/revisão e o trabalho repetido**, não o FFmpeg.

### 1.1 Medição do C003 [V]

| Etapa | Tempo de máquina | Observação |
|---|---:|---|
| 8 renders do C003 | **184,7 s** | mudanças de título/legenda/música em iterações separadas |
| 2 downloads finais de B-roll | **69,0 s** | dos quais **40,4 s de visão** |
| `gatilhos-draft` bem-sucedido | **131,8 s** | 8.157 tokens, 4 requisições |
| Tentativas de `gatilhos-draft` | 7 runs | ~23 min entre a 1ª tentativa e a aprovação |
| `assets-check` | 0,052 s | desprezível |
| `units` | 0,018 s | desprezível |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Cada mudança pequena de título/legenda/música dispara um **render completo** (~20 s) + extração de frames + nova rodada de avaliação. | 8 renders no C003 [V] |
| P2 | `gatilhos-draft` é tratado como **pós-produção de clipe**, mas é configuração de campanha/episódio; é regerado (ou tentado) tarde demais. | 7 tentativas, ~23 min [V] |
| P3 | `download-asset` só descobre que o arquivo já existe **depois** de baixar (`asset.py:166-170`). Não há deduplicação antecipada por URL + trecho + duração. | [V] código |
| P4 | Após a remoção do sidecar (migração recente), `broll_reuse.build_index` ainda tenta ler `.meta.json` que o fluxo novo não cria — tags/descrições da visão podem **não participar do ranking de reúso**. | [V] `broll_reuse.py:88-116` |
| P5 | O cache retomável por hash do spec existe em `make_one` (`make.py:171-190`) mas **`make_ids` não o usa** e executa pré-voo/render/score de novo (`make.py:419-475`). | [V] código |
| P6 | `fases.json:13` sugere `gatilhos-approve` sem `--run`, mas a CLI exige a flag (`effects/cli.py:541`) — fricção de UX. | [V] |
| P7 | `gatilhos-draft` usa `reasoning` padrão e `max_tokens=1500`; o log mostra 7.096 completion tokens para um YAML de 39 linhas. | [V] log |

---

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Eliminar re-renders intermediários por mudanças de spec | 1 patch → 1 pré-voo → 1 prova visual → 1 render final |
| O2 | `gatilhos-draft` fora do caminho do clipe | 0 draft quando `gatilhos.yaml` já está aprovado |
| O3 | Nenhum download de B-roll repetido por URL+trecho+duração | 0 `yt-dlp` quando o asset já está no manifesto com `visual` válido |
| O4 | Reúso de B-roll lendo o formato novo | `build_index` lê `item.visual`, fallback ao sidecar legado |
| O5 | Reexecução no-op sem reprocessar | `make_ids` reutiliza MP4/score quando o hash não mudou |

## 3. Não-objetivos (YAGNI explícito)

- **Não** pular `clip-review`, `gatilhos-approve`, ignorar ERRO de pré-voo ou omitir metadados visuais exigidos pelo `assets-check`.
- **Não** criar outro cache de visão (já existe cache LLM por sha1 da folha — `describe.py:85-91`).
- **Não** framework de fases genérico, plugins, event bus, Pydantic (mesma linha do `workflow-desacoplado`).
- **Não** cachear o MP4 completo para specs que mudaram (o C003 tinha specs diferentes em cada versão; cache por hash só ajuda no-op).
- **Não** alterar os comandos congelados (`swarm post`, `visual-plan`, `visual`, `make --recipes`).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Operador (Matheus) | Um clipe aprovado com o mínimo de ciclos e comandos | Ficar re-renderizando por cada ajuste de título |
| Agente IA | Um fluxo com menos chamadas de LLM e menos espera | Pular revisão humana das travas de qualidade |
| Pipeline | Reutilizar assets e resultados já computados | Perder metadados visuais ou licença |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | `clip-edit --patch <arquivo.json>` aplica mudanças de `hook`, `title`, `caption_cards`, `music`, `broll` de uma vez, valida e devolve o spec atualizado sem renderizar. |
| RF2 | `render --contact-sheet` (ou `--prova`) gera uma folha de contato em resolução reduzida (sem loudnorm, sem vídeo final) para aprovação visual antes do render final. |
| RF3 | `gatilhos-draft --if-needed` só gera draft se `documentos/gatilhos.yaml` não existir ou não estiver aprovado; integrado ao `workflow run`. |
| RF4 | `gatilhos-draft` usa esqueleto determinístico a partir de `fontes.yaml`, `REGRAS.md`, entidades do `episode_map` e configuração anterior; IA apenas para lacunas semânticas, com `reasoning: "off"`. |
| RF5 | `download-asset` consulta o manifesto por `video_id/URL + start + dur` antes de chamar `yt-dlp`; se já existe com `visual` válido, retorna o asset existente sem baixar. |
| RF6 | `broll_reuse.build_index` lê `item.visual` do manifesto (formato novo), com fallback ao `.meta.json` legado. |
| RF7 | `make_ids` usa o mesmo cache retomável de `make_one` (hash de spec + receita + assets); reexecução no-op devolve MP4/score existentes. |
| RF8 | `fases.json` sugere `gatilhos-approve` com `--run` preenchido; a fase `gatilhos` só entra no fluxo quando o draft foi gerado. |

### 5.2 Não funcionais

- Camadas respeitadas: `cli -> factories -> core`; nenhum import por dentro de outra factory (herda a regra do `workflow-desacoplado`).
- Determinismo: o esqueleto de gatilhos determinístico produz o mesmo YAML para a mesma entrada.
- Escrita atômica (`.tmp` + rename) no manifesto de assets e no `clip.json`.
- Caminhos travados em `settings/*.yaml`; nenhuma flag de diretório nova.
- A gravação do manifesto de assets é serializada (lock) quando downloads rodam em paralelo.
- Sem rede em testes; nenhum ffmpeg em testes de contrato.

## 6. Alternativas e escolha

| Critério (peso) | A: cache de MP4 por hash | B: lote de mudanças + prova visual | C: acelerar o FFmpeg |
|---|---|---|---|
| Elimina ciclos de revisão (0,35) | baixo (só no-op) | **alto** | nulo |
| Reduz tempo de máquina (0,25) | médio | **alto** | baixo |
| Reduz tokens de LLM (0,15) | nulo | médio | nulo |
| Risco de quebrar contrato (0,15) | baixo | médio | alto |
| Esforço (0,10) | médio | médio | alto |
| **Veredito** | descartado como prioridade | **escolhido** | descartado |

**Escolha:** B (lote de mudanças + prova visual) como peça central, complementada por deduplicação de assets e gatilhos fora do caminho. A (cache de MP4) fica como item secundário (só no-op). C é descartado: o render não é o gargalo.

## 7. Solução escolhida

**Decisão da elicitação:** o lote de mudanças e a prova visual viram **etapas do `workflow make`**, não dois comandos avulsos novos que o operador teria que decorar. O `workflow status` deve mostrar explicitamente quando uma etapa foi pulada por cache/deduplicação (ex.: "broll: 2 reutilizados, 0 baixados").

### 7.1 Lote de mudanças do `clip.json` (etapa do `workflow make`)

O operador (ou a IA) acumula as mudanças num patch JSON e aplica de uma vez:

```json
{
  "hook": ["Tommy did what?"],
  "music": {"file": "she-knows", "start_s": 4.0, "volume": 0.253},
  "broll": [{"file": "asset:2b90c55b237d", "start": 5.0, "end": 7.0, "src_start": 0.0}]
}
```

Fluxo: patch aplicado → `render --preflight-only` → prova visual → OK do usuário → `render`.

### 7.2 Prova visual (contact sheet)

- Resolução reduzida (ex.: 540 px de largura), sem loudnorm, sem encode final.
- 4–6 momentos do clipe (gancho, meio, B-rolls, fim).
- Saída: `cortes/<id>/_fontes/<v>/contact.jpg`.
- Para mudanças **exclusivamente de música**, reutiliza a prova visual anterior.
- **Quando a mudança afeta áudio** (música nova, volume), a prova visual sozinha não basta: incluir preview de áudio (primeiros 3 s) ou aviso explícito de que a sincronia precisa ser conferida no `clip-review`.

### 7.3 Gatilhos fora do caminho do clipe

- `gatilhos-draft --if-needed`: se `documentos/gatilhos.yaml` existe e está aprovado, imprime "já aprovado, nada a fazer" e sai.
- Esqueleto determinístico: monta `schema`, `campanha`, `busca`, `pessoas` (de `episode_map`), `broll_eventos` vazio, `stoplist` padrão, `numeros.limiar_choque` padrão.
- IA só preenche `broll_eventos` e `stoplist` quando há lacuna, com `reasoning: "off"` e saída curta; não escala `max_tokens` automaticamente.

### 7.4 Deduplicação de assets

Antes do `yt-dlp`, procura no manifesto do episódio por `video_id` (ou URL) + `clip.requested.start_s` + `clip.requested.dur_s` **com tolerância de ±0,2 s na duração** (o C003 baixou o mesmo trecho com 1,8 s e 2,0 s). Se encontrar com `visual.read_by` preenchido, retorna `{arquivo, asset_id, reutilizado: true}` sem baixar. Se o asset existe mas o `visual` está vazio, **não reutiliza** (baixa e descreve de novo, para não piorar o ranking de reúso).

### 7.5 Reúso no formato novo

`broll_reuse.build_index` passa a ler `item.visual` (e `item.defaults`) do manifesto; fallback ao `.meta.json` para assets antigos ainda não migrados.

### 7.6 Cache retomável em `make_ids`

Reutiliza a mesma chave de hash de `make_one` (spec + receita + assets + versões relevantes). Se o hash não mudou, devolve o MP4 e o score existentes; spec alterado sempre gera novo pré-voo.

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Renders por clipe (mudanças de spec) | ≤ 1 final + prova visual | F1 |
| `yt-dlp` por asset já existente | 0 | F3 |
| Draft de gatilhos quando já aprovado | 0 | F2 |
| Tempo de máquina por clipe (caso C003-like) | −60% (de ~385 s para ≤ 150 s) | F4 |
| `build_index` lendo `item.visual` | 100% dos assets novos com tags no ranking | F3 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Prova visual não detecta problema de sincronia/movimento | 3 | 3 | 9 | Preview de baixa resolução opcional quando o contact sheet não basta | [H] |
| R2 | Deduplicação por URL+trecho retorna asset errado (título muda no YouTube) | 2 | 2 | 4 | Chave por `video_id` + `start_s` + `dur_s`, não por título | [V] |
| R3 | Paralelização de downloads corrompe o manifesto | 4 | 2 | 8 | Lock de escrita (serializar gravação) | [V] |
| R4 | Esqueleto determinístico de gatilhos perde informação que a IA capturava | 3 | 3 | 9 | IA ainda preenche lacunas; validação `validar_gatilhos` continua | [H] |
| R5 | `reasoning: "off"` degrada a qualidade da descrição visual | 2 | 3 | 6 | Benchmark antes/depois; rollback se degradar | [H] |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Lote de mudanças + prova visual | Cache de MP4 por hash como solução principal | O C003 tinha specs diferentes; cache só ajuda no-op |
| D2 | Esqueleto determinístico de gatilhos | Regerar com IA a cada clipe | Gatilhos são config de campanha, não pós-produção |
| D3 | Deduplicar antes de baixar | Baixar e verificar colisão depois | Evita 30–40 s de download+visão por asset repetido |
| D4 | Manter revisão humana das travas | Automatizar `clip-review`/`gatilhos-approve` | Regra dura do AGENTS.md; são travas de qualidade |

## 11. Perguntas em aberto (de verdade)

1. **Prova visual em resolução reduzida é suficiente** para aprovar título/legenda/B-roll, ou você quer também um preview de vídeo em baixa resolução (mais lento, mas mostra movimento/sincronia)?
2. **`gatilhos-draft` determinístico**: o esqueleto deve nascer com `broll_eventos` vazio para você preencher, ou com sugestões da IA já marcadas como rascunho?
3. **Quick wins da elicitação** (já incluídos no plano): `--run` automático no `gatilhos-approve` (E1), detecção correta de `units` pronta no `workflow status` (E2), validação prévia de provider/modelo antes do `gatilhos-draft` (E3). Confirmar se entram no escopo desta PRD ou se viram hotfix separado.
