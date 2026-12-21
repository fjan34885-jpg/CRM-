from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Employee, Role, Team, User


def role_name(session: Session, user: User) -> str:
    role = session.get(Role, user.role_id)
    if role is None:
        raise RuntimeError("The user's assigned role no longer exists.")
    return role.name


def managed_team_ids(session: Session, user: User) -> list[str]:
    return list(
        session.scalars(
            select(Team.id).where(
                Team.lead_user_id == user.id,
                Team.is_active.is_(True),
            )
        )
    )


def managed_employee_ids(session: Session, user: User) -> list[str]:
    team_ids = managed_team_ids(session, user)
    if not team_ids:
        return []
    return list(
        session.scalars(
            select(Employee.id).where(
                Employee.team_id.in_(team_ids),
                Employee.status == "active",
            )
        )
    )


def managed_user_ids(session: Session, user: User) -> list[str]:
    employee_ids = managed_employee_ids(session, user)
    if not employee_ids:
        return []
    return list(
        session.scalars(
            select(Employee.user_id).where(Employee.id.in_(employee_ids))
        )
    )


def can_manage_employee(session: Session, user: User, employee: Employee) -> bool:
    if role_name(session, user) != "team_lead":
        return False
    return employee.team_id in managed_team_ids(session, user)
