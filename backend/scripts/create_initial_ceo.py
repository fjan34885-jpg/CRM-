import getpass
import sys
from pathlib import Path

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import SessionLocal
from app.models import AuditLog, Role, User
from app.permissions import seed_default_rbac
from app.workforce_security import hash_password, require_strong_password


def main() -> None:
    if SessionLocal is None:
        raise RuntimeError("Set DATABASE_URL in backend/.env before provisioning a CEO.")

    email_adapter = TypeAdapter(EmailStr)
    with SessionLocal() as session:
        seed_default_rbac(session)
        admin_role = session.scalar(select(Role).where(Role.name == "admin"))
        ceo_role = session.scalar(select(Role).where(Role.name == "ceo"))
        if admin_role is None or ceo_role is None:
            raise RuntimeError("Default roles could not be initialized.")
        if not session.scalar(select(User.id).where(User.role_id == admin_role.id)):
            raise SystemExit("Create the initial admin first.")
        if session.scalar(select(User.id).where(User.role_id == ceo_role.id)):
            raise SystemExit("A CEO account already exists; refusing to create another bootstrap CEO.")

        name = input("CEO full name: ").strip()
        email = input("CEO email: ").strip().lower()
        try:
            email = str(email_adapter.validate_python(email))
        except ValidationError as exc:
            raise SystemExit("Enter a valid email address.") from exc
        password = getpass.getpass("CEO password (minimum 12 characters): ")
        confirmation = getpass.getpass("Confirm CEO password: ")
        if password != confirmation:
            raise SystemExit("Passwords do not match.")
        require_strong_password(password)
        if session.scalar(select(User.id).where(User.email == email)):
            raise SystemExit("An account with this email already exists.")

        account = User(
            name=name,
            email=email,
            password_hash=hash_password(password),
            role_id=ceo_role.id,
            status="active",
        )
        session.add(account)
        session.flush()
        session.add(
            AuditLog(
                actor_id=account.id,
                action="initial_ceo_provisioned",
                module="authentication",
                record_id=account.id,
                result="success",
            )
        )
        session.commit()

    print("CEO account created. Sign in through the app to enroll mandatory MFA.")


if __name__ == "__main__":
    main()
