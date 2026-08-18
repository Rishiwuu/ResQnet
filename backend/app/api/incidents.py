"""ResQNet — Incidents API"""
from __future__ import annotations
import uuid
import logging
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlmodel import select, desc
from app.db.engine import get_session, AsyncSessionLocal
from app.db.models import Incident, Memory, MemoryType, Location, VerificationStatus
from app.schemas.schemas import IncidentCreate, IncidentOut, IncidentUpdate
from app.memory.retrieval import store_memory
from app.agents.provider import provider
from app.verification.service import verify_incident

logger = logging.getLogger("resqnet.incidents")

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get("", response_model=List[IncidentOut])
async def list_incidents(
    status: Optional[str] = None,
    severity: Optional[str] = None,
    limit: int = Query(50, le=200),
    session: AsyncSession = Depends(get_session),
):
    stmt = select(Incident).options(selectinload(Incident.location)).order_by(desc(Incident.created_at)).limit(limit)
    if status:
        stmt = stmt.where(Incident.status == status)
    if severity:
        stmt = stmt.where(Incident.severity == severity)
    result = await session.execute(stmt)
    return result.scalars().all()


@router.post("", response_model=IncidentOut, status_code=201)
async def create_incident(
    body: IncidentCreate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    # If location_id is missing, auto-assign to first active location or create default
    location_id = body.location_id
    if not location_id:
        loc_res = await session.execute(select(Location).limit(1))
        existing_loc = loc_res.scalar_one_or_none()
        if existing_loc:
            location_id = existing_loc.id
        else:
            default_loc = Location(
                name="Region Alpha Command Sector",
                lat=28.6139,
                lng=77.2090,
                region="Region Alpha",
                type="village",
                description="Default crisis operational sector",
            )
            session.add(default_loc)
            await session.flush()
            location_id = default_loc.id

    incident = Incident(
        type=body.type,
        description=body.description,
        severity=body.severity,
        location_id=location_id,
        # Public report submission is an observation, never a verification claim.
        verification_status=VerificationStatus.unverified,
        verification_confidence=0.0,
        source_type="citizen",
        source_url=body.source_url,
        reporter_reference=body.reporter_reference,
    )
    session.add(incident)
    await session.flush()

    # Store episodic memory asynchronously in background (non-blocking for fast HTTP response)
    content = f"Incident [{incident.type}] reported: {incident.description}. Severity: {incident.severity}."
    background_tasks.add_task(
        _store_incident_memory_bg,
        incident_id=str(incident.id),
        content=content,
        location_id=incident.location_id,
    )

    # Pre-load location relationship to avoid MissingGreenlet lazy load error during response serialization
    res = await session.execute(
        select(Incident).options(selectinload(Incident.location)).where(Incident.id == incident.id)
    )
    return res.scalar_one()


async def _store_incident_memory_bg(incident_id: str, content: str, location_id):
    """Background task to generate Gemini vector embedding and persist episodic memory."""
    async with AsyncSessionLocal() as session:
        try:
            await store_memory(
                session=session,
                memory_type=MemoryType.episodic,
                content=content,
                embed_fn=provider().embed,
                source_type="incident",
                source_id=uuid.UUID(incident_id),
                location_id=location_id,
            )
            await session.commit()
            logger.info(f"Episodic memory stored for incident {incident_id}")
        except Exception as e:
            logger.error(f"Background incident memory store failed: {e}")


@router.get("/{incident_id}", response_model=IncidentOut)
async def get_incident(incident_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    result = await session.execute(
        select(Incident).options(selectinload(Incident.location)).where(Incident.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@router.patch("/{incident_id}", response_model=IncidentOut)
async def update_incident(
    incident_id: uuid.UUID,
    body: IncidentUpdate,
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        select(Incident).options(selectinload(Incident.location)).where(Incident.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    update_data = body.model_dump(exclude_unset=True)
    # Verification changes must come from the verification workflow, rather than
    # an arbitrary client PATCH request.
    for protected_field in {
        "verification_status", "verification_confidence", "verified_at",
        "verified_by", "verification_reason", "source_type",
    }:
        update_data.pop(protected_field, None)
    for field, value in update_data.items():
        setattr(incident, field, value)
    incident.updated_at = datetime.utcnow()
    session.add(incident)
    return incident


@router.get("/{incident_id}/verification")
async def incident_verification(incident_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    result = await verify_incident(str(incident_id), session)
    return result
