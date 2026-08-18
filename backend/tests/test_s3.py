"""Unit tests for safe S3 failure classification; no AWS credentials required."""
from botocore.exceptions import ClientError

from app.aws.s3 import EvidenceStorageError, _s3_error_message


def client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": "internal detail"}}, "PutObject")


def test_access_denied_is_safe_and_specific():
    assert _s3_error_message(client_error("AccessDenied")) == "Evidence upload was denied."


def test_missing_object_is_safe_and_specific():
    assert _s3_error_message(client_error("NoSuchKey")) == "Evidence object could not be retrieved."


def test_unknown_s3_error_hides_internal_detail():
    message = _s3_error_message(RuntimeError("endpoint token=not-for-client"))
    assert message == "Evidence storage is temporarily unavailable."
    assert "token" not in message


def test_storage_error_keeps_only_safe_message():
    error = EvidenceStorageError(_s3_error_message(client_error("AccessDenied")))
    assert str(error) == "Evidence upload was denied."
