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
def workspace_context():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    identity = {"user": UserIdentity(user_id=str(uuid.uuid4()), email="first@example.test")}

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


def test_workspace_bootstrap_is_idempotent(workspace_context):
    client, _identity = workspace_context
    first = client.post("/api/v1/workspaces/bootstrap")
    second = client.post("/api/v1/workspaces/bootstrap")
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["role"] == "owner"
    workspaces = client.get("/api/v1/workspaces")
    assert workspaces.status_code == 200
    assert len(workspaces.json()) == 1


def test_users_receive_separate_personal_workspaces(workspace_context):
    client, identity = workspace_context
    first = client.post("/api/v1/workspaces/bootstrap")
    identity["user"] = UserIdentity(user_id=str(uuid.uuid4()), email="second@example.test")
    second = client.post("/api/v1/workspaces/bootstrap")
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["id"] != second.json()["id"]
    assert second.json()["owner_user_id"] == identity["user"].user_id


def test_workspace_list_shows_only_memberships_for_current_user(workspace_context):
    client, identity = workspace_context
    own = client.post("/api/v1/workspaces/bootstrap")
    identity["user"] = UserIdentity(user_id=str(uuid.uuid4()), email="outsider@example.test")
    visible = client.get("/api/v1/workspaces")
    assert visible.status_code == 200
    assert visible.json() == []
    not_visible = client.get(f"/api/v1/datasets")
    assert not_visible.status_code == 200
    assert not_visible.json() == []
