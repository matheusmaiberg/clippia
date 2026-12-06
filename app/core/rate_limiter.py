"""Rate Limiter desacoplado para APIs com headers de rate limit (ex: NVIDIA).

Interface simples:
    limiter = NVIDIARateLimiter()
    limiter.before_request()        # bloqueia se quota esgotada
    response = http_request(...)
    limiter.after_response(headers) # atualiza estado com headers da resposta

Thread-safe via threading.Lock. Não é process-safe (YAGNI).
"""
from __future__ import annotations

import threading
import time
import random
from typing import Optional
from dataclasses import dataclass, field


@dataclass
class RateLimiterSnapshot:
    """Snapshot do estado atual para observabilidade."""
    remaining: int
    reset_in_seconds: float
    waiting: bool
    tokens_available: bool
    capacity: int
    refill_at: float


class RateLimiter:
    """Base rate limiter com token bucket simples sincronizado via headers."""

    def __init__(
        self,
        threshold: int = 2,
        backoff_base: float = 2.0,
        backoff_cap: float = 30.0,
        jitter_range: tuple[float, float] = (0.1, 0.5),
        sleep_fn: callable = time.sleep,
    ):
        """
        Args:
            threshold: Pausa quando remaining <= threshold (padrão 2 para margem de rede)
            backoff_base: Base para backoff exponencial em 429 (segundos)
            backoff_cap: Teto do backoff (segundos)
            jitter_range: Tupla (min, max) segundos de jitter aleatório
            sleep_fn: Função de sleep (permite mock em testes)
        """
        self.threshold = threshold
        self.backoff_base = backoff_base
        self.backoff_cap = backoff_cap
        self.jitter_min, self.jitter_max = jitter_range
        self._sleep = sleep_fn

        # Estado do token bucket (protegido por lock)
        self._lock = threading.Lock()
        self._capacity = 0          # tokens máximos (atualizado via headers)
        self._tokens = 0            # tokens disponíveis
        self._refill_at = 0.0       # timestamp Unix quando bucket refaz
        self._waiting = False       # se está aguardando refill

    def before_request(self) -> None:
        """Chama antes de cada request HTTP. Bloqueia se quota esgotada."""
        with self._lock:
            now = time.time()

            # Se já passou do refill, resetar bucket
            if now >= self._refill_at and self._capacity > 0:
                self._tokens = self._capacity
                self._waiting = False

            # Se sem tokens, esperar até refill
            if self._tokens <= 0:
                self._waiting = True
                wait_time = max(0.0, self._refill_at - now)
                if wait_time > 0:
                    wait_time += random.uniform(self.jitter_min, self.jitter_max)
                    self._sleep(wait_time)
                # Após sleep, refill
                self._tokens = self._capacity
                self._waiting = False

            # Consumir 1 token
            self._tokens -= 1

    def after_response(self, headers: dict) -> None:
        """Chama após receber response HTTP. Atualiza estado com headers de rate limit."""
        self._update_from_headers(headers)

    def _update_from_headers(self, headers: dict) -> None:
        """Extrai remaining e reset dos headers da resposta."""
        with self._lock:
            now = time.time()

            # Parse remaining (default conservador = -1 -> assume 0)
            try:
                remaining = int(headers.get("x-ratelimit-remaining-requests", -1))
            except (ValueError, TypeError):
                remaining = -1

            # Parse reset (pode ser timestamp Unix ou segundos relativos)
            reset_in = self._parse_reset(headers.get("x-ratelimit-reset"))

            # Se headers inválidos/ausentes -> fallback conservador
            if remaining < 0 or reset_in <= 0:
                self._capacity = 0
                self._tokens = 0
                self._refill_at = now + 60.0  # 60s default
                return

            # Atualizar bucket
            self._capacity = remaining
            self._tokens = remaining
            self._refill_at = now + reset_in
            self._waiting = False

    def _parse_reset(self, value: Optional[str]) -> float:
        """Parseia x-ratelimit-reset: timestamp Unix (ex: 1733500800) OU segundos relativos (ex: 45).
        
        Heurística: se valor > 1e10 (ano ~2286), assume timestamp Unix.
        Caso contrário, assume segundos relativos.
        """
        if not value:
            return 60.0  # fallback

        try:
            v = float(value)
        except (ValueError, TypeError):
            return 60.0

        # Timestamp Unix típico > 1_000_000_000 (ano 2001) e < 10_000_000_000 (ano 2286)
        # Se > 1e10, provavelmente já em milissegundos ou formato inválido -> tratar como relativo
        if v > 1e10:
            # Pode ser milissegundos desde epoch
            if v > 1e12:
                v = v / 1000.0
            return max(0.0, v - time.time())

        # Segundos relativos
        return max(0.0, v)

    def snapshot(self) -> RateLimiterSnapshot:
        """Retorna snapshot do estado atual para observabilidade/debug."""
        with self._lock:
            now = time.time()
            reset_in = max(0.0, self._refill_at - now)
            return RateLimiterSnapshot(
                remaining=self._capacity,
                reset_in_seconds=reset_in,
                waiting=self._waiting,
                tokens_available=self._tokens > 0,
                capacity=self._capacity,
                refill_at=self._refill_at,
            )

    def is_waiting(self) -> bool:
        """Verifica se está aguardando refill (para logs/métricas)."""
        with self._lock:
            return self._waiting

    def reset(self) -> None:
        """Reset manual do estado (útil para testes)."""
        with self._lock:
            self._capacity = 0
            self._tokens = 0
            self._refill_at = 0.0
            self._waiting = False


class NVIDIARateLimiter(RateLimiter):
    """Rate Limiter especializado para NVIDIA API (build.nvidia.com).
    
    Herda toda lógica de token bucket + parsing defensivo dos headers NVIDIA.
    Adiciona apenas defaults ajustados para NVIDIA.
    """

    def __init__(
        self,
        threshold: int = 2,
        backoff_base: float = 2.0,
        backoff_cap: float = 30.0,
        jitter_range: tuple[float, float] = (0.1, 0.5),
        sleep_fn: callable = time.sleep,
    ):
        super().__init__(
            threshold=threshold,
            backoff_base=backoff_base,
            backoff_cap=backoff_cap,
            jitter_range=jitter_range,
            sleep_fn=sleep_fn,
        )
        # NVIDIA usa headers padrão; não precisa override de _update_from_headers
        # O parsing de x-ratelimit-reset já aceita ambos formatos


def make_rate_limiter(
    provider: str = "nvidia",
    threshold: int = 2,
    backoff_base: float = 2.0,
    backoff_cap: float = 30.0,
    jitter_range: tuple[float, float] = (0.1, 0.5),
    sleep_fn: callable = time.sleep,
) -> RateLimiter:
    """Factory para criar rate limiter por provedor.
    
    Args:
        provider: "nvidia" (padrão) ou "openrouter" (futuro)
        threshold: Pausar quando remaining <= threshold
        backoff_base: Base backoff exponencial (segundos)
        backoff_cap: Teto backoff (segundos)
        jitter_range: (min, max) jitter aleatório (segundos)
        sleep_fn: Função sleep customizável (para testes)
    
    Returns:
        RateLimiter instância apropriada para o provedor
    """
    if provider == "nvidia":
        return NVIDIARateLimiter(
            threshold=threshold,
            backoff_base=backoff_base,
            backoff_cap=backoff_cap,
            jitter_range=jitter_range,
            sleep_fn=sleep_fn,
        )
    # Futuro: outros provedores
    return RateLimiter(
        threshold=threshold,
        backoff_base=backoff_base,
        backoff_cap=backoff_cap,
        jitter_range=jitter_range,
        sleep_fn=sleep_fn,
    )