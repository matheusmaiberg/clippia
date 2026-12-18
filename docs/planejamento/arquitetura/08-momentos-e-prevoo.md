> Fonte original: `app/ARCHITECTURE.md` (seções "Pensar como clipper: momentos MONTADOS (contrato `moments/1` estendido)", "Pré-voo do clipe (`factories/edit/preflight.py` + skill `/clip-preflight`)" e "Auditoria de erros e feedback da seleção (`factories/audit`, `moments/heuristic.py` v2)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Pensar como clipper: momentos MONTADOS (contrato `moments/1` estendido)
O gosto do usuário só aparece depois da edição (os recortes crus de C01, C03 e C09 levaram nota 0; os clipes montados foram aprovados). Por isso o momento deixou de
ser só um intervalo contíguo: pode trazer `parts` (na **ordem de reprodução**): `hook` (frase falada <= 3,5 s, pode vir do futuro: cold open), `setup`, `tension`
(com `drop` para repetição/enrolação) e `payoff` (frase que fecha). Mais `overlay` (2 linhas na tela, inglês, <= 24 caracteres), `title` e `sense_check`. O contrato
continua sendo `moments/1`; momento sem `parts` (heurística, legado) segue válido.
- **Validação (código, `core/contracts.py`):** hook primeiro e payoff por último; nenhuma unidade tocada duas vezes (cold open exige `drop` na parte que a continha);
  setup/tension/payoff avançam para frente na origem (nunca resposta sob outra pergunta); história <= 120 s entre as pontas; duração tocada 25–60 s (`core.contracts.DUR_MIN/DUR_MAX`; a campanha pode estreitar a janela com `core.campaign_cfg.banda_dur`); por padrão o topo da banda (60 s) tem o bônus `dur_bonus` na heurística (com banda da campanha, o bônus premia o ALVO dela); no ranking do swarm o peso é NEUTRO por padrão (`peso_60s` da campanha liga); hook literal e <= 3,5 s.
  `llm.ingest` ainda barra patrocínio, overlay/título malformado ou com japonês/chaves e JSON fora do formato (descarta e conta, não quebra).
- **Features determinísticas (`moments/features.py`):** candidatos a gancho (H), a payoff (P) e início de história (Q) vão marcados nas linhas da entrada do LLM.
  A entrada também leva os clipes aprovados (`"aprovado": true` no clip.json) e as notas do usuário (rotulos.jsonl) como calibração de gosto.
- **Montagem (`factories/edit/resolve.py`):** `segments_from_parts` gera os trechos na ordem de reprodução; `normalize_segments` funde trechos contínuos (sem emenda/queda de áudio)
  e encurta a sobreposição de palavras do Whisper; triggers e fotos do split procuram a frase só nos trechos que tocam, em ordem de reprodução.
- **Pendências conhecidas (revisão do Opus):** a avaliação (`eval/metrics`, `blind`) ainda usa o intervalo da história (start/end), não o que toca: não comparar P@k de
  momento montado com heurística/legado até corrigir; o teste cego do próximo ciclo deve ser sobre o MP4 montado.

## Pré-voo do clipe (`factories/edit/preflight.py` + skill `/clip-preflight`)
Antes de renderizar, o roteiro tocado é lido como um espectador FRIO. Nasceu do C22 (Foreman x Ali): o corte mantinha "I was always an Ali fan" e cortava
"he was the bad guy / Ali was the good guy", então o "him" de "by the time I had fought him" lia-se como Ali, com a tela dizendo Foreman.
- **Código (zero tokens), roda dentro de `clip`:** monta o roteiro (tempo final, quem fala, frase) e acusa `pronome_sem_referente`, `referente_ambiguo` (2+ pessoas nomeadas antes de um he/him/she/her, ou referents do momento que deixam o pronome ambíguo), `comeca_no_meio`, `tela_cita_quem_ninguem_fala`, `palavrao`, `patrocinio`, `referencia_interna`. Referents vêm do `episode_map` do momento (`moment_referents`) e, quando a ficha traz `pronoun_referents` (pronome literal → `person_id`s), o pronome é resolvido por esse mapa mesmo sem ninguém nomeado antes (candidato único resolve; múltiplos = ERRO). **ERRO bloqueia o render** (`--ignore-preflight` assume o risco; `--preflight-only` só gera `_fontes/preflight.md`). Ao lado do `preflight.md` é gravado o espelho estruturado `preflight.json` (`preflight_decision/1`, findings + decisão) para consumo de máquina (post-send/workflow); `preflight.md` segue sendo o artefato humano. Pessoas vêm de `content/assets/imagens/pessoas/_pessoas.json` (inclui Muhammad Ali).
- **Skill `clip-preflight` (`.claude/skills/clip-preflight/SKILL.md`):** as 7 perguntas do espectador frio (sobre quem é, a quem cada pronome aponta, conhecimento
  prévio, gancho se cumpre, 3 s iniciais, imagem negativa, emendas), com Red Team + Pre-mortem do `elicitacao`, e a ordem de correção (cortar, trazer o contexto, nomear, reordenar).
- O prompt do LLM do método manual (`moments_v2.md`) ganhou a mesma regra: nada de pronome sem dono nem de referência de fora nos primeiros 10 s.
- **Gate de logo (regra 12), vale para standard e split:** `cameras.json` pode guardar caixas de logo por câmera (`logo_boxes`; usadas quando a campanha proíbe logos de terceiros no quadro) e o pré-voo cruza a janela
  VISÍVEL de cada tomada (standard = recorte 9:16 de altura cheia; split = janela 900x800 acima da cintura) com essas caixas: `logo_no_quadro` é ERRO. A camiseta do Zach reprova a
  standard e passa no split.
- **Pré-voo do split:** audita as fotos da metade de baixo (`foto_split`, `foto_generica`, `foto_parada_demais`, `split_sem_foto`) e roda também no comando `render`.
- **Uso obrigatório:** `AGENTS.md` manda rodar `/clip-preflight` antes de renderizar ou entregar qualquer clipe novo ou alterado.
- **Sinal de promessa/viewer no pré-voo (AVISO por padrão):** `preflight.viewer_promise_findings(...)` aplica `core.viewer_promise.evaluate_opening` na abertura falada/overlay (e payoff) e emite achados `promessa_*` como **AVISO** por padrão (não bloqueia render). O `helpers._preflight` integra esse sinal e evita duplicar quando já existe `pronome_sem_referente`/`referente_ambiguo`. A skill/markdown do pré-voo traz checklist operacional de 1s (entendi em 3s? promessa cumpre? falta contexto?).
- **Gate determinístico de promessa (swarm):** `core.viewer_promise` avalia o contrato (`viewer_effect/promise_1s/payoff_proof/context_ok`) e a concretude da abertura (pronome/deíctico sem referente, saudação/CTA de host, sem âncora). O swarm expoe o resultado em `viewer_promise` (pool/nota/moments_md) e separa lote vs reserva. O contrato pode vir do LLM (nota `nota_v4` / lacunas `moment_finder_v5`, parse tolerante) ou ser preenchido por fallback deterministico (`core.viewer_promise.fallback_contract`: hook/payoff/risco de contexto; sem sobrescrever campo valido do LLM; compat com resposta antiga). Gate reprova => reserva (nao promove, nao descarta); preenchido + concreto + contexto ok => lote.


- **PENDENCIAS pos-make (PRD `workflow-pendencias-pos-make`, Fase 1-2):** `factories/edit/pendencias.py` gera `_fontes/<v>/PENDENCIAS.md` (deterministico, derivado, re-geravel; nao aprova conteudo) a partir de spec efetivo + broll.md + achados do preflight.md + receita/campanha + post.yaml. Seccoes fixas: status, gate (checklist derivado), erros_preflight, broll (pendentes/ok/sem_material; arquivo esperado), camera, hook_payoff, post (stale/ausente), proxima_acao. Plugado no fim de `swarm make --ids` (`make_ids`); avulso: `clippia clip-pendencias --campaign <c> --clip <C##> [--version <v>] [--dry-run|--apply]` (`--dry-run` lista; `--apply` aplica so whitelist com evidencia segura e regenera; nunca decide camera sozinho, nunca baixa/inventa broll, hook so com sidecar autorizado).

## Auditoria de erros e feedback da seleção (`factories/audit`, `moments/heuristic.py` v2)
`clippia clip-audit --campaign C --clip C## [--recipe <esperada>] [--refresh-preflight]`: lê os artefatos já gravados
(`_fontes/preflight.md` do `render --preflight-only`, `_fontes/<receita>.score.json` do `clip-score`, `_fontes/<receita>.clip.json`
+ `.recipe.json`, `post.md`) e grava `errors/1` em `_fontes/erros.json` / `.md`. Contrato: `achados[]` com `origem`
(preflight | clipscore | spec), `nivel` (ERRO | AVISO), `codigo`, `t`, `msg`, `acao`; `resumo`; `feedback` com uids/trechos
bloqueados e códigos penalizados; `sha1` determinístico. Uma linha compacta vai para `<campanha>/runs/erros.jsonl`
(sem duplicar sha1). `--refresh-preflight` roda o MESMO `_preflight` do render, sem renderizar. A auditoria nunca
aprova nem renderiza: o portão humano continua soberano, e nenhuma IA é chamada.

`find --method heuristic` (v2) consome esse log **por padrão** (`--no-feedback` desliga, `--feedback <arquivo>` aponta
outro): ERRO objetivo (`feedback.bloqueio`) remove janelas que tocam os uids/trechos reprovados; AVISO só desconta
pontos pelos códigos. A qualidade da janela entra no ranking sem modelo: gancho LITERAL que cabe em `HOOK_MAX_S`,
sujeito da campanha nos 3 s iniciais (`falantes` + `speaker_aliases`), payoff na última unidade, palavrão, pausas
>= 350 ms e WPM baixo. Pesos em `heuristic.WEIGHTS`, tudo registrado em `method.params`/`registro.jsonl`.
Erro real corrigido: o C01 (`u0056-u0060`, 441-475 s) veio de um run `llm`, não da heurística, com `hook` string
("sleigh"), receita `podcasts/split` e fotos de boxe — a auditoria agora acusa `receita_divergente`,
`hook_tipo_invalido`, `foto_generica_receita` e `hashtags_da_receita`, e o `find` não propõe
o mesmo trecho de novo. Ver `docs/planejamento/01_extracao/auditoria-erros-selecao.md` e, para o fluxo heurística + subagente,
`docs/planejamento/01_extracao/selecao-heuristica-ia.md`.
