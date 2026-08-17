"""ResQNet — Resources API"""
from __future__ import annotations
import uuid
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select, desc
from app.db.engine import get_session
from app.db.models import Resource, ResourceTransaction, Memory, MemoryType
from app.schemas.schemas import (
    ResourceCreate, ResourceOut,
    ResourceTransactionCreate, ResourceTransactionOut,
)
from app.memory.retrieval import store_memory
from app.agents.provider import provider

router = APIRouter(prefix="/resources", tags=["resources"])


@router.get("", response_model=List[ResourceOut])
async def list_resources(
    resource_type: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = Query(100, le=500),
    session: AsyncSession = Depends(get_session),
):
    stmt = select(Resource).order_by(desc(Resource.updated_at)).limit(limit)
    if resource_type:
        stmt = stmt.where(Resource.type == resource_type)
    if status:
        stmt = stmt.where(Resource.status == status)
    result = await session.execute(stmt)
    return result.scalars().all()


@router.post("", response_model=ResourceOut, status_code=201)
async def create_resource(body: ResourceCreate, session: AsyncSession = Depends(get_session)):
    resource = Resource(**body.model_dump())
    session.add(resource)
    await session.flush()

    # Store as operational memory
    content = f"Resource available: {resource.quantity} {resource.unit} of {resource.type}. Status: {resource.status}."
    await store_memory(
        session=session, memory_type=MemoryType.operational,
        content=content, embed_fn=provider().embed,
        source_type="resource", source_id=resource.id,
        location_id=resource.location_id,
    )
    return resource


@router.get("/{resource_id}", response_model=ResourceOut)
async def get_resource(resource_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Resource).where(Resource.id == resource_id))
    r = result.scalar_one_or_none()
    if not r:
        from fastapi import HTTPException
        raise HTTPException(404, "Resource not found")
    return r


@router.post("/transactions", response_model=ResourceTransactionOut, status_code=201)
async def create_transaction(
    body: ResourceTransactionCreate,
    session: AsyncSession = Depends(get_session),
):
    # Fetch resource and update quantity/status
    result = await session.execute(select(Resource).where(Resource.id == body.resource_id))
    resource = result.scalar_one_or_none()

    tx = ResourceTransaction(**body.model_dump())
    session.add(tx)

    if resource:
        if body.operation in ("RESOURCE_DISTRIBUTED", "RESOURCE_RECEIVED"):
            resource.quantity = max(0, resource.quantity - body.quantity)
        elif body.operation == "RESOURCE_AVAILABLE":
            resource.quantity += body.quantity
        resource.status = body.operation.replace("RESOURCE_", "").lower()
        resource.updated_at = datetime.utcnow()
        session.add(resource)

        # Store as episodic memory
        content = (
            f"Resource transaction: {body.operation} — {body.quantity} "
            f"{resource.unit} of {resource.type}."
        )
        await store_memory(
            session=session, memory_type=MemoryType.episodic,
            content=content, embed_fn=provider().embed,
            source_type="resource_transaction", source_id=tx.id,
        )

    await session.flush()
    return tx


@router.get("/transactions/recent", response_model=List[ResourceTransactionOut])
async def recent_transactions(
    limit: int = Query(50, le=200),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        select(ResourceTransaction).order_by(desc(ResourceTransaction.created_at)).limit(limit)
    )
    return result.scalars().all()
