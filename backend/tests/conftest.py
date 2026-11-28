"""Pytest fixtures providing isolated temporary storage and SQLite databases."""

from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings
from app.main import create_app


@pytest.fixture
def isolated_settings(tmp_path: Path) -> Settings:
    """Create isolated directory and SQLite paths per test."""
    data_dir = tmp_path / "data"
    return Settings(
        base_dir=tmp_path,
        data_dir=data_dir,
        models_dir=tmp_path / "models",
        reports_dir=tmp_path / "reports",
        db_path=data_dir / "test_app.db",
    )


@pytest.fixture
def client(isolated_settings: Settings) -> TestClient:
    """Return a FastAPI TestClient running full lifespan with isolated storage."""
    app = create_app(isolated_settings)
    with TestClient(app) as test_client:
        yield test_client
