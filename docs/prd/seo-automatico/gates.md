# Gates — SEO automático preenchido pelos agentes swarm com trechos do momento

**PRD:** `docs/prd/seo-automatico/prd.md`  
**Status:** rascunho (não implementado).  
**Data:** 2026-12-11.

---

## 1. Gates obrigatórios antes de considerar entregue

| # | Gate | Como verificar |
|---|------|----------------|
| G1 | Testes passam | `python -m unittest app.tests.test_seo app.tests.test_schema app.tests.test_recipe_families` → OK |
| G2 | `seo.md` gerado com trechos reais | `clippia post-seo --campaign <c> --clip <id> --ia` gera `seo.md` com descrição contendo citação entre aspas |
| G3 | `post.json` valida contra `post/1` | `clippia validate --spec .../post.json` → 0 ERRO |
| G4 | Título ≤ 100 chars, inglês | `seo.md` título passa em `compliance.text_findings` sem ERRO de marca/IA/japonês |
| G5 | 5–8 tags | `seo.md` tem entre 5 e 8 tags em inglês |
| G6 | Hashtags ≤ 8, sem `#` | `seo.md` hashtags respeitam o limite |
| G7 | CTA termina em `?` | `seo.md` comentário fixado termina com `?` e ≤ 90 chars |
| G8 | Cache 0 requisição | Rodar `post-seo --ia` duas vezes; a segunda faz 0 requisição de rede (mesmo sha1) |

---

## 2. Gates não bloqueadores (avisos)

| # | Gate | Observação |
|---|------|------------|
| G9 | Thumbnail (`capa`) apenas texto | `capa.t_s` e `capa.versao` preenchidos; nenhuma imagem gerada por IA |
| G10 | `post-seo` determinístico ainda funciona | Sem `--ia`, o `seo.md` é gerado igual antes (teste de regressão) |

---

## 3. Checklist para o outro agente (implementação)

- [ ] `compose_ia` implementada em `seo.py` com o prompt do PRD
- [ ] Flag `--ia` em `cmd_post_seo` (ou integração com swarm `creator`)
- [ ] Agente swarm lê `clip.json` + `words`, monta trechos, chama o modelo, grava `seo.md` + `post.json`
- [ ] `seo.md` contém citação direta entre aspas do falado no trecho
- [ ] `post.json` valida contra `post/1.schema.json` (0 ERRO)
- [ ] Testes de schema/receita/seo passam
- [ ] Cache implementado (segunda geração = 0 requisição de rede)
