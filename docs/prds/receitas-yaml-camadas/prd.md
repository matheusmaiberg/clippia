# PRD — Receitas e specs em YAML total, em camadas (estilo CapCut)

**Arquivo:** `docs/prds/receitas-yaml-camadas/prd.md`
**Status:** implementado (2026-12-14), mergeado na `main` via PR #24 (2026-12-15) — F0–F3 concluídas; ver `plano-implementacao.md` (Apêndice A = tabela de presets) e `gates.md` (evidência registrada no fechamento de 2026-12-15: testes dos gates 47/47 OK isolados em checkout limpo; suíte completa limpa com falhas alheias, detalhadas em `gates.md`). Doc canônica atualizada: `docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md`.
**Data:** 2026-12-14
**Documentos irmãos:** `plano-implementacao.md`, `gates.md` (a escrever após a aprovação deste desenho)
**Relação com PRDs anteriores:** sucede `render-declarativo-camadas-prd.md` (camadas declarativas + validação; item `layers[z]` foi substituído por slots V10–V80 na `effects-library`, sem implementação do YAML). Contradiz conscientemente a elicitação de 2026-12-13 que rejeitou YAML total para o artefato congelado — a decisão do usuário em 2026-12-14 foi YAML total com loader estrito (ver §6).

Legenda: **[V]** verificado no repositório (medição, arquivo:linha ou comando) · **[H]** hipótese a confirmar na implementação.

---

## 1. Problema

As 15 receitas atuais são `recipe.json`, e o spec de cada clipe é `clip.json` — formatos legíveis para máquina, ruins para humano e para modelo de IA com pouco contexto. O usuário sente que "não tá legal": os nomes misturam formato visual, acessório e caso específico (`simple/plus`, `simple/plus-hasta`, `split/papel`, `gaming/split-uefn-emiru`), chave faltando é pulada em silêncio (foi assim que a dark-motivation saiu a −24 LUFS sem erro), e editar/derivar exige copiar JSON na mão. Ele pede: separar as receitas em **camadas** (como um editor estilo CapCut) e escrever tudo em **YAML**, "pra ficar fácil de ler e gastar menos tokens".

### 1.1 Estado atual

| Área | Hoje | Evidência |
|---|---|---|
| Receitas | 15 `recipe.json` (**[V]** varredura 2026-12-14): 5 variantes sem `version` própria no arquivo, resolvendo por herança da raiz | `app/factories/edit/recipes/**` |
| Loader | `deep_merge` de JSON, sem validação de schema no caminho do render | `recipe.py:16-58` |
| Ordem visual | Fixa no código via slots V10–V80 (`graph.py`); grade depois dos brolls desde o PR #15 | `graph.py:837,909,993` |
| Specs | `clip/1` JSON em `_fontes/<v>/clip.json`, amarrado por sha1 em `review.json`/`post.json` | `schemas/clip-1.schema.json`, `fases.json:14` |
| Bugs recentes de receita | loudnorm ausente (silencioso), `cada_s=5` incompatível com 2 brolls, CRF 20 em tudo (arquivos grandes), `cut_rules` 25–60 uniforme contra alvo ≤25s | esta sessão, PRs #12–#15 |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Nome de preset não diz o que o espectador vê; formato, acessório e caso específico misturados no mesmo nome | inventário das 15 receitas **[V]** |
| P2 | Chave faltando = comportamento silenciosamente errado (loudnorm, cada_s, grade) | dark −24 LUFS **[V]**; elicitação anterior |
| P3 | Variantes sem `version` própria: a versão congelada no spec não identifica a variante | 5 arquivos **[V]** |
| P4 | JSON cru como superfície de edição: modelo menor copia/edita na mão, descobre schema tarde | sessão sean-omalley **[V]** |
| P5 | Receita é um bloco único: trocar um acessório (broll, grade, hook) exige receita nova ou override opaco | `simple/plus*` **[V]** |

## 2. Objetivos

| ID | Objetivo | Medida |
|---|---|---|
| O1 | Receita e spec autorais em YAML legível, em camadas declaradas | `recipe.yaml`/`clip.yaml` com pilha de camadas explícita (§7.1) |
| O2 | Nome de preset = família visual + no máximo um traço; acessórios são camadas/parâmetros, não nomes novos | tabela de presets novos na implementação; antigos viram alias (§7.3) |
| O3 | Chave faltando/desconhecida/duplicada = ERRO nomeado com caminho, na carga — nunca silencioso | loader estrito (§7.2) + teste por classe de erro |
| O4 | Economia de tokens na leitura/edição de receitas e specs | medir antes/depois num spec mediano (~2,4 KB JSON) **[H]** |
| O5 | Reprodutibilidade intacta: clipe entregue continua reproduzível pelo snapshot congelado | snapshot canônico por versão (§7.4), sha sobre serialização canônica |

## 3. Não-objetivos (YAGNI explícito)

- Editor visual/interativo estilo CapCut de verdade (timeline clicável): o desenho é *declarativo em texto*, como a pilha de camadas do CapCut, sem UI nova.
- Migrar/reescrever clipes já entregues: `clip.json` histórico permanece leitura válida para sempre (leitor duplo permanente nos congelados).
- Mudar o motor de render (`graph.py` slots V10–V80 continuam sendo quem monta o filtro).
- Reordenar a cadeia de **áudio** por camadas: áudio segue a ordem fixa atual (concat → atempo → sfx → música → loudnorm), que é correta.
- Renomear campanhas, pastas de clipe ou receitas já postadas nos artefatos entregues.

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Usuário-revisor | Ler receita/spec em 1 tela e entender a pilha | Caçar JSON de 25 chaves |
| Agente-modelo-menor | Editar YAML curto e validado na hora, com erro que diz o conserto | Tropeçar em coerção silenciosa nem montar derivado na mão |
| QA/auditoria | Snapshot congelado + sha estável meses depois | Ver `review.json`/`post.json` perderem a amarração |
| Dev-mantenedor | Um loader só (`cliplayout`/recipe), sem dual-write eterno de formatos novos | Dois formatos de escrita convivendo sem prazo |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | Loader de receita aceita `.yaml` (novo, principal) e `.json` (legado) com a MESMA validação estrita; resolução por `extends` idêntica. |
| RF2 | Spec novo é gravado como `clip.yaml` canônico em `_fontes/<v>/`; leitura aceita `clip.json` legado em qualquer `_fontes/<v>/` existente. |
| RF3 | Toda receita declara `layers:` (pilha visual com `id` + parâmetros da camada); o `graph.py` consome a pilha via slots existentes — sem `layers`, vale a pilha default atual (compat). |
| RF4 | Presets renomeados por família visual; nomes antigos continuam resolvendo como alias (com AVISO de deprecação), inclusive nos specs congelados. |
| RF5 | Snapshot por versão continua existindo: receita resolvida congelada junto ao spec daquela versão, em serialização canônica única (§7.4). |
| RF6 | Erro de YAML/validação nomeia arquivo, caminho do campo e correção sugerida; exit ≠ 0 no comando que montou/derivou. |

### 5.2 Não funcionais

- Determinismo: dump canônico com chaves ordenadas, indentação fixa, `\n` LF, UTF-8 — sha1 calculado sobre ESSES bytes, jamais sobre o texto que o agente digitou.
- Escrita atômica (`.tmp` + rename) em todo artefato novo; nunca sobrescrever versão entregue.
- Desempenho: YAML de receita/spec é pequeno (<10 KB); custo de parse é irrelevante na CPU atual **[H]**.
- Caminhos continuam travados em `settings/*.yaml`; nenhuma flag nova muda diretório de saída.

## 6. Alternativas e escolha

| Alternativa | Leitura/tokens | Risco | Esforço | Veredito |
|---|---|---|---|---|
| **A. YAML total + camadas + loader estrito (escolhida pelo usuário)** | Boa | Médio — armadilhas conhecidas, mitigáveis no loader (§7.2) | M | Escolhida |
| B. YAML só nas receitas, spec JSON canônico | Boa nas receitas | Baixo | M | Rejeitada pelo usuário (quer total) |
| C. JSON + camadas + schema (PRD antiga como está) | Ruim | Baixo | M | Rejeitada: não resolve leitura/tokens nem nomeação |

Armadilhas do YAML que o desenho A **precisa** neutralizar (todas verificadas na elicitação de 2026-12-13 com os dados reais): título com `:` sem aspas vira dicionário; `#tag` vira comentário; `on/off/yes/no` vira bool; `1:20` vira número; chave duplicada some em silêncio; indentação errada parseia como estrutura errada válida; âncoras criam acoplamento invisível e destroem determinismo de bytes.

## 7. Solução escolhida

### 7.1 Camadas (a pilha declarada na receita)

A pilha visual declarada na receita, consumida pelos slots existentes do `graph.py` (V10–V80), de baixo para cima:

```
layout        # janela/split/tela-cheia, crop e tracking por falante
broll         # inserts (janela temporal, ≤2s) — pode não existir na pilha
grade         # cor/vinheta aplicada DEPOIS do broll (camada superior de imagem)
overlays      # efeitos/HyperFrames (pops de imagem, lower thirds)
texto         # hook + cartões + legenda (uma camada `text`, ASS único)
marca         # watermark (depois da grade, legível)
audio         # cadeia fixa separada (não entra na pilha visual)
encode        # crf/preset (default econômico, não CRF 20)
```

Regra herdada do PR #15: `grade` fica acima de `broll`; `texto`/`marca` ficam acima da grade, limpos. Empate de ordem entre camadas é erro de validação.

### 7.2 Loader estrito (o coração anti-bug)

Construído sobre PyYAML `safe_load` com construtores/agregados próprios:

1. **Rejeita** chaves duplicadas no mesmo nível (erro com linha).
2. **Rejeita** âncoras, aliases e merge keys (`<<`) em receita/spec.
3. **Campos de texto conhecidos são sempre string** (`hook`, `title`, `cta_question`, `descricao`, `tags[]`): o loader rejeita (não coage) valor não-string com erro "ponha entre aspas".
4. **Valida contra o schema** (`recipe/1`, `clip/1`): campo desconhecido, tipo errado ou obrigatório ausente = ERRO com `$.caminho` — nunca AVISO silencioso; o validador roda na carga da receita e na montagem do spec, não só no pré-voo.
5. Defaults explícitos e auditáveis: todo campo que hoje vive escondido no código (ex.: `cada_s` default de broll) passa a ter default **declarado na receita resolvida** e visível no snapshot.

### 7.3 Nomes de presets

Família visual primeiro, um traço no máximo; acessórios (hook ligado, broll, grade) viram camadas/parâmetros da receita, não sufixo de nome. Nomes antigos viram **alias de leitura** (resolvem com AVISO), nunca renomeados nos artefatos já entregues. A tabela nome-novo ↔ nome-antigo é parte da implementação e entra neste PRD como apêndice aprovado antes do código **[decisão na implementação, com OK do usuário]**.

### 7.4 Snapshot e sha (reprodutibilidade)

- Por versão, `_fontes/<v>/` grava: `clip.yaml` (spec canônico), `recipe.yaml` (receita resolvida congelada, com `extends` achatado) e `saida.json` (metadados/shas, como hoje).
- O sha de auditoria (`clip_json_sha1` em review/post) passa a ser calculado sobre a **serialização canônica** (dump ordenado LF UTF-8) do spec — o campo mantém o nome por compatibilidade, com o significado documentado; specs legados em JSON continuam com sha sobre os bytes do arquivo.
- `fases.json` e leitores (`promoted_clip`, audit, postsend) passam a resolver o artefato por `cliplayout` (um resolver só: `clip.yaml` OU `clip.json` legado).

### 7.5 Migração

1. Loader duplo (YAML+JSON) com validação estrita → 2. Receitas convertidas para YAML (15 arquivos; JSON antigo sai do repo, leitura dele continua no loader) → 3. Escrita nova em YAML (specs e snapshot) → 4. Presets renomeados com alias. Clipes já entregues em `cortes/` **não são tocados**. Rollback: reverter o commit da migração restaura os JSON (nenhum dado de usuário é migrado).

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Receitas/spec no repo e nas versões novas em YAML | 15/15 receitas; 100% dos specs novos | 2–3 |
| Chave faltando/desconhecida em receita | ERRO nomeado na carga, 0 silenciosos | 1 |
| Tokens de um spec mediano (ler+editar) | redução medida vs JSON atual | 3 **[H]** |
| Clipes legados abrindo/renderizando | 100% dos `clip.json` existentes legíveis (`--preflight-only` amostras) | 2–3 |
| Suíte existente | verde (goldens regenerados só onde o desenho muda) | todas |

## 9. Riscos

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Coerção YAML muda valor de título/hook sem erro visível | 5 | 4 | 20 | §7.2 itens 3–4 (string forçado + schema na carga) | [V] armadilha provada nos dados |
| R2 | Dois formatos de leitura viram permanência acidental | 3 | 3 | 9 | Escrita nova só YAML; leitura JSON só para congelados legados, sem prazo de morte | [V] |
| R3 | Sha sobre YAML digitado quebra review/post antigos | 4 | 2 | 8 | Sha sobre serialização canônica; legados intactos (§7.4) | [V] |
| R4 | Renomear presets quebra memória de comandos do usuário/agentes | 3 | 4 | 12 | Alias permanente de leitura com AVISO (§7.3) | [H] |
| R5 | YAML não economiza token como esperado | 2 | 3 | 6 | Medir na fase 3; se neutro, o ganho de leitura já justifica | [H] |

## 10. Fases (proposta — plano detalhado após aprovação)

| Fase | Entrega | Gate |
|---|---|---|
| **F0** | Loader estrito dual-read (YAML+JSON) + validação com caminho do campo | testes existentes verdes; erro nomeado em chave duplicada/desconhecida |
| **F1** | Receitas convertidas para YAML com `layers:` declaradas (default = pilha atual dos slots) | goldens byte-idênticos de saída para receitas sem broll novo; suíte verde |
| **F2** | Escrita de specs novos em `clip.yaml` + snapshot canônico + leitores unificados (`cliplayout`) | clipes legados legíveis (amostras); pré-voo/render de um clipe novo ponta a ponta |
| **F3** | Renomeação de presets por família visual com alias; doc canônica (`19-receitas-podcast-e-regras.md`) atualizada | OK do usuário na tabela de nomes antes do merge |

## 11. Perguntas em aberto

1. A tabela de nomes novos dos presets (família visual + traço) será aprovada nome a nome antes da F3 — quem propõe a lista: este PRD na implementação, com seu OK.
2. O snapshot congelado vira `recipe.yaml`+`clip.yaml` (proposta §7.4) — confirma que tudo bem o nome do artefato mudar para versões novas, mantendo legado?
3. `post.json`/`review.json` (fora do escopo YAML total desta rodada) continuam JSON — OK manter?
