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
REVIEWER_A = str(uuid.uuid4())
REVIEWER_B = str(uuid.uuid4())


@pytest.fixture
def test_context():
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


def create_project_fixture(client):
    dataset_response = client.post(
        "/api/v1/datasets",
        json={
            "slug": "annotation-fixture",
            "name": "Annotation Fixture",
            "description": "Test dataset",
            "source_name": "Test Source",
            "source_url": "https://example.test/dataset",
            "license_name": "CC BY 4.0",
            "attribution_text": "Test attribution for fixture dataset.",
        },
    )
    assert dataset_response.status_code == 201, dataset_response.text
    dataset_id = dataset_response.json()["id"]

    version_response = client.post(
        f"/api/v1/datasets/{dataset_id}/versions",
        json={"version_tag": "version-1", "notes": "Annotation fixture"},
    )
    assert version_response.status_code == 201, version_response.text
    version_id = version_response.json()["id"]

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

    guideline_payload = {
        "dataset_id": dataset_id,
        "version_tag": "guide-v1",
        "title": "Fixture intent guideline",
        "instructions": "Choose the single intent that best describes the user's primary request.",
        "labels": [
            {
                "label_key": "card_arrival",
                "display_name": "Card arrival",
                "definition": "Use when the customer asks where a newly issued card is or when it will arrive.",
                "examples": ["My card has not arrived yet."],
                "exclusions": ["A customer asking to replace a stolen card."],
                "edge_cases": [],
            },
            {
                "label_key": "pending_transfer",
                "display_name": "Pending transfer",
                "definition": "Use when the customer asks about a transfer that has not completed yet.",
                "examples": ["Why is my bank transfer still pending?"],
                "exclusions": ["A transfer that failed with an error."],
                "edge_cases": [],
            },
        ],
    }
    guideline = client.post("/api/v1/guidelines", json=guideline_payload)
    assert guideline.status_code == 201, guideline.text
    guideline_id = guideline.json()["id"]

    published = client.post(f"/api/v1/guidelines/{guideline_id}/publish")
    assert published.status_code == 200, published.text

    project_response = client.post(
        "/api/v1/projects",
        json={
            "dataset_version_id": version_id,
            "guideline_version_id": guideline_id,
            "name": "Annotation API test project",
        },
    )
    assert project_response.status_code == 201, project_response.text
    project_id = project_response.json()["id"]

    for reviewer_id in (REVIEWER_A, REVIEWER_B):
        member_response = client.post(
            f"/api/v1/projects/{project_id}/members",
            json={"user_id": reviewer_id, "role": "annotator"},
        )
        assert member_response.status_code == 201, member_response.text

    assignments = client.post(
        f"/api/v1/projects/{project_id}/assignments",
        json={"annotator_ids": [REVIEWER_A, REVIEWER_B]},
    )
    assert assignments.status_code == 200, assignments.text
    assert assignments.json()["records_assigned"] == 2
    assert assignments.json()["tasks_created"] == 4

    return project_id


def test_two_annotators_receive_separate_tasks_and_own_submissions_only(test_context):
    client, identity = test_context
    project_id = create_project_fixture(client)

    identity["user"] = UserIdentity(user_id=REVIEWER_A, email="reviewer-a@example.test")
    tasks_a = client.get("/api/v1/annotation/tasks")
    assert tasks_a.status_code == 200
    assert len(tasks_a.json()) == 2
    task_a_id = tasks_a.json()[0]["task_id"]

    task_detail = client.get(f"/api/v1/annotation/tasks/{task_a_id}")
    assert task_detail.status_code == 200
    detail = task_detail.json()
    assert "text" in detail
    assert "reference_intent" not in detail
    assert "reference_label" not in detail
    assert len(detail["guideline"]["labels"]) == 2

    identity["user"] = UserIdentity(user_id=REVIEWER_B, email="reviewer-b@example.test")
    tasks_b = client.get("/api/v1/annotation/tasks")
    assert tasks_b.status_code == 200
    assert len(tasks_b.json()) == 2
    assert tasks_b.json()[0]["task_id"] != task_a_id

    # Reviewer B cannot open a task assigned to Reviewer A.
    hidden_task = client.get(f"/api/v1/annotation/tasks/{task_a_id}")
    assert hidden_task.status_code == 404

    identity["user"] = UserIdentity(user_id=REVIEWER_A, email="reviewer-a@example.test")
    submitted = client.post(
        f"/api/v1/annotation/tasks/{task_a_id}/submit",
        json={"label_key": "card_arrival", "confidence_score": 4, "rationale": "The customer asks about delivery of a new card."},
    )
    assert submitted.status_code == 201, submitted.text
    duplicate = client.post(
        f"/api/v1/annotation/tasks/{task_a_id}/submit",
        json={"label_key": "card_arrival"},
    )
    assert duplicate.status_code == 409


def test_guideline_cannot_publish_without_complete_label_definitions(test_context):
    client, identity = test_context
    response = client.post(
        "/api/v1/datasets",
        json={
            "slug": "guideline-incomplete",
            "name": "Incomplete Guideline Dataset",
            "source_name": "Test Source",
            "license_name": "CC BY 4.0",
            "attribution_text": "Test attribution text.",
        },
    )
    dataset_id = response.json()["id"]
    guideline_response = client.post(
        "/api/v1/guidelines",
        json={
            "dataset_id": dataset_id,
            "version_tag": "draft-1",
            "title": "Incomplete guideline",
            "instructions": "Select the primary intent expressed in the customer message.",
            "labels": [
                {"label_key": "one", "display_name": "One", "definition": "A sufficiently long definition for label one.", "examples": ["Example one"]},
                {"label_key": "two", "display_name": "Two", "definition": "A sufficiently long definition for label two.", "examples": []},
            ],
        },
    )
    assert guideline_response.status_code == 201
    guideline_id = guideline_response.json()["id"]
    published = client.post(f"/api/v1/guidelines/{guideline_id}/publish")
    assert published.status_code == 422


def test_project_requires_imported_dataset_and_published_guideline(test_context):
    client, identity = test_context
    dataset_response = client.post(
        "/api/v1/datasets",
        json={
            "slug": "draft-dataset",
            "name": "Draft Dataset",
            "source_name": "Test Source",
            "license_name": "CC BY 4.0",
            "attribution_text": "Test attribution text.",
        },
    )
    dataset_id = dataset_response.json()["id"]
    version_response = client.post(
        f"/api/v1/datasets/{dataset_id}/versions",
        json={"version_tag": "version-1"},
    )
    assert version_response.status_code == 201
    version_id = version_response.json()["id"]
    project = client.post(
        "/api/v1/projects",
        json={
            "dataset_version_id": version_id,
            "guideline_version_id": str(uuid.uuid4()),
            "name": "Should fail",
        },
    )
    assert project.status_code == 409 or project.status_code == 404


def test_assignment_requires_two_distinct_annotator_ids(test_context):
    client, identity = test_context
    # Pydantic rejects duplicate IDs before the request reaches the handler.
    response = client.post(
        "/api/v1/projects/00000000-0000-0000-0000-000000000001/assignments",
        json={"annotator_ids": [REVIEWER_A, REVIEWER_A]},
    )
    assert response.status_code == 422
