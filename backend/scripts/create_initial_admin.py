import getpass
import sys
from pathlib import Path

from pydantic import TypeAdapter, EmailStr, ValidationError
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import SessionLocal
from app.models import AuditLog, Role, User
from app.permissions import seed_default_rbac
from app.workforce_security import hash_password, require_strong_password


def main() -> None:
    if SessionLocal is None:
        raise RuntimeError("Set DATABASE_URL in backend/.env before provisioning an admin.")

    email_adapter = TypeAdapter(EmailStr)
    with SessionLocal() as session:
        seed_default_rbac(session)
        admin_role = session.scalar(select(Role).where(Role.name == "admin"))
        if admin_role is None:
            raise RuntimeError("The default admin role could not be initialized.")
        if session.scalar(select(User.id).where(User.role_id == admin_role.id)):
            raise SystemExit("An admin account already exists; refusing to create another bootstrap admin.")

        name = input("Admin full name: ").strip()
        email = input("Admin email: ").strip().lower()
        try:
            email = str(email_adapter.validate_python(email))
        except ValidationError as exc:
            raise SystemExit("Enter a valid email address.") from exc
        password = getpass.getpass("Admin password (minimum 12 characters): ")
        confirmation = getpass.getpass("Confirm admin password: ")
        if password != confirmation:
            raise SystemExit("Passwords do not match.")
        require_strong_password(password)

        if session.scalar(select(User.id).where(User.email == email)):
            raise SystemExit("An account with this email already exists.")

        admin = User(
            name=name,
            email=email,
            password_hash=hash_password(password),
            role_id=admin_role.id,
            status="active",
        )
        session.add(admin)
        session.flush()
        session.add(
            AuditLog(
                actor_id=admin.id,
                action="initial_admin_provisioned",
                module="authentication",
                record_id=admin.id,
                result="success",
            )
        )
        session.commit()

    print("Initial admin created. Sign in through the workforce auth API to enroll mandatory MFA.")


if __name__ == "__main__":
    main()
