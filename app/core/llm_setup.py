"""Monta o LLMClient de uma campanha (catálogo em cache, orçamento, chave do ambiente/.env). A chave NUNCA é impressa."""
from __future__ import annotations

from .paths import PROJECT_ROOT, Campaign

ENV_PATH = PROJECT_ROOT / ".env"


def make_client(c: Campaign, session_limit: int = 150, timeout: float = 300.0):
    """-> (client, catalog, key). Catálogo ausente = erro claro (rode `llm-models-refresh`).
    Budget isolado por campanha (REQ-BGT-03): cache_llm/<campanha>/budget.json.
    """
    from . import llm_catalog, llm_client
    from .llm_budget import Budget
    cache = c.cache_dir / "llm"
    catalog = llm_catalog.load(cache)
    if not catalog:
        raise SystemExit("catálogo em cache ausente: rode `clippia llm-models-refresh` primeiro")
    key = llm_client.get_setting("OPENROUTER_API_KEY", env_path=ENV_PATH)
    client = llm_client.LLMClient(
        cache, catalog, api_key=key, base_url=llm_client.get_setting("OPENROUTER_BASE_URL", llm_client.DEFAULT_BASE, ENV_PATH),
        app_title=llm_client.get_setting("OPENROUTER_APP_TITLE", "clipping-pipeline", ENV_PATH),
        budget=Budget(cache, campaign=c.name, session_limit=session_limit),
        data_collection=llm_client.get_setting("OPENROUTER_DATA_COLLECTION", "deny", ENV_PATH), timeout=timeout)
    return client, catalog, key
