# Progresso: correção da cadeia de assets/B-roll (branch fix/asset-pipeline)

Base: main 34f57e9. Testes: `py -3.12 -I -X utf8 -m pytest app/tests -q` a partir da raiz do worktree.

| Bug | Status | Commit | Evidência |
|---|---|---|---|
| B1 `resolve_broll_file` ignorava `asset:` | corrigido | a422f3a | `test_broll_asset_ref.py` falhava (TypeError: assinatura sem `episode`), agora 4 passam. `resolve_broll_file(name, c, clip_dir, episode="")`; chamadores (render `resolve_extras`, pré-voo `helpers.py`) passam `c.episode_id(spec["episode"])` |
| B1b (decorrência) `asset:` ausente abortava o pré-voo | corrigido | 7fce3d6 | `broll_source_findings` converte SystemExit do resolve em ERRO `broll_ausente` (teste falhava antes) |
| B2 `resolve_asset`/`find_asset_by_sha1` procuravam em `assets/<ep>/assets` e por nome | corrigido | e548b0b | `test_asset_resolve.py`: 5 falhavam antes; agora via `manifesto.json` (chave com prefixo sha12/sha1 -> `episode_assets_dir/arquivo`), depois outros episódios e biblioteca; ambíguo e ausente = SystemExit claro; fallback por nome só dentro de `broll/` |
| B3 sidecar do B-roll no lugar errado | corrigido | 299584b | `test_broll_trava.py`: teste do layout novo falhava; `broll_sidecar` testa `assets/<ep>/_manifest/` quando o pai é `broll/`, mantém `<pasta>/_manifest/` e o formato ao lado do vídeo |
| B4 migrate não achava sidecars legados | corrigido (só código+testes; NENHUMA migração real executada) | f7cc1dd | `test_assets_migrate.py`: 3 falhavam antes. `_find_sidecar_files` olha ao lado e em `<dir>/_manifest/`; `<arquivo>.frames.jpg` (name, não stem) em plano, cópia, duplicatas e rollback; `_extract_asset_metadata` usa o mesmo localizador |
| B5 `register` duplicado em assets/cli.py | corrigido | d5b61ce | `test_cli_registry.py` (adicionado `assets-migrate` ao conjunto) falhava 2x; removida a 2ª `register`; `assets-migrate` incluído em `factory.json`; `py -3.12 -I -X utf8 app/run.py --help` lista `assets-migrate` |
| B6 `--clip` inexistente criava pasta | corrigido | 3601fe0 | `test_download.py::test_download_asset_clip_inexistente_nao_cria_pasta` falhava; usa `parse_clip_ref(...).folder` sem mkdir e SystemExit "o clipe não existe" |
| B7 textos desatualizados | corrigido | dfce4c2 | help/docstring de `download/cli.py` e `.claude/skills/clippia/SKILL.md` (repo); o comando agora imprime `asset:<sha12>` para colar no clip.json. `~/.claude/skills` NÃO editado |
| B8 `assets-index --campaign-root` | informativo, não alterado | - | inconsistente com `--campaign` dos demais; registrar para decisão futura |

## Decisões
- `asset:` aceita sha12 ou sha1 completo; prefixo vazio é erro; mais de um sha1 distinto com o prefixo no mesmo episódio é "ambíguo".
- `find_asset_by_sha1` ganhou o degrau de manifesto, mantendo o rglob antigo como fallback.
- Fixture de `test_assets_migrate` passou a gerar `<name>.frames.jpg` (padrão real) e ganhou opção `in_manifest`.

## Achados não corrigidos (fora do escopo)
- `migrate.rollback` (ação `move`) procura sidecars ao lado do destino, mas `apply` os copia para `assets/<ep>/_manifest/`: o rollback não devolve sidecars de originais. Só as duplicatas têm sidecars ao lado.
- `broll_obrigatorio` e outros textos de preflight ainda não citam `asset:<sha12>`.

## Dúvidas
- Nenhuma download/render real foi executado; `clip.json` com `asset:` nunca passou por um render real.

## Suíte
- Worktree e checkout limpo do HEAD: 794 passed, 1 skipped (0 falhas; as falhas de ambiente conhecidas não apareceram).
- Correções de rota durante o trabalho: o commit dfce4c2 trouxe uma f-string quebrada em download/cli.py (corrigida em commit seguinte) e `resolve_broll_file` passou a chamar `c.episode_id` só no ramo `asset:` (testes de `resolve_extras` usam campanha None).
