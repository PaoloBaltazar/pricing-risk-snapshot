import httpx

from app.config import settings

DELIVERABLE_STATUSES = {"valid", "catch-all"}
REJECT_STATUSES = {"invalid", "spamtrap", "abuse", "do_not_mail"}


class ZeroBounceError(Exception):
    pass


async def verify_email(email: str) -> tuple[bool, str]:
    """
    Verify email via ZeroBounce.
    Returns (is_deliverable, status_string).
    """
    if not settings.zerobounce_api_key:
        # Dev bypass when key not set — treat as valid
        return True, "skipped"

    url = "https://api.zerobounce.net/v2/validate"
    params = {"api_key": settings.zerobounce_api_key, "email": email}

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(url, params=params)
        if response.status_code != 200:
            raise ZeroBounceError(
                f"ZeroBounce error {response.status_code}: {response.text[:300]}"
            )
        data = response.json()

    status = (data.get("status") or "").lower()
    if status in DELIVERABLE_STATUSES:
        return True, status
    if status in REJECT_STATUSES:
        return False, status
    # Unknown statuses — reject to avoid bad sends
    return False, status or "unknown"
