import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


@pytest.fixture(scope="session")
def test_env(tmp_path_factory):
    base = tmp_path_factory.mktemp("toi_test_env")
    db_file = base / "test_toi.db"
    storage_dir = base / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["STORAGE_ROOT"] = str(storage_dir)
    os.environ["SECRET_KEY"] = "test-secret-key-for-toi-automated-suite-32bytes"
    os.environ["OSINT_ALLOW_LIVE_QUERIES"] = "false"
    os.environ["SEED_DEMO_DATA"] = "true"

    from app.config import get_settings
    get_settings.cache_clear()

    import app.models  # noqa: F401 - register all ORM models on Base.metadata
    from app.database import Base, build_engine, get_db
    from sqlalchemy.orm import sessionmaker

    eng = build_engine(os.environ["DATABASE_URL"])
    Base.metadata.create_all(bind=eng)
    TestSession = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

    import app.database as db_mod
    import app.main as main_mod
    db_mod.engine = eng
    db_mod.SessionLocal = TestSession
    main_mod.engine = eng
    main_mod.SessionLocal = TestSession

    def _override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    main_mod.app.dependency_overrides[get_db] = _override_get_db

    from app.seed import seed_database
    with TestSession() as db:
        seed_database(db)

    return {"db_file": db_file, "storage_dir": storage_dir, "SessionLocal": TestSession}


@pytest.fixture(scope="session")
def client(test_env):
    from app.main import app
    with TestClient(app) as c:
        yield c


def auth_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
