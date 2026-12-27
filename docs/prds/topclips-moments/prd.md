# PRD — Referências permanentes: top clips no moments.md

**Arquivo:** `docs/prds/topclips-moments/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-24
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`
**Relação com PRDs anteriores:** complementa `docs/prds/busca-rapida/prd.md` e `docs/prds/busca-total/prd.md` (formas de buscar). Não substitui `moments.md`/`snapshot` do scraper — adiciona uma seção eternizada nele.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

---

## 1. Problema

Os clipes que mais performam numa campanha vivem num snapshot do scraper (`top_clips` em `data/campaigns/<id>/campanha.yaml`), mas o arquivo que o agente **já abre** para decupar — `documentos/moments.md` — não os referencia. O usuário quer o top sempre visível ali, como referência de gancho/embalagem, sem baixar clipe nenhum nem processar áudio: o Short já tem transcrição (auto-legenda do YouTube).

### 1.1 Estado atual

| Peça | Onde mora | Uso hoje |
|---|---|---|
| `top_clips` (prateleira) | `data/campaigns/43c7d7af…/campanha.yaml:65-128` [V] | 7 itens (rank/user/views/submission_id/post/video_cdn/title), captured `2026-12-23T21:15:50-03:00`; warning `top_clips_payload_so_traz_7_itens_top10_ainda_indisponivel` |
| `documentos/campanha.yaml` | `Cortes\...\dr-guillaume-dulude\documentos\campanha.yaml:1,72-75` [V] | gerado 15/12; **sem** `top_clips`; projeção via `scraper project` exige `--snapshot` |
| `moments.md` | `documentos/moments.md` (105 momentos) + gerador `app/factories/agents/swarm/agentes/moments_md.py:325-340` [V] | `regerar()` reescreve o arquivo inteiro (`_gravar` atômico); `render():157-253` **não preserva** seção extra |
| Blindagem | preservador de blocos em `app/core/moments_doc.py` | NÃO EXISTE hoje [V por leitura do `regerar`/`_gravar`] |
| Auto-legenda por URL | `app/factories/stages/captions.py:163-173` (`yt-dlp --write-auto-subs --skip-download --sub-format json3`); comando `clippia captions --campaign/--episode` é por episódio (`transcricao/<ep>.yt.json`) [V] | padrão reutilizável p/ URL avulsa em scratch; **não** serve p/ clipper sem fingir episódio |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Seção manual no `moments.md` é apagada na próxima regeneração do swarm | [V] `moments_md.py:325-340` + `render():157-253` |
| P2 | Tabela-snapshot lida como verdade viva; ranking/views apodrecem, link pode morrer | [V] `post` é URL pública do YouTube; sem campo de validade no modelo (`models.py:230-237`) |
| P3 | Payload promete top-10 e traz 7; contagem muda sem ninguém notar | [V] warning em `campanha.yaml:68` + `embedded.py:712-713` |
| P4 | Churn de ranking: item sai do top-7 no tick seguinte; tabela e YAML divergem | [V] tick regenera prateleira+índice (`tick.py:663-688`) |
| P5 | `hook ~mm:ss` inventado vira “medido”: 1ª fala da legenda ≠ gancho editorial | [V] nenhuma definição operacional hoje |
| P6 | Auto-legenda falha por URL (sem captions, bot-check, plataforma ≠ YouTube) | [V] helper cobre só youtube/twitch (`captions.py:176-177`) |
| P7 | Viés de tema: copiar “o que performou” concentra pauta | [V] 4/7 são Mike Tyson (títulos em `campanha.yaml:78,95,103,120`) |
| P8 | Ninguém lê seção no fim de arquivo de 116 linhas | [V] cabeçalho (`moments.md:1-9`) é o que se lê primeiro |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Seção permanente no fim do `moments.md` com descrição p/ o agente, data do snapshot e tabela `Link · Hook ~mm:ss · Views · Clipper · Título/gancho · Duração` | seção presente após regeneração do swarm; diff mecânico vs YAML = 0 divergências |
| O2 | `hook ~mm:ss` honesto: fonte marcada `(auto-sub)` ou `— (não medido)`; nunca `0:00` assumido | nenhuma célula com tempo sem fonte; precisão ±5s declarada |
| O3 | Blindagem: regenerar não apaga a seção | teste: regenerar preserva o bloco byte a byte |
| O4 | Refresh sob demanda simples (reler YAML, regravar tabela, hooks portados por URL) | `captured_at` novo citado; contagem confere; hooks antigos preservados |

## 3. Não-objetivos (YAGNI explícito)

- Sem download de clipe, sem `video_cdn`, sem extração de áudio, sem Whisper, sem `units`/`words`, sem store `ref-*`, sem pasta `.metadata` nova.
- Sem hook no tick nem no `swarm metrics` (o tick trabalha na prateleira, não em `documentos/`; quem escreve `moments.md` é a fase do swarm — o acoplamento certo é o preservador, não um gancho).
- Sem colunas `submission_id`/CDN/data-por-linha/likes (não existem no payload).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Agente decupando clipes | ver o que performou (gancho/abertura) no arquivo que já abre | rebuscar a web a cada sessão |
| Usuário | referência histórica com data, sem fingir verdade viva | confundir ranking com curadoria de estilo |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | Seção entre marcadores `<!-- TOPCLIPS:BEGIN -->` … `<!-- TOPCLIPS:END -->` no fim do `moments.md`, com descrição p/ o agente + data do snapshot + warning “payload traz 7 itens — top-10 ainda indisponível” + disclaimer “ranking por views, não curadoria de estilo” + regra “revalidar se >30 dias” |
| RF2 | Tabela: `# · Link · Hook ~mm:ss · Views · Clipper · Título/gancho · Duração` — 1 linha por item de `top_clips`, fiel ao YAML (rank/views/user/post/title idênticos) |
| RF3 | `Hook ~mm:ss`: 1 tentativa por URL com o padrão existente (`yt-dlp --skip-download --write-auto-subs --sub-format json3`, scratch fora de `documentos/`/`transcricao/`); célula `mm:ss (auto-sub)` = início do segmento que contém o gancho; falha/plataforma sem legenda ⇒ `— (não medido)`. Já iniciados portam por URL em refresh |
| RF4 | `Duração`: só se vier do mesmo fetch (fim do último segmento); senão `—` |
| RF5 | `regerar()` preserva o bloco entre marcadores (extrai antes de `render()`, reinsere depois) + teste automatizado |
| RF6 | Refresh sob demanda documentado (tick/prateleira → regravar seção; manter hooks por URL) |

### 5.2 Não funcionais

- Camadas: `cli -> factories -> core`; sem flag muda diretório de saída [V regra do projeto].
- Escrita atômica do `moments.md` (padrão atual `_gravar`); scratch de legendas fora de `documentos/`/`transcricao/`.
- Snapshot honesto: título+views permanecem como registro histórico mesmo se o link morrer (não é dependência viva).

## 6. Alternativas e escolha

| Critério (peso) | A: tabela no moments.md + preservador | B: sidecar `.md` separado linkado | C: só no YAML da prateleira (status quo) |
|---|---|---|---|
| Visibilidade p/ o agente (3) | 5 (no arquivo que abre) | 3 (arquivo extra) | 1 (ninguém abre a prateleira) |
| Sobrevivência à regeneração (3) | 5 (preservador + teste) | 5 (arquivo separado) | 5 |
| Esforço (2) | 4 (seção + ~15 linhas no gerador) | 5 (só o arquivo) | 5 |
| Reuso do pipeline (1) | 4 (moments_md já dono) | 2 | 3 |
| **Total** | **23** | 19 | 17 |

**Escolha: A** — decidido com o usuário (tabela no `moments.md`, sem processamento). B é o fallback se o preservador provar frágil.

## 7. Solução escolhida

### 7.1 Seção (formato travado)

```markdown
<!-- TOPCLIPS:BEGIN -->
## Referências permanentes — top clips do Content Rewards

> Snapshot de 2026-12-23 (fonte: data/campaigns/43c7…/campanha.yaml, captured_at
> 2026-12-23T21:15:50-03:00). O payload traz 7 itens — top-10 ainda indisponível.
> Ranking por views (não é curadoria de estilo): usar como referência de gancho/abertura
> p/ próximos cortes. `Hook ~mm:ss` = início aproximado da abertura, relativo ao clipe,
> com a fonte entre parênteses; `—` = não medido. Revalidar se o snapshot tiver >30 dias.

| # | Link | Hook ~mm:ss | Views | Clipper | Título/gancho | Duração |
|---|---|---|---|---|---|---|
<!-- TOPCLIPS:END -->
```

### 7.2 Preservador em `moments_md.regerar()`

Antes de `render()`/`_gravar`: extrair o texto entre marcadores do arquivo atual (se existir e o bloco fechar); depois de montar o corpo, anexar o bloco extraído (ou manter o novo se um refresh o tiver regravado mais recente — regra simples: o bloco **do arquivo em disco** sempre vence, porque só ele é editado à mão/agente).

### 7.3 Sonda de hook (scratch, sem baixar vídeo)

Para cada `post` novo: `yt-dlp --skip-download --write-auto-subs --sub-format json3 <url>` (padrão `captions.py:165-167`) em pasta temporária; `mm:ss` = início do primeiro segmento cujo texto contém o gancho do título (heurística simples documentada no plano); falha ⇒ `— (não medido)`. URLs já medidas portam a célula no refresh.

### 7.4 Refresh

`clippia scraper tick` → reler `top_clips` da prateleira → regravar a seção (nova data/warning), portando hooks por URL.

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Fidelidade da tabela | diff mecânico rank/views/user/post/title vs YAML = 0 | escrita da seção |
| Honestidade do hook | 100% das células com fonte `(auto-sub)` ou `—`; zero `0:00` assumido | sonda |
| Sobrevivência | regenerar 1× preserva a seção byte a byte | teste do preservador |
| Frescor | data do snapshot na seção = `captured_at` do YAML | refresh |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | Regeneração apaga a seção (mata a permanência) | 5 | 5 | 25 | Preservador + teste (RF5) | [V] |
| R2 | Tabela lida como verdade viva 6 meses depois | 4 | 4 | 16 | Data + “revalidar >30 dias” no cabeçalho da seção | [V] |
| R3 | Contagem 7≠10 passa despercebida | 3 | 4 | 12 | Warning repetido no cabeçalho; contagem conferida no refresh | [V] |
| R4 | `hook ~mm:ss` inventado tratado como medido | 4 | 3 | 12 | Fonte por célula; `—` honesto; proibido `0:00` | [V] |
| R5 | Auto-legenda indisponível por URL | 3 | 3 | 9 | Fallback `—`; só YouTube entra na sonda | [V] |
| R6 | Viés de pauta (copiar Tyson 4/7) | 3 | 4 | 12 | Disclaimer de 1 linha na descrição | [V] |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Tabela no `moments.md` com preservador | Sidecar separado / só YAML | Usuário: “no moments.md deve haver uma tabela” com descrição+data |
| D2 | Hook via auto-legenda do YouTube (sem processar) | Whisper/extração/units | Usuário: “o shorts já tem transcrição” |
| D3 | Fonte = `top_clips` da prateleira | `documentos/campanha.yaml` (sem a chave) / `video_cdn` | Projeção exige `--snapshot`; CDN é mídia de terceiros (ToS) |
| D4 | Refresh manual sob demanda | Hook no tick/swarm | Tick não escreve em `documentos/`; acoplamento certo é o preservador |

## 11. Perguntas em aberto (de verdade)

| # | Pergunta | Por que importa | Default proposto |
|---|---|---|---|
| Q1 | Fase 2: ponteiro no cabeçalho do `moments.md` (“Referências: seção TOPCLIPS”)? | P8 (ninguém lê o fim) | Só se a seção provar invisível no uso real |
