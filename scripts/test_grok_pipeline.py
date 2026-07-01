#!/usr/bin/env python3
"""
Week 1 validation script — test the two-call Grok pipeline against real companies.

Usage:
  python scripts/test_grok_pipeline.py "Acme Federal Solutions"
  python scripts/test_grok_pipeline.py --file scripts/companies.txt

Requires GROK_API_KEY in .env or environment.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.services.research import research_company
from app.services.grok import generate_snapshot
from app.services.validation import (
    count_pricing_signals,
    is_thin_research,
    validate_research,
)


def _audit_sources(validated: dict) -> list[str]:
    lines = []
    for award in validated.get("recent_awards", []):
        lines.append(f"Award ({award.get('agency')}): {award.get('source_url')}")
    for posting in validated.get("pricing_or_cost_job_postings", []):
        lines.append(f"Job ({posting.get('title')}): {posting.get('source_url')}")
    for team in validated.get("teaming_announcements", []):
        lines.append(f"Teaming ({team.get('partner')}): {team.get('source_url')}")
    for dcaa in validated.get("dcaa_or_accounting_mentions", []):
        lines.append(f"DCAA ({dcaa.get('detail', '')[:40]}): {dcaa.get('source_url')}")
    if validated.get("employee_count_estimate"):
        lines.append(f"Headcount: {validated.get('employee_count_source')}")
    return lines


async def run_pipeline(company: str) -> dict:
    print(f"\n{'='*60}\nCompany: {company}\n{'='*60}")

    print("\n[1/3] Research call...")
    raw = await research_company(company)
    print(json.dumps(raw, indent=2))

    print("\n[2/3] Validation...")
    validated = validate_research(raw)
    signal_count = count_pricing_signals(validated)
    print(f"Pricing signals (sourced): {signal_count}")
    print(json.dumps(validated, indent=2))

    if is_thin_research(validated):
        print("\n[3/3] THIN DATA — skipping generation")
        return {"status": "thin", "signals": signal_count, "validated_research": validated}

    print("\n[3/3] Generation call...")
    snapshot = await generate_snapshot(validated)
    print(json.dumps(snapshot, indent=2))

    print("\n--- Source audit ---")
    for line in _audit_sources(validated):
        print(f"  {line}")

    return {
        "status": "scored" if not snapshot.get("low_confidence") else "low_confidence",
        "signals": signal_count,
        "validated_research": validated,
        "snapshot": snapshot,
    }


def _print_summary(results: list[dict]) -> None:
    print(f"\n{'='*60}\nSUMMARY ({len(results)} companies)\n{'='*60}")
    for r in results:
        company = r.get("company", "?")
        status = r.get("status", "error")
        signals = r.get("signals", "-")
        score = r.get("snapshot", {}).get("risk_score", "—")
        print(f"  {company:<35} {status:<16} signals={signals}  score={score}")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Test Grok pipeline")
    parser.add_argument("company", nargs="?", help="Company name or UEI")
    parser.add_argument("--file", help="File with one company per line")
    args = parser.parse_args()

    companies: list[str] = []
    if args.file:
        companies = [
            line.strip()
            for line in Path(args.file).read_text().splitlines()
            if line.strip()
        ]
    elif args.company:
        companies = [args.company]
    else:
        parser.error("Provide a company name or --file")

    results = []
    for company in companies:
        try:
            result = await run_pipeline(company)
            results.append({"company": company, **result})
        except Exception as exc:
            print(f"\nERROR: {exc}")
            results.append({"company": company, "status": "error", "error": str(exc)})

    _print_summary(results)

    out_path = ROOT / "pipeline_test_results.json"
    out_path.write_text(json.dumps(results, indent=2))
    print(f"\nResults written to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
