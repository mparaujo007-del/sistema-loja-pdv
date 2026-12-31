"""Password hashing and short-lived access tokens. No embedded credentials."""

import os
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

password_hasher = PasswordHash.recommended()
ALGORITHM = "HS256"
ISSUER = "online-store"


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def get_signing_key() -> str:
    key = os.environ.get("JWT_SECRET", "")
    if len(key.encode("utf-8")) < 32:
        raise RuntimeError("Set JWT_SECRET to a random key of at least 32 bytes.")
    return key


def create_access_token(user_id: int) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "iss": ISSUER,
            "iat": now,
            "exp": now + timedelta(minutes=30),
        },
        get_signing_key(),
        algorithm=ALGORITHM,
    )


def read_access_token(token: str) -> int:
    claims = jwt.decode(
        token,
        get_signing_key(),
        algorithms=[ALGORITHM],
        issuer=ISSUER,
        options={"require": ["sub", "iss", "exp", "iat"]},
    )
    subject = claims["sub"]
    if not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal():
        raise jwt.InvalidTokenError("Invalid user identifier")
    if len(subject) > 19 or not 0 < int(subject) < 2**63:
        raise jwt.InvalidTokenError("Invalid user identifier")
    return int(subject)
