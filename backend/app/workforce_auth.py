import io
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

import pyotp
import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import PlainTextResponse, StreamingResponse
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .config import CORS_ORIGINS
from .database import get_db
from .models import (
    MfaCredential,
    PasswordResetToken,
    Role,
    User,
    UserSession,
)
from .rate_limit import limiter
from .workforce_dependencies import get_workforce_user
from .workforce_schemas import (
    MfaCode,
    PasswordResetComplete,
    PasswordResetRequest,
    WorkforceLogin,
    WorkforcePasswordChange,
)
from .workforce_security import (
    SESSION_PURPOSE_AUTHENTICATED,
    SESSION_PURPOSE_PENDING_ENROLLMENT,
    SESSION_PURPOSE_PENDING_VERIFICATION,
    audit_event,
    create_session,
    decrypt_mfa_secret,
    encrypt_mfa_secret,
    generate_recovery_codes,
    hash_password,
    matched_totp_step,
    require_strong_password,
    request_session,
    set_session_cookie,
    store_recovery_codes,
    token_digest,
    user_response,
    verify_password,
    verify_recovery_code,
    clear_session_cookie,
    send_password_reset_email,
    SESSION_COOKIE,
)


router = APIRouter(prefix="/api/workforce/auth", tags=["Workforce authentication"])


def _check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in CORS_ORIGINS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Request origin is not allowed.",
        )


def _pending_session(
    request: Request,
    session: Session,
) -> tuple[UserSession, User]:
    auth_session = request_session(
        session,
        request,
        {
            SESSION_PURPOSE_PENDING_ENROLLMENT,
            SESSION_PURPOSE_PENDING_VERIFICATION,
        },
    )
    user = session.get(User, auth_session.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Account is unavailable.")
    return auth_session, user


@router.post("/login")
@limiter.limit("5/minute")
def login(
    request: Request,
    response: Response,
    payload: WorkforceLogin,
    session: Annotated[Session, Depends(get_db)],
) -> dict:
    _check_origin(request)
    user = session.scalar(
        select(User).where(func.lower(User.email) == payload.email)
    )
    if (
        user is None
        or user.status != "active"
        or not verify_password(payload.password, user.password_hash)
    ):
        audit_event(
            session,
            actor_id=user.id if user else None,
            action="login_failed",
            result="failure",
            request=request,
        )
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
        )

    role = session.get(Role, user.role_id)
    if role is None or role.name != payload.role:
        audit_event(
            session,
            actor_id=user.id,
            action="login_role_mismatch",
            result="failure",
            request=request,
        )
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account does not have the selected role.",
        )

    credential = session.scalar(
        select(MfaCredential).where(MfaCredential.user_id == user.id)
    )
    if credential is None:
        credential = MfaCredential(
            user_id=user.id,
            encrypted_secret=encrypt_mfa_secret(pyotp.random_base32()),
        )
        session.add(credential)
        purpose = SESSION_PURPOSE_PENDING_ENROLLMENT
    elif credential.enabled_at is None:
        purpose = SESSION_PURPOSE_PENDING_ENROLLMENT
    else:
        purpose = SESSION_PURPOSE_PENDING_VERIFICATION

    token = create_session(session, user, purpose, request)
    audit_event(
        session,
        actor_id=user.id,
        action="mfa_challenge_started",
        result="success",
        request=request,
    )
    session.commit()
    set_session_cookie(response, token, purpose)
    return {
        "mfa_required": True,
        "enrollment_required": purpose == SESSION_PURPOSE_PENDING_ENROLLMENT,
        "user": user_response(session, user),
    }


@router.get("/enroll/qr")
def enrollment_qr(
    request: Request,
    session: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    _check_origin(request)
    auth_session, user = _pending_session(request, session)
    if auth_session.purpose != SESSION_PURPOSE_PENDING_ENROLLMENT:
        raise HTTPException(status_code=403, detail="MFA enrollment is not active.")
    credential = session.scalar(
        select(MfaCredential).where(MfaCredential.user_id == user.id)
    )
    if credential is None or credential.enabled_at is not None:
        raise HTTPException(status_code=409, detail="MFA enrollment is unavailable.")
    secret = decrypt_mfa_secret(credential.encrypted_secret)
    uri = pyotp.TOTP(secret).provisioning_uri(
        name=user.email,
        issuer_name="DeepVision CRM",
    )
    image = qrcode.make(uri)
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
    request: Request,
    session: Annotated[Session, Depends(get_db)],
) -> PlainTextResponse:
    _check_origin(request)
    auth_session, user = _pending_session(request, session)
    if auth_session.purpose != SESSION_PURPOSE_PENDING_ENROLLMENT:
        raise HTTPException(status_code=403, detail="MFA enrollment is not active.")
    credential = session.scalar(
        select(MfaCredential).where(MfaCredential.user_id == user.id)
    )
    if credential is None or credential.enabled_at is not None:
        raise HTTPException(status_code=409, detail="MFA enrollment is unavailable.")
    return PlainTextResponse(
        decrypt_mfa_secret(credential.encrypted_secret),
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


@router.post("/verify")
@limiter.limit("5/minute")
def verify_mfa(
    request: Request,
    response: Response,
    payload: MfaCode,
    session: Annotated[Session, Depends(get_db)],
) -> dict:
    _check_origin(request)
    pending, user = _pending_session(request, session)
    credential = session.scalar(
        select(MfaCredential).where(MfaCredential.user_id == user.id)
    )
    if credential is None:
        raise HTTPException(status_code=409, detail="MFA enrollment must be started again.")
    pending = session.scalar(
        select(UserSession)
        .where(UserSession.id == pending.id)
        .with_for_update()
    )
    credential = session.scalar(
        select(MfaCredential)
        .where(MfaCredential.id == credential.id)
        .with_for_update()
    )
    if pending is None or credential is None:
        raise HTTPException(status_code=401, detail="MFA challenge is unavailable.")

    code = payload.code.strip()
    is_enrollment = pending.purpose == SESSION_PURPOSE_PENDING_ENROLLMENT
    recovery_used = False
    step = None
    if len(code) == 6 and code.isdigit():
        secret = decrypt_mfa_secret(credential.encrypted_secret)
        step = matched_totp_step(secret, code)
        if step is not None and credential.last_used_step is not None:
            if step <= credential.last_used_step:
                step = None
    elif not is_enrollment and credential.enabled_at is not None:
        recovery_used = verify_recovery_code(session, credential, code)

    if step is None and not recovery_used:
        audit_event(
            session,
            actor_id=user.id,
            action="mfa_verification_failed",
            result="failure",
            request=request,
        )
        session.commit()
        raise HTTPException(status_code=401, detail="Verification code is invalid.")

    recovery_codes: list[str] = []
    now = datetime.now(timezone.utc)
    if is_enrollment:
        if credential.enabled_at is not None:
            raise HTTPException(status_code=409, detail="MFA enrollment is already complete.")
        credential.enabled_at = now
        recovery_codes = generate_recovery_codes()
        store_recovery_codes(session, credential, recovery_codes)
    elif credential.enabled_at is None:
        raise HTTPException(status_code=409, detail="MFA enrollment must be completed.")
    if step is not None:
        credential.last_used_step = step

    pending.revoked_at = now
    token = create_session(
        session, user, SESSION_PURPOSE_AUTHENTICATED, request
    )
    audit_event(
        session,
        actor_id=user.id,
        action="mfa_enrolled" if is_enrollment else "login_verified",
        result="success",
        request=request,
    )
    session.commit()
    set_session_cookie(response, token, SESSION_PURPOSE_AUTHENTICATED)
    return {
        "authenticated": True,
        "user": user_response(session, user),
        "recovery_codes": recovery_codes,
    }


@router.get("/me")
def me(
    request: Request,
    session: Annotated[Session, Depends(get_db)],
) -> dict:
    auth_session = request_session(
        session, request, {SESSION_PURPOSE_AUTHENTICATED}
    )
    user = session.get(User, auth_session.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Account is unavailable.")
    return user_response(session, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
) -> Response:
    _check_origin(request)
    _check_origin(request)
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        record = session.scalar(
            select(UserSession).where(UserSession.token_hash == token_digest(token))
        )
        if record is not None and record.revoked_at is None:
            record.revoked_at = datetime.now(timezone.utc)
            audit_event(
                session,
                actor_id=record.user_id,
                action="logout",
                result="success",
                request=request,
            )
            session.commit()
    clear_session_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/password-reset/request")
@limiter.limit("3/hour")
def request_password_reset(
    request: Request,
    payload: PasswordResetRequest,
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    _check_origin(request)
    if not os.getenv("SMTP_HOST", "").strip() or not os.getenv(
        "SMTP_FROM_EMAIL", ""
    ).strip():
        raise HTTPException(
            status_code=503,
            detail="Password reset email is unavailable until SMTP is configured.",
        )

    user = session.scalar(
        select(User).where(func.lower(User.email) == payload.email)
    )
    if user is not None and user.status == "active":
        now = datetime.now(timezone.utc)
        session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        token = secrets.token_urlsafe(32)
        reset_record = PasswordResetToken(
            user_id=user.id,
            token_hash=token_digest(token),
            expires_at=now + timedelta(minutes=30),
        )
        session.add(reset_record)
        audit_event(
            session,
            actor_id=user.id,
            action="password_reset_requested",
            result="success",
            request=request,
        )
        session.commit()
        try:
            send_password_reset_email(user.email, token)
        except HTTPException:
            reset_record.used_at = datetime.now(timezone.utc)
            session.commit()
            raise
    return {"message": "If the account exists, reset instructions were sent."}


@router.post("/password-reset/complete")
@limiter.limit("5/minute")
def complete_password_reset(
    request: Request,
    payload: PasswordResetComplete,
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    _check_origin(request)
    now = datetime.now(timezone.utc)
    reset_record = session.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_digest(payload.token))
        .with_for_update()
    )
    expires_at = reset_record.expires_at if reset_record is not None else now
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if (
        reset_record is None
        or reset_record.used_at is not None
        or expires_at <= now
    ):
        raise HTTPException(status_code=400, detail="Password reset link is invalid or expired.")

    user = session.get(User, reset_record.user_id)
    if user is None or user.status != "active":
        raise HTTPException(status_code=400, detail="Password reset link is invalid or expired.")
    require_strong_password(payload.new_password)
    user.password_hash = hash_password(payload.new_password)
    user.session_version += 1
    reset_record.used_at = now
    session.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    audit_event(
        session,
        actor_id=user.id,
        action="password_reset_completed",
        result="success",
        request=request,
    )
    session.commit()
    return {"message": "Password reset successfully. Sign in and verify MFA to continue."}


@router.post("/password")
def change_password(
    request: Request,
    response: Response,
    payload: WorkforcePasswordChange,
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    _check_origin(request)
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Current password is incorrect.")
    require_strong_password(payload.new_password)
    credential = session.scalar(
        select(MfaCredential)
        .where(MfaCredential.user_id == user.id)
        .with_for_update()
    )
    if credential is None or credential.enabled_at is None:
        raise HTTPException(status_code=403, detail="MFA enrollment is required.")

    code = payload.code.strip()
    step = None
    if len(code) == 6 and code.isdigit():
        step = matched_totp_step(
            decrypt_mfa_secret(credential.encrypted_secret), code
        )
        if step is not None and credential.last_used_step is not None:
            if step <= credential.last_used_step:
                step = None
        if step is None:
            raise HTTPException(status_code=401, detail="Authenticator code is invalid.")
        credential.last_used_step = step
    elif not verify_recovery_code(session, credential, code):
        raise HTTPException(status_code=401, detail="Recovery code is invalid.")

    now = datetime.now(timezone.utc)
    user.password_hash = hash_password(payload.new_password)
    user.session_version += 1
    session.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    token = create_session(
        session, user, SESSION_PURPOSE_AUTHENTICATED, request
    )
    audit_event(
        session,
        actor_id=user.id,
        action="password_changed",
        result="success",
        request=request,
    )
    session.commit()
    set_session_cookie(response, token, SESSION_PURPOSE_AUTHENTICATED)
    return {"message": "Password updated. Other active sessions have been revoked."}
