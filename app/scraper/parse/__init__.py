"""Parsers puros e offline do scraper."""

from .embedded import ALLOWED_QUERY_KEYS, ParsedPayload, extract_queries, parse_payload

__all__ = ["ALLOWED_QUERY_KEYS", "ParsedPayload", "extract_queries", "parse_payload"]
