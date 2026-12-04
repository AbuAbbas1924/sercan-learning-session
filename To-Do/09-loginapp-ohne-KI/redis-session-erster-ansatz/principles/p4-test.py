from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher

# --- PASSWORD-HASH ---
hasher = PasswordHasher()

password = "my-test-password"
password_hash = hasher.hash(password)

print(password_hash)
print(hasher.verify(password_hash, "my-test-password"))
# print(hasher.verify(password_hash, "wrong-password"))


# --- JWT ---
JWT_KEY = "demo-only-secret-key-at-least-32-bytes-long"

payload = {
    "user_id": 1,
    "exp": datetime.now(UTC) + timedelta(seconds=30),
}

token = jwt.encode(payload, JWT_KEY, algorithm="HS256")
print("Token:", token)

decoded = jwt.decode(token, JWT_KEY, algorithms=["HS256"])
print("Verified payload:", decoded)