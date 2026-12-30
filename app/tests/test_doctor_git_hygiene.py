"""Task 4: doctor git-hygiene — leitura pura de saídas git injetadas (sem git real)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.doctor.cli import (  # noqa: E402
    avaliar_branches_gone,
    avaliar_bak_untracked,
    avaliar_higiene_git,
    avaliar_upstream_atual,
    avaliar_worktrees_stashes,
    contar_bak_untracked,
    contar_stashes,
    contar_worktrees_extras,
)

STATUS_COM_BAK = """\
 M app/factories/scraper/cli.py
?? app/core/settings.py.bak-2026-12-23-1417
?? app/factories/assets/backfill.py.bak-20261223-154141.py
?? app/tests/test_warmup_config.py
?? settings/paths.yaml.bak-2026-12-23-1417
"""

BRANCH_VV = """\
  backup/worktree-20261229 a455c05 backup: x
* feat/bot-discord-mvp 761b19c feat(workflow): fase submit_queue
  feat/clippia-algorithm-review 7ec5dc1 [origin/feat/clippia-algorithm-review: gone] docs: y
+ feat/desacoplamento-fundacoes 9a37d99 (C:/wt) [origin/feat/desacoplamento-fundacoes: gone] docs: z
  main dcc9e3e [origin/main: ahead 1] download-asset: w
"""

WORKTREE_PORCELAIN = """\
worktree C:/Users/mathe/Videos/clipping
HEAD 761b19c
branch refs/heads/feat/bot-discord-mvp

worktree C:/wt/a
HEAD a455c05
branch refs/heads/feat/a

worktree C:/wt/b
HEAD 96a16a1
detached

"""

STASH_LIST = """\
stash@{0}: On (no branch): wip-unstaged2
stash@{1}: On (no branch): wip-unstaged-pre-rebase-continue
stash@{2}: On fix/cr-cdp-attach: WIP antes do rebase
"""


class BakUntrackedTests(unittest.TestCase):
    def test_conta_so_bak_untracked(self):
        self.assertEqual(contar_bak_untracked(STATUS_COM_BAK), 3)

    def test_bak_presente_avisa_com_contagem_e_conserto(self):
        nivel, msg = avaliar_bak_untracked(3)
        self.assertEqual(nivel, "AVISO")
        self.assertIn("3", msg)
        self.assertIn(".bak", msg)
        self.assertIn(".gitignore", msg)

    def test_bak_zero_e_ok(self):
        nivel, msg = avaliar_bak_untracked(0)
        self.assertEqual(nivel, "OK")
        self.assertIn("0", msg)


class BranchesGoneTests(unittest.TestCase):
    def test_gone_nomeia_branches(self):
        nivel, msg = avaliar_branches_gone(
            ["feat/clippia-algorithm-review", "feat/desacoplamento-fundacoes"])
        self.assertEqual(nivel, "AVISO")
        self.assertIn("feat/clippia-algorithm-review", msg)
        self.assertIn("feat/desacoplamento-fundacoes", msg)
        self.assertIn("gone", msg)

    def test_sem_gone_e_ok(self):
        self.assertEqual(avaliar_branches_gone([])[0], "OK")


class UpstreamAtualTests(unittest.TestCase):
    def test_sem_upstream_avisa_com_push_u(self):
        nivel, msg = avaliar_upstream_atual("feat/bot-discord-mvp", False, 0)
        self.assertEqual(nivel, "AVISO")
        self.assertIn("git push -u origin feat/bot-discord-mvp", msg)

    def test_ahead_avisa_com_push_u(self):
        nivel, msg = avaliar_upstream_atual("main", True, 2)
        self.assertEqual(nivel, "AVISO")
        self.assertIn("git push -u origin main", msg)
        self.assertIn("2", msg)

    def test_sincronizada_e_ok(self):
        self.assertEqual(avaliar_upstream_atual("main", True, 0)[0], "OK")


class WorktreesStashesTests(unittest.TestCase):
    def test_contagens(self):
        self.assertEqual(contar_worktrees_extras(WORKTREE_PORCELAIN), 2)
        self.assertEqual(contar_worktrees_extras("worktree C:/repo\nHEAD abc\n"), 0)
        self.assertEqual(contar_stashes(STASH_LIST), 3)
        self.assertEqual(contar_stashes(""), 0)

    def test_extras_e_stashes_sao_info_com_contagens(self):
        nivel, msg = avaliar_worktrees_stashes(2, 3)
        self.assertEqual(nivel, "INFO")
        self.assertIn("2", msg)
        self.assertIn("3", msg)

    def test_zero_e_ok(self):
        self.assertEqual(avaliar_worktrees_stashes(0, 0)[0], "OK")


class HigieneAgregadaTests(unittest.TestCase):
    def test_repo_sujo_agrega_tudo(self):
        achados = avaliar_higiene_git(
            status_porcelain=STATUS_COM_BAK,
            branch_vv=BRANCH_VV,
            worktree_porcelain=WORKTREE_PORCELAIN,
            stash_list=STASH_LIST,
        )
        niveis = [n for n, _ in achados]
        self.assertIn("AVISO", niveis)
        self.assertIn("INFO", niveis)
        texto = " ".join(m for _, m in achados)
        self.assertIn("gone", texto)
        self.assertIn("feat/bot-discord-mvp", texto)
        self.assertIn("git push -u origin feat/bot-discord-mvp", texto)

    def test_repo_limpo_e_ok(self):
        achados = avaliar_higiene_git(
            status_porcelain=" M app/x.py\n",
            branch_vv="* main abc123 [origin/main] msg\n",
            worktree_porcelain="worktree C:/repo\nHEAD abc\nbranch refs/heads/main\n",
            stash_list="",
        )
        self.assertEqual([n for n, _ in achados], ["OK"])


if __name__ == "__main__":
    unittest.main()
