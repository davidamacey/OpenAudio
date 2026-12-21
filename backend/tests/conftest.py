"""Test configuration and fixtures."""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from tests.db_guard import test_database_name

# Set test environment before importing app
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-testing-only-do-not-use-in-production"
os.environ["ENCRYPTION_KEY"] = "test-encryption-key-for-testing-only"
os.environ["DEFAULT_ADMIN_PASSWORD"] = "AdminPass123!@#"
os.environ["DEFAULT_ADMIN_EMAIL"] = "admin@test.local"
os.environ["POSTGRES_HOST"] = os.environ.get("POSTGRES_HOST", "localhost")
os.environ["POSTGRES_PORT"] = os.environ.get("POSTGRES_PORT", "5476")
os.environ["POSTGRES_USER"] = os.environ.get("POSTGRES_USER", "postgres")
os.environ["POSTGRES_PASSWORD"] = os.environ.get("POSTGRES_PASSWORD", "openaudio")
os.environ["POSTGRES_DB"] = test_database_name(os.environ)
os.environ["REDIS_HOST"] = os.environ.get("REDIS_HOST", "localhost")
os.environ["REDIS_PORT"] = os.environ.get("REDIS_PORT", "5477")

from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture(scope="session")
def test_settings():
    """Create test settings."""
    return Settings()


@pytest.fixture(scope="session")
def test_engine(test_settings):
    """Create test database engine."""
    engine = create_engine(test_settings.DATABASE_URL, echo=False)
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def db_session(test_engine):
    """Create a fresh database session for each test."""
    TestingSessionLocal = sessionmaker(bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        # Clean up all tables
        for table in reversed(Base.metadata.sorted_tables):
            session.execute(table.delete())
        session.commit()
        session.close()


@pytest.fixture
def client(db_session):
    """Create a test client with overridden DB dependency.

    Uses raise_server_exceptions=False for the lifespan to avoid hanging
    on migrations during unit tests. The DB is set up via
    Base.metadata.create_all in test_engine instead.
    """
    from contextlib import asynccontextmanager

    from fastapi import FastAPI

    # Create a lightweight app clone that skips the real lifespan
    # (which runs alembic migrations, service init, etc.)
    @asynccontextmanager
    async def _noop_lifespan(app: FastAPI):
        yield

    original_lifespan = app.router.lifespan_context
    app.router.lifespan_context = _noop_lifespan

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    app.router.lifespan_context = original_lifespan


@pytest.fixture
def test_password():
    """Return a valid test password."""
    return "SecureP@ss123!"


@pytest.fixture
def test_email():
    """Return a test email."""
    return "testuser@example.com"


@pytest.fixture
def registered_user(client, test_email, test_password):
    """Register and return a test user."""
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": test_email,
            "password": test_password,
            "full_name": "Test User",
        },
    )
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def auth_tokens(client, registered_user, test_email, test_password):
    """Login and return tokens."""
    response = client.post(
        "/api/v1/auth/login",
        data={"username": test_email, "password": test_password},
    )
    assert response.status_code == 200
    return response.json()


@pytest.fixture
def auth_header(auth_tokens):
    """Return authorization header."""
    return {"Authorization": f"Bearer {auth_tokens['access_token']}"}


@pytest.fixture
def sample_wav():
    """Return path to a short sample WAV (for generic file tests)."""
    from pathlib import Path

    SAMPLES_DIR = Path("/app/samples")
    candidates = [
        SAMPLES_DIR / "yamnet" / "cat_meow.wav",
        SAMPLES_DIR / "yamnet" / "speech_whistling.wav",
        SAMPLES_DIR / "diarization" / "english_speech.wav",
    ]
    for p in candidates:
        if p.exists():
            return p
    pytest.skip("No sample WAV files found in /app/samples/")


@pytest.fixture
def db():
    """DB session for integration tests running inside worker containers."""
    from app.db.session import SessionManager

    with SessionManager() as session:
        yield session


@pytest.fixture
def create_collection(db_session):
    """Factory fixture to create Collection objects."""
    from app.db.models.collection import Collection

    created = []

    def _create(**kwargs):
        defaults = {"name": "Test Collection", "description": "Test"}
        defaults.update(kwargs)
        obj = Collection(**defaults)
        db_session.add(obj)
        db_session.flush()
        created.append(obj)
        return obj

    yield _create


@pytest.fixture
def create_audio_file(db_session, create_collection):
    """Factory fixture to create AudioFile objects."""
    from app.db.models.audio_file import AudioFile

    created = []

    def _create(**kwargs):
        # If no collection_id provided, create one
        if "collection_id" not in kwargs:
            pass  # collection_id is nullable, leave as None

        defaults = {
            "name": "test.wav",
            "original_filename": "test.wav",
            "storage_path": "test/test.wav",
            "file_size": 1024,
            "file_format": "wav",
            "duration": 10.0,
            "sample_rate": 16000,
            "channels": 1,
        }
        defaults.update(kwargs)
        obj = AudioFile(**defaults)
        db_session.add(obj)
        db_session.flush()
        created.append(obj)
        return obj

    yield _create
