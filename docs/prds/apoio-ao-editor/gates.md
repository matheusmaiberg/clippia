# Gates — apoio-ao-editor

Critério objetivo de passa/falha por fase. Falhou = a fase não está pronta.

## G0 — PRD escrito

- [ ] `prd.md`, `plano-implementacao.md`, `gates.md` existem em `docs/prds/apoio-ao-editor/`
- [ ] Cada afirmação sobre o código leva **[V]** (arquivo:linha/comando) ou **[H]**
- [ ] `prds.resumo.md` atualizado (linha do PRD + mapa de seção)
- [ ] Status = `proposto, aguardando OK` (só muda com OK do usuário)

## G1 — Reclassificação stealth

- [ ] Nota de legado/caminho principal presente nos 3 arquivos (roteador, `arquitetura/19`, `04_edicao/CONTEXT.md`)
- [ ] Nenhum comando/contrato alterado (só docs)
- [ ] `links.py --graph` sem link quebrado; índice ICM consistente

## G2 — Arquivamento de PRDs

- [ ] Cada PRD da lista final está em `docs/prds/_archive/` (nada apagado do disco)
- [ ] Cabeçalho de arquivado com data + motivo em cada original
- [ ] `prds.resumo.md`: tabela viva sem os arquivados; seção “Arquivados” com motivo de 1 linha cada; total de KB recalculado
- [ ] Nenhuma citação viva órfã (busca por nome do PRD no repo sem resultado fora de `_archive/`/ponteiros)
- [ ] `_template/` intacto

## G3 — Worktrees

- [ ] `git worktree prune` executado (3 prunable removidos — feito 2026-12-20)
- [ ] Os 15 restantes examinados um a um, com decisão registrada (manter/mergear/descartar)
- [ ] Nenhum worktree com branch não mergeada deletado sem confirmação explícita do usuário
- [ ] `git worktree list` final confere com as decisões registradas

## G4 — Ponte como padrão

- [ ] Roteador ICM cita o padrão “MP4 nasce em `cortes/00# titulo/` + `post.yaml`” por ponteiro para a skill `concat` (sem copiar schema)
- [ ] Um clipe manual novo percorre preparar→editar→registrar→postar→CR sem passo inventado fora dos dois documentos
- [ ] `post-check` limpo antes de qualquer `post-send` nesse caminho
