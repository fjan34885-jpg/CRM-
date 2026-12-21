import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from fastapi import HTTPException, status

from .config import JWT_EXPIRES_MINUTES, JWT_SECRET


PBKDF2_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, iterations, salt_hex, digest_hex = encoded.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def create_token(
    user_id: str, purpose: str = "access", session_version: int = 0
) -> str:
    now = int(time.time())
    payload = {
        "sub": user_id,
        "purpose": purpose,
        "ver": session_version,
        "iat": now,
        "exp": now + (JWT_EXPIRES_MINUTES * 60 if purpose == "access" else 600),
    }
    header = _b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = _b64encode(json.dumps(payload).encode())
    signature = hmac.new(
        JWT_SECRET.encode(), f"{header}.{body}".encode(), hashlib.sha256
    ).digest()
    return f"{header}.{body}.{_b64encode(signature)}"


def decode_token(token: str, expected_purpose: str = "access") -> dict[str, Any]:
    try:
        header, body, signature = token.split(".")
        signed = f"{header}.{body}".encode()
        expected = hmac.new(JWT_SECRET.encode(), signed, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _b64decode(signature)):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64decode(body))
        if (
            payload.get("purpose") != expected_purpose
            or int(payload.get("exp", 0)) < int(time.time())
        ):
            raise ValueError("Expired or incorrect token")
        return payload
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def require_strong_password(password: str) -> str:
    if len(password) < 12 or not any(char.isdigit() for char in password):
        raise HTTPException(
            status_code=422,
            detail="Use at least 12 characters and include at least one number.",
        )
    return password
