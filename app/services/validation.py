"""Strip unsourced facts from research JSON before generation."""

from copy import deepcopy
from typing import Any

PRICING_SIGNAL_KEYS = (
    "recent_awards",
    "pricing_or_cost_job_postings",
    "teaming_announcements",
    "dcaa_or_accounting_mentions",
)


def _has_source_url(item: dict[str, Any]) -> bool:
    url = item.get("source_url")
    return isinstance(url, str) and url.strip() != ""


def _filter_sourced_objects(items: list[Any]) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict) and _has_source_url(item)]


def validate_research(research: dict[str, Any]) -> dict[str, Any]:
    """
    Walk research JSON and remove any object missing a non-empty source_url.
    Drop scalar fields that claim specificity without support.
    """
    data = deepcopy(research)

    for key in PRICING_SIGNAL_KEYS:
        data[key] = _filter_sourced_objects(data.get(key, []))

    estimate = data.get("employee_count_estimate")
    source = data.get("employee_count_source")
    if estimate is not None and (not isinstance(source, str) or not source.strip()):
        data["employee_count_estimate"] = None
        data["employee_count_source"] = None

    return data


def count_pricing_signals(research: dict[str, Any]) -> int:
    """Count sourced pricing-relevant facts (arrays with source_url only)."""
    return sum(len(research.get(key) or []) for key in PRICING_SIGNAL_KEYS)


def has_scoring_basis(research: dict[str, Any]) -> bool:
    """
    True when research has at least one sourced signal that can justify a score.
    Website, LinkedIn, and bare company name do NOT count.
    """
    if count_pricing_signals(research) > 0:
        return True
    estimate = research.get("employee_count_estimate")
    source = research.get("employee_count_source")
    return estimate is not None and isinstance(source, str) and bool(source.strip())


def is_thin_research(research: dict[str, Any]) -> bool:
    """True when validated research lacks enough public signals to score confidently."""
    return not has_scoring_basis(research)
