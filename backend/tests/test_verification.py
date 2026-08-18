"""Unit tests for the conservative verification policy (no live services required)."""
import uuid

from app.db.models import Evidence, IncidentSeverity, Report, VerificationStatus
from app.verification.service import evaluate_verification


def report(source="citizen", reporter_reference=None, status=VerificationStatus.unverified):
    return Report(
        operation_id=uuid.uuid4(), content="Road access report", severity=IncidentSeverity.high,
        source_type=source, reporter_reference=reporter_reference, verification_status=status,
    )


def evidence():
    return Evidence(incident_id=uuid.uuid4(), s3_key="evidence/test.jpg", file_type="image/jpeg", original_filename="test.jpg")


def test_single_citizen_report_is_unverified():
    result = evaluate_verification(incident_source_type="citizen", reports=[report()], evidence=[], memories=[])
    assert result["status"] == VerificationStatus.unverified
    assert result["confidence"] < 0.5


def test_independent_reports_are_corroborated():
    result = evaluate_verification(
        incident_source_type="citizen",
        reports=[report(reporter_reference="worker-a"), report(reporter_reference="worker-b")],
        evidence=[], memories=[],
    )
    assert result["status"] == VerificationStatus.corroborated


def test_two_evidence_objects_are_corroborated_not_verified():
    result = evaluate_verification(incident_source_type="citizen", reports=[], evidence=[evidence(), evidence()], memories=[])
    assert result["status"] == VerificationStatus.corroborated


def test_official_signal_can_be_verified():
    result = evaluate_verification(incident_source_type="official", reports=[], evidence=[], memories=[])
    assert result["status"] == VerificationStatus.verified
