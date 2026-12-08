# Gates — <Título curto>

**PRD:** `docs/prds/<pasta>/prd.md` · **Plano:** `docs/prds/<pasta>/plano-implementacao.md`
Cada gate é objetivo: comando ou contagem, com critério de passa/falha. Uma fase só fecha com todos os itens em PASSA. Comandos: `clippia <comando>`.
<!-- Evite "funciona bem", "está limpo". Escreva o comando e o número. Hipótese de medição ([H]) diz como medir se a ferramenta não existir. -->

## GG — globais (todas as fases)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` | 0 falhas e 0 erros |
| GG2 | Nada escrito fora do lugar | listagem de `bruto/` e `content/` antes/depois | 0 alteração |
| GG3 | Grafo atualizado | `graphify update .` | exit 0 |
| GG4 | Nenhuma flag muda diretório | revisão dos comandos novos | caminhos só de `settings/*.yaml` |

## G0 — <fase>

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G0.1 | | | |

<!-- Para fase [dados do usuário], inclua sempre:
| Gx.1 | Dry-run não escreve | hash dos arquivos antes/depois | idênticos |
| Gx.2 | Dry-run idempotente | 2 execuções | mesmo sha1 de plano |
| Gx.3 | Aplicação exige o plano lido | --apply sem/errado --confirm | recusa, 0 escrita |
| Gx.4 | Nenhum arquivo perdido | contagem + sha1 antes/depois | iguais |
| Gx.5 | Reversível | --rollback e reaplicar | árvore idêntica; mesmo plano |
| Gx.6 | Falha no meio | arquivo travado | para, diário consistente, retomada sem duplicar |
-->
