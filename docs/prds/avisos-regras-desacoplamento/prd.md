# PRD — Desacoplamento do sistema de avisos e regras

- Status: em andamento (Fase 0 + Fase 1 + Fase 2 mínima no-op + Fase 3 no-op aplicadas; sem mudança de comportamento)
- Data: 2026-06-13
- Autor: subagente (leitura/auditoria)
- Escopo: mapear o sistema atual de “avisos e regras” (validação, preflight, compliance, gates do swarm, bloqueios de render/post) e propor desacoplamento seguro, sem mudança de comportamento.
- Fora de escopo: implementar código, alterar regras de negócio, mudar UX/CLI, mexer em `bruto/`, rodar `clip-review`/`gatilhos-approve`/`post-send --confirm`.

## Andamento (mínimo)

- 2026-06-18 (subagente): Fase 0 — testes de caracterização mínimos para pregate.process (descarta só objetivo / anota não-objetivo / limpo) e âncora de códigos principais de post.validate/stale (`app/tests/test_avisos_desacoplamento_f0.py`).
- 2026-06-18 (subagente): Fase 1 — contrato leve `Finding` + adapters (preflight/post/swarm) + registry de metadados só-mapeamento (`app/core/findings.py`); integração no-op na borda preflight->swarm e compliance->swarm em `app/factories/agents/swarm/agentes/nota.py`; testes de round-trip (`app/tests/test_avisos_desacoplamento_f1.py`). Sem mover lógica de domínio.
- 2026-06-18 (subagente): Fase 2 — `decide()` + `DecisionReport` central em `app/core/findings.py` (policy de bloqueio no-op; `BROLL_TRAVA` reexportada por `preflight.py`); `helpers._preflight` usa `decide()` e grava espelho estruturado `preflight.json` ao lado do `preflight.md`; `postsend` lê `preflight.json` (fallback regex legado no md); `post-build`/`post-check` resumem ERRO/AVISO via `DecisionReport` mantendo códigos/mensagens. Sem mover regras de domínio.
- 2026-12-18 (subagente): Fase 3 — `core.policy.exclusoes_de` como único leitor de `exclusoes.json` (`FilePolicy` e `evidence.exclude_ranges` compartilham a leitura; apresentações intactas: policy preserva ordem/duplicados, evidence soma capítulos e ordena sem duplicar); `campaign_cfg.load()` vira composição de leitura única sobre a `FilePolicy` (dict cru passado adiante via `cfg=`) e `campaign_cfg.regras_text()` usa um só `load`; compliance já tinha definição única em `app/core/compliance.py` (fixado por teste de identidade do reexport em `factories/edit`). Caracterização: `app/tests/test_avisos_desacoplamento_f3.py` (20 testes verdes antes e depois). Sem mover regras de domínio.

## 1. Contexto e problema

O pipeline de clipping tem regras espalhadas em camadas diferentes: pré-voo do clipe, compliance de texto/marca/IA, validação de schema, gates de swarm (pregate/topo/nota/pool), exclusões de campanha, e bloqueios de postagem. “Aviso/regra” hoje não é um conceito único: cada camada inventa seu próprio formato, severidade, ponto de decisão e modo de bloqueio.

Isso dói porque:
- a mesma regra aparece em mais de um lugar (ou precisa ser lembrada em mais de um lugar) para não haver fuga;
- o “quem bloqueia” está misturado com “quem detecta” e com “quem faz I/O/render”;
- swarm, render e postagem têm contratos de resultado diferentes (`ERRO/AVISO`, `code_risks` com `source=codigo`, `anotacoes`/`descartado`, `SystemExit`, warning no log);
- mudar uma regra exige tocar detector, orquestrador, CLI e às vezes texto do relatório;
- o comportamento de bloqueio depende de flags (`--ignore-preflight`, `--ignore-broll`, `--strict`, `--confirm`) verificadas em pontos distintos.

Referências de arquitetura/política já existentes: `docs/planejamento/AGENTS.md` (regra dura: IA não roda `clip-review`/`gatilhos-approve`; pré-voo antes de render; ler `preflight.md`, não exit code), `docs/planejamento/arquitetura/06-principios-e-portas.md` (contratos em arquivo, portas, config por YAML), `docs/planejamento/arquitetura/08-momentos-e-prevoo.md` (preflight/gate mental), `docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md` (travas de B-roll/preflight/câmera), `docs/planejamento/arquitetura/21-seo-postagem.md` (post.yaml como fonte única; validate/stale), `docs/planejamento/arquitetura/23-manual-operacional-agente.md` (ERRO bloqueia; exit 0 no `--preflight-only`; gates do usuário).

## 2. Estado atual (inventário)

### 2.1 Tipos de “regra/aviso” observados

| Tipo atual | Forma | Bloqueia? | Onde aparece |
|---|---|---|---|
| Achado de preflight | `{nivel: "ERRO"|"AVISO", codigo, t, msg, categoria?}` | ERRO bloqueia render/post conforme chamador; AVISO não | `app/factories/edit/preflight.py`, consumido por `helpers._preflight` |
| Achado de validação de contrato/schema | `{nivel, codigo, caminho, msg}` via `core.jsonschema_lite` | ERRO bloqueia montagem/render/validate conforme chamador | `app/factories/edit/validar.py`, `core/jsonschema_lite` (indireto) |
| Achado de compliance textual | `text_findings`/`english_findings` retornam dicts; `cta_errors` retorna strings | vira ERRO/AVISO no preflight; `post.validate` também usa | `app/core/compliance.py`, reexport `app/factories/edit/compliance.py` |
| Achado de post | `{nivel, codigo, caminho, msg}` (`_f`) | ERRO bloqueia save/refresh/CLI; stale pode ser ERRO ou AVISO | `app/factories/edit/post.py` (`validate`, `stale`) |
| Risco do swarm | `{code, detail, source}` (`source="codigo"`/`modelo`) | não remove momento; anota; G11 informa | `nota.py`, `pool.py`, `transcricao.py`, `pregate_risks` |
| Anotação pregate | `{code, uid, detalhe, correcao_sugerida}` dentro de `pregate` | só falha objetiva descarta; resto vira anotação/risco | `app/factories/agents/swarm/agentes/pregate.py` |
| Gate informativo G11 | bloco `g11` com checks/pass/falhas/na | **não veta** (`D3/D5/D17` no docstring) | `app/factories/agents/swarm/agentes/topo.py`, `metrics.py`, `cli.py` |
| Exclusão de faixa / t_min | motivo `antes_do_t_min` / `faixa_excluida` | descarta candidato no pregate; vira risco objetivo no pool; preflight acusa ERRO | `evidence.py`, `pregate.py`, `pool.py`, `helpers.py` |
| Bloqueio operacional | `SystemExit` com mensagem | bloqueia comando | `helpers.py`, `render.py`, `cli.py`, `postsend.py` |

### 2.2 Inventário (arquivo -> regra -> tipo -> consumidor)

| Arquivo | Regra / detector | Tipo | Consumidor / efeito |
|---|---|---|---|
| `app/factories/edit/preflight.py:64-204` `findings()` | `pronome_sem_referente`, `referente_ambiguo`, `palavrao`, `patrocinio`, `referencia_interna`, `comeca_no_meio`, `tela_cita_quem_ninguem_fala` | ERRO/AVISO | `helpers._preflight` agrega; também reusado por `swarm/agentes/nota.preflight_risks()` (`nota.py:28-47`) |
| `app/factories/edit/preflight.py:220-239` `logo_findings()` | `logo_no_quadro` (regra 12, janela visível x logo_boxes) | ERRO | `helpers._preflight` |
| `app/factories/edit/preflight.py:241-286` `photo_findings()`/`video_findings()` | `foto_split`, `split_sem_foto`, `foto_generica`, `foto_parada_demais`, `split_sem_video`, `video_terceiros`, `split_comeca_sem_video`, `video_logo_no_crop`, `video_curto/longo`, `video_sem_evidencia`, `imagem_negativa`, `video_r9_nao_revisado`, `video_ampliado` | ERRO/AVISO | `helpers._preflight` |
| `app/factories/edit/preflight.py:288-304` `hook_findings()` | `gancho_fraco`, `gancho_sem_sujeito` | AVISO | `helpers._preflight` |
| `app/factories/edit/preflight.py:412-501` `sentence_changes()`/`seam_findings()`/`structural_findings()` | `ressalva_cortada`, `emenda_em_fala`/`emenda_sem_pausa`, `marcador_orfao`, `corte_em_palavra_incerta`, `emendas_demais` | ERRO/AVISO | `helpers._preflight` |
| `app/factories/edit/preflight.py:509-526` `camera_findings()` | `sem_janela_camera` | AVISO | `helpers._preflight` |
| `app/factories/edit/preflight.py:581-721` `narrative_findings()`/`titulo_findings()`/`hook_payoff_findings()` | `final_incompleto`, `fases_invalidas`, `contexto_antes_do_gancho`, `fases_obrigatorias`/`sem_fases`, `sem_cold_open`, `titulo_sem_lastro`, `hook_sem_payoff` | ERRO/AVISO | `helpers._preflight` |
| `app/factories/edit/preflight.py:686-725` `broll_findings()` | `broll_receita_sem_suporte`, `broll_obrigatorio`, `broll_lacuna`, `broll_longo`, `broll_no_gancho`, `broll_na_emenda`, `broll_proximo`, `broll_desalinhado`; trava `BROLL_TRAVA` | ERRO/AVISO (trava separada) | `helpers._preflight` (`ignore_broll` só libera trava B-roll) |
| `app/factories/edit/preflight.py:739-801` `preroll_findings()`/`broll_source_findings()` | `preroll_ausente/curto/voz_cortada/voz_ia/longo`, `broll_ausente/broll_ia/broll_sem_manifesto/broll_nao_revisado/broll_sensivel` | ERRO/AVISO | `helpers._preflight` |
| `app/factories/edit/preflight.py:803-847` `advanced_findings()` | `elemento_cobre_rosto`, `cobre_marca_dagua`, `podcast_visivel_min/podcast_visivel` | ERRO/AVISO | **definido, mas sem chamador encontrado no código** (grep só achou definição em `preflight.py`) — risco de regra morta/fora da porta |
| `app/factories/edit/preflight.py:311-323` `categoria()` | classifica `estrutural/material_pendente/factual` | metadado (não bloqueia) | `helpers._preflight` (`f.setdefault("categoria", ...)`) |
| `app/core/compliance.py:41-93` `normalizar()/has_ai_term()/text_findings()/cta_errors()/english_findings()` | `menciona_ia`, `japones`, `marca_no_texto`, `nao_ingles`, CTA inválida | ERRO/AVISO (texto) ou lista de strings | `helpers._preflight` (marca/CTA/idioma de campos na tela), `post.validate()`, `render.validate_interludes()`/motion validate, `swarm/agentes/nota.code_risks()` |
| `app/factories/edit/compliance.py:1-2` | reexport de `core.compliance` | compat | chamadores legados `factories.edit.compliance` |
| `app/factories/edit/validar.py:33-80` `validate_recipe/clip/clip_strict/post()` | `schema_*` (tipo/obrigatório/valor/campo desconhecido) | ERRO/AVISO (post: desconhecido já ERRO) | `helpers._preflight` (recipe/clip), `helpers.validar_spec_estrito`, `render.py` (contrato antes do ffmpeg), `cli.cmd_validate`, `post.validate()` (estrutura) |
| `app/factories/edit/helpers.py:75-152` `validar_spec_estrito()`/`_persistir_spec()` | spec inválido na montagem; versão idêntica já existe (`content_hash`) | bloqueio `SystemExit` | `cli.cmd_clip` (antes de persistir/preflight), `render._validar_spec_freeze` (via helpers), `render` guarda de identidade |
| `app/factories/edit/helpers.py:153-323` `_preflight()` | orquestra detectores e decide bloqueio | ERRO bloqueia (com exceções por flag) | `cli.cmd_clip`, `cli.cmd_render` |
| `app/factories/edit/helpers.py:192-200,314-317` | `camera_refs_faltantes` (AVISO) + gate de render por câmera bloqueada | AVISO estrutural + bloqueio render | `helpers._preflight` (gera AVISO; bloqueia render se sem refs/sem decisão `no_camera`) |
| `app/factories/edit/helpers.py:212-219` | `faixa_excluida` (segmento cruza `policy.exclusoes`) | ERRO | `helpers._preflight` |
| `app/factories/edit/helpers.py:258-268` | `famoso_nao_declarado`, `cta_invalida`, `sem_cta` | ERRO/AVISO | `helpers._preflight` |
| `app/factories/edit/helpers.py:309-323` | política de bloqueio: `--preflight-only` (exit 0/1 por `--strict`), `camera_bloqueada`, `--ignore-broll` só para `BROLL_TRAVA`, `--ignore-preflight` para demais ERROs | bloqueio `SystemExit` | CLI (`clip`/`render`) |
| `app/factories/edit/render.py:99-122` `resolve_bed_assets()`/`audio_findings()` | `sfx_ausente`, `fx_asset_ausente`, `fx_audio_invalido` | ERRO/AVISO | preflight (`helpers`) e render (`_flush_plan_findings`/validação) |
| `app/factories/edit/render.py:550-564` `validate_interludes()` | valida interlúdios (overlay) | delega para `factories.motion.interludes` + compliance de texto | `helpers._preflight` e `render.render()` |
| `app/factories/edit/render.py:1034-1037` | interlúdios inválidos no render | bloqueio `SystemExit` | `render()` |
| `app/factories/edit/render.py:1080-1112` | tracking sem rosto / janela de câmera insuficiente (`tracking_sem_rosto`) e source vertical em receita split | bloqueio `SystemExit` | `render()` |
| `app/factories/edit/render.py:131-175,1215-1279` | loudnorm/verificação/medição de volume (`lufs_fora_do_alvo`) e pós-render de post | AVISO/warn (não derruba render) | `render()` registra em `warns`; post inválido vira `[post_invalido]` warning |
| `app/factories/edit/cli.py:404-528` `cmd_post_build()` | `validate` ERRO, stale ERRO/AVISO, edição manual (`conteudo_sha1` divergente), post.md manual | bloqueio `SystemExit` ou aviso | operador/CI |
| `app/factories/edit/cli.py:530-605` `cmd_post_check()` | `post_ausente`, `post_invalido`, `sem_versao_vigente`, `post_md_divergente`, `post_json_editado`, stale | ERRO => `SystemExit`; AVISO não | operador/CI |
| `app/factories/edit/post.py:449-510` `validate()` | hashtags obrigatórias ausentes, `menciona_ia`, `japones`, `nao_ingles`, `homoglifo`, `marca_bloqueada`, CTA, crédito ausente na descrição, `<`/`>` no YouTube, tags/tamanho IG/X, avisos de casa/checklist | ERRO/AVISO | `edit/cli post-build/post-check`, `campaign/postsend._textos`, `swarm/postpack` (indireto) |
| `app/factories/edit/post.py:513-533` `stale()` | `post_stale` (campos de texto mudaram) = ERRO; `post_stale_trechos` (trechos mudaram além da tolerância) = AVISO | ERRO/AVISO | `post-build`, `post-check`, `postsend._textos` |
| `app/factories/edit/post_io.py:92-160` `ensure()/refresh_base()/write_md()` | post inválido não grava; edição manual preservada; `.md` manual não sobrescrito sem force | bloqueio lógico/retorno de achados | `render` (ensure), `post-build` |
| `app/factories/campaign/postsend.py:329-419` `_textos()` | valida post (ERRO) + compara stale com spec vigente (ERRO/AVISO) antes de postar | bloqueio `SystemExit` (`texto reprovado`) | `cmd_post_send` |
| `app/factories/campaign/postsend.py:646-670` `cmd_post_send()` | pré-voo com ERRO bloqueia postagem (`--ignore-preflight` só explícito) | bloqueio `SystemExit` | operador |
| `app/factories/campaign/postsend.py:751-782` | falha ao atualizar tracking espelho | AVISO (não derruba envio) | `cmd_post_send` |
| `app/factories/agents/swarm/agentes/pregate.py:89-143` `detect()` | `pronome_sem_dono`, `abertura_host_cta`, `patrocinio`/`anuncio_inteiro`, `referente_ambiguo` (reuso preflight), `logo_no_quadro`, `apresentador_ausente` | detecção (sem formato comum) | `process()` |
| `app/factories/agents/swarm/agentes/pregate.py:223-308` `fix()/process()` | tenta consertar (swap hook, drop, overlay nome, refit); falha objetiva descarta; resto anota | descarte só objetivo; anotação | `pool._item()` |
| `app/factories/agents/swarm/agentes/pool.py:165-184` `objective_risks()` | `nao_renderizavel`, `duracao_fora`, região bloqueada (`toca região bloqueada`) + riscos de transcrição | risco (não remove; anota) | `pool._item()` |
| `app/factories/agents/swarm/agentes/pool.py:276-295` `anotar_ganchos_duplicados()` | `gancho_duplicado` | risco anotado (não remove/reordena) | `pool.run()` |
| `app/factories/agents/swarm/agentes/nota.py:28-67` `preflight_risks()`/`code_risks()`/`pregate_risks()` | reaproveita preflight (pronome/referente/patrocínio), compliance (IA/japonês/marca), anotações do pregate | risco `source=codigo` | `pool._item()` e `nota.run()` |
| `app/factories/agents/swarm/agentes/transcricao.py:307-384` `riscos_*()` | `fala_perdida`, `credito_bumper`, `legenda_corrompida`, `gancho_fora_da_janela` | risco `source=codigo` | `pool.objective_risks()`, `topo` (gancho/credito/fala) |
| `app/factories/agents/swarm/agentes/topo.py:125-193` `avaliar()` (G11) | `gancho_literal`, `fala_perdida` (medido/ruim/não medido), `sem_credito`, `duracao` na banda | gate informativo (`passa`/`falhas`/`na`) — **não veta** | `swarm/cli.py:408`, `metrics.py`, `moments_md.py` |
| `app/factories/agents/swarm/agentes/common.py:14-17` `RISK_CODES` | taxonomia de códigos de risco do swarm | enum informal | `nota.py`, `pregate_risks`, prompts/normalização |
| `app/factories/agents/swarm/agentes/evidence.py:93-141` `exclude_ranges()/blocked()/touches_blocked()` | `antes_do_t_min`, `faixa_excluida` (capítulo/campanha `exclusoes.json`) | bloqueio objetivo (descarta/anota risco) | `pregate`, `pool`, `heuristic/moments` (via params), `helpers._preflight` usa `policy.exclusoes` |
| `app/core/policy.py:184-287` `CampaignPolicy`/`FilePolicy` | regras de campanha: `t_min`, `exclusoes`, `hashtags_base`, `marcas_bloqueadas`, `regras_text`, `falantes`, `marca_dagua`, `preroll_tts_max_s`, `clip_template`, `defaults` | fonte de dados de regra | `helpers`, `render`, `post`, `postsend`, `pregate`, `nota`, `campaign_cfg` |
| `app/core/campaign_cfg.py:34-156` `load()/regras_text()/banda_dur()/swarm_params()` | mescla `campanha.json` + `CampaignPolicy`; banda de duração; injeta regras no swarm | fonte de dados/config de regra | `pregate`, `pool`, `metrics`, `common.ask` (injeta REGRAS.md) |
| `app/core/paths.py:206-209,274-283` `Campaign.config()/resolve_rel()` | resolve arquivos de config (`.clippia/` ou raiz legado); resolve caminhos de artefato | infraestrutura (não regra), mas define onde regras moram | policy/campaign_cfg/postsend |
| `app/factories/edit/recipe.py:121-141` (cit. doc 19) `validate_layers` | pilha `layers`/bloco divergente | ERRO na carga da receita | loader de receita (`recipe.load`) |

Observação de cobertura: o inventário cobre os pontos de partida pedidos e os consumidores diretos encontrados por leitura/grep. Há outros produtores menores de `AVISO/ERRO` no ecossistema de B-roll/efeitos/motion (`broll_slots`, `broll_resolve`, `effects/*`, `motion/*`) que já alimentam o mesmo pipeline de achados; eles devem ser migrados pelo mesmo contrato, mas não foram todos lidos linha a linha nesta auditoria.

## 3. Problemas de acoplamento (evidências)

1. **Detector ≠ decisor ≠ apresentador, mas estão colados.**  
   Evidência: `helpers._preflight()` (`helpers.py:153-323`) calcula script/timeline, chama ~15 detectores, resolve assets/receita/plano B-roll, cruza câmeras, lê áudio para seams, calcula fotos/cards/video, mescla achados, categoriza, gera markdown, imprime, decide exit code e levanta `SystemExit`. O detector de preflight (`preflight.py`) está relativamente puro, mas a política de bloqueio está no helper.

2. **Dois formatos de achado incompatíveis.**  
   Evidência: preflight usa `{nivel,codigo,t,msg}` (`preflight.py:64,349, 793-800`); schema/JSON schema usa `{nivel,codigo,caminho,msg}` (`validar.py`, `jsonschema_lite` via uso); post usa `_f(nivel,codigo,caminho,msg)` (`post.py:387-389`); swarm usa `{code,detail,source}` (`transcricao.py:47-50`, `pool.py:550`, `nota.py:43-66`). Isso obriga adaptadores ad hoc (`pregate_risks` mapeia códigos manualmente em `nota.py:56-66`; `nota.preflight_risks` traduz preflight em risco em `nota.py:28-47`).

3. **Mesma regra duplicada em motores diferentes.**  
   Evidência: pronome/referente/patrocínio existem no preflight (`preflight.py:120-188`) e são rechecados no swarm (`pregate.detect` chama `nota.preflight_risks` -> `preflight.findings`, `pregate.py:116-124`; `nota.code_risks` também chama preflight, `nota.py:49-54`). Compliance de IA/japonês/marca existe em `core/compliance.py` e é usada tanto por preflight (`helpers.py:263`) quanto por post (`post.py:470-479`) quanto por nota (`nota.py:49-53`). Regras de CTA existem como `cta_errors` (strings) em compliance e viram ERRO no preflight (`helpers.py:265`) e no post (`post.py:480-481`).

4. **Severidade e bloqueio variam por chamador.**  
   Evidência: em preflight, ERRO bloqueia render salvo `--ignore-preflight`/`--ignore-broll` (`helpers.py:318-323`). Em `--preflight-only`, ERRO não vira exit != 0 sem `--strict` (`helpers.py:310-313`); o manual documenta “ler `preflight.md`, não o exit code” (`23-manual-operacional-agente.md:19,99`). Em postsend, qualquer ERRO no preflight.md bloqueia salvo `--ignore-preflight` (`postsend.py:665-670`). Em post-build, ERRO de validação/stale bloqueia gravação (`cli.py:434-458,505-514`). No swarm, riscos não removem (`pool.py:165-184`, `nota.py:2-4`) e G11 “só informa: nunca remove, reordena ou reprova” (`topo.py:8-10`). O significado de “ERRO” não é global.

5. **Fonte de regra de campanha duplicada/mesclada em dois caminhos.**  
   Evidência: `campaign_cfg.load()` carrega raw `campanha.json` e mescla `FilePolicy().load()` (`campaign_cfg.py:40-57`), enquanto vários consumidores chamam `FilePolicy().load()` direto (`helpers.py:160-162`, `render.py:910`, `postsend.py:336`, `pregate.py:41`, `nota.py:144`). `pregate` usa ambos (`campaign_cfg.load` e `FilePolicy().load`, `pregate.py:40-41`). `evidence.exclude_ranges` lê `exclusoes.json` por conta própria (`evidence.py:36-42`) enquanto `policy.exclusoes` também vem de `exclusoes.json` (`policy.py:259-264`) e `helpers` checa `policy.exclusoes` (`helpers.py:216-218`). Há risco de drift semântico.

6. **Bloqueios de post misturam contrato, migração de formato, I/O e decisão.**  
   Evidência: `postsend._textos()` (`postsend.py:329-419`) lê post.yaml canônico, valida, calcula stale contra spec vigente, lê formatos legados (`post.json`/`*.post.json`), deriva seed determinístico quando falta post, injeta créditos/hashtags finais e devolve erros textuais. Isso mistura leitura, compatibilidade legada, regra de negócio e preparação de payload.

7. **Render faz validação, planejamento, decisão de promoção, pós-processo de post e log de warning no mesmo fluxo.**  
   Evidência: `render.py:901+` valida contrato/schema, resolve receita/assets, aloca versão, aplica trava de identidade (`content_hash`), valida interlúdios (`1034-1037`), aborta por tracking sem rosto/source inválida (`1080-1112`), mede loudnorm e transforma falha em warning (`1215-1238`), gera/garante post e transforma falha em warning (`1241-1279`), promove/rebaixa arquivos.

8. **Regra morta ou fora da porta.**  
   Evidência: `preflight.advanced_findings()` está implementada (`preflight.py:813-847`), mas grep não encontrou chamadores fora da definição. Isso indica custo de manutenção: regra existe, mas ninguém sabe se está ativa.

9. **Política de override do usuário é implícita e desigual.**  
   Evidência: `--ignore-preflight` ignora ERROs “normais”, mas não trava B-roll (`helpers.py:318-322`); `--ignore-broll` libera só códigos em `BROLL_TRAVA` (`preflight.py:659-660`). Postsend aceita `--ignore-preflight` e só registra (`postsend.py:668-669,748,772`). Não existe matriz declarativa de “quais regras podem ser aceitas manualmente, por quem, com que registro”.

10. **Sinais de regra vazam para formatos de relatório.**  
    Evidência: postsend procura ERRO no preflight por regex no markdown (`postsend.py:665-667`: `^- \*\*ERRO\*\* ...`). O bloqueio depende do formato textual do relatório, não de um artefato de decisão estruturado.

## 4. Arquitetura alvo desacoplada

### 4.1 Princípios

- **Detector puro**: calcula achados a partir de um contexto; não imprime, não lê CLI args, não decide exit code.
- **Política de decisão separada**: recebe achados + contexto de execução e decide `bloquear`, `avisar`, `anotar`, `ignorar com justificativa`.
- **Contrato único de finding**: um shape canônico interno; adaptadores nas bordas para formatos legados.
- **Origem da regra explícita**: cada achado carrega `source`/`rule_id`/`domain`/`severity`/`override_policy`.
- **Sem mudança de comportamento por padrão**: primeira migração só encapsula o que já existe.
- **Portas existentes preservadas**: `core` não importa `factories`/`cli`; swarm continua sem depender de detalhes de render além das portas já permitidas.

### 4.2 Contrato alvo (interno)

```python
# shape conceitual (não implementar neste PRD)
Finding = {
    "rule_id": "preflight.pronome_sem_referente",   # estável
    "domain": "preflight|compliance|post|swarm|campaign|schema|render",
    "severity": "ERRO|AVISO|INFO",
    "blocking": "hard|overridable|never",             # política padrão da regra
    "code": "pronome_sem_referente",                  # compat legada
    "message": "...",
    "path": "$.descricao_yt" | None,                 # para schema/post
    "t": 12.3 | None,                                  # para timeline
    "evidence": {...},                                 # ids, trecho, campos, faixa
    "source": "codigo|modelo|usuario|derivado",
}
```

Regras de compatibilidade:
- Preflight markdown continua sendo gerado a partir de `Finding` (mesmos códigos/níveis/texto inicial).
- Post validate/stale continua retornando o shape atual via adaptador até a fase final.
- Swarm continua recebendo `code_risks` via adaptador (`risk_code = mapping[rule_id]`).
- `preflight.md` passa a ter espelho estruturado (`preflight.json` ou bloco JSON) para consumidores máquina (postsend/workflow), eliminando regex em markdown.

### 4.3 Componentes alvo

1. **Rule Registry (catálogo declarativo)**  
   Cadastro único de metadados por regra: id, domínio, severidade padrão, bloqueio padrão, quem pode sobrescrever, mensagem padrão/categoria, mapeamento legado.  
   Local sugerido: `app/core/rules/registry.py` (ou `app/rules/` se ficar fora de `core`; decidir na implementação respeitando a guarda de arquitetura).

2. **Rule Context**  
   Objeto de entrada normalizado: campanha/policy, spec, recipe, timeline, script, transcript health, episode map, artefatos disponíveis, flags de execução. Evita cada detector carregar campanha do seu jeito.

3. **Detectors por domínio**  
   - `preflight.detectors.*` (pronome, hook, seam, narrativa, broll, logo, preroll, etc.)
   - `compliance.detectors.*` (texto/CTA/idioma/marca/IA)
   - `post.detectors.*` (schema, stale, md divergente, base desatualizada)
   - `swarm.detectors.*` (pregate/transcricao/evidence/ganchos duplicados)
   - `schema.detectors.*` (já existe via jsonschema_lite; só adaptar)

4. **Decision/Policy Engine**  
   Função pura: `decide(findings, context, overrides) -> DecisionReport`.  
   Responsável por aplicar:
   - `--ignore-preflight` (somente regras overridable não-BROLL, como hoje);
   - `--ignore-broll` (somente `BROLL_TRAVA`);
   - `--strict` no preflight-only;
   - “G11 nunca veta”;
   - “tracking/manual-draft é AVISO não-blocking” (já decidido em regras recentes do workflow, quando aplicável);
   - bloqueios de usuário (`clip-review`/`gatilhos-approve`/confirmações) permanecem fora da IA.

5. **Reporters/Adapters**  
   - Markdown humano (`preflight.md` igual no conteúdo essencial).
   - JSON máquina (`preflight.json`/`post-check.json` ou campo estruturado no retorno).
   - Adaptador swarm risk.
   - Adaptador CLI (`SystemExit` só na borda).

### 4.4 Mapa “quem decide bloquear” (alvo)

| Domínio | Detector | Quem decide bloquear |
|---|---|---|
| Preflight clip | `preflight.detectors` | `DecisionEngine` chamado por comando render/clip/preflight |
| Câmera bloqueada | regra estrutural `camera_refs_faltantes` + decisão `no_camera` | `DecisionEngine` (regra hard-block em modo render) |
| Post validate/stale | `post.detectors` | `post-build/post-check/postsend` via `DecisionEngine` |
| Post-send preflight | leitura de `preflight.json` (fallback md) | `postsend` via `DecisionEngine` |
| Swarm pregate | `swarm.detectors.pregate` | política swarm: só falha objetiva descarta; resto anota |
| Swarm pool/nota | detectores de risco | política swarm: nunca descarta por risco |
| G11 | `topo.avaliar` | política G11: informativo, nunca veta |
| Render pós-processo | loudnorm/post-md/tracking espelho | política explícita: warn/erro operacional conforme regra |

### 4.5 Contratos de interface propostos

```python
class Rule(Protocol):
    rule_id: str
    def evaluate(self, ctx: RuleContext) -> list[Finding]: ...

def evaluate_rules(ctx: RuleContext, domains: list[str]) -> list[Finding]: ...
def decide(findings: list[Finding], *, mode: str, overrides: set[str]) -> DecisionReport: ...
```

`mode` exemplos: `render`, `preflight_only`, `post_build`, `post_check`, `post_send`, `swarm_pool`, `swarm_nota`, `metrics`.

`DecisionReport` mínimo:
- `findings` (normalizados)
- `errors`, `warnings`, `infos`
- `blocking_findings` (após overrides)
- `exit_code` sugerido
- `machine_readable` (dict para JSON)

## 5. Fases de migração (pequenas, seguras, no-op)

### Fase 0 — Baseline e caracterização (no-op)
- Congelar comportamento atual com testes de caracterização nos pontos críticos:
  - `helpers._preflight` (ERRO bloqueia, `--ignore-preflight`, `--ignore-broll`, `--preflight-only --strict`, `camera_refs_faltantes`).
  - `post.validate`/`post.stale` (códigos e níveis).
  - `postsend._textos` (stale/validate/legado).
  - `pregate.process` (descarta só objetivo; anota o resto).
  - `topo.avaliar` (nunca veta; n/a de fala perdida).
- Criar snapshot tests do `preflight.md` para 1-2 fixtures existentes (sem tocar em `bruto/`).
- Critério de saída: baseline verde; nenhum comportamento alterado.

### Fase 1 — Contrato interno + adapters (no-op)
- Introduzir `Finding`/`DecisionReport` e adaptadores:
  - `from_preflight_dict`, `to_preflight_dict`
  - `from_post_dict`, `to_post_dict`
  - `to_swarm_risk`, `from_swarm_risk`
- Implementar `Rule Registry` só com metadados das regras já existentes (sem mover lógica).
- Fazer `helpers._preflight` usar adapter só na borda; manter `preflight.py` intacto.
- Critério de saída: markdown/exit codes idênticos.

### Fase 2 — Decision engine central (no-op)
- Extrair de `helpers._preflight` a política de bloqueio para `decide(...)`.
- Posts end passa a ler decisão estruturada (novo `preflight.json` ao lado do `preflight.md`), com fallback regex legado temporário.
- `cli post-build/post-check` usam `DecisionReport` para resumir ERRO/AVISO, mas mantêm códigos/mensagens.
- Critério de saída: mesmas decisões para os mesmos inputs.

### Fase 3 — Desacoplar compliance e fontes de campanha
- Tornar `CampaignPolicy`/`FilePolicy` a fonte canônica de dados de regra de campanha.
- `campaign_cfg.load()` vira composição explícita (ou fachada) sem duplicar semântica de exclusão/t_min.
- `evidence.exclude_ranges` e `policy.exclusoes` passam a compartilhar um resolvedor único.
- Centralizar `has_ai_term`/marca/CTA/idioma como detectores de compliance reutilizados por preflight, post e swarm (sem reimport ad hoc).
- Critério de saída: mesmas regras, menos leituras divergentes.

### Fase 4 — Migrar domínios de detector
- Migrar em fatias pequenas:
  1. preflight determinístico puro (já quase puro).
  2. post validate/stale.
  3. swarm pregate/transcricao/ganchos duplicados.
  4. render checks operacionais (interlúdios, tracking_sem_rosto, source orientation).
- A cada fatia: manter adapter de formato antigo.
- Critério de saída: cada domínio com testes próprios e sem decisão de bloqueio embutida.

### Fase 5 — Limpeza controlada
- Remover regex em markdown no postsend (após janela de compatibilidade).
- Marcar/decidir `advanced_findings()` (ligar ao pipeline com teste ou remover com evidência de desuso).
- Documentar matriz de overrides permitidos.
- Atualizar docs de arquitetura (`06`, `08`, `19`, `21`, `23`) com o contrato único.

## 6. Critérios de aceite

1. **No-op comprovado**: para fixtures atuais, os códigos/níveis de achados e as decisões de bloqueio permanecem iguais (exceto formato interno não exposto).
2. **Contrato único**: todo novo detector retorna `Finding`; adaptadores cobrem formatos legados.
3. **Bloqueio centralizado**: nenhuma decisão de `SystemExit` por regra de negócio fica espalhada fora da borda CLI/runner, exceto wrappers temporários documentados.
4. **Postsend sem regex de markdown**: decisão usa artefato estruturado (fallback legado só durante migração).
5. **Swarm preservado**: riscos continuam anotados (`source=codigo/modelo`), G11 continua informativo, sem veto.
6. **Regras de usuário preservadas**: `clip-review`/`gatilhos-approve` continuam manuais; `--ignore-preflight`/`--ignore-broll` mantêm semântica atual.
7. **Fonte de campanha unificada**: `t_min`/exclusões/marcas/hashtags/regras_text têm resolvedor canônico.
8. **Rastreabilidade**: cada finding inclui `rule_id` e origem.

### Testes mínimos (quando implementar)

- Unit: adaptadores de formato (`preflight/post/swarm`).
- Unit: `decide()` com matriz de override (`ignore_preflight`, `ignore_broll`, `strict`, modos).
- Caracterização: `preflight.findings` + `helpers._preflight` (inclui `camera_refs_faltantes` + no_camera).
- Caracterização: `post.validate`/`post.stale` códigos e severidades.
- Caracterização: `pregate.process` (conserta/anota/descarta objetivo).
- Caracterização: `topo.avaliar` (n/a fala perdida não conta como aprovado).
- Integração leve: `post-check` e `post-send` dry-run bloqueiam por stale/ERRO como antes.
- Regra morta: teste explícito para `advanced_findings` (ou remoção documentada).

## 7. Riscos / o que não fazer

- **Não mudar regra junto com refactor.** Cada fase é no-op comportamental.
- **Não trocar “ERRO/AVISO” por “warning genérico” no usuário.** Manter códigos e mensagens reconhecíveis.
- **Não mover gates humanos para automação.** `clip-review`, `gatilhos-approve` e confirmações de envio seguem do usuário.
- **Não deixar o swarm bloquear por risco textual.** D3/D5/D17 do topo e regra “nunca remove por risco” continuam.
- **Não criar segundo config paralelo.** Registry de regras não substitui `settings/*.yaml`/`campanha.json`/`REGRAS.md`; só cataloga metadados e wiring.
- **Não quebrar compatibilidade de artefatos.** `preflight.md`, `post.yaml`, `post.md`, `moments.json`, `_g11` precisam continuar legíveis.
- **Não depender de regex de markdown como contrato de longo prazo.** Manter só como fallback temporário.
- **Não esconder falha operacional.** Erros de I/O/probe/render continuam nomeados (podem virar findings operacionais, mas sem silenciar).
- **Não tocar `bruto/`.**

## 8. Definição de pronto

O desacoplamento é considerado pronto quando:
- existe um catálogo de regras com `rule_id`, severidade, domínio e política de override;
- detectores retornam `Finding` canônico e os adaptadores preservam os formatos legados;
- a decisão de bloqueio de preflight/post está centralizada e coberta por testes de caracterização;
- postsend/CLI consomem decisão estruturada (sem regex no markdown como fonte primária);
- swarm continua anotando riscos sem veto indevido e G11 continua informativo;
- as fontes de regra de campanha (`policy/campaign_cfg/exclusoes`) estão unificadas por resolvedor canônico;
- docs de arquitetura/manual operacional foram atualizados para apontar o novo contrato;
- nenhuma regra de negócio mudou sem teste e nota explícita de migração.

## 9. Evidências principais (leitura)

- `app/factories/edit/preflight.py:1-847` — detectores de preflight, categorias, BROLL_TRAVA, hook/CTA/narrativa/B-roll/logo/advanced.
- `app/factories/edit/helpers.py:19-323` — orquestração do preflight, persistência spec, bloqueios por flag/câmera.
- `app/factories/edit/render.py:46-123,550-564,901-1130,1215-1325` — validação/guarda de identidade/interlúdios/tracking/loudnorm/post no render.
- `app/factories/edit/cli.py:73-121,132-218,389-605,1038-1047` — comandos clip/render/post-build/post-check e flags de preflight.
- `app/factories/edit/post.py:103-533` — contrato post/1, validate/stale/seed/render_md.
- `app/factories/edit/post_io.py:1-160` — I/O fino post.yaml/post.md, ensure/refresh/write.
- `app/factories/edit/validar.py:1-80` — validação schema recipe/clip/post.
- `app/core/compliance.py:1-93` — normalização, IA/japonês/marca/CTA/inglês.
- `app/core/policy.py:1-287` — CampaignPolicy/FilePolicy, clip_template, defaults, exclusoes.
- `app/core/campaign_cfg.py:1-156` — load/merge/banda_dur/swarm_params/regras_text.
- `app/core/paths.py:206-315` — config paths, tracking, resolve_rel.
- `app/factories/campaign/postsend.py:311-419,614-783` — textos/validação/stale/post-send bloqueio preflight/tracking warn.
- `app/factories/agents/swarm/agentes/pregate.py:1-329` — detect/fix/process (anota, descarta só objetivo).
- `app/factories/agents/swarm/agentes/pool.py:165-184,276-295,529-668` — objective risks, gancho duplicado, pipeline pool.
- `app/factories/agents/swarm/agentes/nota.py:1-198` — preflight_risks/code_risks/pregate_risks, sem veto.
- `app/factories/agents/swarm/agentes/common.py:14-105` — RISK_CODES, injeção de REGRAS.md.
- `app/factories/agents/swarm/agentes/evidence.py:36-141` — exclusões/t_min/heat/tags.
- `app/factories/agents/swarm/agentes/topo.py:1-193` — G11 informativo.
- `app/factories/agents/swarm/agentes/metrics.py:317-520` — G11/nota/exec no relatório.
- `app/factories/agents/swarm/agentes/transcricao.py:1-384` — riscos determinísticos de transcrição.
- `app/factories/agents/swarm/cli.py:408` — grava `doc["g11"]`.
- `docs/planejamento/arquitetura/06-principios-e-portas.md:1-32` — princípios/portas/config.
- `docs/planejamento/arquitetura/08-momentos-e-prevoo.md:1-45` — contrato preflight/gate.
- `docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md:78-87` — travas e regras operacionais.
- `docs/planejamento/arquitetura/21-seo-postagem.md:1-32` — post.yaml/post-check/stale.
- `docs/planejamento/arquitetura/23-manual-operacional-agente.md:1-200` — operação real, ERRO bloqueia, exit 0 no preflight-only, gates humanos.
