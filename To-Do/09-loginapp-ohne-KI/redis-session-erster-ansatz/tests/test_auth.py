"""Request checks using an isolated test key and a fake database session."""

import asyncio
import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch

# These settings belong only to this test process; no real .env is loaded.
os.environ["JWT_KEY"] = "test-only-key-for-authentication-checks-1234567890"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://test:test@localhost/test"

import jwt
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError
from sqlalchemy.exc import IntegrityError

import security
from models import User
from routing_auth import router
from session import get_session


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.redis = Mock()
        self.redis.set = AsyncMock(return_value=True)
        self.redis.get = AsyncMock(return_value="1")
        redis_patch = patch.object(security, "rds", self.redis)
        redis_patch.start()
        self.addCleanup(redis_patch.stop)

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

        self.fake_session = fake_session
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_session] = fake_session
        self.client = TestClient(app)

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

    def test_missing_or_mismatched_session(self):
        for stored_user_id in (None, "2"):
            with self.subTest(stored_user_id=stored_user_id):
                self.redis.get.return_value = stored_user_id
                response = self.client.get("/auth/me", headers=self.headers())
                self.assertEqual(response.status_code, 401)
        self.session.get.assert_not_awaited()

    def test_session_store_unavailable(self):
        self.redis.get.side_effect = ConnectionError("Redis unavailable")
        self.redis.set.side_effect = ConnectionError("Redis unavailable")
        self.assertEqual(self.client.get("/auth/me", headers=self.headers()).status_code, 503)
        response = self.client.post(
            "/auth/login", json={"email": self.user.email, "password": "practice-password"}
        )
        self.assertEqual(response.status_code, 503)

    def test_expired_token(self):
        response = self.client.get(
            "/auth/me", headers=self.headers(exp=datetime.now(UTC) - timedelta(seconds=1))
        )
        self.assertEqual(response.status_code, 401)

    def test_wrong_signing_key(self):
        token = jwt.encode(
            {"user_id": 1, "exp": datetime.now(UTC) + timedelta(minutes=2)},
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
        self.redis.set.assert_awaited_once_with(
            f"session:{payload['jti']}", str(self.user.id), exat=payload["exp"]
        )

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
        from main import app

        app.dependency_overrides[get_session] = self.fake_session
        try:
            client = TestClient(app)
            self.result.scalar_one.return_value = 1
            self.assertEqual(client.get("/test-db").json(), {"database_ok": True})
            self.session.execute.side_effect = OSError("test database unavailable")
            with self.assertLogs("main", level="ERROR"):
                response = client.get("/test-db")
            self.assertEqual(response.status_code, 503)
        finally:
            app.dependency_overrides.pop(get_session, None)


if __name__ == "__main__":
    unittest.main()
