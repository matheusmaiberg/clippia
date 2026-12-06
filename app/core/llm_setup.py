"""Monta o LLMClient de uma campanha (catálogo em cache, orçamento, chave do ambiente/.env). A chave NUNCA é impressa."""
from __future__ import annotations

from .paths import PROJECT_ROOT, Campaign

ENV_PATH = PROJECT_ROOT / ".env"


def make_client(c: Campaign, session_limit: int = 150, timeout: float = 300.0, provider: str = "nvidia",
                rate_limit_threshold: int = 2, rate_limit_backoff_base: float = 2.0, 
                rate_limit_backoff_cap: float = 30.0, rate_limit_jitter: tuple[float, float] = (0.1, 0.5)):
    """-> (client, catalog, key). Catálogo ausente = erro claro (rode `llm-models-refresh`).
    
    provider: "nvidia" (padrão, API direta build.nvidia.com) ou "openrouter" (modelos :free)
    Budget isolado por campanha (REQ-BGT-03): cache_llm/<campanha>/budget.json.
    rate_limit_*: configurações do rate limiter (só aplicado para provider="nvidia")
    """
    from . import llm_catalog, llm_client
    from .llm_budget import Budget
    from .rate_limiter import make_rate_limiter
    cache = c.cache_dir / "llm"
    
    if provider == "nvidia":
        # NVIDIA direto: catálogo próprio, base URL diferente
        catalog = llm_catalog.load_nvidia(cache)
        if not catalog:
            raise SystemExit("catálogo NVIDIA em cache ausente: rode `clippia llm-models-refresh --provider nvidia` primeiro")
        key = llm_client.get_setting("NVIDIA_API_KEY", env_path=ENV_PATH)
        base_url = llm_client.get_setting("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1", ENV_PATH)
        app_title = llm_client.get_setting("NVIDIA_APP_TITLE", "clipping-pipeline", ENV_PATH)
        data_collection = "allow"  # NVIDIA direto não tem essa opção
        
        # Rate limiter para NVIDIA (usa headers x-ratelimit-*)
        rate_limiter = make_rate_limiter(
            provider="nvidia",
            threshold=rate_limit_threshold,
            backoff_base=rate_limit_backoff_base,
            backoff_cap=rate_limit_backoff_cap,
            jitter_range=rate_limit_jitter,
        )
    else:
        # OpenRouter (opcional, modelos :free)
        catalog = llm_catalog.load(cache)
        if not catalog:
            raise SystemExit("catálogo em cache ausente: rode `clippia llm-models-refresh` primeiro")
        key = llm_client.get_setting("OPENROUTER_API_KEY", env_path=ENV_PATH)
        base_url = llm_client.get_setting("OPENROUTER_BASE_URL", llm_client.DEFAULT_BASE, ENV_PATH)
        app_title = llm_client.get_setting("OPENROUTER_APP_TITLE", "clipping-pipeline", ENV_PATH)
        data_collection = llm_client.get_setting("OPENROUTER_DATA_COLLECTION", "deny", ENV_PATH)
        rate_limiter = None  # OpenRouter não expõe headers de rate limit padrão
    
    client = llm_client.LLMClient(
        cache, catalog, api_key=key, base_url=base_url,
        app_title=app_title, budget=Budget(cache, campaign=c.name, session_limit=session_limit),
        data_collection=data_collection, timeout=timeout, only_free=(provider == "openrouter"), provider=provider,
        rate_limiter=rate_limiter)
    return client, catalog, key
