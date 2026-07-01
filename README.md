# Pricing Risk Snapshot

Inbound self-diagnostic tool for [PricingFocus.com](https://pricingfocus.com). A GovCon company enters its name and work email, and receives a personalized pricing-risk snapshot built from public federal contract data.

## Week 1 priority

Prove the **two-call Grok pipeline** produces credible, non-hallucinated snapshots before polishing delivery. Run the test script against 5–10 real companies and hand-verify every `source_url`.

## Quick start

```bash
cd pricing-risk-snapshot
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Add GROK_API_KEY (and other keys as needed)
```

### Test the Grok pipeline (no server required)

```bash
python scripts/test_grok_pipeline.py "Company Name Here"
```

### Run the API + landing page

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open http://localhost:8000

## Architecture

```
Landing form → POST /api/snapshot
  → ZeroBounce (email gate, before any Grok call)
  → USAspending.gov (sourced contract awards — deterministic)
  → Grok research (supplemental job postings, teaming, DCAA)
  → Validation (strip unsourced facts)
  → Grok generation (score + flags from validated facts only)
  → Resend (report email) + Postgres (lead row) + alert (high risk/value)
```

**Note:** Grok's chat API does not reliably browse the web. Award data comes from USAspending; Grok adds supplemental signals and writes the snapshot narrative.

## API endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/` | Landing page |
| GET | `/healthz` | Uptime check |
| POST | `/api/snapshot` | Run full snapshot flow |
| POST | `/api/calendly-webhook` | Log Calendly bookings |
| POST | `/api/nurture/{touch}` | Fire nurture emails (n8n) |

## Environment variables

See `.env.example`. Required for Week 1: `GROK_API_KEY`. ZeroBounce, Resend, and Postgres can be added in Week 2.

## Anti-hallucination rules

1. Two separate Grok calls — research, then generation
2. Every research fact must carry a `source_url`
3. Validation strips unsourced facts before generation
4. Inferences phrased as questions or "based on public signals"
5. Thin data → honest message, never a fabricated score

## Nurture schedule (n8n)

Wire n8n cron jobs to `POST /api/nurture/nurture_1` (day 2), `nurture_2` (day 5), `nurture_3` (day 9).
