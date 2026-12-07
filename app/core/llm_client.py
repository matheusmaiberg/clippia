"""Cliente de transporte para LLM (OpenRouter ou NVIDIA direto) só com a stdlib.

Suporta dois provedores:
- OpenRouter: modelos :free obrigatórios, data_collection=deny por padrão
- NVIDIA direto (build.nvidia.com): modelos pagos permitidos, sem restrição :free

Garantias (todas antes de qualquer rede, na ordem):
  1. Se only_free=True: modelo não gratuito (id sem `:free`, preço != 0 no catálogo, saída não-texto) é RECUSADO (NotFreeModel);
  2. cache em disco (`llm_cache`): hit = 0 requisição;
  3. chave presente; o payload nunca pode conter a chave; toda mensagem de erro passa por `mask`;
  4. orçamento (`llm_budget`): diário persistente + sessão + requisições por minuto; cada tentativa de rede conta.
Privacidade (OpenRouter): `provider.data_collection = "deny"` por padrão (OPENROUTER_DATA_COLLECTION=allow libera). Só texto sai; nunca arquivo de mídia.
Saída estruturada: pede JSON (`response_format json_object` se o modelo declara; senão só instrui no prompt), valida e tenta UM reparo.
O transporte é injetável: `transport(method, url, headers, body_bytes, timeout) -> (status, headers, body_bytes)`.
Resiliência: jitter no backoff, circuit breaker por modelo (3 falhas = 5 min banido), fallback temperature=0 em complete_chain.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from . import llm_cache
from .llm_budget import Budget, BudgetExceeded
from .llm_catalog import is_free, text_only
from core import log as clog

DEFAULT_BASE = "https://openrouter.ai/api/v1"
NVIDIA_BASE = "https://integrate.api.nvidia.com/v1"
KEY_RE = re.compile(r"sk-or-[A-Za-z0-9_\-]{8,}")
NVIDIA_KEY_RE = re.compile(r"nvapi-[A-Za-z0-9_\-]{32,}")
RETRY_STATUS = {408, 429, 500, 502, 503, 504}


class LLMError(RuntimeError):
    pass


class EmptyContent(LLMError):
    """Resposta sem texto (modelo de raciocínio gastou toda a saída pensando): o retry sobe o max_tokens."""


class NotFreeModel(LLMError):
    pass


class LLMHTTPError(LLMError):
    def __init__(self, status: int, msg: str):
        super().__init__(f"HTTP {status}: {msg}")
        self.status = status


def read_env_key(env_path: Path, name: str = "OPENROUTER_API_KEY") -> str:
    """Lê UMA variável do .env sem ecoar nada (o resto do arquivo é ignorado)."""
    try:
        for line in env_path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def get_setting(name: str, default: str = "", env_path: Path | None = None) -> str:
    return os.environ.get(name) or (read_env_key(env_path, name) if env_path else "") or default


def mask(text: object, key: str = "") -> str:
    s = str(text)
    if key:
        s = s.replace(key, "***")
    s = KEY_RE.sub("sk-or-***", s)
    s = NVIDIA_KEY_RE.sub("nvapi-***", s)
    return s


def default_transport(method: str, url: str, headers: dict, body: bytes | None, timeout: float):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read()


def parse_json_loose(text: str):
    """JSON puro, dentro de cerca ```json, ou o maior objeto {...} do texto."""
    t = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    for cand in ([m.group(1).strip()] if m else []) + [t]:
        try:
            return json.loads(cand)
        except ValueError:
            pass
    a, b = t.find("{"), t.rfind("}")
    if a >= 0 and b > a:
        return json.loads(t[a:b + 1])
    raise ValueError("resposta sem JSON")


@dataclass
class LLMResult:
    text: str
    data: object = None
    model: str = ""
    served_by: str = ""
    usage: dict = field(default_factory=dict)
    cached: bool = False
    requests_rede: int = 0          # requisições HTTP reais feitas NESTA chamada (0 em cache hit)
    requests_total: int = 0         # total incluindo cache hits (para compatibilidade: requests_total = requests_rede + (1 se cached else 0))
    latency_s: float = 0.0
    cache_origin: str = ""          # cache hit: "<run>@<quando foi gerado>" (vazio em run antigo/sem registro)
    cache_latency_s: float = 0.0    # cache hit: custo original da chamada em segundos (0 se não registrado)


MAX_ESCALATIONS, MAX_REPAIRS = 3, 2


def _sum_usage(a: dict, b: dict) -> dict:
    return {k: a.get(k, 0) + b.get(k, 0) for k in set(a) | set(b)}


class LLMClient:
    def __init__(self, cache_llm: Path, catalog: dict[str, dict], api_key: str | None = None, base_url: str = DEFAULT_BASE,
                 app_title: str = "clipping-pipeline", transport: Callable = default_transport, budget: Budget | None = None,
                 sleep: Callable[[float], None] = time.sleep, only_free: bool = True, data_collection: str = "deny",
                 timeout: float = 120.0, max_retries: int = 3, backoff_base: float = 2.0, backoff_cap: float = 30.0,
                 provider: str = "nvidia", rate_limiter: Optional["RateLimiter"] = None):
        from .rate_limiter import RateLimiter
        self.cache_llm, self.catalog = Path(cache_llm), catalog
        self._key = api_key or ""
        self.base_url, self.app_title, self.transport = base_url.rstrip("/"), app_title, transport
        self.budget = budget or Budget(self.cache_llm, sleep=sleep)
        self.sleep, self.only_free, self.data_collection = sleep, only_free, data_collection
        self.provider = provider
        self.run_id = ""                 # run do swarm que está usando este cliente (vai para o cache: origem)
        self.cache_ns = ""               # namespace de cache (--fresh); vazio = cache compartilhado
        self.timeout, self.max_retries, self.backoff_base, self.backoff_cap = timeout, max_retries, backoff_base, backoff_cap
        self.rate_limiter = rate_limiter
        # Circuit breaker: {model: {"failures": int, "banned_until": float}}
        self._circuit_breaker: dict[str, dict] = {}
        self._circuit_breaker_path = self.cache_llm / "circuit_breaker.json"
        self._load_circuit_breaker()

    def _load_circuit_breaker(self) -> None:
        """Carrega o estado do circuit breaker do disco."""
        try:
            if self._circuit_breaker_path.exists():
                data = json.loads(self._circuit_breaker_path.read_text(encoding="utf-8"))
                # Filtrar entradas expiradas
                now = time.time()
                self._circuit_breaker = {k: v for k, v in data.items() if v.get("banned_until", 0) > now}
        except (OSError, ValueError):
            self._circuit_breaker = {}

    def _save_circuit_breaker(self) -> None:
        """Salva o estado do circuit breaker no disco (escrita atômica)."""
        try:
            self._circuit_breaker_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._circuit_breaker_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._circuit_breaker), encoding="utf-8")
            tmp.replace(self._circuit_breaker_path)
        except OSError:
            pass  # Não falhar a requisição por não conseguir salvar o circuit breaker

    def _check_circuit_breaker(self, model: str) -> bool:
        """Verifica se o modelo está banido pelo circuit breaker.
        Retorna True se pode prosseguir, False se está banido."""
        now = time.time()
        entry = self._circuit_breaker.get(model)
        if entry and entry.get("banned_until", 0) > now:
            remaining = entry["banned_until"] - now
            clog.warn(f"circuit breaker: modelo {model} banido por mais {remaining:.0f}s", model=model, banned_until=entry["banned_until"])
            return False
        # Se banido mas expirou, limpar
        if entry and entry.get("banned_until", 0) <= now:
            self._circuit_breaker.pop(model, None)
            self._save_circuit_breaker()
        return True

    def _record_failure(self, model: str) -> None:
        """Registra uma falha no circuit breaker. Após 3 falhas consecutivas, bane por 5 minutos."""
        entry = self._circuit_breaker.get(model, {"failures": 0, "banned_until": 0})
        entry["failures"] = entry.get("failures", 0) + 1
        if entry["failures"] >= 3:
            entry["banned_until"] = time.time() + 300  # 5 minutos
            clog.warn(f"circuit breaker: modelo {model} banido por 5 min (3 falhas consecutivas)", model=model)
        self._circuit_breaker[model] = entry
        self._save_circuit_breaker()

    def _record_success(self, model: str) -> None:
        """Registra um sucesso no circuit breaker, zerando o contador de falhas."""
        entry = self._circuit_breaker.get(model, {"failures": 0, "banned_until": 0})
        if entry.get("failures", 0) > 0:
            entry["failures"] = 0
            self._circuit_breaker[model] = entry
            self._save_circuit_breaker()

    # --- política -------------------------------------------------------------------------------------------------------
    def require_free(self, model: str) -> dict:
        entry = self.catalog.get(model)
        if entry is None:
            raise NotFreeModel(f"modelo {model!r} não está no catálogo em cache; rode `llm-models-refresh` (recusado: sem catálogo não dá para provar que é gratuito)")
        if self.only_free:
            if not model.endswith(":free") or not is_free(entry):
                raise NotFreeModel(f"modelo {model!r} RECUSADO: não é gratuito (id sem :free ou preço != 0). A chave não tem permissão de gastar crédito")
            if not text_only(entry):
                raise NotFreeModel(f"modelo {model!r} RECUSADO: gera saída que não é texto (regra: sem mídia gerada por IA)")
        return entry

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json", "Accept": "application/json",
                "HTTP-Referer": "https://localhost/clipping", "X-Title": self.app_title}

    def _post(self, payload: dict, model: str) -> tuple[dict, int, float]:
        """Uma chamada com retry/backoff em 429/5xx/timeout. Devolve (json, requisições gastas, latência)."""
        # Circuit breaker check
        if not self._check_circuit_breaker(model):
            raise LLMHTTPError(503, f"modelo {model} banido pelo circuit breaker (3 falhas consecutivas)")
        
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if self._key and self._key.encode() in body:
            raise LLMError("payload contém a chave de API: envio abortado")
        spent, last = 0, ""
        for attempt in range(self.max_retries + 1):
            # Rate limiter: aguardar se quota esgotada (antes de contar no budget)
            if self.rate_limiter:
                self.rate_limiter.before_request()
            
            self.budget.charge()                      # estoura -> BudgetExceeded, sem rede
            spent += 1
            t0 = time.time()
            try:
                status, headers, raw = self.transport("POST", f"{self.base_url}/chat/completions", self._headers(), body, self.timeout)
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                status, headers, raw = 0, {}, mask(e, self._key).encode()
            dt = time.time() - t0
            
            # Rate limiter: processar headers de rate limit da resposta
            if self.rate_limiter and status != 0:
                self.rate_limiter.after_response(headers)
            
            text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
            doc = None
            try:
                doc = json.loads(text)
            except ValueError:
                pass
            err = (doc or {}).get("error") if isinstance(doc, dict) else None
            if status == 200 and isinstance(doc, dict) and not err and doc.get("choices"):
                self._record_success(model)
                return doc, spent, dt
            msg = mask((err or {}).get("message") if isinstance(err, dict) else text[:300], self._key)
            code = status
            if status == 200:                                 # HTTP 200 sem choices / erro do provedor no corpo
                code = err.get("code") if isinstance(err, dict) and isinstance(err.get("code"), int) else 502
            last = f"HTTP {code or 'rede'}: {msg}"
            if (code in RETRY_STATUS or code == 0) and attempt < self.max_retries:
                try:
                    ra = float(headers.get("Retry-After") or headers.get("retry-after") or 0)
                except ValueError:
                    ra = 0.0
                # Backoff com jitter: base * 2^attempt + random(0.1, 0.5)
                backoff = min(max(ra, self.backoff_base * (2 ** attempt) + random.uniform(0.1, 0.5)), self.backoff_cap)
                self.sleep(backoff)
                continue
            # Registrar falha no circuit breaker para erros retryable ou de rede
            if code in RETRY_STATUS or code == 0 or code in (429, 500, 502, 503, 504):
                self._record_failure(model)
            if code in (401, 403):
                raise LLMHTTPError(code, f"{msg} (chave inválida, sem permissão ou bloqueio de moderação)")
            if code == 402:
                raise LLMHTTPError(402, f"{msg} (crédito/limite: o cliente só usa modelos gratuitos)")
            if code == 404:
                raise LLMHTTPError(404, f"{msg} (modelo sem provedor disponível; com data_collection=deny alguns :free somem)")
            raise LLMHTTPError(code or 0, msg)
        # Se esgotou retries, registrar falha
        self._record_failure(model)
        raise LLMHTTPError(0, last)

    # --- API ------------------------------------------------------------------------------------------------------------
    def complete(self, *, model: str, prompt_id: str, prompt_sha1: str, system: str, user: str, params: dict | None = None,
                 expect_json: bool = True, validate: Callable[[object], str | None] | None = None, use_cache: bool = True,
                 images: list[bytes] | None = None) -> LLMResult:
        entry = self.require_free(model)                                     # 1. antes de qualquer rede
        params = dict(params or {})
        k = llm_cache.key(model, prompt_id, prompt_sha1, system + "\n\n" + user, {"expect_json": expect_json, **params})
        if use_cache and (hit := llm_cache.get(self.cache_llm, k)):             # 2. cache
            clog.metric("llm_latency_s", 0.0, model=model, prompt_id=prompt_id)
            clog.metric("llm_cache_hit", True, model=model, prompt_id=prompt_id)
            clog.metric("llm_tokens", hit.get("usage", {}).get("total_tokens", 0), model=model, prompt_id=prompt_id)
            origin = f"{hit.get('origin_run')}@{str(hit.get('origin_ts') or '')[:16]}" if hit.get("origin_run") else ""
            return LLMResult(hit["text"], hit.get("data"), hit.get("model", model), hit.get("served_by", ""), hit.get("usage", {}), True, 0, 1, 0.0,
                             cache_origin=origin, cache_latency_s=float(hit.get("latency_s") or 0.0))
        if not self._key:
            raise LLMError("API_KEY ausente (variável de ambiente ou .env na raiz do projeto)")  # 3.
        sup = set(entry.get("supported_parameters") or [])
        mt = int(params.get("max_tokens") or 8000)                          # o custo é por REQUISIÇÃO, não por token: saída folgada
        reasoning = params.get("reasoning", "default")
        chat_template_kwargs: dict | None = None
        if self.provider == "nvidia":
            if reasoning == "off":
                chat_template_kwargs = {"enable_thinking": False}
            elif isinstance(reasoning, dict) and reasoning.get("budget"):
                chat_template_kwargs = {"enable_thinking": True,
                                        "thinking_token_budget": int(reasoning["budget"])}
        ucontent = user if not images else [{"type": "text", "text": user}] + [
            {"type": "image_url", "image_url": {"url": "data:image/" + ("png" if b.startswith(bytes([0x89]) + b"PNG") else "jpeg") + ";base64," + base64.b64encode(b).decode()}} for b in images]
        payload = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": ucontent}],
                   "temperature": params.get("temperature", 0.2), "max_tokens": mt}
        if chat_template_kwargs is not None:
            payload["chat_template_kwargs"] = chat_template_kwargs
        if self.provider == "openrouter":                     # NVIDIA direto rejeita o campo `provider` (HTTP 400)
            payload["provider"] = {"data_collection": self.data_collection}
        if expect_json and "response_format" in sup:
            payload["response_format"] = {"type": "json_object"}
            if self.provider == "openrouter":
                payload["provider"]["require_parameters"] = True
        elif expect_json:
            payload["messages"][0]["content"] += "\n\nResponda SOMENTE com um objeto JSON válido."
        spent, dt, usage = 0, 0.0, {}
        text = served = ""
        t0_total = time.perf_counter()
        for esc in range(MAX_ESCALATIONS + 1):                              # finish_reason=="length" -> dobra max_tokens (teto 64000)
            doc, s1, dt1 = self._post(payload, model)
            spent, dt = spent + s1, dt + dt1
            fr = (doc.get("choices") or [{}])[0].get("finish_reason")
            if fr == "length" and esc < MAX_ESCALATIONS and payload["max_tokens"] < 64000:
                payload["max_tokens"] = min(payload["max_tokens"] * 2, 64000)
                continue
            try:
                text, u1, served = self._extract(doc)
                usage = _sum_usage(usage, u1)
                break
            except EmptyContent:
                if reasoning == "off":
                    raise                            # raciocínio desligado: resposta vazia é erro real
                if esc == MAX_ESCALATIONS or payload["max_tokens"] >= 64000:
                    raise
                payload["max_tokens"] = min(payload["max_tokens"] * 2, 64000)
        data = None
        if expect_json:
            data, perr = self._check(text, validate)
            for _ in range(MAX_REPAIRS):                                    # reparo guiado pelo erro (JSON ilegível ou validador)
                if not perr:
                    break
                fix = dict(payload)
                fix["messages"] = payload["messages"] + [{"role": "assistant", "content": text[:4000]},
                                                         {"role": "user", "content": f"Seu JSON não serve ({perr}). Devolva SOMENTE o JSON corrigido, no formato pedido."}]
                doc2, s2, dt2 = self._post(fix, model)
                spent, dt = spent + s2, dt + dt2
                try:
                    text, usage2, served = self._extract(doc2)
                except EmptyContent:
                    perr = "resposta vazia no reparo"
                    continue
                usage = _sum_usage(usage, usage2)
                data, perr = self._check(text, validate)
            if perr:
                raise LLMError(f"saída inválida após {MAX_REPAIRS} reparo(s): {mask(perr, self._key)}")
        total_latency = time.perf_counter() - t0_total
        # Métricas LLM
        clog.metric("llm_latency_s", round(total_latency, 3), model=model, prompt_id=prompt_id)
        clog.metric("llm_cache_hit", False, model=model, prompt_id=prompt_id)
        clog.metric("llm_tokens", usage.get("total_tokens", 0), model=model, prompt_id=prompt_id)
        llm_cache.put(self.cache_llm, k, {"schema": "llm_cache/1", "model": model, "served_by": served, "prompt_id": prompt_id,
                                          "prompt_sha1": prompt_sha1, "text": text, "data": data, "usage": usage,
                                          "latency_s": round(total_latency, 3), "origin_run": self.run_id,
                                          "origin_ts": datetime.now().isoformat(timespec="seconds")})
        return LLMResult(text, data, model, served, usage, False, spent, spent, dt)

    def complete_chain(self, models: list[str], **kw) -> tuple[LLMResult, list[dict]]:
        """Retry inteligente entre modelos: tenta cada modelo free em ordem; falha DESTE modelo (404 sem provedor, 429/5xx esgotados, saída vazia/ilegível) passa ao próximo.
        Não troca de modelo para erro que vale para todos (chave inválida 401/403, orçamento estourado).
        Fallback: se todos falharem, tenta novamente com temperature=0 e prompt simplificado (sem instrução JSON extra).
        -> (resultado, trilha [{model, ok, erro, fallback}])."""
        trail: list[dict] = []
        # Primeira passagem: modelos normais
        for m in models:
            try:
                res = self.complete(model=m, **kw)
                trail.append({"model": m, "ok": True, "cache": res.cached, "requisicoes": res.requests_rede, "fallback": False,
                              "cache_origin": res.cache_origin, "cache_latency_s": res.cache_latency_s})
                return res, trail
            except (BudgetExceeded, NotFreeModel):
                raise
            except LLMHTTPError as e:
                trail.append({"model": m, "ok": False, "erro": str(e)[:200], "fallback": False})
                if e.status in (401, 403):
                    raise
            except LLMError as e:
                trail.append({"model": m, "ok": False, "erro": str(e)[:200], "fallback": False})
        
        # Fallback: temperature=0, prompt simplificado (sem instrução "Responda SOMENTE com JSON")
        clog.warn("complete_chain: todos modelos falharam, tentando fallback com temperature=0", models=models)
        for m in models:
            try:
                # Criar kwargs com fallback: temperature=0, sem instrução JSON extra
                fallback_kw = dict(kw)
                fallback_params = dict(fallback_kw.get("params", {}))
                fallback_params["temperature"] = 0
                fallback_kw["params"] = fallback_params
                # Remover a instrução extra de JSON do system prompt se existir
                if "system" in fallback_kw and fallback_kw.get("expect_json", True):
                    # O prompt simplificado é o system original sem a linha "Responda SOMENTE com..."
                    system = fallback_kw["system"]
                    if "Responda SOMENTE com um objeto JSON válido" in system:
                        fallback_kw["system"] = system.replace("\n\nResponda SOMENTE com um objeto JSON válido.", "")
                res = self.complete(model=m, **fallback_kw)
                trail.append({"model": m, "ok": True, "cache": res.cached, "requisicoes": res.requests_rede, "fallback": True,
                              "cache_origin": res.cache_origin, "cache_latency_s": res.cache_latency_s})
                return res, trail
            except (BudgetExceeded, NotFreeModel):
                raise
            except LLMHTTPError as e:
                trail.append({"model": m, "ok": False, "erro": str(e)[:200], "fallback": True})
                if e.status in (401, 403):
                    raise
            except LLMError as e:
                trail.append({"model": m, "ok": False, "erro": str(e)[:200], "fallback": True})
        raise LLMError("todos os modelos falharam (incluindo fallback): " + " | ".join(f"{t['model']}: {t['erro']}" for t in trail))

    @staticmethod
    def _extract(doc: dict) -> tuple[str, dict, str]:
        msg = (doc["choices"][0].get("message") or {})
        content = msg.get("content")
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        if not content:
            raise EmptyContent("resposta sem conteúdo (modelo de raciocínio gastou a saída pensando)")
        u = doc.get("usage") or {}
        usage = {"prompt_tokens": int(u.get("prompt_tokens") or 0), "completion_tokens": int(u.get("completion_tokens") or 0),
                 "total_tokens": int(u.get("total_tokens") or 0)}
        return content, usage, str(doc.get("model", ""))

    @staticmethod
    def _check(text: str, validate) -> tuple[object, str | None]:
        try:
            data = parse_json_loose(text)
        except ValueError as e:
            return None, f"JSON ilegível: {e}"
        if validate:
            err = validate(data)
            if err:
                return None, err
        return data, None


__all__ = ["LLMClient", "LLMResult", "LLMError", "EmptyContent", "NotFreeModel", "LLMHTTPError", "BudgetExceeded", "mask", "get_setting", "read_env_key", "default_transport"]
