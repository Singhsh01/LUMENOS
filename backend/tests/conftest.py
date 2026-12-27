import os
import tempfile

import pytest

# Must be set before lumenos is imported. LUMENOS_TEST_DATABASE_URL runs the same suite on Postgres.
_dir = tempfile.mkdtemp(prefix="lumenos-test-")
os.environ.update(
    LUMENOS_DATA_DIR=_dir, LUMENOS_ENABLE_FIXTURES="true", LUMENOS_EMBEDDED_WORKER="false",
    LUMENOS_DATABASE_URL=os.environ.get("LUMENOS_TEST_DATABASE_URL", ""), LUMENOS_WEB_ORIGIN="http://localhost:3100",
)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from lumenos.api import routes  # noqa: E402
from lumenos.api.app import create_app  # noqa: E402
from lumenos.cli import BACKEND  # noqa: E402
from lumenos.db import get_engine  # noqa: E402
from lumenos.models import Base, new_id  # noqa: E402

PASSWORD = "correct horse battery"


@pytest.fixture(scope="session", autouse=True)
def schema():
    # The real migrations, not create_all, so the tests also prove that they work.
    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")


@pytest.fixture(autouse=True)
def clean():
    yield
    with get_engine().begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(text(f"DELETE FROM {table.name}"))
    routes._logins._hits.clear()
    routes._submits._hits.clear()


def sign_up(email="mira@example.com"):
    client = TestClient(create_app(), base_url="http://localhost")
    r = client.post("/api/v1/auth/register", json={"email": email, "name": "Mira", "password": PASSWORD})
    assert r.status_code == 201, r.text
    return client


@pytest.fixture
def client():
    return sign_up()


@pytest.fixture
def project(client):
    return client.post("/api/v1/projects/demo").json()["id"]


FIXTURE = {"provider": "fixture", "model": "fixture-card"}


def generate(client, pid, prompt="The car in the foundry", key=None, **body):
    return client.post(
        f"/api/v1/projects/{pid}/generations", headers={"Idempotency-Key": key or new_id()},
        json={"prompt": prompt, **FIXTURE, **body},
    )
