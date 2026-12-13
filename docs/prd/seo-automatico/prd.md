# PRD — SEO automático preenchido pelos agentes swarm com trechos do momento

**Campanha alvo:** qualquer campanha com receita de edição (ex.: `podcasts/simple/plus`).  
**Status:** rascunho para revisão.  
**Data:** 2026-12-11.

---

## 1. Contexto

Hoje o `seo.md` de um clipe é gerado por `clippia post-seo` de forma **determinística e sem IA** (`factories/edit/seo.py`: `compose` + `render_md`). Ele lê o `clip.json` (title/hook/tags) e as palavras alinhadas, mas **não usa os trechos reais do momento** nem deixa o agente swarm preencher o SEO com o conteúdo falado.

O resultado é um SEO raso: título genérico, descrição curta, sem o que o convidado realmente disse naquele trecho. Para o YouTube, falta o corpo da história que o espectador procura.

O objetivo deste PRD: transformar o `seo.md` num recurso **preenchido automaticamente pelos agentes swarm** a partir dos trechos reais do momento (transcrição alinhada), com título, descrição, tags, hashtags, thumbnail e comentário fixado gerados por um prompt de modelo.

---

## 2. Escopo

### Dentro do escopo

- Prompt de modelo (agente swarm) que recebe os trechos do momento (transcrição alinhada + unidades) e gera o `seo.md` preenchido.
- Campos do `post/1.schema.json` populados automaticamente: `titulo`, `legenda_curta`, `descricao_yt`, `tags_yt`, `hashtags`, `cta`, `plataformas.youtube`, `plataformas.instagram`, `capa`, `checklist`.
- Integração com o fluxo existente: `swarm post` (capacidade `creator`) grava `post.md` / `<clip>.post.json`; o novo fluxo grava também/em vez disso `seo.md` no `_fontes/<v>/` ou na raiz do clipe.
- Suporte a trechos reais do momento (segmentos de `clip.json` + `words` alinhados).
- Schema `post/1` já existe e cobre os campos necessários; nenhuma mudança de schema obrigatória, apenas validação de que o `seo.md` bate com `post/1`.

### Fora do escopo

- Comando novo de CLI (usa `swarm post` ou `post-seo` existente).
- Geração de imagem/miniatura por IA (regra do AGENTS.md: sem imagem gerada por IA).
- Qualquer geração por IA de vídeo/imagem/voz para o conteúdo principal do clipe.
- Mudança no schema `post/1` (já cobre os campos).

---

## 3. Regras de negócio

| ID | Regra |
|----|-------|
| R1 | O `seo.md` só é gerado se houver `clip.json` com `segments` válidos e transcrição alinhada disponível. |
| R2 | Título ≤ 100 caracteres, inglês, sem marcas bloqueadas, sem IA/japonês no texto de tela (mesmas guardas de `compliance.py`). |
| R3 | Descrição deve conter pelo menos um trecho literal falado no momento (citação direta entre aspas). |
| R4 | Tags: 5–8, em inglês, baseadas nas palavras-chave reais do trecho + tags pad (`shorts`, `clips`, `highlights`, `podcast`, `interview`). |
| R5 | Hashtags: máx. 8, sem `#`, baseadas na campanha (`hashtags_base`) + assunto do clipe. |
| R6 | Comentário fixado (CTA) termina em `?`, ≤ 90 caracteres. |
| R7 | O agente swarm gera o SEO com 0 requisição de rede se houver cache (chave = sha1 do clip.json + trechos). |
| R8 | `post-seo` (determinístico) continua funcionando; o fluxo swarm é uma camada automática opcional por cima. |

---

## 4. Interface do usuário

### No `swarm post` (capacidade `creator`)

O agente swarm, ao rodar `swarm post`, deve:
1. Carregar o `clip.json` do clipe escolhido.
2. Carregar as `words` alinhadas do episódio (`core.units_index.units_for` + `resolve.load_words`).
3. Extrair os trechos (`segments`) do `clip.json` e montar o texto falado real.
4. Chamar o modelo com o prompt abaixo (capacidade `creator`) para gerar o `post/1` preenchido.
5. Gravar `seo.md` na raiz do clipe (`cortes/<id>/seo.md`) e/ou `post.md` / `<clip>.post.json` em `_fontes/<v>/`.

### Prompt do modelo (modelo para copiar no agente swarm)

```
Você é um especialista em SEO de YouTube Shorts/Reels para o podcast Double Coverage (MMA/UFC).

Entrada: trechos reais da transcrição alinhada de um momento de clipe (segmentos de tempo + palavras faladas).

Tarefa: gerar um objeto JSON válido seguindo o schema post/1 com estes campos:
- titulo (≤100 chars, inglês, chamativo, sem marcas bloqueadas, sem IA/japonês)
- legenda_curta (legenda do Instagram, inglês, com hashtags no fim)
- descricao_yt (descrição do YouTube, inglês, corpo com pelo menos uma citação direta entre aspas do que foi falado)
- tags_yt (5-8 tags em inglês, baseadas nas palavras-chave reais do trecho)
- hashtags (máx 8, sem #, baseadas na campanha + assunto)
- cta.pergunta (≤90 chars, inglês, termina em ?)
- cta.fixar (true)
- plataformas.youtube.titulo (≤100 chars)
- plataformas.youtube.descricao (mesma de descricao_yt)
- plataformas.youtube.tags (mesma de tags_yt)
- plataformas.instagram.legenda (mesma de legenda_curta)
- capa.versao (letra, ex: "a")
- capa.t_s (0.0)
- checklist (lista de strings curtas)

Regras obrigatórias:
1. A descrição DEVE incluir pelo menos uma citação literal entre aspas do que o falante disse no trecho.
2. Título e descrição em inglês apenas.
3. Não usar palavras de IA, japonês ou marcas bloqueadas no texto.
4. JSON válido, sem texto fora do JSON.

Trechos da transcrição:
{TRECHOS}

Metadados do clipe:
- Título atual do clip.json: {TITULO_CLIP}
- Hook do clip.json: {HOOK_CLIP}
- Pergunta CTA do momento: {CTA_MOMENTO}
- Hashtags base da campanha: {HASHTAGS_BASE}

Saída: apenas o JSON.
```

---

## 5. Arquitetura / código alterado

| Arquivo | Mudança |
|---------|---------|
| `app/factories/edit/seo.py` | Adicionar função `compose_ia(spec, words, momento, ...)` que chama o modelo com o prompt acima e retorna campos `post/1` preenchidos. `compose` (determinístico) continua intacto. |
| `app/factories/edit/cli.py` | `cmd_post_seo` ganha opção `--ia` (ou via swarm) para gerar SEO pelo modelo; caso contrário usa `compose` atual. |
| `app/factories/agents/swarm/agentes/creator.py` | Adicionar passo que lê `clip.json` + `words`, monta os trechos, chama o modelo com o prompt SEO e grava `seo.md` + `post.json`. |
| `app/factories/edit/schemas/post-1.schema.json` | Sem mudança (já cobre todos os campos). |
| `docs/prd/seo-automatico/` | Este PRD, plano e gates. |

O render (`render.py`) e o pré-voo (`preflight.py`) continuam consumindo `clip.json` — nenhuma mudança neles.

---

## 6. Como o outro agente recria o fluxo

1. Confirmar que `clip.json` existe em `cortes/<id>/_fontes/<v>/clip.json` com `segments`.
2. Confirmar que a transcrição do episódio existe (`transcricao/ep001.json` + `ep001.wav`).
3. Rodar `clippia post-seo --campaign <camp> --clip <id> --ia` (ou `swarm post` com o agente creator atualizado).
4. Verificar `cortes/<id>/seo.md` com título, descrição (com citação entre aspas), tags, hashtags e comentário fixado.
5. Validar contra `post/1.schema.json`: `clippia validate --spec <post.json>`.

---

## 7. Gates de entrega

- [ ] `app/run.py test` passa (testes de seo não quebrados).
- [ ] `seo.md` gerado com título ≤ 100 chars, descrição com citação entre aspas, 5–8 tags.
- [ ] `post.json` valida contra `post/1.schema.json` (0 ERRO).
- [ ] Agente swarm gera o SEO com 0 requisição de rede quando cache existe.
- [ ] `post-seo` determinístico (sem `--ia`) continua funcionando igual antes.
