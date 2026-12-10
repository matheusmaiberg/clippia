# Resumo e índice — `prd.md` (contexto de campanha)

`prd.md` tem ~49 KB: leia este resumo e abra só a seção que precisa (`Read offset/limit`).

**O quê:** `clippia context --campaign C` recalcula o estado da campanha das fontes da verdade e gera 4 markdowns derivados em `documentos/` (`checklist.md`, `moments.md`, `clips.md`, `assets.md`), com o **próximo comando exato** na 3ª linha do checklist. `clippia moment show <M##|run/id>` dá o detalhe de um momento. Zero LLM, zero escrita fora de `documentos/`, nunca em campanha legada.

**Desacoplado (restrição do usuário):** factory própria `app/factories/context/` que importa só `core`; 10 portas de leitura (arquivo + schema → dataclass, degradam com AVISO); etapas do checklist em `etapas.yaml` (vocabulário fechado); renderers puros sobre `context/1`.

**Números medidos:** Benavidez 49 registros de momento em 4/13 runs → 19 únicos; shannon 85 → 27. 13/13 runs do Benavidez sobre a transcrição antiga (44/399 unidades com o mesmo tempo). `moments.json` do swarm sobrescrito pelo envelope da fase. 15 MP4, só 4 ligados a `saida.json`.

| Seção | Linha |
|---|---|
| §1 Problema · 1.2 Defeitos P1-P15 · 1.3 Achados colaterais | 19 · 37 · 57 |
| §2 Objetivos · §3 Não-objetivos · §5 Requisitos (RF1-RF14) | 64 · 77 · 95 |
| §6 Alternativas | 122 |
| §7.1 Arquitetura desacoplada · 7.2 Protocolo do primeiro run | 137 · 168 |
| §7.3 Portas de leitura · 7.3b `etapas.yaml` | 180 · 203 |
| §7.4 Momentos (dedup, limiar, id, estados) · 7.5 Clipes · 7.6 Etapas | 242 · 270 · 276 |
| §7.7 Avisos · 7.8 `context/1` · 7.9 Formatos dos `.md` | 300 · 304 · 324 |
| §7.10 Escrita/Windows · 7.11 Tokens · 7.12 Contratos · 7.13 `moment show` · 7.14 Mapa da restrição | 383 · 390 · 394 · 405 · 409 |
| §8 Métricas · §9 Riscos · §10 Decisões · §11 Perguntas Q1-Q10 · Não verificado | 418 · 429 · 448 · 464 · 479 |

**Conflito aberto:** `swarm-simplificacao` rev. 2 (RF8) também quer escrever `documentos/moments.md`; decisão em Q10 (recomendação: `context` é o único escritor).

Fases (plano): F0 → F1 → (F2 ∥ F3) → F4 → F5 → F6 → F7 (validação real, só leitura) → F8 (docs; AGENTS com OK). Gates: `gates.md` (G-ARQ, G-ETAPA, G-DEGRADA, G-DEDUP, G-GOLDEN, G-SEMESCRITA, G-STALE, G-TOKENS, G-LEGADO, G-LIMPO, G-INDEP).
