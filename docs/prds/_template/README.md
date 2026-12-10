# Template de PRD (`docs/prds/_template/`)

Ponto de partida de todo PRD novo do Clippia. Exemplo completo preenchido: `docs/prds/effects-library/`.

## Arquivos

| Arquivo | Obrigatório | Para quê |
|---|---|---|
| `prd.md` | sim | O quê e por quê: problema com evidência, objetivos medíveis, não-objetivos, requisitos, arquitetura, riscos, decisões, perguntas |
| `plano-implementacao.md` | sim | Como: fases pequenas e verificáveis, dependências, arquivos, rollback, quem executa |
| `gates.md` | sim | Quando está pronto: critério objetivo de passa/falha por fase |
| `elicitacao-log.md` | opcional | Registro das rodadas da skill `elicitacao` (método, achado, decisão). Use quando houver decisão delegada ou alternativa descartada que precise de auditoria |

## Como usar

1. Copie a pasta: `docs/prds/<nome-curto>/` (kebab-case). PRD de arquivo único antigo (`docs/prds/<nome>-prd.md`) continua valendo; o formato em pasta é para PRDs novos.
2. Antes de escrever, mapeie o estado real: `graphify query "<pergunta>"` e leitura dirigida. Cada afirmação sobre o código leva **[V]** (com arquivo:linha ou comando) ou **[H]** (hipótese).
3. Rode a skill `elicitacao` (Pre-mortem, Red/Blue, Tree of Thoughts, Round Table, Critique and Refine). O que ela mudar vai para o `prd.md` (riscos, decisões). Se houver mais de uma decisão disputada, registre no `elicitacao-log.md`.
4. Preencha os três arquivos. Apague as instruções entre `<!-- -->` ao preencher.
5. Atualize `docs/prds/prds.resumo.md` (abaixo).
6. Status inicial: `proposto, aguardando OK`. Só muda com OK do usuário.

## Regras que todo PRD deste projeto respeita

- Comandos sempre `clippia <comando>`, nunca `py -3.12 ... app/run.py`.
- Caminhos de saída só em `settings/*.yaml`; nenhuma flag muda diretório.
- `bruto/` e `content/` somente leitura; `.clippia/` só escrito pelo sistema; `documentos/` só por comando explícito do usuário, **exceto** `documentos/moments.md` (`swarm run`, nunca sobrescreve arquivo sem o cabeçalho `Gerado: ... swarm`).
- **Fase que move dados do usuário** (`C:\Users\mathe\Videos\Cortes\...`) precisa de: dry-run obrigatório que não escreve, aplicação com `--confirm <sha1 do plano>` dada pelo usuário, diário com mapa inverso, verificação por sha1, rollback, nada apagado. O gate dela tem os itens "dry-run não escreve", "idempotente", "reversível" e "nenhum arquivo perdido".
- IA: provedor padrão **NVIDIA direto, qualquer modelo NVIDIA** (decisão do usuário, 2026-12-10); OpenRouter só `:free`. A IA devolve IDs (nunca segundos), e rascunho da IA exige pré-voo e OK do usuário.
- Campanhas independentes: nenhum dado de campanha em código ou em receita genérica.

## Como atualizar `docs/prds/prds.resumo.md`

1. Na tabela principal, acrescente uma linha no formato existente:
   `| \`<pasta>/prd.md\` (+ plano, gates[, log]) | <KB do prd.md> | <status do cabeçalho> | <objetivo em 1 linha> | <obs.: fases, onde estão as perguntas> |`
   KB: `(Get-Item docs/prds/<pasta>/prd.md).Length / 1KB`, arredondado.
2. Em "Mapas de seção", acrescente `**<nome>:** §1 Problema l.N · §2 ... ` com os números de linha dos `##` do `prd.md` (`Select-String -Path docs/prds/<pasta>/prd.md -Pattern '^## '`).
3. Atualize o total de KB no título do resumo se mudar de forma visível.
4. Ao mudar o status ou as seções do PRD, atualize a linha e o mapa no mesmo commit.
