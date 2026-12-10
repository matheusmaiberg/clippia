"""Orçamento de requisições ao LLM: teto diário persistente (budget.json, escrita atômica), teto de sessão e limite por minuto.

Cada TENTATIVA de rede conta (retry incluso): o provedor também conta. O arquivo guarda só contagens por dia, nunca chave nem conteúdo.

Budget por campanha (REQ-BGT-03): o arquivo fica em `cache_llm/<campanha>/budget.json`.
Migração automática na primeira execução: lê o `budget.json` global (se existir) e cria um por campanha copiando os dias.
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
    def __init__(self, cache_llm: Path, campaign: str | None = None, daily_limit: int = DAILY_LIMIT, session_limit: int = SESSION_LIMIT, rpm: int = RPM_LIMIT,
                 clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep, today: Callable[[], str] | None = None):
        # Budget por campanha: cache_llm/<campanha>/budget.json
        # Se campaign é None, usa o global (compatibilidade; não deve acontecer em produção)
        base = Path(cache_llm)
        if campaign:
            base = base / campaign
            base.mkdir(parents=True, exist_ok=True)
        self.path = base / "budget.json"
        self.daily_limit, self.session_limit, self.rpm = daily_limit, session_limit, rpm
        self.clock, self.sleep = clock, sleep
        self.today = today or (lambda: date.today().isoformat())
        self.session = 0
        self._stamps: list[float] = []
        self._lock = threading.Lock()
        self._migrated = False

    def _migrate_if_needed(self) -> None:
        """Migra budget global (cache_llm/budget.json) para por-campanha na primeira execução."""
        if self._migrated:
            return
        self._migrated = True
        global_path = Path(self.path).parent.parent / "budget.json"
        if global_path.exists() and not self.path.exists():
            try:
                global_data = read_json(global_path)
                if isinstance(global_data, dict) and "days" in global_data:
                    write_json(self.path, global_data, indent=1)
            except Exception:
                pass  # Se falhar, começa do zero

    def _read(self) -> dict:
        self._migrate_if_needed()
        return read_json(self.path) if self.path.exists() else {"schema": "llm_budget/1", "days": {}}

    def restantes(self) -> int:
        """Requisições que ainda cabem agora: o menor entre o que resta da sessão e do dia."""
        return max(0, min(self.session_limit - self.session, self.daily_limit - self.used_today()))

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
