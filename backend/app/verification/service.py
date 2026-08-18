from __future__ import annotations

import logging
import uuid
from collections import Counter
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db.models import Evidence, Incident, Memory, Report, VerificationStatus

logger = logging.getLogger("resqnet.verification")

OFFICIAL_SOURCE_TYPES = {"official", "government", "emergency_authority"}


def evaluate_verification(
    *,
    incident_source_type: str | None,
    reports: list[Report],
    evidence: list[Evidence],
    memories: list[Memory],
) -> dict[str, Any]:
    """Derive a conservative status from persisted, attributable signals only.

    An uploaded file is evidence, not proof.  Two separately attributable reports
    or two evidence objects can corroborate an incident; only a pre-existing
    official source can verify it.  This function is intentionally pure so the
    policy can be tested without a live CockroachDB connection.
    """
    supporting: list[dict[str, str]] = []
    conflicting: list[dict[str, str]] = []
    report_sources: set[str] = set()
    official_signal = (incident_source_type or "").lower() in OFFICIAL_SOURCE_TYPES

    for report in reports:
        source = (report.source_type or "citizen").lower()
        identity = report.reporter_reference or str(report.reporter_id or report.id)
        if report.verification_status == VerificationStatus.rejected:
            conflicting.append({"type": "report", "id": str(report.id), "source": source})
        else:
            supporting.append({"type": "report", "id": str(report.id), "source": source})
            report_sources.add(identity)
        official_signal = official_signal or (
            source in OFFICIAL_SOURCE_TYPES
            and report.verification_status == VerificationStatus.verified
        )

    for evidence_item in evidence:
        supporting.append({"type": "evidence", "id": str(evidence_item.id), "source": evidence_item.original_filename})

    for memory in memories:
        content = (memory.content or "").lower()
        item = {"type": "memory", "id": str(memory.id), "source": memory.source_type or "historical"}
        if "contradict" in content or "rejected" in content:
            conflicting.append(item)
        elif memory.source_type in OFFICIAL_SOURCE_TYPES:
            supporting.append(item)
            official_signal = True

    corroborating_signals = len(report_sources) + len(evidence)
    if official_signal:
        status, confidence, reasoning = (
            VerificationStatus.verified,
            0.95,
            "A persisted official or emergency-authority source supports this incident.",
        )
    elif conflicting and not supporting:
        status, confidence, reasoning = (
            VerificationStatus.rejected,
            0.15,
            "Available sources contradict the incident and no supporting signal is recorded.",
        )
    elif corroborating_signals >= 2:
        status, confidence, reasoning = (
            VerificationStatus.corroborated,
            min(0.9, 0.55 + corroborating_signals * 0.1),
            "Multiple independently attributable reports or evidence objects support the incident.",
        )
    else:
        status, confidence, reasoning = (
            VerificationStatus.unverified,
            0.38 if supporting else 0.0,
            "The report lacks independent corroboration from trusted sources or evidence.",
        )

    return {
        "status": status,
        "confidence": confidence,
        "supporting_sources": supporting,
        "conflicting_sources": conflicting,
        "reasoning": reasoning,
        "evidence_count": len(evidence),
    }


async def verify_incident(incident_id: str | Any, session: AsyncSession) -> dict[str, Any]:
    """Compute a trust-aware verification state for an incident using known local evidence."""
    try:
        parsed_incident_id = incident_id if isinstance(incident_id, uuid.UUID) else uuid.UUID(str(incident_id))
        incident = await session.get(Incident, parsed_incident_id)
    except (TypeError, ValueError):
        incident = None

    if incident is None:
        return {
            "status": VerificationStatus.unverified,
            "confidence": 0.0,
            "supporting_sources": [],
            "conflicting_sources": [],
            "reasoning": "Incident not found.",
            "evidence_count": 0,
        }

    reports = (await session.execute(select(Report).where(Report.incident_id == incident.id))).scalars().all()
    evidence = (await session.execute(select(Evidence).where(Evidence.incident_id == incident.id))).scalars().all()
    memories = (await session.execute(select(Memory).where(Memory.location_id == incident.location_id))).scalars().all()

    evaluation = evaluate_verification(
        incident_source_type=incident.source_type,
        reports=reports,
        evidence=evidence,
        memories=memories,
    )
    status = evaluation["status"]
    confidence = evaluation["confidence"]
    reasoning = evaluation["reasoning"]

    incident.verification_status = status
    incident.verification_confidence = confidence
    incident.verification_reason = reasoning
    incident.verified_by = incident.verified_by or "verification-engine"
    if status == VerificationStatus.verified:
        incident.verified_at = incident.verified_at or datetime.utcnow()
    session.add(incident)

    return evaluation
