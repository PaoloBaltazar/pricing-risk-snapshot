import json
from typing import Any

import asyncpg

from app.config import settings


class DatabaseError(Exception):
    pass


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS leads (
  id              SERIAL PRIMARY KEY,
  company_input   TEXT NOT NULL,
  email           TEXT NOT NULL,
  zb_status       TEXT,
  research_json   JSONB,
  snapshot_json   JSONB,
  risk_score      INT,
  source          TEXT DEFAULT 'snapshot_tool',
  created_at      TIMESTAMPTZ DEFAULT now(),
  report_sent_at  TIMESTAMPTZ,
  alerted_at      TIMESTAMPTZ,
  booked_at       TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS outreach_log (
  id          SERIAL PRIMARY KEY,
  lead_id     INT REFERENCES leads(id),
  touch       TEXT,
  sent_at     TIMESTAMPTZ DEFAULT now()
);
"""


async def get_pool() -> asyncpg.Pool:
    return await asyncpg.create_pool(settings.database_url, min_size=1, max_size=5)


async def init_db(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as conn:
        await conn.execute(SCHEMA_SQL)


async def insert_lead(
    pool: asyncpg.Pool,
    *,
    company_input: str,
    email: str,
    zb_status: str,
    research_json: dict[str, Any] | None,
    snapshot_json: dict[str, Any] | None,
    risk_score: int | None,
) -> int:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO leads (company_input, email, zb_status, research_json, snapshot_json, risk_score)
            VALUES ($1, $2, $3, $4::jsonb, $5::jsonb, $6)
            RETURNING id
            """,
            company_input,
            email,
            zb_status,
            json.dumps(research_json) if research_json else None,
            json.dumps(snapshot_json) if snapshot_json else None,
            risk_score,
        )
    return int(row["id"])


async def mark_report_sent(pool: asyncpg.Pool, lead_id: int) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE leads SET report_sent_at = now() WHERE id = $1
            """,
            lead_id,
        )
        await conn.execute(
            """
            INSERT INTO outreach_log (lead_id, touch) VALUES ($1, 'report')
            """,
            lead_id,
        )


async def mark_alerted(pool: asyncpg.Pool, lead_id: int) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE leads SET alerted_at = now() WHERE id = $1
            """,
            lead_id,
        )


async def mark_booked(pool: asyncpg.Pool, email: str) -> int | None:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE leads
            SET booked_at = now()
            WHERE id = (
              SELECT id FROM leads
              WHERE lower(email) = lower($1) AND booked_at IS NULL
              ORDER BY created_at DESC
              LIMIT 1
            )
            RETURNING id
            """,
            email,
        )
    return int(row["id"]) if row else None


async def log_nurture_touch(pool: asyncpg.Pool, lead_id: int, touch: str) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO outreach_log (lead_id, touch) VALUES ($1, $2)
            """,
            lead_id,
            touch,
        )


async def get_leads_for_nurture(
    pool: asyncpg.Pool, touch: str, days_after_report: int
) -> list[asyncpg.Record]:
    async with pool.acquire() as conn:
        return await conn.fetch(
            """
            SELECT l.id, l.email, l.company_input, l.snapshot_json
            FROM leads l
            WHERE l.report_sent_at IS NOT NULL
              AND l.report_sent_at <= now() - make_interval(days => $1)
              AND NOT EXISTS (
                SELECT 1 FROM outreach_log o
                WHERE o.lead_id = l.id AND o.touch = $2
              )
            """,
            days_after_report,
            touch,
        )
