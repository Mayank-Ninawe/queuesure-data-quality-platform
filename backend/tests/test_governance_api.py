import csv
import hashlib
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
ADJUDICATOR_ID = str(uuid.uuid4())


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


def create_governance_project(client):
    dataset = client.post(
        "/api/v1/datasets",
        json={
            "slug": f"governance-{uuid.uuid4().hex[:8]}",
            "name": "Governance Fixture Dataset",
            "description": "Small test dataset",
            "source_name": "Test Source",
            "source_url": "https://example.test/dataset",
            "license_name": "CC BY 4.0",
            "attribution_text": "Test attribution for the governance fixture dataset.",
        },
    )
    assert dataset.status_code == 201, dataset.text
    dataset_id = dataset.json()["id"]

    version = client.post(
        f"/api/v1/datasets/{dataset_id}/versions",
        json={"version_tag": "pilot-v1", "notes": "Governance fixture"},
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
        files={"file": ("fixture.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    assert imported.status_code == 201, imported.text

    guideline = client.post(
        "/api/v1/guidelines",
        json={
            "dataset_id": dataset_id,
            "version_tag": "guide-v1",
            "title": "Governance fixture guideline",
            "instructions": "Choose the one intent that best represents the customer's primary request.",
            "labels": [
                {
                    "label_key": "card_arrival",
                    "display_name": "Card arrival",
                    "definition": "Use when the customer asks where a newly issued card is or when it will arrive.",
                    "examples": ["My card has not arrived yet."],
                    "exclusions": ["A stolen card replacement request."],
                },
                {
                    "label_key": "pending_transfer",
                    "display_name": "Pending transfer",
                    "definition": "Use when the customer asks about a transfer that has not completed yet.",
                    "examples": ["Why is my bank transfer still pending?"],
                    "exclusions": ["A transfer that has failed."],
                },
            ],
        },
    )
    assert guideline.status_code == 201, guideline.text
    guideline_id = guideline.json()["id"]
    published = client.post(f"/api/v1/guidelines/{guideline_id}/publish")
    assert published.status_code == 200, published.text

    project = client.post(
        "/api/v1/projects",
        json={
            "dataset_version_id": version_id,
            "guideline_version_id": guideline_id,
            "name": "Governance test project",
        },
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]

    for user_id, role in (
        (REVIEWER_A, "annotator"),
        (REVIEWER_B, "annotator"),
        (ADJUDICATOR_ID, "adjudicator"),
    ):
        response = client.post(
            f"/api/v1/projects/{project_id}/members",
            json={"user_id": user_id, "role": role},
        )
        assert response.status_code == 201, response.text

    assignments = client.post(
        f"/api/v1/projects/{project_id}/assignments",
        json={"annotator_ids": [REVIEWER_A, REVIEWER_B]},
    )
    assert assignments.status_code == 200, assignments.text
    assert assignments.json()["tasks_created"] == 4

    return project_id


def submit_both_reviewers(client, identity):
    for reviewer_id in (REVIEWER_A, REVIEWER_B):
        identity["user"] = UserIdentity(user_id=reviewer_id, email="reviewer@example.test")
        task_response = client.get("/api/v1/annotation/tasks")
        assert task_response.status_code == 200, task_response.text
        for task in task_response.json():
            if task["source_record_id"] == "R-001" and reviewer_id == REVIEWER_A:
                label = "card_arrival"
            elif task["source_record_id"] == "R-001" and reviewer_id == REVIEWER_B:
                label = "pending_transfer"  # deliberate disagreement
            else:
                label = "pending_transfer"
            submitted = client.post(
                f"/api/v1/annotation/tasks/{task['task_id']}/submit",
                json={
                    "label_key": label,
                    "confidence_score": 4,
                    "rationale": "The message supports this intent based on the supplied guideline.",
                },
            )
            assert submitted.status_code == 201, submitted.text


def lock_project(client, identity, project_id):
    identity["user"] = UserIdentity(user_id=ADMIN_ID, email="admin@example.test")
    response = client.post(f"/api/v1/governance/projects/{project_id}/lock")
    assert response.status_code == 200, response.text
    return response


def test_lock_rejects_unsubmitted_tasks(test_context):
    client, identity = test_context
    project_id = create_governance_project(client)
    response = client.post(f"/api/v1/governance/projects/{project_id}/lock")
    assert response.status_code == 409
    assert "All independent annotation tasks must be submitted" in response.text


def test_only_adjudicator_can_read_queue_after_lock_and_reference_labels_stay_hidden(test_context):
    client, identity = test_context
    project_id = create_governance_project(client)
    submit_both_reviewers(client, identity)
    lock_project(client, identity, project_id)

    identity["user"] = UserIdentity(user_id=REVIEWER_A, email="reviewer-a@example.test")
    denied = client.get(f"/api/v1/adjudication/projects/{project_id}/queue")
    assert denied.status_code == 403

    identity["user"] = UserIdentity(user_id=ADJUDICATOR_ID, email="adjudicator@example.test")
    queue = client.get(f"/api/v1/adjudication/projects/{project_id}/queue")
    assert queue.status_code == 200, queue.text
    data = queue.json()
    assert data["eligible_records"] == 2
    assert data["incomplete_record_pairs"] == 0
    assert len(data["items"][0]["submissions"]) == 2
    assert "reference_intent" not in str(data).lower()
    assert "annotator_id" not in str(data).lower()


def test_adjudication_is_append_only_and_completes_project(test_context):
    client, identity = test_context
    project_id = create_governance_project(client)
    submit_both_reviewers(client, identity)
    lock_project(client, identity, project_id)

    identity["user"] = UserIdentity(user_id=ADJUDICATOR_ID, email="adjudicator@example.test")
    queue = client.get(f"/api/v1/adjudication/projects/{project_id}/queue")
    items = queue.json()["items"]
    first_record = items[0]
    second_record = items[1]

    first = client.post(
        f"/api/v1/adjudication/projects/{project_id}/records/{first_record['project_record_id']}",
        json={
            "label_key": "card_arrival",
            "rationale": "The customer explicitly asks about a card that has not arrived.",
        },
    )
    assert first.status_code == 201, first.text
    assert first.json()["decision_number"] == 1

    missing_reason = client.post(
        f"/api/v1/adjudication/projects/{project_id}/records/{first_record['project_record_id']}",
        json={
            "label_key": "card_arrival",
            "rationale": "The decision remains the most appropriate intent.",
        },
    )
    assert missing_reason.status_code == 422

    revision = client.post(
        f"/api/v1/adjudication/projects/{project_id}/records/{first_record['project_record_id']}",
        json={
            "label_key": "card_arrival",
            "rationale": "The original decision is retained after a second guideline review.",
            "revision_reason": "A reviewer requested reconsideration using the same pinned guideline.",
        },
    )
    assert revision.status_code == 201, revision.text
    assert revision.json()["decision_number"] == 2
    assert revision.json()["supersedes_adjudication_id"] == first.json()["id"]

    second = client.post(
        f"/api/v1/adjudication/projects/{project_id}/records/{second_record['project_record_id']}",
        json={
            "label_key": "pending_transfer",
            "rationale": "The message asks why a bank transfer has not completed.",
        },
    )
    assert second.status_code == 201, second.text

    decisions = client.get(f"/api/v1/adjudication/projects/{project_id}/decisions")
    assert decisions.status_code == 200
    assert len(decisions.json()) == 3  # original + revision + second record

    progress = client.get(f"/api/v1/projects/{project_id}/progress")
    assert progress.status_code == 200
    assert progress.json()["project_status"] == "completed"


def test_governed_csv_export_contains_final_labels_hash_and_no_reference_label(test_context):
    client, identity = test_context
    project_id = create_governance_project(client)
    submit_both_reviewers(client, identity)
    lock_project(client, identity, project_id)

    identity["user"] = UserIdentity(user_id=ADJUDICATOR_ID, email="adjudicator@example.test")
    queue = client.get(f"/api/v1/adjudication/projects/{project_id}/queue")
    for item in queue.json()["items"]:
        label = "card_arrival" if item["source_record_id"] == "R-001" else "pending_transfer"
        adjudicated = client.post(
            f"/api/v1/adjudication/projects/{project_id}/records/{item['project_record_id']}",
            json={
                "label_key": label,
                "rationale": "The final label follows the published guideline definition and examples.",
            },
        )
        assert adjudicated.status_code == 201, adjudicated.text

    exported = client.post(f"/api/v1/governance/projects/{project_id}/exports")
    assert exported.status_code == 200, exported.text
    body = exported.content.decode("utf-8")
    assert "reference_intent" not in body
    assert "final_label" in body
    rows = list(csv.DictReader(io.StringIO(body)))
    assert len(rows) == 2
    assert {row["final_label"] for row in rows} == {"card_arrival", "pending_transfer"}

    expected_hash = hashlib.sha256(exported.content).hexdigest()
    assert exported.headers["x-content-sha256"] == expected_hash
    assert exported.headers["x-queuesure-record-count"] == "2"

    history = client.get(f"/api/v1/governance/projects/{project_id}/exports")
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["sha256"] == expected_hash
    assert history.json()[0]["manifest"]["reference_labels_included"] is False


def test_export_is_blocked_until_all_records_have_final_decisions(test_context):
    client, identity = test_context
    project_id = create_governance_project(client)
    submit_both_reviewers(client, identity)
    lock_project(client, identity, project_id)

    identity["user"] = UserIdentity(user_id=ADJUDICATOR_ID, email="adjudicator@example.test")
    queue = client.get(f"/api/v1/adjudication/projects/{project_id}/queue")
    item = queue.json()["items"][0]
    decision = client.post(
        f"/api/v1/adjudication/projects/{project_id}/records/{item['project_record_id']}",
        json={
            "label_key": "card_arrival",
            "rationale": "This test decision is sufficient for the selected record.",
        },
    )
    assert decision.status_code == 201

    exported = client.post(f"/api/v1/governance/projects/{project_id}/exports")
    assert exported.status_code == 409


def test_end_to_end_dataset_annotation_quality_adjudication_export(test_context):
    """Verify the complete QueueSure workflow across integrated API modules."""

    client, identity = test_context

    # 1. Create dataset, import records, publish guideline,
    #    create project and assign two independent reviewers.
    project_id = create_governance_project(client)

    # 2. Run an initial quality check before annotation submission.
    initial_quality = client.post(
        f"/api/v1/quality/projects/{project_id}/checks"
    )
    assert initial_quality.status_code == 201, initial_quality.text

    initial_report = initial_quality.json()
    assert initial_report["summary"]["project_record_count"] == 2
    assert initial_report["summary"]["actual_task_count"] == 4
    assert initial_report["summary"]["pending_task_count"] == 4

    # 3. Submit annotations independently from both reviewers.
    submit_both_reviewers(client, identity)

    # Restore administrator identity for quality operations.
    identity["user"] = UserIdentity(
        user_id=ADMIN_ID,
        email="admin@example.test",
    )

    # 4. Verify completed annotation quality.
    completed_quality = client.post(
        f"/api/v1/quality/projects/{project_id}/checks"
    )
    assert completed_quality.status_code == 201, completed_quality.text

    quality_report = completed_quality.json()
    assert quality_report["summary"]["submitted_task_count"] == 4
    assert quality_report["summary"]["pending_task_count"] == 0

    # 5. Calculate paired annotation agreement.
    agreement = client.post(
        f"/api/v1/quality/projects/{project_id}/agreement"
    )
    assert agreement.status_code == 201, agreement.text

    agreement_data = agreement.json()
    assert agreement_data["total_project_records"] == 2
    assert agreement_data["compared_records"] == 2
    assert agreement_data["incomplete_pairs"] == 0
    assert agreement_data["observed_agreement"] == 0.5

    # 6. Lock the project after all independent submissions.
    lock_response = lock_project(client, identity, project_id)
    assert lock_response.status_code == 200

    # 7. Authenticate as the adjudicator and retrieve the queue.
    identity["user"] = UserIdentity(
        user_id=ADJUDICATOR_ID,
        email="adjudicator@example.test",
    )

    queue_response = client.get(
        f"/api/v1/adjudication/projects/{project_id}/queue"
    )
    assert queue_response.status_code == 200, queue_response.text

    queue = queue_response.json()
    assert queue["eligible_records"] == 2
    assert queue["incomplete_record_pairs"] == 0

    # 8. Submit a final decision for every project record.
    final_labels = {
        "R-001": "card_arrival",
        "R-002": "pending_transfer",
    }

    for item in queue["items"]:
        source_record_id = item["source_record_id"]
        assert source_record_id in final_labels

        decision = client.post(
            f"/api/v1/adjudication/projects/{project_id}/records/"
            f"{item['project_record_id']}",
            json={
                "label_key": final_labels[source_record_id],
                "rationale": (
                    "The final intent is supported by the customer query "
                    "and the published guideline definition."
                ),
            },
        )

        assert decision.status_code == 201, decision.text

    # 9. Confirm that all records have final decisions.
    progress = client.get(
        f"/api/v1/projects/{project_id}/progress"
    )
    assert progress.status_code == 200, progress.text
    assert progress.json()["project_status"] == "completed"

    decisions = client.get(
        f"/api/v1/adjudication/projects/{project_id}/decisions"
    )
    assert decisions.status_code == 200
    assert len(decisions.json()) == 2

    # 10. Generate and verify the governed CSV export.
    exported = client.post(
        f"/api/v1/governance/projects/{project_id}/exports"
    )
    assert exported.status_code == 200, exported.text

    csv_content = exported.content.decode("utf-8")

    assert "reference_intent" not in csv_content
    assert "final_label" in csv_content

    rows = list(csv.DictReader(io.StringIO(csv_content)))
    assert len(rows) == 2

    exported_labels = {
        row["final_label"] for row in rows
    }
    assert exported_labels == {
        "card_arrival",
        "pending_transfer",
    }

    expected_hash = hashlib.sha256(
        exported.content
    ).hexdigest()

    assert exported.headers["x-content-sha256"] == expected_hash
    assert exported.headers["x-queuesure-record-count"] == "2"

    # 11. Verify export history and manifest.
    history = client.get(
        f"/api/v1/governance/projects/{project_id}/exports"
    )
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["sha256"] == expected_hash
    assert (
        history.json()[0]["manifest"]["reference_labels_included"]
        is False
    )
