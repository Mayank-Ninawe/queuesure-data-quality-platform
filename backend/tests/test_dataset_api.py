import csv
import io
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import UserIdentity, get_admin_user, get_current_user
from app.db.base import Base
from app.db.session import get_db
from app.main import app


ADMIN_ID = str(uuid.uuid4())


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_user():
        return UserIdentity(user_id=ADMIN_ID, email="admin@example.test")

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_admin_user] = override_user

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def create_dataset_and_version(client):
    dataset_response = client.post(
        "/api/v1/datasets",
        json={
            "slug": "banking77-test",
            "name": "BANKING77 Test Fixture",
            "description": "Temporary test dataset.",
            "source_name": "PolyAI",
            "source_url": "https://huggingface.co/datasets/PolyAI/banking77",
            "license_name": "CC BY 4.0",
            "attribution_text": "BANKING77 by PolyAI, CC BY 4.0.",
        },
    )
    assert dataset_response.status_code == 201, dataset_response.text
    dataset_id = dataset_response.json()["id"]

    version_response = client.post(
        f"/api/v1/datasets/{dataset_id}/versions",
        json={"version_tag": "test-v1", "notes": "API integration test."},
    )
    assert version_response.status_code == 201, version_response.text
    return dataset_id, version_response.json()["id"]


def test_create_dataset_and_version(client):
    dataset_id, version_id = create_dataset_and_version(client)
    versions = client.get(f"/api/v1/datasets/{dataset_id}/versions")
    assert versions.status_code == 200
    assert versions.json()[0]["id"] == version_id


def test_import_and_reference_labels_are_not_returned(client):
    dataset_id, version_id = create_dataset_and_version(client)
    csv_buffer = io.StringIO()
    writer = csv.DictWriter(
        csv_buffer,
        fieldnames=["record_id", "text", "reference_intent", "source_split", "source_row_number"],
    )
    writer.writeheader()
    writer.writerow({"record_id": "TEST-001", "text": "My card has not arrived.", "reference_intent": "card_arrival", "source_split": "train", "source_row_number": 1})
    writer.writerow({"record_id": "TEST-002", "text": "A transfer is pending.", "reference_intent": "pending_transfer", "source_split": "train", "source_row_number": 2})

    response = client.post(
        f"/api/v1/datasets/{dataset_id}/versions/{version_id}/records/import",
        files={"file": ("test.csv", csv_buffer.getvalue().encode("utf-8"), "text/csv")},
    )
    assert response.status_code == 201, response.text
    assert response.json()["imported_count"] == 2
    assert response.json()["intent_count"] == 2

    records = client.get(
        f"/api/v1/datasets/{dataset_id}/versions/{version_id}/records"
    )
    assert records.status_code == 200
    payload = records.json()
    assert payload["total"] == 2
    assert "reference_intent" not in payload["items"][0]
    assert "card_arrival" not in str(payload)


def test_import_cannot_be_repeated(client):
    dataset_id, version_id = create_dataset_and_version(client)
    content = (
        "record_id,text,reference_intent,source_split,source_row_number\n"
        "TEST-001,Example text,intent_a,train,1\n"
    )
    first = client.post(
        f"/api/v1/datasets/{dataset_id}/versions/{version_id}/records/import",
        files={"file": ("test.csv", content.encode(), "text/csv")},
    )
    assert first.status_code == 201
    second = client.post(
        f"/api/v1/datasets/{dataset_id}/versions/{version_id}/records/import",
        files={"file": ("test.csv", content.encode(), "text/csv")},
    )
    assert second.status_code == 409
