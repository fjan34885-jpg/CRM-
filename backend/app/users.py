from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from .dependencies import record_activity, require_admin
from .schemas import EmployeeCreate, EmployeeStatus
from .security import hash_password, require_strong_password
from .storage import PENDING_SECRETS, USERS, make_id, safe_user


router = APIRouter(prefix="/api/users", tags=["Users and roles"])


@router.get("")
def list_users(admin: Annotated[dict, Depends(require_admin)]) -> list[dict]:
    return sorted(
        [safe_user(user) for user in USERS.values()],
        key=lambda user: (user["role"] != "Administrator", user["name"].casefold()),
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate, admin: Annotated[dict, Depends(require_admin)]
) -> dict:
    if any(user["email"] == payload.email for user in USERS.values()):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    require_strong_password(payload.password)
    user_id = make_id("usr")
    user = {
        "id": user_id,
        "name": payload.name.strip(),
        "email": payload.email,
        "role": "Employee",
        "active": True,
        "session_version": 0,
        "password_hash": hash_password(payload.password),
        "totp_secret": None,
        "pending_totp_secret": None,
    }
    USERS[user_id] = user
    record_activity(admin, "created", "employee", user_id, f"Created employee account for {user['name']}")
    return safe_user(user)


@router.patch("/{user_id}")
def update_employee_status(
    user_id: str,
    payload: EmployeeStatus,
    admin: Annotated[dict, Depends(require_admin)],
) -> dict:
    user = USERS.get(user_id)
    if not user or user["role"] != "Employee":
        raise HTTPException(status_code=404, detail="Employee account not found.")
    user["active"] = payload.active
    user["session_version"] = user.get("session_version", 0) + 1
    record_activity(
        admin,
        "activated" if payload.active else "deactivated",
        "employee",
        user_id,
        f"{'Activated' if payload.active else 'Deactivated'} employee {user['name']}",
    )
    return safe_user(user)


@router.post("/{user_id}/reset-authenticator")
def reset_authenticator(
    user_id: str, admin: Annotated[dict, Depends(require_admin)]
) -> dict[str, str]:
    user = USERS.get(user_id)
    if not user or user["role"] != "Employee":
        raise HTTPException(status_code=404, detail="Employee account not found.")
    user["totp_secret"] = None
    user["session_version"] = user.get("session_version", 0) + 1
    PENDING_SECRETS.pop(user_id, None)
    record_activity(
        admin,
        "reset",
        "authenticator",
        user_id,
        f"Reset authenticator enrollment for {user['name']}",
    )
    return {"message": "Authenticator reset. The employee must enroll again at next sign-in."}
