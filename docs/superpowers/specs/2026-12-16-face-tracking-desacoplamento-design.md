# Desacoplamento do tracking de rosto — desenho (Abordagem A)

Data: 2026-12-16 · Status: aprovado pelo usuário · Execução: SOMENTE após merge do CameraPlan (`feat/camera-plan`)
Método: loop do usuário — implementador → revisor → PR → CI → merge. Commit deste documento por path na branch de tracking (criada da main pós-merge do CameraPlan), nunca na branch atual nem no PR do CameraPlan.

## Intenção e porquê

O núcleo de produção do face tracking já é hexagonal no lado do detector (`vision/ports.py`: `FaceDetector`, registry `DETECTORS`; `vision/track.py`: funções puras de suavização/blocos/RDP/chaves, cache versionado `ALGO`/`RAW_FMT`). O acoplamento restante está no **contrato de saída**: o `track.json` é um dicionário cru (`chaves`, `blocos`, `trechos`, `janela_px`, `metricas`, `avisos`, `params`) parseado ad-hoc por cada consumidor (`render.resolve_track`, `camera_plan`, fallback do graph, `autocam`, CLI), com a conversão tempo-de-origem → tempo-concat duplicada. Some-se a inversão de dono: `vote_window_s` (janela de voto do olhar, que move a câmera no modo gaze) mora em `captions.face_anchor`, configuração de legenda.

Objetivo: **um contrato tipado só** entre produção (vision) e consumo (edit), dono certo da config de olhar, zero mudança visual e zero invalidação de cache.

## Abordagens consideradas

- **A — TrackDocument tipado + leitor único (ESCOLHIDA, aprovada):** parser único imutável no lado produtor, views derivadas, `vote_window_s` sobe para `recipe.tracking`. Factory física adiada até segundo consumidor externo (mesma condição do B-roll).
- **B — Factory de tracking completa (`factories/tracking/api.py` + `TrackPlan` próprio, re-suavização do cache bruto):** isolamento máximo, mas sobrepõe a fronteira do `CameraPlan` recém-criado e tem o maior raio de explosão (migração de cache). Rejeitada por engenharia demais para o retorno.
- **C — Só costuras nos módulos atuais (dict cru mantido):** barato, mas o contrato frágil sobrevive; a sensação de acoplamento permanece. Rejeitada.

## Desenho aprovado

### 1. `TrackDocument` (`app/factories/vision/trackdoc.py`, novo)
- `TrackDocument.from_dict(doc: dict) -> TrackDocument`: parse único; campos `trechos`, `chaves` como tuplas `(t, cx, nose_dx, nose_dy)`, `blocos`, `janela_px`, `fonte_w`, `fonte_h`, `fps_fonte`, `avisos`, `metricas`, `params`.
- Views: `cuts_concat()` (emendas dos `trechos` + fronteiras dos `blocos` convertidas para tempo concat — única conversão origem→concat do sistema), `to_concat(t_origem)`, acesso tipado a chaves/blocos.
- Tolerância a legado: chave opcional ausente → default vazio; `chaves` ausente → erro nomeado (nada de `KeyError` cru espalhado).
- `to_dict()` round-trip: **formato em disco do `track.json` NÃO muda** (`ALGO`/`RAW_FMT`/`chave` intocados; caches existentes parseiam sem invalidar).

### 2. Consumo em `edit` só via views
- `camera_plan` consome `TrackDocument` (substitui `_cuts_from_doc` e conversões locais); a precedência cortes-do-doc > heurística de salto de chave > janelas de câmera (confirmada na revisão do CameraPlan) fica intacta dentro do plano.
- `faceplace.py` vira re-export fino sobre o plano, assinaturas públicas preservadas (testes existentes importam daí); duplicações internas de corte são deletadas em favor das views.
- `autocam`/CLI: adotam o parser onde consomem o mesmo doc; decisão fina no plano, sem mudança de comportamento.

### 3. Dono certo da config de olhar
- `vote_window_s` passa a `recipe.tracking.vote_window_s` (schema `recipe-1.schema.json`; bloco `tracking` já tem `enabled`/`suavizacao`/`vmax_px_s`).
- Resolução única no plano: `tracking.vote_window_s` > legado `captions.face_anchor.vote_window_s` > default `1.5`. Campo antigo **permanece no schema** (deprecado) porque specs vivos o usam (ex.: `_fontes/e/clip.yaml` do C06) — nada quebra. Crop gaze e gaze da legenda leem o mesmo valor resolvido.

### 4. `render.resolve_track` emagrece
- Retorna `TrackDocument` já parseado + avisos formatados; cache e seed de legado continuam na vision (`track_for_clip`); o render deixa de conhecer `doc["chaves"]`/`metricas` crus.

## Não-objetivos
Detector, formato de cache e presets (`agil`/`agressiva`) intocados; perfil de suavização segue aplicado na produção do documento (re-suavizar do cache bruto = fase 2, se um dia doer); factory física adiada; nenhuma receita promovida/alterada; limiares (salto 120px, defaults, freeze 0.25/0.3 do CameraPlan) sem tuning nesta branch.

## Compatibilidade e gates
- Suíte completa verde; goldens de vídeo byte-idênticos (elegante/escura/limpa) **sem regenerar** — diff de golden = problema (skills `using-superpowers` + `elicitacao` antes de corrigir, regra permanente do usuário).
- Testes novos: parser (legado com chaves faltantes, `chaves` ausente), `cuts_concat` com trechos+blocos, precedência de config (tracking > legado > default), round-trip `to_dict`.
- Única diferença de saída conhecida é a já existente do CameraPlan (split de legenda no corte); esta branch não adiciona nenhuma.

## Sequência
1. Merge do CameraPlan (fix-loop → re-revisão → PR → CI → merge) — em andamento.
2. Branch `feat/tracking-desacoplado` da main atualizada; commit deste spec por path.
3. `writing-plans`: plano com tarefas/checkpoints sobre as interfaces finais do `camera_plan` pós-merge.
4. Loop do usuário: implementador (checkpoints) → revisor independente (incl. invariante de goldens e impacto na elegante) → PR → merge.

## Decisões deixadas ao plano (builder)
Tipos exatos dos campos do dataclass e nomes finais das views; se o aviso de uso do legado `captions.face_anchor.vote_window_s` é emitido e onde; adoção do parser em `autocam`/CLI caso a caso; destino final de `faceplace.py` (re-export puro vs. remoção com redirects de teste).
