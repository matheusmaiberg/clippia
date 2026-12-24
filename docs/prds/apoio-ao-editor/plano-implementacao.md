# Plano de implementação — apoio-ao-editor

Fases pequenas e verificáveis. Dono de cada fase e rollback indicados. Nenhuma fase move dado de campanha (`Cortes/...`); F2/F3 movem só docs do repo e registros git.

## F0 — Este PRD (docs)

- **Fazer:** escrever `prd.md`/`plano-implementacao.md`/`gates.md`; atualizar `prds.resumo.md` (linha + mapa de seção).
- **Feito quando:** `gates.md` G0 verde.
- **Rollback:** apagar a pasta `docs/prds/apoio-ao-editor/` (é aditiva).

## F1 — Reclassificar o caminho principal (stealth)

- **Arquivos:** `docs/planejamento/AGENTS.md` (roteador ICM, linha de edição), `docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md` (nota de legado no topo), `docs/planejamento/04_edicao/CONTEXT.md` (apontar Concat como caminho principal e este PRD).
- **Fazer:** nota curta em cada um: “edição de clipe novo = Concat via skill `concat`; fábrica/receitas = legado opcional congelado (ver `docs/prds/apoio-ao-editor/prd.md` D1)”. Sem mudar comando, sem tocar código.
- **Feito quando:** G1 verde (nenhum link quebrado; `links.py --graph` limpo).
- **Rollback:** remover as 3 notas (diff pequeno e reversível).

## F2 — Arquivar PRDs superados

- **Fazer:** para cada PRD da lista final (§7.5 do PRD, após Q1): (1) buscar citações vivas (`grep` no repo) e anotar; (2) mover para `docs/prds/_archive/<nome>/` (pasta) ou `docs/prds/_archive/<nome>.md`; (3) cabeçalho no original: “Arquivado em AAAA-MM-DD pelo PRD apoio-ao-editor; motivo: …”; (4) atualizar `prds.resumo.md` (sai da tabela viva, entra em “Arquivados”).
- **Ordem:** um PRD por vez, na ordem da tabela de §7.5; pará no primeiro com citação viva não resolvida.
- **Feito quando:** G2 verde.
- **Rollback:** mover de volta (o move é `git mv`; nada é apagado).

## F3 — Limpar worktrees (um a um)

- **Feito:** `git worktree prune` dos 3 prunable (Temp) — 2026-12-20.
- **Fazer:** para cada um dos 15 restantes: `git -C <wt> status` + `git log <branch> --not main` (o que diverge) + decisão registrada (manter / mergear / descartar com confirmação do usuário). Descarte = `git worktree remove <path>` + apagar branch, **só com confirmação**.
- **Feito quando:** G3 verde (lista examinada; deletados têm confirmação registrada).
- **Rollback:** worktree removido não volta; por isso a confirmação por item é o gate.

## F4 — Ponte Concat→Clippia como padrão (docs)

- **Fazer:** garantir o padrão já vivo na skill `concat` (§Destino do MP4) citado no roteador ICM: MP4 nasce em `cortes/00# titulo/` + `_fontes/post.yaml` post/1 completo; schema/gerador moram na skill `clippia` (ponteiro, sem cópia).
- **Feito quando:** G4 verde (1 clipe manual novo percorre o caminho sem passo inventado).
- **Rollback:** remover a citação (o padrão já era prática; documentar não quebra nada).
