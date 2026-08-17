"""ResQNet — Requests and Locations API stubs (referenced in main.py)"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select, desc
from typing import List, Optional
from app.db.engine import get_session
from app.db.models import AidRequest, Location
from app.schemas.schemas import AidRequestCreate, AidRequestOut, LocationOut

router = APIRouter(prefix="/requests", tags=["requests"])


@router.get("", response_model=List[AidRequestOut])
async def list_requests(
    status: Optional[str] = None,
    priority: Optional[str] = None,
    limit: int = Query(50, le=200),
    session: AsyncSession = Depends(get_session),
):
    stmt = select(AidRequest).order_by(desc(AidRequest.created_at)).limit(limit)
    if status:
        stmt = stmt.where(AidRequest.status == status)
    if priority:
        stmt = stmt.where(AidRequest.priority == priority)
    result = await session.execute(stmt)
    return result.scalars().all()


@router.post("", response_model=AidRequestOut, status_code=201)
async def create_request(body: AidRequestCreate, session: AsyncSession = Depends(get_session)):
    req = AidRequest(**body.model_dump())
    session.add(req)
    await session.flush()
    return req
