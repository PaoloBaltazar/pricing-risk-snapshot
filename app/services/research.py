"""Orchestrate public data fetch + Grok supplemental research."""

from typing import Any

from app.services.grok import research_company as grok_research
from app.services.usaspending import fetch_public_footprint, merge_research


async def research_company(company_input: str) -> dict[str, Any]:
    """
    Two-layer research:
    1. USAspending (deterministic, sourced awards)
    2. Grok (supplemental job postings, teaming, DCAA — may be empty)
    """
    footprint = await fetch_public_footprint(company_input)
    supplemental = await grok_research(company_input, seed=footprint)
    return merge_research(footprint, supplemental)
