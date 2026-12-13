# Plano de implementação — SEO automático preenchido pelos agentes swarm com trechos do momento

**PRD:** `docs/prd/seo-automatico/prd.md`  
**Status:** rascunho (não implementado).  
**Data:** 2026-12-11.

---

## 1. Ordem de implementação (a fazer)

| Passo | O que | Arquivo | Status |
|-------|-------|---------|--------|
| 1 | Função `compose_ia` em `seo.py` que chama o modelo com o prompt SEO | `app/factories/edit/seo.py` | ⬜ |
| 2 | Flag `--ia` no `cmd_post_seo` (ou integração com swarm creator) | `app/factories/edit/cli.py` | ⬜ |
| 3 | Agente swarm `creator` lê `clip.json` + `words`, monta trechos, chama o modelo, grava `seo.md` + `post.json` | `app/factories/agents/swarm/agentes/creator.py` | ⬜ |
| 4 | Testes de SEO (schema + geração) passam | `app/tests/` | ⬜ |
| 5 | Documentar no `AGENTS.md` / roteador se necessário | `docs/planejamento/AGENTS.md` | ⬜ |

---

## 2. Como o outro agente recria o fluxo

### Passo A — Gerar SEO automático pelo swarm

```bash
clippia swarm post --campaign <camp> --clip <id> --render
```

Ou, se preferir o comando direto (determinístico ou IA):

```bash
clippia post-seo --campaign <camp> --clip <id> --ia
```

### Passo B — Confirmar o `seo.md`

Deve conter:
- Título chamativo, inglês, ≤ 100 chars
- Descrição com pelo menos uma citação direta entre aspas do falado no trecho
- 5–8 tags em inglês
- Hashtags (máx 8, sem `#`)
- Comentário fixado (CTA) terminando em `?`

### Passo C — Validar

```bash
clippia validate --spec cortes/<id>/_fontes/<v>/post.json
```

---

## 3. Arquivos criados/modificados (referência rápida)

### Criados

- `docs/prd/seo-automatico/prd.md` — este PRD
- `docs/prd/seo-automatico/plano-implementacao.md` — este plano
- `docs/prd/seo-automatico/gates.md` — gates de entrega

### Modificados (previstos)

- `app/factories/edit/seo.py` — `compose_ia`
- `app/factories/edit/cli.py` — flag `--ia` em `post-seo`
- `app/factories/agents/swarm/agentes/creator.py` — passo de geração de SEO

---

## 4. Pontos de atenção para o outro agente

1. **Não quebrar o determinístico:** `compose` atual continua funcionando para quem não usar `--ia`. O fluxo swarm é opcional.
2. **Trechos reais:** o prompt do modelo deve receber os segmentos de `clip.json` mapeados nas `words` alinhadas, não só title/hook vazios.
3. **Sem imagem gerada por IA:** a thumbnail (`capa`) é só descrição de texto, não geração de imagem.
4. **Cache:** chave = sha1(clip.json + trechos). 0 requisição de rede se já gerado.
5. **Guardas de compliance:** título/descrição passam por `compliance.text_findings` (marcas bloqueadas, IA, japonês).
6. **Nome do artefato tem um dono:** `seo.md` na raiz do clipe; `post.json` em `_fontes/<v>/`. Não coincidir com `.phase.json`.
