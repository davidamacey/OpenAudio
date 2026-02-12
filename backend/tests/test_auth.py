"""Integration tests for authentication endpoints."""

import uuid

import pytest
from jose import jwt

from app.core.config import settings
from app.core.security import create_access_token, create_refresh_token


class TestRegister:
    """Tests for POST /auth/register."""

    def test_register_success(self, client):
        """Successful registration returns 201 with user data."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "newuser@example.com",
                "password": "SecureP@ss123!",
                "full_name": "New User",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "newuser@example.com"
        assert data["full_name"] == "New User"
        assert data["role"] == "user"
        assert data["is_active"] is True
        assert "id" in data
        assert "hashed_password" not in data

    def test_register_duplicate_email(self, client, registered_user, test_email):
        """Duplicate email returns 409 Conflict."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": test_email,
                "password": "AnotherP@ss123!",
            },
        )
        assert response.status_code == 409

    def test_register_weak_password(self, client):
        """Weak password returns 422 with policy errors."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "user@example.com",
                "password": "weak",
            },
        )
        assert response.status_code == 422
        data = response.json()
        assert "errors" in data.get("detail", {})

    def test_register_no_uppercase(self, client):
        """Password missing uppercase returns 422."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "user2@example.com",
                "password": "securep@ss123!",
            },
        )
        assert response.status_code == 422

    def test_register_no_lowercase(self, client):
        """Password missing lowercase returns 422."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "user3@example.com",
                "password": "SECUREP@SS123!",
            },
        )
        assert response.status_code == 422

    def test_register_no_digit(self, client):
        """Password missing digit returns 422."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "user4@example.com",
                "password": "SecureP@ssword!",
            },
        )
        assert response.status_code == 422

    def test_register_no_special(self, client):
        """Password missing special character returns 422."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "user5@example.com",
                "password": "SecurePassword1",
            },
        )
        assert response.status_code == 422

    def test_register_too_short(self, client):
        """Password shorter than min_length returns 422."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "user6@example.com",
                "password": "S@1abcdefg",  # 10 chars, min is 12
            },
        )
        assert response.status_code == 422

    def test_register_at_min_length(self, client):
        """Password exactly at min_length is accepted."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "user7@example.com",
                "password": "S@1abcdefghi",  # 12 chars, min is 12
            },
        )
        assert response.status_code == 201

    def test_register_without_full_name(self, client):
        """Registration without full_name succeeds (optional field)."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "noname@example.com",
                "password": "SecureP@ss123!",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["full_name"] is None

    def test_register_response_has_timestamps(self, client):
        """Registration response includes created_at and updated_at."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "timestamps@example.com",
                "password": "SecureP@ss123!",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert "created_at" in data
        assert "updated_at" in data

    def test_register_invalid_email_format(self, client):
        """Invalid email format returns 422."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "not-an-email",
                "password": "SecureP@ss123!",
            },
        )
        assert response.status_code == 422

    def test_register_empty_email(self, client):
        """Empty email returns 422."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "",
                "password": "SecureP@ss123!",
            },
        )
        assert response.status_code == 422

    def test_register_empty_password(self, client):
        """Empty password returns 422."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "emptypass@example.com",
                "password": "",
            },
        )
        assert response.status_code == 422


class TestRegisterThenLogin:
    """End-to-end tests: register a new user, then login with those credentials."""

    def test_register_then_login_succeeds(self, client):
        """Register a user and immediately log in with those credentials."""
        email = "e2e-user@example.com"
        password = "SecureP@ss123!"

        # Register
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "full_name": "E2E User"},
        )
        assert reg.status_code == 201
        user_data = reg.json()
        assert user_data["email"] == email

        # Login
        login = client.post(
            "/api/v1/auth/login",
            data={"username": email, "password": password},
        )
        assert login.status_code == 200
        tokens = login.json()
        assert "access_token" in tokens

        # Access /me
        me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        assert me.status_code == 200
        assert me.json()["email"] == email
        assert me.json()["full_name"] == "E2E User"

    def test_register_then_login_wrong_password_fails(self, client):
        """After registration, login with wrong password fails."""
        email = "e2e-wrong@example.com"
        client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "SecureP@ss123!"},
        )
        login = client.post(
            "/api/v1/auth/login",
            data={"username": email, "password": "WrongP@ss999!"},
        )
        assert login.status_code == 401

    def test_register_login_access_protected_route(self, client):
        """Registered user can access protected collection endpoint."""
        email = "e2e-collections@example.com"
        password = "SecureP@ss123!"

        client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        login = client.post(
            "/api/v1/auth/login",
            data={"username": email, "password": password},
        )
        tokens = login.json()

        response = client.get(
            "/api/v1/collections",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        # Should get 200 (empty list) not 401
        assert response.status_code == 200

    def test_register_login_refresh_logout_flow(self, client):
        """Full auth lifecycle: register -> login -> refresh -> access -> logout."""
        email = "e2e-lifecycle@example.com"
        password = "SecureP@ss123!"

        # Register
        client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )

        # Login
        login = client.post(
            "/api/v1/auth/login",
            data={"username": email, "password": password},
        )
        tokens = login.json()

        # Refresh
        refresh = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens["refresh_token"]},
        )
        assert refresh.status_code == 200
        new_tokens = refresh.json()

        # Access with new token
        me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
        )
        assert me.status_code == 200

        # Logout
        logout = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
        )
        assert logout.status_code == 200

    def test_multiple_users_independent(self, client):
        """Two registered users have independent sessions."""
        users = [
            {"email": "user-a@example.com", "password": "SecureP@ss123!", "full_name": "User A"},
            {"email": "user-b@example.com", "password": "DifferentP@ss1!", "full_name": "User B"},
        ]

        tokens_list = []
        for u in users:
            client.post("/api/v1/auth/register", json=u)
            login = client.post(
                "/api/v1/auth/login",
                data={"username": u["email"], "password": u["password"]},
            )
            assert login.status_code == 200
            tokens_list.append(login.json())

        # Each user sees their own profile
        for i, u in enumerate(users):
            me = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {tokens_list[i]['access_token']}"},
            )
            assert me.status_code == 200
            assert me.json()["email"] == u["email"]
            assert me.json()["full_name"] == u["full_name"]


class TestDefaultAdminSetup:
    """Tests for default admin account creation and login."""

    def test_admin_created_with_correct_email(self, db_session):
        """First admin has the configured DEFAULT_ADMIN_EMAIL."""
        from app.services.auth_service import AuthService

        service = AuthService(db_session)
        admin = service.create_first_admin()

        assert admin is not None
        assert admin.email == settings.DEFAULT_ADMIN_EMAIL
        assert admin.role == "admin"
        assert admin.is_active is True

    def test_admin_e2e_login(self, db_session, client):
        """Create default admin via AuthService, then login via HTTP."""
        from app.services.auth_service import AuthService

        service = AuthService(db_session)
        admin = service.create_first_admin()
        assert admin is not None

        # Now login via API
        password = settings.DEFAULT_ADMIN_PASSWORD or "OpenAudio@2025!"
        login_response = client.post(
            "/api/v1/auth/login",
            data={"username": settings.DEFAULT_ADMIN_EMAIL, "password": password},
        )
        assert login_response.status_code == 200
        tokens = login_response.json()
        assert "access_token" in tokens

        # Verify admin role via /me
        me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        assert me.status_code == 200
        assert me.json()["role"] == "admin"
        assert me.json()["email"] == settings.DEFAULT_ADMIN_EMAIL

    def test_admin_password_is_hashed_not_plaintext(self, db_session):
        """Admin password is stored hashed, never as plaintext."""
        from app.services.auth_service import AuthService

        service = AuthService(db_session)
        admin = service.create_first_admin()
        assert admin is not None

        password = settings.DEFAULT_ADMIN_PASSWORD or "OpenAudio@2025!"
        assert admin.hashed_password != password
        assert admin.hashed_password.startswith("$pbkdf2-sha256$")

    def test_second_admin_creation_returns_none(self, db_session):
        """create_first_admin returns None when users already exist."""
        from app.services.auth_service import AuthService

        service = AuthService(db_session)
        first = service.create_first_admin()
        assert first is not None

        second = service.create_first_admin()
        assert second is None

    def test_admin_can_access_settings(self, db_session, client):
        """Admin user can access the settings endpoint."""
        from app.services.auth_service import AuthService

        service = AuthService(db_session)
        service.create_first_admin()

        password = settings.DEFAULT_ADMIN_PASSWORD or "OpenAudio@2025!"
        login = client.post(
            "/api/v1/auth/login",
            data={"username": settings.DEFAULT_ADMIN_EMAIL, "password": password},
        )
        tokens = login.json()

        response = client.get(
            "/api/v1/settings",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        # Settings should be accessible (200), not forbidden
        assert response.status_code == 200


class TestDatabaseSetup:
    """Tests verifying database schema and migrations are correct."""

    def test_all_tables_exist(self, db_session):
        """All expected tables exist in the database."""
        from sqlalchemy import inspect

        inspector = inspect(db_session.bind)
        tables = inspector.get_table_names()

        expected_tables = [
            "users",
            "refresh_tokens",
            "collections",
            "audio_files",
            "speakers",
            "speaker_segments",
            "sound_events",
            "tasks",
        ]
        for table in expected_tables:
            assert table in tables, f"Missing table: {table}"

    def test_user_table_has_required_columns(self, db_session):
        """User table has all required columns."""
        from sqlalchemy import inspect

        inspector = inspect(db_session.bind)
        columns = {col["name"] for col in inspector.get_columns("users")}

        required = {
            "id",
            "email",
            "hashed_password",
            "role",
            "is_active",
            "created_at",
            "updated_at",
        }
        for col in required:
            assert col in columns, f"Missing column: users.{col}"

    def test_user_email_has_unique_constraint(self, db_session):
        """User email column has a unique constraint."""
        from sqlalchemy import inspect

        inspector = inspect(db_session.bind)
        unique_constraints = inspector.get_unique_constraints("users")
        indexes = inspector.get_indexes("users")

        # Check either unique constraint or unique index on email
        email_unique = any(
            "email" in (uc.get("column_names", []))
            for uc in unique_constraints
        ) or any(
            idx.get("unique", False) and "email" in idx.get("column_names", [])
            for idx in indexes
        )
        assert email_unique, "users.email should have a unique constraint"

    def test_refresh_tokens_table_exists(self, db_session):
        """Refresh tokens table exists with required columns."""
        from sqlalchemy import inspect

        inspector = inspect(db_session.bind)
        columns = {col["name"] for col in inspector.get_columns("refresh_tokens")}

        required = {"id", "user_id", "jti", "revoked_at"}
        for col in required:
            assert col in columns, f"Missing column: refresh_tokens.{col}"

    def test_tasks_table_has_status_column(self, db_session):
        """Tasks table has status and progress columns for pipeline tracking."""
        from sqlalchemy import inspect

        inspector = inspect(db_session.bind)
        columns = {col["name"] for col in inspector.get_columns("tasks")}

        required = {"id", "task_type", "status", "progress"}
        for col in required:
            assert col in columns, f"Missing column: tasks.{col}"

    def test_audio_files_table_has_storage_path(self, db_session):
        """Audio files table has storage_path for MinIO references."""
        from sqlalchemy import inspect

        inspector = inspect(db_session.bind)
        columns = {col["name"] for col in inspector.get_columns("audio_files")}

        required = {"id", "storage_path", "file_format", "duration", "sample_rate"}
        for col in required:
            assert col in columns, f"Missing column: audio_files.{col}"

    def test_speakers_table_has_embedding_columns(self, db_session):
        """Speakers table has embedding and embedding_model columns."""
        from sqlalchemy import inspect

        inspector = inspect(db_session.bind)
        columns = {col["name"] for col in inspector.get_columns("speakers")}

        required = {"id", "name", "embedding", "embedding_model", "file_id"}
        for col in required:
            assert col in columns, f"Missing column: speakers.{col}"

    def test_sound_events_table_has_confidence(self, db_session):
        """Sound events table has label, confidence, and time columns."""
        from sqlalchemy import inspect

        inspector = inspect(db_session.bind)
        columns = {col["name"] for col in inspector.get_columns("sound_events")}

        required = {"id", "label", "start_time", "end_time", "confidence", "file_id"}
        for col in required:
            assert col in columns, f"Missing column: sound_events.{col}"


class TestHealthEndpoint:
    """Tests for the /health endpoint (no auth required)."""

    def test_health_returns_200(self, client):
        """Health endpoint is accessible without authentication."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert data["service"] == "openaudio-api"

    def test_health_reports_database_status(self, client):
        """Health endpoint reports database connectivity."""
        response = client.get("/health")
        data = response.json()
        assert "database" in data


class TestLogin:
    """Tests for POST /auth/login."""

    def test_login_success(self, client, registered_user, test_email, test_password):
        """Successful login returns tokens."""
        response = client.post(
            "/api/v1/auth/login",
            data={"username": test_email, "password": test_password},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] > 0

    def test_login_wrong_password(self, client, registered_user, test_email):
        """Wrong password returns 401."""
        response = client.post(
            "/api/v1/auth/login",
            data={"username": test_email, "password": "WrongP@ss123!"},
        )
        assert response.status_code == 401

    def test_login_nonexistent_user(self, client):
        """Non-existent user returns 401 (not 404 - no user enumeration)."""
        response = client.post(
            "/api/v1/auth/login",
            data={"username": "nobody@example.com", "password": "anyP@ss123!"},
        )
        assert response.status_code == 401

    def test_login_returns_www_authenticate_header(self, client):
        """401 response includes WWW-Authenticate: Bearer header."""
        response = client.post(
            "/api/v1/auth/login",
            data={"username": "nobody@example.com", "password": "anyP@ss123!"},
        )
        assert response.status_code == 401
        assert response.headers.get("www-authenticate") == "Bearer"

    def test_login_inactive_user(self, client, db_session, test_password):
        """Inactive user cannot log in."""
        from app.core.security import get_password_hash
        from app.db.models.user import User

        user = User(
            email="inactive@example.com",
            hashed_password=get_password_hash(test_password),
            is_active=False,
        )
        db_session.add(user)
        db_session.commit()

        response = client.post(
            "/api/v1/auth/login",
            data={"username": "inactive@example.com", "password": test_password},
        )
        assert response.status_code == 401


class TestMe:
    """Tests for GET /auth/me."""

    def test_me_with_token(self, client, auth_header, test_email):
        """Valid token returns user profile."""
        response = client.get("/api/v1/auth/me", headers=auth_header)
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_email

    def test_me_no_token(self, client):
        """No token returns 401."""
        response = client.get("/api/v1/auth/me")
        assert response.status_code == 401

    def test_me_invalid_token(self, client):
        """Invalid token returns 401."""
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid.token.here"},
        )
        assert response.status_code == 401

    def test_me_expired_token(self, client):
        """Expired access token returns 401."""
        from datetime import timedelta

        token = create_access_token(str(uuid.uuid4()), expires_delta=timedelta(seconds=-1))
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401

    def test_me_refresh_token_rejected(self, client, auth_tokens):
        """Refresh token used as access token returns 401 (type mismatch)."""
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {auth_tokens['refresh_token']}"},
        )
        assert response.status_code == 401

    def test_me_nonexistent_user_id(self, client):
        """Token with valid signature but non-existent user ID returns 401."""
        fake_user_id = str(uuid.uuid4())
        token = create_access_token(fake_user_id, "user")
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401

    def test_me_wrong_secret_token(self, client):
        """Token signed with wrong secret returns 401."""
        token = jwt.encode(
            {"sub": str(uuid.uuid4()), "type": "access", "role": "user"},
            "wrong-secret-key",
            algorithm="HS256",
        )
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401


class TestRefreshToken:
    """Tests for POST /auth/refresh."""

    def test_refresh_success(self, client, auth_tokens):
        """Valid refresh token returns new token pair."""
        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": auth_tokens["refresh_token"]},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["access_token"] != auth_tokens["access_token"]

    def test_refresh_revoked(self, client, auth_tokens):
        """Used refresh token cannot be reused (rotation)."""
        # First refresh succeeds
        response1 = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": auth_tokens["refresh_token"]},
        )
        assert response1.status_code == 200

        # Reusing same refresh token fails (it was revoked)
        response2 = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": auth_tokens["refresh_token"]},
        )
        assert response2.status_code == 401

    def test_refresh_returns_new_refresh_token(self, client, auth_tokens):
        """Refreshed token pair contains a different refresh token."""
        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": auth_tokens["refresh_token"]},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["refresh_token"] != auth_tokens["refresh_token"]

    def test_refresh_new_tokens_work(self, client, auth_tokens):
        """New tokens from refresh are usable for authentication."""
        # Refresh
        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": auth_tokens["refresh_token"]},
        )
        assert response.status_code == 200
        new_tokens = response.json()

        # Use new access token
        me_response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
        )
        assert me_response.status_code == 200

    def test_refresh_with_access_token_fails(self, client, auth_tokens):
        """Access token used as refresh token returns 401 (type mismatch)."""
        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": auth_tokens["access_token"]},
        )
        assert response.status_code == 401

    def test_refresh_with_invalid_token(self, client):
        """Invalid refresh token string returns 401."""
        response = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "not.a.valid.jwt"},
        )
        assert response.status_code == 401

    def test_refresh_chain(self, client, auth_tokens):
        """Multiple sequential refresh operations succeed (token chain)."""
        current_refresh = auth_tokens["refresh_token"]

        for _ in range(3):
            response = client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": current_refresh},
            )
            assert response.status_code == 200
            data = response.json()
            current_refresh = data["refresh_token"]


class TestLogout:
    """Tests for POST /auth/logout."""

    def test_logout_success(self, client, auth_header):
        """Logout returns success."""
        response = client.post("/api/v1/auth/logout", headers=auth_header)
        assert response.status_code == 200
        assert "message" in response.json()

    def test_logout_without_auth_returns_401(self, client):
        """Logout without authorization header returns 401."""
        response = client.post("/api/v1/auth/logout")
        assert response.status_code == 401


class TestProtectedRoutes:
    """Tests for route protection."""

    def test_protected_routes_require_auth(self, client):
        """Protected endpoints return 401 without token."""
        protected_endpoints = [
            ("/api/v1/collections", "GET"),
            ("/api/v1/settings", "GET"),
            ("/api/v1/tasks", "GET"),
        ]
        for url, method in protected_endpoints:
            response = getattr(client, method.lower())(url)
            assert response.status_code == 401, f"{method} {url} should require auth"

    def test_all_protected_prefixes_require_auth(self, client):
        """All non-auth API prefixes require authentication."""
        protected_prefixes = [
            "/api/v1/collections",
            "/api/v1/files",
            "/api/v1/speakers",
            "/api/v1/export",
            "/api/v1/tasks",
            "/api/v1/settings",
        ]
        for prefix in protected_prefixes:
            response = client.get(prefix)
            assert response.status_code in (
                401,
                405,
            ), f"GET {prefix} should require auth or reject method"

    def test_auth_endpoints_are_public(self, client):
        """Auth endpoints don't require authentication to reach."""
        # password-policy is explicitly public
        response = client.get("/api/v1/auth/password-policy")
        assert response.status_code == 200

        # login accepts form data without auth (returns 401 on bad creds, not on missing auth)
        response = client.post(
            "/api/v1/auth/login",
            data={"username": "test@example.com", "password": "test"},
        )
        # Should get 401 (bad creds), not 401 (missing auth header) or 403
        assert response.status_code == 401

    def test_protected_route_with_valid_token(self, client, auth_header):
        """Protected endpoint accessible with valid token."""
        response = client.get("/api/v1/collections", headers=auth_header)
        # Should get 200 (or maybe empty list), not 401
        assert response.status_code != 401


class TestPasswordPolicy:
    """Tests for GET /auth/password-policy."""

    def test_password_policy_endpoint(self, client):
        """Password policy endpoint returns policy JSON."""
        response = client.get("/api/v1/auth/password-policy")
        assert response.status_code == 200
        data = response.json()
        assert "min_length" in data
        assert data["min_length"] >= 12
        assert "require_uppercase" in data
        assert "require_lowercase" in data
        assert "require_digit" in data
        assert "require_special" in data

    def test_password_policy_values_match_config(self, client):
        """Password policy values match application config."""
        response = client.get("/api/v1/auth/password-policy")
        data = response.json()
        assert data["min_length"] == settings.PASSWORD_MIN_LENGTH
        assert data["require_uppercase"] == settings.PASSWORD_REQUIRE_UPPERCASE
        assert data["require_lowercase"] == settings.PASSWORD_REQUIRE_LOWERCASE
        assert data["require_digit"] == settings.PASSWORD_REQUIRE_DIGIT
        assert data["require_special"] == settings.PASSWORD_REQUIRE_SPECIAL


class TestLockout:
    """Tests for account lockout (FedRAMP AC-7)."""

    def test_lockout_after_threshold(self, client, registered_user, test_email):
        """Account locks after too many failed attempts."""
        # Make 5 failed login attempts (threshold is 5)
        for i in range(5):
            response = client.post(
                "/api/v1/auth/login",
                data={"username": test_email, "password": "WrongP@ss!!!" + str(i)},
            )
            assert response.status_code == 401, f"Attempt {i+1} should return 401"

        # 6th attempt should return 423 Locked
        response = client.post(
            "/api/v1/auth/login",
            data={"username": test_email, "password": "WrongP@ss!!!6"},
        )
        assert response.status_code == 423

    def test_lockout_even_with_correct_password(self, client, registered_user, test_email, test_password):
        """Locked account rejects even correct password."""
        # Lock the account
        for i in range(5):
            client.post(
                "/api/v1/auth/login",
                data={"username": test_email, "password": "WrongP@ss!!!" + str(i)},
            )

        # Try correct password while locked
        response = client.post(
            "/api/v1/auth/login",
            data={"username": test_email, "password": test_password},
        )
        assert response.status_code == 423

    def test_failed_count_resets_on_success(self, client, registered_user, test_email, test_password):
        """Successful login resets failed attempt counter."""
        # Make 3 failed attempts (below threshold of 5)
        for i in range(3):
            client.post(
                "/api/v1/auth/login",
                data={"username": test_email, "password": "WrongP@ss!!!" + str(i)},
            )

        # Successful login resets counter
        response = client.post(
            "/api/v1/auth/login",
            data={"username": test_email, "password": test_password},
        )
        assert response.status_code == 200

        # Now 5 more failures needed to lock (counter was reset)
        for i in range(4):
            client.post(
                "/api/v1/auth/login",
                data={"username": test_email, "password": "WrongP@ss!!!" + str(i)},
            )

        # 5th failed attempt (not 6th) — should NOT be locked yet
        # (we did 4 failures, need 5 to trigger lockout)
        response = client.post(
            "/api/v1/auth/login",
            data={"username": test_email, "password": test_password},
        )
        assert response.status_code == 200


class TestFirstAdminCreation:
    """Tests for first admin user auto-creation."""

    def test_create_first_admin(self, db_session):
        """First admin is created when no users exist."""
        from app.services.auth_service import AuthService

        service = AuthService(db_session)
        admin = service.create_first_admin()

        assert admin is not None
        assert admin.role == "admin"
        assert admin.email == settings.DEFAULT_ADMIN_EMAIL

    def test_no_admin_created_when_users_exist(self, db_session, registered_user):
        """No admin created when users already exist."""
        from app.services.auth_service import AuthService

        # registered_user fixture already created a user via API
        # But since we clean tables, let's create one directly
        from app.core.security import get_password_hash
        from app.db.models.user import User

        user = User(
            email="existing@example.com",
            hashed_password=get_password_hash("SecureP@ss123!"),
        )
        db_session.add(user)
        db_session.commit()

        service = AuthService(db_session)
        result = service.create_first_admin()
        assert result is None


class TestTokenClaims:
    """Tests for JWT token claim validation edge cases."""

    def test_token_missing_sub_claim(self, client):
        """Token without sub claim returns 401."""
        token = jwt.encode(
            {"type": "access", "role": "user", "jti": str(uuid.uuid4())},
            settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
        )
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401

    def test_token_missing_type_claim(self, client):
        """Token without type claim returns 401."""
        token = jwt.encode(
            {"sub": str(uuid.uuid4()), "role": "user", "jti": str(uuid.uuid4())},
            settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
        )
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401

    def test_token_wrong_type_claim(self, client):
        """Token with type='refresh' used as access returns 401."""
        token = jwt.encode(
            {
                "sub": str(uuid.uuid4()),
                "type": "refresh",
                "role": "user",
                "jti": str(uuid.uuid4()),
            },
            settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
        )
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401

    def test_empty_bearer_token(self, client):
        """Empty Bearer token returns 401."""
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer "},
        )
        assert response.status_code in (401, 403)


class TestAuthServiceDirect:
    """Direct tests for AuthService business logic."""

    def test_register_creates_user_with_hashed_password(self, db_session):
        """Register stores hashed password, not plain text."""
        from app.services.auth_service import AuthService

        service = AuthService(db_session)
        user = service.register(
            email="direct@example.com",
            password="SecureP@ss123!",
            full_name="Direct Test",
        )
        assert user.hashed_password != "SecureP@ss123!"
        assert user.hashed_password.startswith("$pbkdf2-sha256$")

    def test_register_duplicate_raises(self, db_session):
        """Registering duplicate email raises DuplicateEmailError."""
        from app.services.auth_service import AuthService, DuplicateEmailError

        service = AuthService(db_session)
        service.register(email="dupe@example.com", password="SecureP@ss123!")

        with pytest.raises(DuplicateEmailError):
            service.register(email="dupe@example.com", password="AnotherP@ss123!")

    def test_register_weak_password_raises(self, db_session):
        """Registering with weak password raises PasswordPolicyError."""
        from app.services.auth_service import AuthService, PasswordPolicyError

        service = AuthService(db_session)
        with pytest.raises(PasswordPolicyError):
            service.register(email="weak@example.com", password="weak")

    def test_authenticate_returns_user_and_tokens(self, db_session):
        """Successful authentication returns User and TokenResponse."""
        from app.services.auth_service import AuthService

        service = AuthService(db_session)
        service.register(email="auth@example.com", password="SecureP@ss123!")

        user, tokens = service.authenticate(
            email="auth@example.com",
            password="SecureP@ss123!",
        )
        assert user.email == "auth@example.com"
        assert tokens.access_token
        assert tokens.refresh_token
        assert tokens.token_type == "bearer"
        assert tokens.expires_in > 0

    def test_authenticate_wrong_password_raises(self, db_session):
        """Wrong password raises AuthenticationError."""
        from app.services.auth_service import AuthService, AuthenticationError

        service = AuthService(db_session)
        service.register(email="wrong@example.com", password="SecureP@ss123!")

        with pytest.raises(AuthenticationError):
            service.authenticate(email="wrong@example.com", password="WrongP@ss123!")

    def test_authenticate_nonexistent_user_raises(self, db_session):
        """Non-existent user raises AuthenticationError."""
        from app.services.auth_service import AuthService, AuthenticationError

        service = AuthService(db_session)
        with pytest.raises(AuthenticationError):
            service.authenticate(email="ghost@example.com", password="AnyP@ss123!")

    def test_authenticate_stores_ip_and_user_agent(self, db_session):
        """Authentication stores IP and user agent on refresh token."""
        from app.db.models.refresh_token import RefreshToken
        from app.services.auth_service import AuthService

        service = AuthService(db_session)
        service.register(email="audit@example.com", password="SecureP@ss123!")
        _user, _tokens = service.authenticate(
            email="audit@example.com",
            password="SecureP@ss123!",
            ip_address="192.168.1.1",
            user_agent="TestAgent/1.0",
        )

        token = db_session.query(RefreshToken).filter(
            RefreshToken.ip_address == "192.168.1.1"
        ).first()
        assert token is not None
        assert token.user_agent == "TestAgent/1.0"

    def test_lockout_increments_lockout_count(self, db_session):
        """Lockout increments lockout_count for progressive durations."""
        from app.db.models.user import User
        from app.services.auth_service import AccountLockedError, AuthService

        service = AuthService(db_session)
        service.register(email="lockme@example.com", password="SecureP@ss123!")

        # Fail enough times to trigger lockout
        for _ in range(settings.ACCOUNT_LOCKOUT_THRESHOLD):
            try:
                service.authenticate(email="lockme@example.com", password="Wrong123!@#abc")
            except Exception:
                pass

        user = db_session.query(User).filter(User.email == "lockme@example.com").first()
        assert user.lockout_count == 1
        assert user.locked_until is not None

    def test_refresh_token_rotation_revokes_old(self, db_session):
        """Token refresh marks old refresh token as revoked in DB."""
        from app.db.models.refresh_token import RefreshToken
        from app.services.auth_service import AuthService

        service = AuthService(db_session)
        service.register(email="rotate@example.com", password="SecureP@ss123!")
        _user, tokens = service.authenticate(
            email="rotate@example.com", password="SecureP@ss123!"
        )

        # Refresh
        service.refresh_tokens(tokens.refresh_token)

        # Old token should be revoked
        old_token = db_session.query(RefreshToken).filter(
            RefreshToken.revoked_at.isnot(None)
        ).first()
        assert old_token is not None

    def test_refresh_reuse_revokes_all_user_tokens(self, db_session):
        """Reusing a revoked refresh token revokes all user tokens."""
        from app.db.models.refresh_token import RefreshToken
        from app.services.auth_service import AuthenticationError, AuthService

        service = AuthService(db_session)
        service.register(email="reuse@example.com", password="SecureP@ss123!")
        _user, tokens = service.authenticate(
            email="reuse@example.com", password="SecureP@ss123!"
        )

        old_refresh = tokens.refresh_token

        # First refresh succeeds
        new_tokens = service.refresh_tokens(old_refresh)

        # Attempt reuse of old refresh token
        with pytest.raises(AuthenticationError):
            service.refresh_tokens(old_refresh)

        # All tokens for this user should be revoked
        active_tokens = db_session.query(RefreshToken).filter(
            RefreshToken.user_id == _user.id,
            RefreshToken.revoked_at.is_(None),
        ).count()
        assert active_tokens == 0
