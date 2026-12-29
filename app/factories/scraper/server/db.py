"""Ledger SQLite WAL do bot Discord (PRD bot-discord, RF4/RF5/RF6).

Dinheiro nunca mora no vault JSONL do scraper: aqui cada operacao abre sua
transacao, o debito e atomico condicional e a aprovacao de pagamento e
idempotente por ``status='pending'`` (duplo clique nao credita em dobro).
"""
from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Iterator

FREE_TOTAL = 3

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    discord_id INTEGER PRIMARY KEY,
    credits INTEGER NOT NULL DEFAULT 0 CHECK (credits >= 0),
    free_used INTEGER NOT NULL DEFAULT 0 CHECK (free_used >= 0),
    thread_id INTEGER
);
CREATE TABLE IF NOT EXISTS payments (
    tx_hash TEXT PRIMARY KEY,
    discord_id INTEGER NOT NULL,
    pack_price INTEGER NOT NULL,
    credits INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved'))
);
CREATE TABLE IF NOT EXISTS queries_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    discord_id INTEGER NOT NULL,
    slug TEXT NOT NULL,
    debited INTEGER NOT NULL,
    ts TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class Ledger:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with closing(self._connect()) as conn:
            with conn:
                yield conn

    @contextmanager
    def _write_tx(self) -> Iterator[sqlite3.Connection]:
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def init(self) -> None:
        with self._tx() as conn:
            conn.executescript(_SCHEMA)

    # --- usuarios ------------------------------------------------------
    def ensure_user(self, discord_id: int) -> None:
        with self._tx() as conn:
            conn.execute("INSERT OR IGNORE INTO users (discord_id) VALUES (?)", (discord_id,))

    def credits(self, discord_id: int) -> int:
        self.ensure_user(discord_id)
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT credits FROM users WHERE discord_id=?", (discord_id,)).fetchone()
        return int(row["credits"]) if row else 0

    def free_remaining(self, discord_id: int) -> int:
        self.ensure_user(discord_id)
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT free_used FROM users WHERE discord_id=?", (discord_id,)).fetchone()
        used = int(row["free_used"]) if row else 0
        return max(0, FREE_TOTAL - used)

    def add_credits(self, discord_id: int, credits: int) -> None:
        """Lancamento direto (testes/operador fora do fluxo de aprovacao)."""
        self.ensure_user(discord_id)
        with self._tx() as conn:
            conn.execute("UPDATE users SET credits = credits + ? WHERE discord_id=?", (credits, discord_id))

    def set_thread_id(self, discord_id: int, thread_id: int) -> None:
        self.ensure_user(discord_id)
        with self._tx() as conn:
            conn.execute("UPDATE users SET thread_id=? WHERE discord_id=?", (thread_id, discord_id))

    def thread_id(self, discord_id: int) -> int | None:
        self.ensure_user(discord_id)
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT thread_id FROM users WHERE discord_id=?", (discord_id,)).fetchone()
        return int(row["thread_id"]) if row and row["thread_id"] is not None else None

    # --- consumo (chamar SO quando clips_count >= 1; PRD RF6) ----------
    def consume(self, discord_id: int) -> str | None:
        """Debita 1 credito pago ou 1 gratis, atomicamente. Retorna paid/free/None."""
        self.ensure_user(discord_id)
        with self._write_tx() as conn:
            cur = conn.execute(
                "UPDATE users SET credits = credits - 1 WHERE discord_id=? AND credits > 0",
                (discord_id,),
            )
            if cur.rowcount == 1:
                return "paid"
            cur = conn.execute(
                "UPDATE users SET free_used = free_used + 1 WHERE discord_id=? AND free_used < ?",
                (discord_id, FREE_TOTAL),
            )
            if cur.rowcount == 1:
                return "free"
            return None

    def record_query(self, discord_id: int, slug: str, debited: bool) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO queries_log (discord_id, slug, debited) VALUES (?, ?, ?)",
                (discord_id, slug, 1 if debited else 0),
            )

    # --- pagamentos manuais --------------------------------------------
    def register_payment(self, tx_hash: str, discord_id: int, pack_price: int, credits: int) -> bool:
        """Registra pagamento pendente. False = tx_hash ja conhecido (replay)."""
        tx = tx_hash.strip()
        if not tx:
            return False
        try:
            with self._tx() as conn:
                conn.execute(
                    "INSERT INTO payments (tx_hash, discord_id, pack_price, credits, status)"
                    " VALUES (?, ?, ?, ?, 'pending')",
                    (tx, discord_id, pack_price, credits),
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def payment(self, tx_hash: str) -> dict | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM payments WHERE tx_hash=?", (tx_hash.strip(),)).fetchone()
        return dict(row) if row else None

    def pending_payments(self) -> list[dict]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT tx_hash, discord_id, pack_price, credits FROM payments WHERE status='pending' ORDER BY tx_hash"
            ).fetchall()
        return [dict(r) for r in rows]

    def approve_payment(self, tx_hash: str) -> bool:
        """Idempotente: so o primeiro clique (pending -> approved) credita."""
        tx = tx_hash.strip()
        with self._write_tx() as conn:
            row = conn.execute(
                "SELECT discord_id, credits FROM payments WHERE tx_hash=? AND status='pending'", (tx,)
            ).fetchone()
            if row is None:
                return False
            cur = conn.execute(
                "UPDATE payments SET status='approved' WHERE tx_hash=? AND status='pending'", (tx,)
            )
            if cur.rowcount != 1:
                return False
            conn.execute("INSERT OR IGNORE INTO users (discord_id) VALUES (?)", (int(row["discord_id"]),))
            conn.execute(
                "UPDATE users SET credits = credits + ? WHERE discord_id=?",
                (int(row["credits"]), int(row["discord_id"])),
            )
            return True

    # --- ops ------------------------------------------------------------
    def backup_to(self, dest: Path | str) -> Path:
        """Backup WAL-seguro via API de backup do SQLite (nunca cp do .db)."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as src, closing(sqlite3.connect(dest)) as dst:
            src.backup(dst)
        return dest
