"""Fetch verifiable federal award data from USAspending.gov (no API key required)."""

import re
from datetime import date, timedelta
from typing import Any

import httpx

USASPENDING_BASE = "https://api.usaspending.gov/api/v2"
AWARD_URL_TEMPLATE = "https://www.usaspending.gov/award/{award_id}"

UEI_PATTERN = re.compile(r"^[A-Z0-9]{12}$")


class USASpendingError(Exception):
    pass


def _is_uei(value: str) -> bool:
    return bool(UEI_PATTERN.match(value.strip().upper()))


async def _post(client: httpx.AsyncClient, path: str, payload: dict[str, Any]) -> dict[str, Any]:
    response = await client.post(f"{USASPENDING_BASE}{path}", json=payload)
    if response.status_code != 200:
        raise USASpendingError(
            f"USAspending error {response.status_code} on {path}: {response.text[:300]}"
        )
    return response.json()


async def resolve_recipient_name(company_input: str) -> str | None:
    company_input = company_input.strip()
    if not company_input:
        return None

    queries = [company_input]
    if len(company_input) <= 6 and company_input.replace(" ", "").isalpha():
        queries.append(f"{company_input} international")

    candidates: list[str] = []
    async with httpx.AsyncClient(timeout=45.0) as client:
        for query in queries:
            auto = await _post(
                client,
                "/autocomplete/recipient/",
                {"search_text": query, "limit": 8},
            )
            for item in auto.get("results") or []:
                name = item.get("recipient_name")
                if name and name not in candidates:
                    candidates.append(name)

    if not candidates:
        return None

    best_name: str | None = None
    best_score = -1.0
    for name in candidates[:8]:
        awards, _ = await fetch_recent_awards(name, limit=3, search_text=name)
        name_score = len(awards) * 10
        q = company_input.upper()
        n = name.upper()
        if re.search(rf"\b{re.escape(q)}\b", n):
            name_score += 5
        if re.search(rf"-{re.escape(q)}\b", n):
            name_score -= 8
        if "CANADA)" in n or "CANADA," in n:
            name_score -= 3
        if name_score > best_score:
            best_score = name_score
            best_name = name

    return best_name


async def fetch_recent_awards(
    recipient_name: str,
    *,
    years: int = 3,
    limit: int = 5,
    search_text: str | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Return awards and the recipient name they belong to."""
    end = date.today()
    start = end - timedelta(days=365 * years)
    query_name = search_text or recipient_name

    payload = {
        "filters": {
            "recipient_search_text": [query_name],
            "award_type_codes": ["A", "B", "C", "D"],
            "time_period": [
                {"start_date": start.isoformat(), "end_date": end.isoformat()}
            ],
        },
        "fields": [
            "Award ID",
            "Recipient Name",
            "Award Amount",
            "Awarding Agency",
            "Start Date",
            "Award Type",
            "generated_internal_id",
        ],
        "limit": 50,
        "page": 1,
        "sort": "Start Date",
        "order": "desc",
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        data = await _post(client, "/search/spending_by_award/", payload)

    by_recipient: dict[str, list[dict[str, Any]]] = {}
    for row in data.get("results") or []:
        name = row.get("Recipient Name") or ""
        internal_id = row.get("generated_internal_id") or row.get("Award ID")
        award = {
            "agency": row.get("Awarding Agency") or "",
            "value": row.get("Award Amount"),
            "contract_type": row.get("Award Type"),
            "date": row.get("Start Date") or "",
            "source_url": AWARD_URL_TEMPLATE.format(award_id=internal_id),
        }
        by_recipient.setdefault(name, []).append(award)

    target = recipient_name.upper()
    if target in {n.upper() for n in by_recipient}:
        matched = next(n for n in by_recipient if n.upper() == target)
        return by_recipient[matched][:limit], matched

    if not by_recipient:
        return [], recipient_name

    # Fall back to highest-obligation recipient in search results
    best = max(
        by_recipient,
        key=lambda n: sum(float(a.get("value") or 0) for a in by_recipient[n]),
    )
    return by_recipient[best][:limit], best


async def fetch_public_footprint(company_input: str) -> dict[str, Any]:
    """
    Build a research-shaped dict from USAspending with sourced awards only.
  """
    company_input = company_input.strip()
    footprint: dict[str, Any] = {
        "company_name": company_input,
        "uei": company_input.upper() if _is_uei(company_input) else None,
        "website": None,
        "linkedin": None,
        "recent_awards": [],
        "employee_count_estimate": None,
        "employee_count_source": None,
        "pricing_or_cost_job_postings": [],
        "teaming_announcements": [],
        "dcaa_or_accounting_mentions": [],
        "notes": "Award data sourced from USAspending.gov.",
    }

    recipient_name = (
        company_input if _is_uei(company_input) else await resolve_recipient_name(company_input)
    )
    if not recipient_name:
        footprint["notes"] = "No USAspending recipient match found."
        return footprint

    footprint["company_name"] = recipient_name
    awards, award_recipient = await fetch_recent_awards(
        recipient_name, search_text=company_input
    )
    footprint["recent_awards"] = awards
    if award_recipient != recipient_name:
        footprint["notes"] = (
            f"Awards sourced via related entity {award_recipient} on USAspending.gov."
        )
    elif awards:
        footprint["notes"] = (
            f"Found {len(awards)} recent contract awards via USAspending.gov "
            f"for {recipient_name}."
        )
    else:
        footprint["notes"] = f"Recipient matched ({recipient_name}) but no recent awards found."

    return footprint


def merge_research(base: dict[str, Any], supplemental: dict[str, Any]) -> dict[str, Any]:
    """Merge Grok supplemental research onto USAspending base. Base awards win."""
    merged = {**supplemental, **base}
    merged["recent_awards"] = base.get("recent_awards") or []

    for key in (
        "pricing_or_cost_job_postings",
        "teaming_announcements",
        "dcaa_or_accounting_mentions",
    ):
        existing_urls = {
            item.get("source_url")
            for item in merged["recent_awards"]
            if isinstance(item, dict)
        }
        extra = []
        for item in supplemental.get(key) or []:
            if not isinstance(item, dict):
                continue
            url = item.get("source_url")
            if url and url not in existing_urls:
                extra.append(item)
        merged[key] = extra

    if base.get("company_name"):
        merged["company_name"] = base["company_name"]
    if base.get("uei"):
        merged["uei"] = base["uei"]

    notes = [n for n in (base.get("notes"), supplemental.get("notes")) if n]
    merged["notes"] = " | ".join(notes)
    return merged
