"""Where a stored result came from, and whether it may feed a forecast.

Labels written to `provider_used`:
  "ollama:<model>" / "api:<model>"   a real LLM call
  "seed-demo"                        hand-written demo content
  "rule-based"                       the regex analyzer the user asked for explicitly
  "heuristic-fallback (...)"         legacy v1.x rows: a failed LLM call replaced by rules

Rule-based results can be read, but never move actors, clusters, source scores or forecasts.
"""
from __future__ import annotations

RULE_BASED = "rule-based"
LEGACY_FALLBACK_PREFIX = "heuristic-fallback"


def is_rule_based(label: str | None) -> bool:
    label = label or ""
    return label == RULE_BASED or label.startswith(LEGACY_FALLBACK_PREFIX)


def sql_not_rule_based(column: str) -> str:
    """SQL condition matching `not is_rule_based(column)`. `column` must be a trusted literal."""
    return f"({column} <> '{RULE_BASED}' AND {column} NOT LIKE '{LEGACY_FALLBACK_PREFIX}%')"
