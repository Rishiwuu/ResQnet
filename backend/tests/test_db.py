"""
ResQNet — Database Model Tests
Verifies ORM model instantiation, field types, and critical constraints
including the native VECTOR(768) embedding column.
"""
import pytest
import uuid
from app.db.models import (
    Incident, Report, Memory, MemoryType,
    IncidentSeverity, IncidentStatus, VerificationStatus,
    VectorType,
)
from app.config import settings


@pytest.mark.asyncio
async def test_incident_model_instantiation():
    inc = Incident(
        type="flood",
        description="Test flood in Sector 1",
        severity=IncidentSeverity.high,
    )
    assert inc.type == "flood"
    assert inc.severity == IncidentSeverity.high
    assert isinstance(inc.id, uuid.UUID)
    # Default verification status must be unverified
    assert inc.verification_status == VerificationStatus.unverified


@pytest.mark.asyncio
async def test_incident_verification_status_values():
    """Verify all VerificationStatus enum values exist."""
    assert VerificationStatus.unverified == "unverified"
    assert VerificationStatus.corroborated == "corroborated"
    assert VerificationStatus.verified == "verified"
    assert VerificationStatus.rejected == "rejected"


@pytest.mark.asyncio
async def test_report_default_verification_status_is_unverified():
    report = Report(
        operation_id=uuid.uuid4(),
        content="Road 17 is blocked by flood water.",
        severity=IncidentSeverity.high,
    )
    assert report.verification_status == VerificationStatus.unverified
    assert report.verification_confidence == 0.0
    assert report.source_type == "citizen"


@pytest.mark.asyncio
async def test_incident_verification_transition_metadata():
    incident = Incident(
        type="road_blocked",
        description="Road 17 blocked by debris.",
        severity=IncidentSeverity.critical,
    )
    assert incident.verification_status == VerificationStatus.unverified

    incident.verification_status = VerificationStatus.corroborated
    incident.verification_confidence = 0.78
    incident.verification_reason = "Two independent witness reports and one image match."
    incident.verified_by = "operations-team"

    assert incident.verification_status == VerificationStatus.corroborated
    assert incident.verification_confidence == 0.78
    assert "witness" in incident.verification_reason.lower()
    assert incident.verified_by == "operations-team"


@pytest.mark.asyncio
async def test_memory_model_instantiation():
    mem = Memory(
        memory_type=MemoryType.episodic,
        content="Truck 17 delivered supplies to Shelter Alpha",
        confidence=0.95,
    )
    assert mem.memory_type == MemoryType.episodic
    assert mem.confidence == 0.95


@pytest.mark.asyncio
async def test_memory_embedding_column_is_vector_type():
    """
    Verify that Memory.embedding uses native VectorType(768), NOT ARRAY(Float).
    This is critical for CockroachDB C-SPANN vector indexing to work.
    """
    from sqlmodel import SQLModel
    table = Memory.__table__
    emb_col = table.c["embedding"]
    assert isinstance(emb_col.type, VectorType), (
        f"Expected VectorType, got {type(emb_col.type).__name__}. "
        "memories.embedding MUST be VECTOR(768) for C-SPANN to work."
    )
    assert emb_col.type.dim == settings.embedding_dim == 768


@pytest.mark.asyncio
async def test_vector_type_bind_processor():
    """Verify VectorType serializes list[float] to CockroachDB VECTOR string format."""
    vt = VectorType(768)
    processor = vt.bind_processor(dialect=None)
    embedding = [0.1, 0.2, 0.3]
    result = processor(embedding)
    assert result == "[0.1,0.2,0.3]"


@pytest.mark.asyncio
async def test_vector_type_result_processor():
    """Verify VectorType deserializes VECTOR string back to list[float]."""
    vt = VectorType(768)
    processor = vt.result_processor(dialect=None, coltype=None)
    result = processor("[0.1,0.2,0.3]")
    assert result == pytest.approx([0.1, 0.2, 0.3])


@pytest.mark.asyncio
async def test_vector_type_handles_none():
    """Verify VectorType bind/result processors handle NULL gracefully."""
    vt = VectorType(768)
    bind_proc = vt.bind_processor(dialect=None)
    result_proc = vt.result_processor(dialect=None, coltype=None)
    assert bind_proc(None) is None
    assert result_proc(None) is None


@pytest.mark.asyncio
async def test_embedding_dim_is_768():
    """Verify the configured embedding dimension matches the VECTOR column dimension."""
    assert settings.embedding_dim == 768, (
        f"Expected embedding_dim=768 for gemini-embedding-001, got {settings.embedding_dim}"
    )
