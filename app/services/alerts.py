from typing import Any

import httpx

from app.config import settings


class AlertError(Exception):
    pass


def _parse_award_value(research: dict[str, Any]) -> float:
    total = 0.0
    for award in research.get("recent_awards") or []:
        value = award.get("value")
        if value is None:
            continue
        if isinstance(value, (int, float)):
            total = max(total, float(value))
        elif isinstance(value, str):
            digits = "".join(c for c in value if c.isdigit() or c == ".")
            if digits:
                try:
                    total = max(total, float(digits))
                except ValueError:
                    pass
    return total


def should_alert(*, risk_score: int, research: dict[str, Any]) -> bool:
    if risk_score >= settings.risk_alert_threshold:
        return True
    # High-value award heuristic: $10M+
    return _parse_award_value(research) >= 10_000_000


async def send_william_alert(
    *,
    company: str,
    email: str,
    risk_score: int,
    score_reason: str,
    research: dict[str, Any],
) -> None:
    if not settings.alert_webhook:
        return

    payload = {
        "text": (
            f"High-value pricing-risk lead\n"
            f"Company: {company}\n"
            f"Email: {email}\n"
            f"Risk score: {risk_score}/10\n"
            f"Reason: {score_reason}\n"
            f"Awards: {len(research.get('recent_awards') or [])}"
        ),
        "company": company,
        "email": email,
        "risk_score": risk_score,
        "score_reason": score_reason,
        "research": research,
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            settings.alert_webhook,
            json=payload,
            headers={"Content-Type": "application/json"},
        )
        if response.status_code >= 400:
            raise AlertError(
                f"Alert webhook error {response.status_code}: {response.text[:300]}"
            )
