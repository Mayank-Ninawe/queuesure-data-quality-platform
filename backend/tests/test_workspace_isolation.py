
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import UserIdentity, get_current_user
from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture
def isolation_context():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    identity = {
        "user": UserIdentity(
            user_id=str(uuid.uuid4()),
            email="owner-a@example.test",
        )
    }

    def override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    def override_user():
        return identity["user"]

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = override_user

    with TestClient(app) as client:
        yield client, identity

    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def create_customer_a_project(client, identity):
    reviewer_a = str(uuid.uuid4())
    reviewer_b = str(uuid.uuid4())

    # Create Customer A's personal workspace.
    workspace = client.post("/api/v1/workspaces/bootstrap")
    assert workspace.status_code == 200, workspace.text

    # Create a dataset.
    dataset = client.post(
        "/api/v1/datasets",
        json={
            "slug": f"tenant-{uuid.uuid4().hex[:8]}",
            "name": "Customer A Dataset",
            "description": "Private customer dataset.",
            "source_name": "Test Source",
            "license_name": "CC BY 4.0",
            "attribution_text": "Test attribution for customer A.",
        },
    )
    assert dataset.status_code == 201, dataset.text
    dataset_id = dataset.json()["id"]

    version = client.post(
        f"/api/v1/datasets/{dataset_id}/versions",
        json={
            "version_tag": "version-1",
            "notes": "Customer A dataset version.",
        },
    )
    assert version.status_code == 201, version.text
    version_id = version.json()["id"]

    # Import a small test dataset.
    csv_body = (
        "record_id,text,reference_intent,source_split,source_row_number\n"
        "A-001,My card has not arrived,card_arrival,train,1\n"
        "A-002,My transfer is pending,pending_transfer,train,2\n"
    )

    imported = client.post(
        f"/api/v1/datasets/{dataset_id}/versions/{version_id}/records/import",
        files={
            "file": (
                "customer-a.csv",
                csv_body.encode("utf-8"),
                "text/csv",
            )
        },
    )
    assert imported.status_code == 201, imported.text

    # Create and publish guidelines.
    guideline = client.post(
        "/api/v1/guidelines",
        json={
            "dataset_id": dataset_id,
            "version_tag": "guide-v1",
            "title": "Customer A Guideline",
            "instructions": "Select the primary customer intent.",
            "labels": [
                {
                    "label_key": "card_arrival",
                    "display_name": "Card arrival",
                    "definition": "Questions about delivery of a new card.",
                    "examples": ["Where is my new card?"],
                    "exclusions": [],
                    "edge_cases": [],
                },
                {
                    "label_key": "pending_transfer",
                    "display_name": "Pending transfer",
                    "definition": "Questions about an unfinished transfer.",
                    "examples": ["Why is my transfer pending?"],
                    "exclusions": [],
                    "edge_cases": [],
                },
            ],
        },
    )
    assert guideline.status_code == 201, guideline.text
    guideline_id = guideline.json()["id"]

    published = client.post(
        f"/api/v1/guidelines/{guideline_id}/publish"
    )
    assert published.status_code == 200, published.text

    # Create project.
    project = client.post(
        "/api/v1/projects",
        json={
            "dataset_version_id": version_id,
            "guideline_version_id": guideline_id,
            "name": "Customer A Private Project",
        },
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]

    # Add two annotators.
    for reviewer_id in (reviewer_a, reviewer_b):
        response = client.post(
            f"/api/v1/projects/{project_id}/members",
            json={
                "user_id": reviewer_id,
                "role": "annotator",
            },
        )
        assert response.status_code == 201, response.text

    # Create annotation assignments.
    assignments = client.post(
        f"/api/v1/projects/{project_id}/assignments",
        json={
            "annotator_ids": [reviewer_a, reviewer_b],
        },
    )
    assert assignments.status_code == 200, assignments.text

    # Capture one task assigned to Reviewer A.
    identity["user"] = UserIdentity(
        user_id=reviewer_a,
        email="reviewer-a@example.test",
    )

    tasks = client.get("/api/v1/annotation/tasks")
    assert tasks.status_code == 200, tasks.text
    assert len(tasks.json()) == 2

    task_id = tasks.json()[0]["task_id"]

    # Restore Customer A's owner identity.
    identity["user"] = UserIdentity(
        user_id=workspace.json()["owner_user_id"],
        email="owner-a@example.test",
    )

    return {
        "dataset_id": dataset_id,
        "version_id": version_id,
        "guideline_id": guideline_id,
        "project_id": project_id,
        "task_id": task_id,
    }


def test_customer_cannot_access_another_workspaces_data(isolation_context):
    client, identity = isolation_context

    # Customer A creates private resources.
    customer_a = create_customer_a_project(client, identity)

    # Confirm Customer A can access its own data.
    own_datasets = client.get("/api/v1/datasets")
    assert own_datasets.status_code == 200
    assert any(
        item["id"] == customer_a["dataset_id"]
        for item in own_datasets.json()
    )

    own_projects = client.get("/api/v1/projects")
    assert own_projects.status_code == 200
    assert any(
        item["id"] == customer_a["project_id"]
        for item in own_projects.json()
    )

    # Customer B registers and receives a different workspace.
    customer_b_user = UserIdentity(
        user_id=str(uuid.uuid4()),
        email="owner-b@example.test",
    )
    identity["user"] = customer_b_user

    workspace_b = client.post("/api/v1/workspaces/bootstrap")
    assert workspace_b.status_code == 200
    assert (
        workspace_b.json()["owner_user_id"]
        == customer_b_user.user_id
    )

    # Verify Customer B cannot see Customer A's dataset or project.
    assert client.get("/api/v1/datasets").json() == []
    assert client.get("/api/v1/projects").json() == []

    # Dataset and version access.
    assert client.get(
        f"/api/v1/datasets/{customer_a['dataset_id']}/versions"
    ).status_code == 404

    assert client.get(
        f"/api/v1/datasets/{customer_a['dataset_id']}/versions/"
        f"{customer_a['version_id']}/records"
    ).status_code == 404

    # Guideline access.
    assert client.get(
        f"/api/v1/guidelines/{customer_a['guideline_id']}"
    ).status_code == 404

    # Project and quality access.
    assert client.get(
        f"/api/v1/projects/{customer_a['project_id']}/progress"
    ).status_code == 404

    assert client.post(
        f"/api/v1/quality/projects/{customer_a['project_id']}/checks"
    ).status_code == 404

    # Adjudication access.
    assert client.get(
        f"/api/v1/adjudication/projects/{customer_a['project_id']}/queue"
    ).status_code == 404

    # Export history access.
    assert client.get(
        f"/api/v1/governance/projects/{customer_a['project_id']}/exports"
    ).status_code == 404

    # Another customer cannot open an annotator's task.
    assert client.get(
        f"/api/v1/annotation/tasks/{customer_a['task_id']}"
    ).status_code == 404

    # Another customer cannot add themselves to the private project.
    assert client.post(
        f"/api/v1/projects/{customer_a['project_id']}/members",
        json={
            "user_id": customer_b_user.user_id,
            "role": "adjudicator",
        },
    ).status_code == 404
