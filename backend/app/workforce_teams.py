from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import CORS_ORIGINS
from .database import get_db
from .models import AuditLog, Department, Employee, Role, Team, User
from .permissions import has_permission
from .workforce_dependencies import require_permission
from .workforce_schemas import TeamCreate, TeamMembersUpdate, TeamUpdate
from .workforce_scope import role_name


router = APIRouter(prefix="/api/workforce", tags=["Teams"])


def _check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in CORS_ORIGINS:
        raise HTTPException(status_code=403, detail="Request origin is not allowed.")


def _audit(
    request: Request,
    session: Session,
    actor: User,
    action: str,
    team: Team,
    changes: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            module="teams",
            record_id=team.id,
            new_value=changes,
            ip_address=request.client.host if request.client else None,
            request_id=request.headers.get("x-request-id", "")[:64] or None,
            result="success",
        )
    )


def _team_result(session: Session, team: Team) -> dict[str, Any]:
    department = session.get(Department, team.department_id) if team.department_id else None
    lead = session.get(User, team.lead_user_id) if team.lead_user_id else None
    members = session.execute(
        select(Employee.id, Employee.user_id, User.name)
        .join(User, User.id == Employee.user_id)
        .where(Employee.team_id == team.id, Employee.status == "active")
        .order_by(User.name)
    ).all()
    return {
        "id": team.id,
        "name": team.name,
        "description": team.description,
        "department_id": team.department_id,
        "department": department.name if department else None,
        "lead_user_id": team.lead_user_id,
        "lead_name": lead.name if lead else None,
        "is_active": team.is_active,
        "members": [
            {"employee_id": employee_id, "user_id": user_id, "name": name}
            for employee_id, user_id, name in members
        ],
    }


def _validate_lead(session: Session, user_id: str | None) -> None:
    if user_id is None:
        return
    user = session.get(User, user_id)
    team_lead_role = (
        session.scalar(select(Role).where(Role.name == "team_lead"))
        if user is not None
        else None
    )
    employee = (
        session.scalar(select(Employee).where(Employee.user_id == user_id))
        if user is not None
        else None
    )
    if (
        user is None
        or user.status != "active"
        or team_lead_role is None
        or user.role_id != team_lead_role.id
        or employee is None
        or employee.status != "active"
    ):
        raise HTTPException(
            status_code=422,
            detail="Team lead must be an active Team Lead account with an employee profile.",
        )


def _validate_department(session: Session, department_id: str | None) -> None:
    if department_id and session.get(Department, department_id) is None:
        raise HTTPException(status_code=422, detail="Department does not exist.")


@router.get("/teams")
def list_teams(
    actor: Annotated[User, Depends(require_permission("teams:view"))],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    statement = select(Team).where(Team.is_active.is_(True))
    if role_name(session, actor) == "team_lead":
        statement = statement.where(Team.lead_user_id == actor.id)
    elif not has_permission(session, actor.role_id, "teams:manage"):
        raise HTTPException(status_code=403, detail="Team access is not permitted.")
    return [
        _team_result(session, team)
        for team in session.scalars(statement.order_by(Team.name))
    ]


@router.get("/teams/candidates")
def list_team_candidates(
    _: Annotated[User, Depends(require_permission("teams:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    return [
        {
            "employee_id": employee.id,
            "user_id": account.id,
            "name": account.name,
            "email": account.email,
            "role": role.name,
            "department_id": employee.department_id,
        }
        for employee, account, role in session.execute(
            select(Employee, User, Role)
            .join(User, User.id == Employee.user_id)
            .join(Role, Role.id == User.role_id)
            .where(Employee.status == "active", User.status == "active")
            .order_by(User.name)
        )
    ]


@router.post("/teams", status_code=201)
def create_team(
    request: Request,
    payload: TeamCreate,
    actor: Annotated[User, Depends(require_permission("teams:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    _validate_department(session, payload.department_id)
    _validate_lead(session, payload.lead_user_id)
    name = payload.name.strip()
    if session.scalar(
        select(Team.id).where(
            func.lower(Team.name) == name.lower(),
            Team.department_id == payload.department_id,
        )
    ):
        raise HTTPException(status_code=409, detail="This team already exists in the department.")
    team = Team(
        name=name,
        description=payload.description.strip(),
        department_id=payload.department_id,
        lead_user_id=payload.lead_user_id,
    )
    session.add(team)
    session.flush()
    _audit(
        request,
        session,
        actor,
        "team_created",
        team,
        {"name": team.name, "lead_user_id": team.lead_user_id},
    )
    session.commit()
    return _team_result(session, team)


@router.patch("/teams/{team_id}")
def update_team(
    team_id: str,
    request: Request,
    payload: TeamUpdate,
    actor: Annotated[User, Depends(require_permission("teams:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    team = session.get(Team, team_id)
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found.")
    data = payload.model_dump(exclude_unset=True)
    _validate_department(session, data.get("department_id", team.department_id))
    _validate_lead(session, data.get("lead_user_id", team.lead_user_id))
    old_value = {
        "name": team.name,
        "department_id": team.department_id,
        "lead_user_id": team.lead_user_id,
        "is_active": team.is_active,
    }
    for key, value in data.items():
        if key in {"name", "description"} and value is not None:
            value = value.strip()
        setattr(team, key, value)
    _audit(
        request,
        session,
        actor,
        "team_updated",
        team,
        {
            "old": old_value,
            "new": {
                "name": team.name,
                "department_id": team.department_id,
                "lead_user_id": team.lead_user_id,
                "is_active": team.is_active,
            },
        },
    )
    session.commit()
    return _team_result(session, team)


@router.put("/teams/{team_id}/members")
def replace_team_members(
    team_id: str,
    request: Request,
    payload: TeamMembersUpdate,
    actor: Annotated[User, Depends(require_permission("teams:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    team = session.get(Team, team_id)
    if team is None or not team.is_active:
        raise HTTPException(status_code=404, detail="Active team not found.")
    employee_ids = set(payload.employee_ids)
    employees = (
        session.scalars(
            select(Employee).where(
                Employee.id.in_(employee_ids),
                Employee.status == "active",
            )
        ).all()
        if employee_ids
        else []
    )
    if len(employees) != len(employee_ids):
        raise HTTPException(status_code=422, detail="All team members must be active employees.")
    if team.department_id and any(
        employee.department_id != team.department_id for employee in employees
    ):
        raise HTTPException(
            status_code=422,
            detail="Team members must belong to the team's department.",
        )
    previous_ids = list(
        session.scalars(select(Employee.id).where(Employee.team_id == team.id))
    )
    if employee_ids:
        session.query(Employee).filter(
            Employee.team_id == team.id,
            Employee.id.not_in(employee_ids),
        ).update({Employee.team_id: None}, synchronize_session=False)
        session.query(Employee).filter(Employee.id.in_(employee_ids)).update(
            {Employee.team_id: team.id},
            synchronize_session=False,
        )
    else:
        session.query(Employee).filter(Employee.team_id == team.id).update(
            {Employee.team_id: None},
            synchronize_session=False,
        )
    _audit(
        request,
        session,
        actor,
        "team_members_updated",
        team,
        {"previous_employee_ids": previous_ids, "employee_ids": sorted(employee_ids)},
    )
    session.commit()
    return _team_result(session, team)
