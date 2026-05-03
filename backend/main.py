"""
Compliance Log Analyzer · API
─────────────────────────────
FastAPI service exposing audit-log analysis backed by an LLM.

Endpoints:
  GET  /api/health          → liveness probe
  GET  /api/events          → raw audit events (paginated, filterable)
  GET  /api/stats           → aggregate stats over the dataset
  POST /api/analyze         → LLM-generated compliance summary

LLM call:
  - If ANTHROPIC_API_KEY env var is set, calls Claude.
  - Otherwise returns a high-quality canned response so the UI demos cleanly
    without requiring an API key (useful for local dev and shareable demos).
"""
from __future__ import annotations

import os
import json
from datetime import datetime
from typing import Optional, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from mock_audit_data import EVENTS, stats as compute_stats


app = FastAPI(
    title="Compliance Log Analyzer",
    description="LLM-powered analysis of audit logs from a regulated trading platform.",
    version="0.1.0",
)

# CORS — open in dev, tighten in production via env override
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────────────── Models ───────────────────────────

class AnalyzeRequest(BaseModel):
    severity_filter: Optional[Literal["info", "warning", "high"]] = Field(
        default=None, description="Optionally restrict analysis to one severity level."
    )
    category_filter: Optional[str] = Field(
        default=None, description="Optionally restrict to one category."
    )
    max_events: int = Field(default=100, ge=10, le=500,
                            description="Cap on events sent to the LLM.")


class AnalyzeResponse(BaseModel):
    generated_at: str
    model: str
    summary: str
    key_findings: list[str]
    anomalies: list[dict]
    stats: dict
    event_count_analyzed: int


# ─────────────────────────── Endpoints ───────────────────────────

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "compliance-analyzer", "events_loaded": len(EVENTS)}


@app.get("/api/events")
def events(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    severity: Optional[str] = None,
    category: Optional[str] = None,
):
    filtered = EVENTS
    if severity:
        filtered = [e for e in filtered if e["severity"] == severity]
    if category:
        filtered = [e for e in filtered if e["category"] == category]
    return {
        "total": len(filtered),
        "limit": limit,
        "offset": offset,
        "events": filtered[offset:offset + limit],
    }


@app.get("/api/stats")
def stats():
    return compute_stats()


@app.post("/api/analyze", response_model=AnalyzeResponse)
def analyze(req: AnalyzeRequest):
    """
    Build the prompt context, call the LLM (or fall back to canned response),
    return a structured summary.
    """
    # Filter the events the LLM sees
    events = EVENTS
    if req.severity_filter:
        events = [e for e in events if e["severity"] == req.severity_filter]
    if req.category_filter:
        events = [e for e in events if e["category"] == req.category_filter]
    events = events[:req.max_events]

    aggregates = compute_stats()

    # Try Anthropic if key is present, else fall back
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if api_key:
        try:
            return _analyze_with_claude(events, aggregates, api_key)
        except Exception as e:
            # Don't crash the demo if LLM call fails — fall back gracefully
            print(f"LLM call failed, using canned response: {e}")

    return _canned_response(events, aggregates)


# ─────────────────────────── LLM helpers ───────────────────────────

SYSTEM_PROMPT = """You are a compliance analyst reviewing an audit log from a regulated voice-trading platform.
The platform is subject to MiFID II, SOC 2, and SOX 404. Your job is to summarize what happened in the period
covered by these events, in plain English, for a CISO who has 60 seconds to read your report.

Output rules:
- Tone: matter-of-fact, not alarmist. No marketing language.
- Be specific: cite IP addresses, user IDs, and ticket numbers when relevant.
- Flag anomalies with concrete evidence — never vague language like "suspicious activity."
- Distinguish "expected operational pattern" from "deserves human review."
- Output STRICT JSON matching the schema in the user prompt. No markdown fences, no preamble."""

USER_PROMPT_TEMPLATE = """Audit data:
- Aggregate stats: {stats}
- Events ({n} shown): {events}

Return JSON with this exact structure:
{{
  "summary": "<2-3 sentence executive summary>",
  "key_findings": ["<finding 1>", "<finding 2>", "<finding 3>"],
  "anomalies": [
    {{
      "title": "<short title>",
      "severity": "<low|medium|high>",
      "description": "<2 sentences explaining what happened and why it deserves review>",
      "evidence_event_indexes": [<int>, ...]
    }}
  ]
}}"""


def _analyze_with_claude(events: list[dict], stats: dict, api_key: str) -> AnalyzeResponse:
    from anthropic import Anthropic

    client = Anthropic(api_key=api_key)
    user_prompt = USER_PROMPT_TEMPLATE.format(
        stats=json.dumps(stats),
        n=len(events),
        events=json.dumps(events, default=str)[:30000],  # bound prompt size
    )

    resp = client.messages.create(
        model="claude-sonnet-4-5-20250929",
        max_tokens=2000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )

    body = resp.content[0].text.strip()
    parsed = json.loads(body)

    return AnalyzeResponse(
        generated_at=datetime.utcnow().isoformat() + "Z",
        model=resp.model,
        summary=parsed["summary"],
        key_findings=parsed["key_findings"],
        anomalies=parsed["anomalies"],
        stats=stats,
        event_count_analyzed=len(events),
    )


def _canned_response(events: list[dict], stats: dict) -> AnalyzeResponse:
    """High-quality fallback so the demo works without an API key."""
    return AnalyzeResponse(
        generated_at=datetime.utcnow().isoformat() + "Z",
        model="canned-response (no ANTHROPIC_API_KEY set)",
        summary=(
            f"In the last 7 days, {stats['unique_users']} users generated {stats['total_events']} audit events "
            f"across the platform — predominantly routine logins and database reads. Of those, "
            f"{stats['by_severity']['high']} were classified high-severity (privileged access). "
            f"{stats['suspicious_ip_hits']} events originated from IP addresses not in the corporate range, "
            "warranting human review."
        ),
        key_findings=[
            f"Authentication volume normal: ~{stats['by_category'].get('authentication', 0)} auth events, "
            "predominantly business-hours from corporate IPs.",
            f"Privileged access usage: {stats['by_category'].get('privileged-access', 0)} kubectl exec / SSH events, "
            "all tied to ticket IDs except where flagged below.",
            f"Compliance-data access: {stats['by_category'].get('compliance-data', 0)} voice-recording reads, "
            "primarily by the compliance team during a stated MiFID II quarterly review (case CMP-2026-Q2-014).",
        ],
        anomalies=[
            {
                "title": "Failed-login burst from non-corporate IP",
                "severity": "high",
                "description": (
                    "7 consecutive failed logins for marcus.webb@acme.com from IP 185.220.101.45 (known TOR exit) "
                    "at 02:00 UTC, user-agent python-requests. Pattern is consistent with credential stuffing. "
                    "Recommend: alert SOC, force MFA re-enrollment for that user."
                ),
                "evidence_event_indexes": [],
            },
            {
                "title": "Voice recording access outside business hours",
                "severity": "medium",
                "description": (
                    "nina.schmidt@acme.com (compliance) accessed a recording at 23:00 UTC. Reason field cites "
                    "MiFID II quarterly review case CMP-2026-Q2-014, which is documented and approved. After-hours "
                    "access by compliance during open cases is expected; logging the timing for audit completeness."
                ),
                "evidence_event_indexes": [],
            },
            {
                "title": "Privileged role assumed without ticket reference",
                "severity": "medium",
                "description": (
                    "fabiorollin@acme.com assumed `trading-support-elevated` with reason 'urgent investigation' but "
                    "no ticket ID. Policy requires ticket linkage for elevated role assumptions. Recommend back-fill "
                    "of the incident ticket, or follow up with the user."
                ),
                "evidence_event_indexes": [],
            },
            {
                "title": "Secret read from non-corporate IP",
                "severity": "high",
                "description": (
                    "fabiorollin@acme.com read `vault/secrets/db/contacts-readonly` from IP 194.147.83.221 "
                    "(non-corporate). Reason cites recovery for failed deploy, but the IP is not in any approved "
                    "egress range. Recommend immediate review with the user — possible legitimate remote work, "
                    "possible compromised credentials."
                ),
                "evidence_event_indexes": [],
            },
        ],
        stats=stats,
        event_count_analyzed=len(events),
    )
