# Progresso — scraper-campanhas (ledger SDD)

Plano: `plano-implementacao.md` · PRD: `prd.md` (rev. 2 aprovada 2026-12-14)

Task F1 (F0 parcial + esqueleto): review spec ✅, qualidade aprovada com ressalvas (2026-12-14, sem Critical)
Task F1: minor (deferred): `parse/embedded.py:182,246` nome fictício em falha + `extract_queries` descarta warnings — propagar warnings na API pública (triagem final/F2)
Task F1: minor (deferred): `models.py:59-64` campo monetário ausente vira 0 silencioso — exigir chave ou preservar None
Task F1: minor (deferred): golden `2026-12-14T004311_brief.txt:48` mantém `?si=` — remover parâmetro da cópia
Task F1: minor (deferred): `test_scraper_vault.py` leitura legada `*_usd` só cobre `cpm_usd` — parametrizar min/max/budget
Task F1: minor (deferred): `parse/embedded.py` fora do layout §7.2 original — alinhar nome/layout na F2 ou atualizar o PRD
Task F1: fix round 1/5 dispatched — `vault.py:84-100` append_history read-modify-write perde linha sob concorrência interprocesso (sessão implementador retomada no Ember; sem commit nesta rodada: arquivos da fase ainda untracked, commit só após re-review limpa)

## Fix round 1 — vault append_history

- Mudança: `app/scraper/vault.py:138-169` — `append_history` não lê nem reescreve mais o arquivo; cria o pai se preciso, abre `historico.jsonl` via `os.open(O_WRONLY|O_CREAT|O_APPEND|O_BINARY)`, faz uma única `os.write` da linha JSON UTF-8 + `\n`, `os.fsync` e fecha. Removidos o read-modify-write e o `threading.RLock` intra-processo.
- Lock interprocesso: `app/scraper/vault.py:56-107` — arquivo irmão `historico.jsonl.lock` com byte-range lock (`msvcrt.locking` no Windows, `fcntl.flock` nos demais), liberado ao fechar; protege só a escrita única. Motivo medido: em reprodução isolada neste Python/Windows, `O_APPEND` sozinho (com/sem `O_BINARY`) perdeu/corrompeu linhas sob 3 processos; o lock torna o append determinístico sem voltar ao rewrite.
- Teste novo: `VaultTests.test_historico_concorrencia_interprocesso_sem_perda` em `app/tests/test_scraper_vault.py` — 3 processos filhos × 20 appends com payloads únicos via `SnapshotVault.append_history` real, sobem juntos e são aguardados com `communicate()` (sem sleep de sincronização); ao final asserta 60 linhas parseáveis e conjunto de payloads igual ao esperado.
- Comando rodado: `py -3.12 -m unittest discover -s app/tests -p "test_scraper_vault.py" -v`
- Saída (resumo fiel): `Ran 8 tests in 0.353s — OK`, incluindo `test_historico_concorrencia_interprocesso_sem_perda ... ok`. A primeira execução do teste novo, antes do lock interprocesso, falhou com perda/corrupção de linhas; após o lock, verde.
- Concerns: fica o artefato interno `historico.jsonl.lock` ao lado do histórico; timeout de 30s no lock vira `TimeoutError`. Nenhum outro arquivo de produção tocado nesta rodada (só `vault.py`, o teste dele e este ledger).
- Re-review escopada (2026-12-14): finding Important **ADDRESSED** (`vault.py:138-169` escrita única sob lock interprocesso; teste focado re-executado pelo revisor OK). Sem Critical/Important novo.
- Task F1: fix round 1/5 (1 addressed, 0 open — append_history interprocesso; re-review limpa)
- Task F1: minor (deferred): lock do vault não-reentrante + timeout assimétrico Windows/POSIX (latente: sem chamador aninhado hoje; loop Windows captura OSError até o deadline)
- Task F1: minor (deferred): escrita parcial em `append_history` persiste bytes sem rollback (risco aceito do append de linha única)
- Task F1: minor (deferred, out-of-scope): `core/atomicio.append_jsonl` mantém o mesmo padrão RLock+rewrite — triagem na review final
- Task F1: complete (review clean; commit da fase F0/F1 neste HEAD — ver git log)
