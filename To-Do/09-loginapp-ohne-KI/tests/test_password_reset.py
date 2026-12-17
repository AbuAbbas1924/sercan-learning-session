"""Run against local Docker services with uv run python tests/test_password_reset.py.

Creates one disposable auth3 account and one RustMail message per run.
"""

import json
import os
import re
import time
import unittest
from uuid import uuid4

import httpx


# Mailpit (previous setup)
# def read_reset_token(inbox: httpx.Client, email: str) -> str:
#     for _ in range(25):
#         messages = inbox.get("/api/v1/messages").json()["messages"]
#         for message in messages:
#             if message["To"][0]["Address"] == email:
#                 body = inbox.get(f"/api/v1/message/{message['ID']}").json()["Text"]
#                 return re.search(r"(?m)^[\w-]{43}\r?$", body)[0].strip()
#         time.sleep(0.2)
#     raise AssertionError("Reset email did not arrive in Mailpit")


def read_reset_token(inbox: httpx.Client, email: str) -> str:
    for _ in range(25):
        response = inbox.get("/api/v1/messages")
        response.raise_for_status()
        for message in response.json()["messages"]:
            if message["subject"] != "Reset your password":
                continue
            recipients = message["recipients"]
            if isinstance(recipients, str):
                recipients = json.loads(recipients)
            if email not in recipients:
                continue

            detail = inbox.get(f"/api/v1/messages/{message['id']}")
            detail.raise_for_status()
            body = detail.json()["text_body"]
            match = re.search(r"(?m)^[\w-]{43}\r?$", body)
            if not match:
                raise AssertionError("Reset email contains no valid token")
            return match.group().strip()
        time.sleep(0.2)
    raise AssertionError("Reset email did not arrive in RustMail")


@unittest.skipUnless(__name__ == "__main__", "Requires the local Docker stack")
class PasswordResetTest(unittest.TestCase):
    def test_password_reset(self):
        api_port = os.getenv("FA_PORT", "8000")
        mail_port = os.getenv("MAIL_PORT", "8025")
        api = httpx.Client(base_url=f"http://127.0.0.1:{api_port}/auth3/", trust_env=False)
        inbox = httpx.Client(base_url=f"http://127.0.0.1:{mail_port}", trust_env=False)
        self.addCleanup(api.close)
        self.addCleanup(inbox.close)

        email = f"reset-{uuid4().hex}@example.com"
        account = {"email": email, "password": "old-test-password"}
        unknown = api.post("forgot-password", json={"email": email})
        self.assertEqual(unknown.status_code, 202)
        self.assertEqual(api.post("register", json=account).status_code, 201)
        login = api.post("login", json=account).json()
        headers = {"Authorization": f"Bearer {login['access_token']}"}
        self.assertEqual(api.get("me", headers=headers).status_code, 200)

        request = api.post("forgot-password", json={"email": email})
        self.assertEqual(request.status_code, 202)
        self.assertEqual(request.json(), unknown.json())
        token = read_reset_token(inbox, email)
        reset = {"token": token, "new_password": "new-test-password"}
        self.assertEqual(api.post("reset-password", json=reset).status_code, 200)
        self.assertEqual(api.post("reset-password", json=reset).status_code, 400)
        self.assertEqual(api.get("me", headers=headers).status_code, 401)
        self.assertEqual(api.post("login", json=account).status_code, 401)
        account["password"] = reset["new_password"]
        self.assertEqual(api.post("login", json=account).status_code, 200)


if __name__ == "__main__":
    unittest.main()
