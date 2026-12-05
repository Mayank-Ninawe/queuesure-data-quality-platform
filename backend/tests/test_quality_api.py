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
REVIEWER_A = str(uuid.uuid4())
REVIEWER_B = str(uuid.uuid4())


@pytest.fixture
def quality_context():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    identity = {"user": UserIdentity(user_id=ADMIN_ID, email="admin@example.test")}

    def override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    def override_user():
        return identity["user"]

    def override_admin():
        if identity["user"].user_id != ADMIN_ID:
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail="Administrator access is required.")
        return identity["user"]

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_admin_user] = override_admin

    with TestClient(app) as client:
        yield client, identity

    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def create_quality_project(client):
    dataset = client.post(
        "/api/v1/datasets",
        json={
            "slug": "quality-fixture",
            "name": "Quality Fixture",
            "description": "Quality engine integration fixture.",
            "source_name": "Test Source",
            "source_url": "https://example.test/dataset",
            "license_name": "CC BY 4.0",
            "attribution_text": "Test data for QueueSure quality tests.",
        },
    )
    assert dataset.status_code == 201, dataset.text
    dataset_id = dataset.json()["id"]

    version = client.post(
        f"/api/v1/datasets/{dataset_id}/versions",
        json={"version_tag": "quality-v1", "notes": "Test fixture."},
    )
    assert version.status_code == 201, version.text
    version_id = version.json()["id"]

    csv_body = (
        "record_id,text,reference_intent,source_split,source_row_number\n"
        "R-001,My card has not arrived,card_arrival,train,1\n"
        "R-002,My transfer is pending,pending_transfer,train,2\n"
    )
    imported = client.post(
        f"/api/v1/datasets/{dataset_id}/versions/{version_id}/records/import",
        files={"file": ("fixture.csv", csv_body.encode(), "text/csv")},
    )
    assert imported.status_code == 201, imported.text

    guideline = client.post(
        "/api/v1/guidelines",
        json={
            "dataset_id": dataset_id,
            "version_tag": "quality-guide-v1",
            "title": "Quality fixture guideline",
            "instructions": "Choose the single intent that best describes the customer's primary request.",
            "labels": [
                {
                    "label_key": "card_arrival",
                    "display_name": "Card arrival",
                    "definition": "Use when a customer asks about the arrival of a newly issued bank card.",
                    "examples": ["My card has not arrived yet."],
                },
                {
                    "label_key": "pending_transfer",
                    "display_name": "Pending transfer",
                    "definition": "Use when a customer asks about a transfer that has not yet completed.",
                    "examples": ["Why is my transfer still pending?"],
                },
            ],
        },
    )
    assert guideline.status_code == 201, guideline.text
    guideline_id = guideline.json()["id"]
    published = client.post(f"/api/v1/guidelines/{guideline_id}/publish")
    assert published.status_code == 200, published.text

    project_response = client.post(
        "/api/v1/projects",
        json={
            "dataset_version_id": version_id,
            "guideline_version_id": guideline_id,
            "name": "Quality Engine Test Project",
        },
    )
    assert project_response.status_code == 201, project_response.text
    project_id = project_response.json()["id"]

    for reviewer_id in (REVIEWER_A, REVIEWER_B):
        response = client.post(
            f"/api/v1/projects/{project_id}/members",
            json={"user_id": reviewer_id, "role": "annotator"},
        )
        assert response.status_code == 201, response.text

    assignments = client.post(
        f"/api/v1/projects/{project_id}/assignments",
        json={"annotator_ids": [REVIEWER_A, REVIEWER_B]},
    )
    assert assignments.status_code == 200, assignments.text
    assert assignments.json()["tasks_created"] == 4
    return project_id


def submit_all_tasks(client, identity, reviewer_id, label_by_record):
    identity["user"] = UserIdentity(user_id=reviewer_id, email="reviewer@example.test")
    tasks = client.get("/api/v1/annotation/tasks")
    assert tasks.status_code == 200, tasks.text
    for task in tasks.json():
        label_key = label_by_record[task["source_record_id"]]
        response = client.post(
            f"/api/v1/annotation/tasks/{task['task_id']}/submit",
            json={"label_key": label_key, "confidence_score": 4, "rationale": "Test rationale."},
        )
        assert response.status_code == 201, response.text


def test_quality_check_run_persists_aggregate_report_and_is_role_restricted(quality_context):
    client, identity = quality_context
    project_id = create_quality_project(client)

    response = client.post(f"/api/v1/quality/projects/{project_id}/checks")
    assert response.status_code == 201, response.text
    report = response.json()
    assert report["overall_status"] == "warning"
    assert report["summary"]["project_record_count"] == 2
    assert report["summary"]["expected_task_count"] == 4
    assert report["summary"]["actual_task_count"] == 4
    assert report["summary"]["pending_task_count"] == 4

    assignment_check = next(
        item for item in report["checks"]
        if item["key"] == "two_reviewer_assignment_coverage"
    )
    assert assignment_check["status"] == "pass"
    assert "text_content" not in str(report)
    assert "reference_intent" not in str(report)

    identity["user"] = UserIdentity(user_id=REVIEWER_A, email="reviewer-a@example.test")
    denied = client.post(f"/api/v1/quality/projects/{project_id}/checks")
    assert denied.status_code == 403


def test_agreement_uses_paired_submissions_and_separates_reference_alignment(quality_context):
    client, identity = quality_context
    project_id = create_quality_project(client)

    submit_all_tasks(
        client,
        identity,
        REVIEWER_A,
        {"R-001": "card_arrival", "R-002": "pending_transfer"},
    )
    submit_all_tasks(
        client,
        identity,
        REVIEWER_B,
        {"R-001": "card_arrival", "R-002": "card_arrival"},
    )

    identity["user"] = UserIdentity(user_id=ADMIN_ID, email="admin@example.test")
    response = client.post(f"/api/v1/quality/projects/{project_id}/agreement")
    assert response.status_code == 201, response.text
    result = response.json()

    assert result["total_project_records"] == 2
    assert result["compared_records"] == 2
    assert result["incomplete_pairs"] == 0
    assert result["agreements"] == 1
    assert result["observed_agreement"] == 0.5
    assert result["expected_agreement"] == 0.5
    assert result["cohen_kappa"] == 0.0

    alignment_values = sorted(
        item["alignment"]
        for item in result["source_reference_alignment"].values()
    )
    assert alignment_values == [0.5, 1.0]
    assert "reference_intent" not in str(result)
    assert "text_content" not in str(result)
