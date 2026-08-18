import uuid

import pytest

from app.api.reports import list_reports
from app.db.models import IncidentSeverity, Location, LocationType, Report
from app.schemas.schemas import ReportOut


class FakeResult:
    def __init__(self, reports):
        self.reports = reports

    def scalars(self):
        return self

    def all(self):
        return self.reports


class FakeSession:
    def __init__(self, reports):
        self.reports = reports
        self.statement = None

    async def execute(self, statement):
        self.statement = statement
        return FakeResult(self.reports)


@pytest.mark.asyncio
async def test_list_reports_eager_loads_location_and_serializes_response():
    location = Location(
        id=uuid.uuid4(),
        name="Sector 7",
        lat=19.076,
        lng=72.8777,
        region="Mumbai",
        type=LocationType.other,
    )
    report = Report(
        id=uuid.uuid4(),
        operation_id=uuid.uuid4(),
        content="Road access is blocked.",
        severity=IncidentSeverity.high,
        location_id=location.id,
        location=location,
    )
    session = FakeSession([report])

    reports = await list_reports(limit=50, session=session)
    response = ReportOut.model_validate(reports[0])

    assert session.statement._with_options
    assert response.location is not None
    assert response.location.id == location.id
    assert response.location.name == "Sector 7"
