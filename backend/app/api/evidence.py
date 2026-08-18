"""ResQNet — Evidence Upload API"""
from __future__ import annotations
import logging
import uuid
from typing import List
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select
from app.db.engine import get_session
from app.db.models import Evidence, Incident
from app.aws.s3 import EvidenceStorageError, get_s3
from app.schemas.schemas import EvidenceOut
from app.verification.service import verify_incident

logger = logging.getLogger("resqnet.evidence")

router = APIRouter(prefix="/evidence", tags=["evidence"])

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "application/pdf"}
MAX_SIZE_MB = 10


@router.post("/upload", response_model=EvidenceOut, status_code=201)
async def upload_evidence(
    incident_id: str,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
):
    try:
        iid = uuid.UUID(incident_id)
    except ValueError:
        raise HTTPException(400, "Invalid incident_id")

    result = await session.execute(select(Incident).where(Incident.id == iid))
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(404, "Incident not found")

    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(400, f"File type not allowed: {file.content_type}")

    file_bytes = await file.read()
    if len(file_bytes) > MAX_SIZE_MB * 1024 * 1024:
        raise HTTPException(400, f"File too large (max {MAX_SIZE_MB}MB)")

    s3 = get_s3()
    try:
        key = await s3.upload_file(file_bytes, file.filename or "evidence.bin", file.content_type)
    except EvidenceStorageError as exc:
        logger.warning("Evidence upload failed: %s", type(exc).__name__)
        raise HTTPException(503, str(exc)) from exc

    evidence = Evidence(
        incident_id=iid,
        s3_key=key,
        file_type=file.content_type,
        original_filename=file.filename or "evidence.bin",
    )
    session.add(evidence)
    await session.flush()
    # Uploading evidence is a signal, not proof; recompute conservatively.
    await verify_incident(iid, session)

    try:
        url = await s3.get_presigned_url(key)
    except Exception as exc:
        logger.warning("Evidence presign failed: %s", type(exc).__name__)
        url = None

    out = EvidenceOut.model_validate(evidence)
    out.url = url
    return out


@router.get("/{incident_id}", response_model=List[EvidenceOut])
async def list_evidence(incident_id: str, session: AsyncSession = Depends(get_session)):
    try:
        parsed_incident_id = uuid.UUID(incident_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid incident_id") from exc
    result = await session.execute(
        select(Evidence).where(Evidence.incident_id == parsed_incident_id)
    )
    items = result.scalars().all()
    s3 = get_s3()
    output = []
    for ev in items:
        try:
            url = await s3.get_presigned_url(ev.s3_key)
        except Exception as exc:
            logger.warning("Evidence retrieval failed for %s: %s", ev.id, type(exc).__name__)
            url = None
        out = EvidenceOut.model_validate(ev)
        out.url = url
        output.append(out)
    return output
