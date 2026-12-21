import io
import secrets
from typing import Annotated

import pyotp
import qrcode
from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import PlainTextResponse, StreamingResponse

from .dependencies import (
    get_current_user,
    get_enrollment_user,
    get_verification_user,
    record_activity,
)
from .schemas import (
    LoginRequest,
    PasswordChange,
    ProfileUpdate,
    TotpRequest,
)
from .security import create_token, hash_password, require_strong_password, verify_password
from .storage import PENDING_SECRETS, USERS, authenticator_uri, safe_user


router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login")
def login(payload: LoginRequest) -> dict:
    user = next(
        (candidate for candidate in USERS.values() if candidate["email"] == payload.email),
        None,
    )
    if not user or not user["active"] or not verify_password(
        payload.password, user["password_hash"]
    ):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    if payload.role is not None and user["role"] != payload.role:
        raise HTTPException(status_code=403, detail="This account does not have the selected role.")

    enrollment_required = not user["totp_secret"]
    if enrollment_required:
        PENDING_SECRETS.setdefault(user["id"], pyotp.random_base32())
    return {
        "enrollment_required": enrollment_required,
        "verification_required": not enrollment_required,
        "enrollment_token": (
            create_token(
                user["id"],
                purpose="enroll",
                session_version=user.get("session_version", 0),
            )
            if enrollment_required
            else None
        ),
        "verification_token": (
            create_token(
                user["id"],
                purpose="verify",
                session_version=user.get("session_version", 0),
            )
            if not enrollment_required
            else None
        ),
        "user": safe_user(user),
    }


@router.get("/enroll/qr")
def enrollment_qr(
    user: Annotated[dict, Depends(get_enrollment_user)],
) -> StreamingResponse:
    secret = PENDING_SECRETS.get(user["id"])
    if not secret:
        raise HTTPException(status_code=409, detail="Start sign-in to begin enrollment.")
    image = qrcode.make(authenticator_uri(user, secret))
    output = io.BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="image/png",
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


@router.get("/enroll/manual-key", response_class=PlainTextResponse)
def enrollment_manual_key(
    user: Annotated[dict, Depends(get_enrollment_user)],
) -> PlainTextResponse:
    secret = PENDING_SECRETS.get(user["id"])
    if not secret:
        raise HTTPException(status_code=409, detail="Start sign-in to begin enrollment.")
    return PlainTextResponse(
        secret,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


@router.post("/verify")
def verify_totp(
    payload: TotpRequest, user: Annotated[dict, Depends(get_verification_user)]
) -> dict:
    if not pyotp.TOTP(user["totp_secret"]).verify(payload.code, valid_window=1):
        raise HTTPException(status_code=401, detail="That verification code is not valid. Try again.")
    return {
        "access_token": create_token(
            user["id"], session_version=user.get("session_version", 0)
        ),
        "token_type": "bearer",
        "user": safe_user(user),
    }


@router.post("/enroll/verify")
def verify_enrollment(
    payload: TotpRequest, user: Annotated[dict, Depends(get_enrollment_user)]
) -> dict:
    secret = PENDING_SECRETS.get(user["id"])
    if not secret or not pyotp.TOTP(secret).verify(payload.code, valid_window=1):
        raise HTTPException(status_code=401, detail="That verification code is not valid. Try again.")
    first_enrollment = not user["totp_secret"]
    user["totp_secret"] = secret
    user["session_version"] = user.get("session_version", 0) + 1
    PENDING_SECRETS.pop(user["id"], None)
    if first_enrollment:
        record_activity(user, "enabled", "authenticator", user["id"], "Enabled authenticator verification")
    else:
        record_activity(user, "re-enrolled", "authenticator", user["id"], "Re-enrolled authenticator")
    return {
        "access_token": create_token(
            user["id"], session_version=user["session_version"]
        ),
        "token_type": "bearer",
        "user": safe_user(user),
    }


@router.get("/me")
def me(user: Annotated[dict, Depends(get_current_user)]) -> dict:
    return safe_user(user)


@router.patch("/profile")
def update_profile(
    payload: ProfileUpdate, user: Annotated[dict, Depends(get_current_user)]
) -> dict:
    user["name"] = payload.name.strip()
    record_activity(user, "updated", "profile", user["id"], "Updated profile details")
    return safe_user(user)


@router.post("/password")
def change_password(
    payload: PasswordChange, user: Annotated[dict, Depends(get_current_user)]
) -> dict[str, str]:
    if not verify_password(payload.current_password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Current password is incorrect.")
    require_strong_password(payload.new_password)
    if not user["totp_secret"] or not pyotp.TOTP(user["totp_secret"]).verify(
        payload.code, valid_window=1
    ):
        raise HTTPException(status_code=401, detail="Authenticator code is not valid.")
    user["password_hash"] = hash_password(payload.new_password)
    user["session_version"] = user.get("session_version", 0) + 1
    record_activity(user, "changed", "password", user["id"], "Changed account password")
    return {
        "message": "Password updated. Other active sessions have been signed out.",
        "access_token": create_token(
            user["id"], session_version=user["session_version"]
        ),
        "token_type": "bearer",
    }


@router.post("/totp/re-enroll")
def begin_totp_reenrollment(
    payload: TotpRequest, user: Annotated[dict, Depends(get_current_user)]
) -> dict[str, str]:
    if not user["totp_secret"] or not pyotp.TOTP(user["totp_secret"]).verify(
        payload.code, valid_window=1
    ):
        raise HTTPException(status_code=401, detail="Authenticator code is not valid.")
    PENDING_SECRETS[user["id"]] = pyotp.random_base32()
    record_activity(user, "started", "authenticator", user["id"], "Started authenticator re-enrollment")
    return {
        "enrollment_token": create_token(
            user["id"],
            purpose="enroll",
            session_version=user.get("session_version", 0),
        )
    }
