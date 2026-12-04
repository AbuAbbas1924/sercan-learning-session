"""Request checks using an isolated test key and mocked PostgreSQL and Redis."""

import asyncio
import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch

# These settings belong only to this test process; no real .env is loaded.
os.environ["JWT_KEY"] = "test-only-key-for-authentication-checks-1234567890"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://test:test@localhost/test"
os.environ["REDIS_URL"] = "redis://localhost:6379/0"

import jwt
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError
from sqlalchemy.exc import IntegrityError

import security
from main import app
from models import User
from session import get_session


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.user = User(
            id=1,
            email="learner@example.com",
            password_hash=asyncio.run(security.hash_password("practice-password")),
            created_at=datetime.now(UTC),
        )
        self.session = Mock()
        self.session.get = AsyncMock(return_value=self.user)
        self.result = Mock()
        self.result.scalar_one_or_none.return_value = self.user
        self.session.execute = AsyncMock(return_value=self.result)
        self.session.commit = AsyncMock()
        self.session.rollback = AsyncMock()
        self.session.refresh = AsyncMock()

        async def fake_session():
            yield self.session

        # Simulate Redis reads and writes so tests can run without the container.
        self.redis_set = self.enterContext(patch.object(security.redis, "set", new_callable=AsyncMock))
        self.redis_get = self.enterContext(patch.object(security.redis, "get", new_callable=AsyncMock))
        self.redis_get.return_value = str(self.user.id)
        app.dependency_overrides[get_session] = fake_session
        self.addCleanup(app.dependency_overrides.pop, get_session)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def headers(self, **claims):
        payload = {
            "user_id": 1,
            "jti": "test-session",
            "exp": datetime.now(UTC) + timedelta(minutes=2),
        }
        payload.update(claims)
        token = jwt.encode(payload, security.JWT_KEY, algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    def test_current_user_and_public_response(self):
        response = self.client.get("/auth/me", headers=self.headers())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], 1)
        self.assertNotIn("password_hash", response.json())

    def test_missing_token(self):
        self.assertEqual(self.client.get("/auth/me").status_code, 401)

    def test_expired_token(self):
        response = self.client.get(
            "/auth/me", headers=self.headers(exp=datetime.now(UTC) - timedelta(seconds=1))
        )
        self.assertEqual(response.status_code, 401)

    def test_wrong_signing_key(self):
        token = jwt.encode(
            {
                "user_id": 1,
                "jti": "test-session",
                "exp": datetime.now(UTC) + timedelta(minutes=2),
            },
            "different-test-only-signing-key-1234567890",
            algorithm="HS256",
        )
        response = self.client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 401)

    def test_missing_expiration(self):
        token = jwt.encode(
            {"user_id": 1, "jti": "test-session"}, security.JWT_KEY, algorithm="HS256"
        )
        response = self.client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 401)

    def test_invalid_user_id(self):
        response = self.client.get("/auth/me", headers=self.headers(user_id="1"))
        self.assertEqual(response.status_code, 401)

    def test_deleted_user(self):
        self.session.get.return_value = None
        self.assertEqual(self.client.get("/auth/me", headers=self.headers()).status_code, 401)

    def test_login_issues_verifiable_token(self):
        response = self.client.post(
            "/auth/login", json={"email": self.user.email, "password": "practice-password"}
        )
        self.assertEqual(response.status_code, 200)
        payload = asyncio.run(security.verify_token(response.json()["access_token"]))
        self.assertEqual(payload["user_id"], self.user.id)
        self.assertIn("iat", payload)
        self.assertEqual(payload["exp"] - payload["iat"], security.SESSION_SECONDS)
        self.redis_set.assert_awaited_once_with(
            f"session:{payload['jti']}", str(self.user.id), exat=payload["exp"]
        )

    def test_missing_redis_session_rejects_valid_token(self):
        self.redis_get.return_value = None
        response = self.client.get("/auth/me", headers=self.headers())
        self.assertEqual(response.status_code, 401)
        self.redis_get.assert_awaited_once_with("session:test-session")
        self.session.get.assert_not_awaited()

    def test_redis_unavailable_returns_service_unavailable(self):
        self.redis_get.side_effect = ConnectionError("Redis unavailable")
        response = self.client.get("/auth/me", headers=self.headers())
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Session store unavailable"})

    def test_wrong_password_and_unknown_email(self):
        for known_user in (self.user, None):
            with self.subTest(known_user=known_user is not None):
                self.result.scalar_one_or_none.return_value = known_user
                response = self.client.post(
                    "/auth/login", json={"email": self.user.email, "password": "wrong"}
                )
                self.assertEqual(response.status_code, 401)

    def test_input_validation(self):
        for endpoint in ("/auth/login", "/auth/register"):
            for data in (
                {"email": "invalid", "password": "practice-password"},
                {"email": self.user.email, "password": ""},
            ):
                with self.subTest(endpoint=endpoint, data=data):
                    self.assertEqual(self.client.post(endpoint, json=data).status_code, 422)

    def test_duplicate_registration_rolls_back(self):
        original_error = Exception("test unique violation")
        original_error.sqlstate = "23505"
        self.session.commit.side_effect = IntegrityError("insert", {}, original_error)
        response = self.client.post(
            "/auth/register", json={"email": self.user.email, "password": "practice-password"}
        )
        self.assertEqual(response.status_code, 409)
        self.session.rollback.assert_awaited_once()

    def test_registration_returns_public_fields(self):
        async def refresh(user):
            user.id = 2
            user.created_at = datetime.now(UTC)

        self.session.refresh.side_effect = refresh
        response = self.client.post(
            "/auth/register", json={"email": self.user.email, "password": "practice-password"}
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["id"], 2)
        self.assertNotIn("password_hash", response.json())
        stored_user = self.session.add.call_args.args[0]
        self.assertTrue(asyncio.run(security.verify_password("practice-password", stored_user.password_hash)))

    def test_database_health_success_and_failure(self):
        self.result.scalar_one.return_value = 1
        self.assertEqual(self.client.get("/test-db").json(), {"database_ok": True})
        self.session.execute.side_effect = OSError("test database unavailable")
        with self.assertLogs("main", level="ERROR"):
            response = self.client.get("/test-db")
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
