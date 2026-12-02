"""Orçamento de requisições ao LLM: teto diário persistente (budget.json, escrita atômica), teto de sessão e limite por minuto.

Cada TENTATIVA de rede conta (retry incluso): o provedor também conta. O arquivo guarda só contagens por dia, nunca chave nem conteúdo.
"""
from __future__ import annotations

import threading
import time
from datetime import date
from pathlib import Path
from typing import Callable

from .atomicio import read_json, write_json

DAILY_LIMIT = 1000
SESSION_LIMIT = 150
RPM_LIMIT = 20


class BudgetExceeded(RuntimeError):
    pass


class Budget:
    def __init__(self, cache_llm: Path, daily_limit: int = DAILY_LIMIT, session_limit: int = SESSION_LIMIT, rpm: int = RPM_LIMIT,
                 clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep, today: Callable[[], str] | None = None):
        self.path = Path(cache_llm) / "budget.json"
        self.daily_limit, self.session_limit, self.rpm = daily_limit, session_limit, rpm
        self.clock, self.sleep = clock, sleep
        self.today = today or (lambda: date.today().isoformat())
        self.session = 0
        self._stamps: list[float] = []
        self._lock = threading.Lock()                  # votantes em paralelo (threads) compartilham o mesmo orçamento e o mesmo limite por minuto

    def _read(self) -> dict:
        return read_json(self.path) if self.path.exists() else {"schema": "llm_budget/1", "days": {}}

    def used_today(self) -> int:
        return int(self._read()["days"].get(self.today(), {}).get("calls", 0))

    def snapshot(self) -> dict:
        d = self._read()["days"]
        return {"dia": self.today(), "hoje": self.used_today(), "limite_dia": self.daily_limit, "sessao": self.session,
                "limite_sessao": self.session_limit, "rpm": self.rpm, "dias": {k: v.get("calls", 0) for k, v in sorted(d.items())[-7:]}}

    def charge(self) -> None:
        """Reserva UMA requisição (espera se passar de rpm). Estoura -> BudgetExceeded antes de qualquer rede. Thread-safe."""
        with self._lock:
            self._charge()

    def _charge(self) -> None:
        if self.session >= self.session_limit:
            raise BudgetExceeded(f"orçamento de sessão estourado ({self.session}/{self.session_limit} requisições); aumente --session-limit se for de propósito")
        doc = self._read()
        day = doc["days"].setdefault(self.today(), {"calls": 0})
        if day["calls"] >= self.daily_limit:
            raise BudgetExceeded(f"orçamento diário estourado ({day['calls']}/{self.daily_limit} requisições em {self.today()})")
        now = self.clock()
        self._stamps = [t for t in self._stamps if now - t < 60.0]
        if len(self._stamps) >= self.rpm:
            self.sleep(max(60.0 - (now - self._stamps[0]) + 0.05, 0.0))
            now = self.clock()
            self._stamps = [t for t in self._stamps if now - t < 60.0]
        self._stamps.append(now)
        self.session += 1
        day["calls"] += 1
        write_json(self.path, doc, indent=1)
