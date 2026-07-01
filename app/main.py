from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import ROOT_DIR, settings
from app.db import (
    get_pool,
    init_db,
    insert_lead,
    mark_alerted,
    mark_booked,
    mark_report_sent,
)
from app.models import (
    SnapshotRequest,
    SnapshotResult,
)
from app.services.alerts import send_william_alert, should_alert
from app.services.grok import generate_snapshot
from app.services.research import research_company
from app.services.resend_mail import send_report_email
from app.services.validation import is_thin_research, validate_research
from app.services.zerobounce import verify_email

THIN_DATA_MESSAGE = (
    "We couldn't find enough public data to score you confidently — "
    "here's what we'd review on a call."
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = None
    try:
        pool = await get_pool()
        await init_db(pool)
        app.state.db_pool = pool
    except Exception:
        app.state.db_pool = None
    yield
    if pool:
        await pool.close()


app = FastAPI(title="Pricing Risk Snapshot", lifespan=lifespan)

WEB_DIR = ROOT_DIR / "web"
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/")
async def landing_page():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.post("/api/snapshot")
async def create_snapshot(body: SnapshotRequest):
    company = body.company.strip()
    email = str(body.email).strip().lower()

    deliverable, zb_status = await verify_email(email)
    if not deliverable:
        raise HTTPException(
            status_code=422,
            detail={"error": "invalid_email"},
        )

    raw_research = await research_company(company)
    validated_research = validate_research(raw_research)

    if is_thin_research(validated_research):
        pool = app.state.db_pool
        if pool:
            await insert_lead(
                pool,
                company_input=company,
                email=email,
                zb_status=zb_status,
                research_json=validated_research,
                snapshot_json=None,
                risk_score=None,
            )
        return {
            "status": "thin",
            "message": THIN_DATA_MESSAGE,
            "calendly_url": settings.calendly_url,
        }

    raw_snapshot = await generate_snapshot(validated_research)
    snapshot = SnapshotResult.model_validate(raw_snapshot)

    if snapshot.low_confidence or snapshot.risk_score <= 0:
        pool = app.state.db_pool
        if pool:
            await insert_lead(
                pool,
                company_input=company,
                email=email,
                zb_status=zb_status,
                research_json=validated_research,
                snapshot_json=snapshot.model_dump(),
                risk_score=None,
            )
        return {
            "status": "thin",
            "message": snapshot.score_reason or THIN_DATA_MESSAGE,
            "calendly_url": settings.calendly_url,
        }

    lead_id = None
    pool = app.state.db_pool
    if pool:
        lead_id = await insert_lead(
            pool,
            company_input=company,
            email=email,
            zb_status=zb_status,
            research_json=validated_research,
            snapshot_json=snapshot.model_dump(),
            risk_score=snapshot.risk_score,
        )

    try:
        await send_report_email(
            to=email,
            company=validated_research.get("company_name") or company,
            risk_score=snapshot.risk_score,
            score_reason=snapshot.score_reason,
            flags=[f.model_dump() for f in snapshot.flags],
            cta=snapshot.cta,
        )
        if pool and lead_id:
            await mark_report_sent(pool, lead_id)
    except Exception:
        pass  # Report send is best-effort; teaser still returned

    if should_alert(risk_score=snapshot.risk_score, research=validated_research):
        try:
            await send_william_alert(
                company=validated_research.get("company_name") or company,
                email=email,
                risk_score=snapshot.risk_score,
                score_reason=snapshot.score_reason,
                research=validated_research,
            )
            if pool and lead_id:
                await mark_alerted(pool, lead_id)
        except Exception:
            pass

    return {
        "risk_score": snapshot.risk_score,
        "score_reason": snapshot.score_reason,
        "status": "sent",
        "calendly_url": settings.calendly_url,
    }


@app.post("/api/calendly-webhook")
async def calendly_webhook(request: Request):
  payload: dict[str, Any] = await request.json()
  event = payload.get("event") or payload.get("type", "")

  if event not in ("invitee.created", "invitee_created"):
      return {"status": "ignored"}

  invitee = payload.get("payload", {}).get("invitee", {})
  email = invitee.get("email") or payload.get("payload", {}).get("email")
  if not email:
      return {"status": "no_email"}

  pool = app.state.db_pool
  if pool:
      lead_id = await mark_booked(pool, email)
      return {"status": "booked", "lead_id": lead_id}

  return {"status": "booked", "lead_id": None}


@app.post("/api/nurture/{touch}")
async def trigger_nurture(touch: str):
    """Endpoint for n8n to fire nurture emails by touch name."""
    from app.db import get_leads_for_nurture, log_nurture_touch
    from app.services.resend_mail import send_nurture_email

    schedule = {"nurture_1": 2, "nurture_2": 5, "nurture_3": 9}
    if touch not in schedule:
        raise HTTPException(status_code=400, detail="Unknown nurture touch")

    pool = app.state.db_pool
    if not pool:
        return {"sent": 0, "reason": "no_database"}

    leads = await get_leads_for_nurture(pool, touch, schedule[touch])
    sent = 0
    for lead in leads:
        try:
            await send_nurture_email(to=lead["email"], touch=touch)
            await log_nurture_touch(pool, lead["id"], touch)
            sent += 1
        except Exception:
            continue

    return {"sent": sent, "touch": touch}
