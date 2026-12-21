from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .security import decode_token
from .storage import USERS


bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_token(credentials.credentials)
    user = USERS.get(payload["sub"])
    if (
        not user
        or not user["active"]
        or payload.get("ver", 0) != user.get("session_version", 0)
    ):
        raise HTTPException(status_code=401, detail="Account is unavailable.")
    return user


def get_enrollment_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Enrollment session required.")
    payload = decode_token(credentials.credentials, expected_purpose="enroll")
    user = USERS.get(payload["sub"])
    if not user or not user["active"] or payload.get("ver", 0) != user.get("session_version", 0):
        raise HTTPException(status_code=401, detail="Account is unavailable.")
    return user


def get_verification_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Verification session required.")
    payload = decode_token(credentials.credentials, expected_purpose="verify")
    user = USERS.get(payload["sub"])
    if (
        not user
        or not user["active"]
        or not user["totp_secret"]
        or payload.get("ver", 0) != user.get("session_version", 0)
    ):
        raise HTTPException(status_code=401, detail="Account is unavailable.")
    return user


def require_admin(user: Annotated[dict, Depends(get_current_user)]) -> dict:
    if user["role"] != "Administrator":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return user


def record_activity(
    actor: dict, action: str, resource: str, record_id: str, summary: str
) -> None:
    from datetime import datetime, timezone
    from uuid import uuid4

    from .storage import ACTIVITY_LOG

    ACTIVITY_LOG.insert(
        0,
        {
            "id": f"act_{uuid4().hex[:10]}",
            "actor_id": actor["id"],
            "action": action,
            "resource": resource,
            "record_id": record_id,
            "summary": summary,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
