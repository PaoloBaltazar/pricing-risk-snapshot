from typing import Any

import httpx
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.config import settings


class ResendError(Exception):
    pass


def _render_report_html(
    *,
    company: str,
    risk_score: int,
    score_reason: str,
    flags: list[dict[str, str]],
    cta: str,
) -> str:
    template_dir = settings.report_template_path.parent
    env = Environment(
        loader=FileSystemLoader(template_dir),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template(settings.report_template_path.name)
    return template.render(
        company=company,
        risk_score=risk_score,
        score_reason=score_reason,
        flags=flags,
        cta=cta,
        calendly_url=settings.calendly_url,
    )


async def _send_email(*, to: str, subject: str, html: str) -> None:
    if not settings.resend_api_key:
        return

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {settings.resend_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "from": settings.resend_from,
                "to": [to],
                "subject": subject,
                "html": html,
            },
        )
        if response.status_code not in (200, 201):
            raise ResendError(
                f"Resend error {response.status_code}: {response.text[:300]}"
            )


async def send_report_email(
    *,
    to: str,
    company: str,
    risk_score: int,
    score_reason: str,
    flags: list[dict[str, str]],
    cta: str,
) -> None:
    html = _render_report_html(
        company=company,
        risk_score=risk_score,
        score_reason=score_reason,
        flags=flags,
        cta=cta,
    )
    subject = f"Your GovCon pricing-risk snapshot — {company}"
    await _send_email(to=to, subject=subject, html=html)


NURTURE_TEMPLATES: dict[str, dict[str, str]] = {
    "nurture_1": {
        "subject": "What your top pricing flag could cost",
        "body": """
<p>Hi,</p>
<p>A few days ago we sent your pricing-risk snapshot. The top flag we surfaced
isn't just a compliance checkbox — left unaddressed, it often shows up as
under-recovered indirects or audit findings on cost-type work.</p>
<p>Want a 20-minute Pricing Structure Review to walk through what it means for
your rate structure? <a href="{calendly_url}">Book here</a>.</p>
<p><a href="{unsubscribe_url}">Unsubscribe</a></p>
""",
    },
    "nurture_2": {
        "subject": "How one GovCon team closed a wrap-rate gap",
        "body": """
<p>Hi,</p>
<p>Quick proof point: teams that catch indirect-structure gaps before their
second major award typically recover 2–4 points on wrap — without cutting
margin on the prime work.</p>
<p>If you'd like us to sanity-check your structure against your public footprint,
<a href="{calendly_url}">grab 20 minutes here</a>.</p>
<p><a href="{unsubscribe_url}">Unsubscribe</a></p>
""",
    },
    "nurture_3": {
        "subject": "Still want that pricing review?",
        "body": """
<p>Hi,</p>
<p>No pressure — if a free 20-minute Pricing Structure Review is still useful,
<a href="{calendly_url}">the link is here</a>. If not, we'll leave you alone
after this.</p>
<p><a href="{unsubscribe_url}">Unsubscribe</a></p>
""",
    },
}


async def send_nurture_email(
    *,
    to: str,
    touch: str,
    unsubscribe_url: str = "#",
) -> None:
    template = NURTURE_TEMPLATES.get(touch)
    if not template:
        raise ResendError(f"Unknown nurture touch: {touch}")

    html = template["body"].format(
        calendly_url=settings.calendly_url,
        unsubscribe_url=unsubscribe_url,
    )
    await _send_email(to=to, subject=template["subject"], html=html)
