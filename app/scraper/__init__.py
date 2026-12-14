"""Núcleo desacoplado do scraper de campanhas.

Os adaptadores externos entram pelas portas de ``ports``. Este pacote não
conhece factories, browser, CLI nem a resolução global de caminhos do Clippia.
"""

from .models import CAMPAIGN_SCHEMA, Campaign

__all__ = ["CAMPAIGN_SCHEMA", "Campaign"]
