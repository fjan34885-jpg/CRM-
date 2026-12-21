import hashlib
import logging
import os
import secrets
import smtplib
import time
from email.message import EmailMessage
from datetime import datetime, timezone

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import JWT_EXPIRES_MINUTES, session_cookie_secure
from .models import (
    AuditLog,
    MfaCredential,
    MfaRecoveryCode,
    Role,
    User,
    UserSession,
)


SESSION_COOKIE = "deepvn_session"
SESSION_COOKIE_PATH = "/"
SESSION_PURPOSE_PENDING_ENROLLMENT = "mfa_enrollment"
SESSION_PURPOSE_PENDING_VERIFICATION = "mfa_verification"
SESSION_PURPOSE_AUTHENTICATED = "authenticated"
password_hasher = PasswordHasher()
logger = logging.getLogger(__name__)


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (InvalidHashError, VerifyMismatchError):
        return False


def _fernet() -> Fernet:
    key = os.getenv("MFA_ENCRYPTION_KEY", "").strip()
    if not key:
        raise RuntimeError("MFA_ENCRYPTION_KEY must be configured for MFA secrets.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("MFA_ENCRYPTION_KEY must be a valid Fernet key.") from exc


def encrypt_mfa_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode("ascii")).decode("ascii")


def decrypt_mfa_secret(encrypted_secret: str) -> str:
    try:
        return _fernet().decrypt(encrypted_secret.encode("ascii")).decode("ascii")
    except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError) as exc:
        raise RuntimeError("Unable to decrypt the stored MFA credential.") from exc


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def create_session(
    session: Session,
    user: User,
    purpose: str,
    request: Request,
) -> str:
    token = secrets.token_urlsafe(32)
    lifetime = (
        10
        if purpose
        in {
            SESSION_PURPOSE_PENDING_ENROLLMENT,
            SESSION_PURPOSE_PENDING_VERIFICATION,
        }
        else JWT_EXPIRES_MINUTES
    )
    client = request.client
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=token_digest(token),
            purpose=purpose,
            session_version=user.session_version,
            expires_at=datetime.fromtimestamp(
                time.time() + lifetime * 60, tz=timezone.utc
            ),
            ip_address=client.host if client else None,
            user_agent=request.headers.get("user-agent", "")[:500],
        )
    )
    session.flush()
    return token


def set_session_cookie(response: Response, token: str, purpose: str) -> None:
    max_age = 10 * 60 if purpose != SESSION_PURPOSE_AUTHENTICATED else JWT_EXPIRES_MINUTES * 60
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        secure=session_cookie_secure(),
        samesite="lax",
        path=SESSION_COOKIE_PATH,
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        path=SESSION_COOKIE_PATH,
        secure=session_cookie_secure(),
        httponly=True,
        samesite="lax",
    )


def request_session(
    session: Session, request: Request, allowed_purposes: set[str]
) -> UserSession:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
        )
    record = session.scalar(
        select(UserSession).where(UserSession.token_hash == token_digest(token))
    )
    now = datetime.now(timezone.utc)
    expires_at = record.expires_at if record is not None else now
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if (
        record is None
        or record.revoked_at is not None
        or expires_at <= now
        or record.purpose not in allowed_purposes
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or expired.",
        )
    user = session.get(User, record.user_id)
    if (
        user is None
        or user.status != "active"
        or record.session_version != user.session_version
    ):
        if record.revoked_at is None:
            record.revoked_at = now
            session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is unavailable.",
        )
    return record


def user_response(session: Session, user: User) -> dict[str, str]:
    role = session.get(Role, user.role_id)
    if role is None:
        raise RuntimeError("The user's assigned role no longer exists.")
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": role.name,
    }


def audit_event(
    session: Session,
    *,
    actor_id: str | None,
    action: str,
    result: str,
    request: Request,
) -> None:
    client = request.client
    session.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            module="authentication",
            result=result,
            ip_address=client.host if client else None,
            request_id=request.headers.get("x-request-id", "")[:64] or None,
        )
    )


def matched_totp_step(secret: str, code: str) -> int | None:
    totp = pyotp.TOTP(secret)
    current_step = int(time.time() // totp.interval)
    for step in (current_step + 1, current_step, current_step - 1):
        if step >= 0 and secrets.compare_digest(totp.at(step * totp.interval), code):
            return step
    return None


def generate_recovery_codes() -> list[str]:
    return [secrets.token_urlsafe(12) for _ in range(10)]


def verify_recovery_code(
    session: Session, credential: MfaCredential, supplied_code: str
) -> bool:
    unused_codes = session.scalars(
        select(MfaRecoveryCode).where(
            MfaRecoveryCode.credential_id == credential.id,
            MfaRecoveryCode.used_at.is_(None),
        )
    )
    for recovery_code in unused_codes:
        try:
            matches = password_hasher.verify(recovery_code.code_hash, supplied_code)
        except (InvalidHashError, VerifyMismatchError):
            matches = False
        if matches:
            recovery_code.used_at = datetime.now(timezone.utc)
            return True
    return False


def store_recovery_codes(
    session: Session, credential: MfaCredential, codes: list[str]
) -> None:
    for code in codes:
        session.add(
            MfaRecoveryCode(
                credential_id=credential.id,
                code_hash=hash_password(code),
            )
        )


def require_strong_password(password: str) -> None:
    if (
        len(password) < 12
        or not any(character.isdigit() for character in password)
        or not any(character.isalpha() for character in password)
    ):
        raise HTTPException(
            status_code=422,
            detail="Use at least 12 characters and include letters and a number.",
        )


def send_password_reset_email(email: str, token: str) -> None:
    host = os.getenv("SMTP_HOST", "").strip()
    sender = os.getenv("SMTP_FROM_EMAIL", "").strip()
    if not host or not sender:
        raise HTTPException(
            status_code=503,
            detail="Password reset email is unavailable until SMTP is configured.",
        )

    port = int(os.getenv("SMTP_PORT", "587"))
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    application_url = os.getenv("APPLICATION_URL", "http://localhost:5173").rstrip("/")
    reset_link = f"{application_url}/reset-password?token={token}"
    message = EmailMessage()
    message["Subject"] = "Reset your DeepVision CRM password"
    message["From"] = sender
    message["To"] = email
    message.set_content(
        "A password reset was requested for your DeepVision CRM account.\n\n"
        f"Use this link within 30 minutes: {reset_link}\n\n"
        "If you did not request this, you can ignore this message."
    )

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=10) as smtp:
                if username:
                    smtp.login(username, password)
                smtp.send_message(message)
        else:
            with smtplib.SMTP(host, port, timeout=10) as smtp:
                smtp.ehlo()
                if os.getenv("SMTP_STARTTLS", "true").strip().lower() == "true":
                    smtp.starttls()
                    smtp.ehlo()
                if username:
                    smtp.login(username, password)
                smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        logger.error("Password reset email delivery failed.", exc_info=exc)
        raise HTTPException(
            status_code=503,
            detail="Password reset email could not be delivered.",
        ) from exc
