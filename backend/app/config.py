import os
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")

JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_EXPIRES_MINUTES = int(os.getenv("JWT_EXPIRES_MINUTES", "60"))
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]
DEMO_ADMIN_PASSWORD = os.getenv("DEMO_ADMIN_PASSWORD", "AdminDemo!2026")
DEMO_EMPLOYEE_PASSWORD = os.getenv("DEMO_EMPLOYEE_PASSWORD", "EmployeeDemo!2026")


def session_cookie_secure() -> bool:
    environment = os.getenv("APP_ENV", "development").strip().lower() or "development"
    configured = os.getenv("SESSION_COOKIE_SECURE", "false").strip().lower()
    if configured not in {"true", "false"}:
        raise RuntimeError("SESSION_COOKIE_SECURE must be set to 'true' or 'false'.")

    secure = configured == "true"
    if environment not in {"development", "dev", "test"} and not secure:
        raise RuntimeError(
            "SESSION_COOKIE_SECURE=true is required outside development and test."
        )
    return secure
