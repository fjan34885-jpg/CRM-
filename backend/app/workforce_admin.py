from datetime import date
from typing import Annotated, Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import CORS_ORIGINS
from .database import get_db
from .models import (
    AuditLog,
    CompanySetting,
    Department,
    Designation,
    Permission,
    Role,
    WorkSchedule,
    User,
    role_permissions,
)
from .permissions import ROLE_PERMISSION_MATRIX
from .workforce_dependencies import get_workforce_user, require_permission
from .workforce_schemas import (
    CompanySettingsUpdate,
    DepartmentCreate,
    DesignationCreate,
    RolePermissionsUpdate,
    WorkScheduleCreate,
)


router = APIRouter(prefix="/api/workforce", tags=["Settings and audit logs"])


def _check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in CORS_ORIGINS:
        raise HTTPException(status_code=403, detail="Request origin is not allowed.")


@router.get("/departments")
def list_departments(
    _: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    return [
        {
            "id": item.id,
            "name": item.name,
            "description": item.description,
            "is_active": item.is_active,
        }
        for item in session.scalars(
            select(Department).where(Department.is_active.is_(True)).order_by(Department.name)
        )
    ]


@router.post("/departments", status_code=201)
def create_department(
    request: Request,
    payload: DepartmentCreate,
    actor: Annotated[User, Depends(require_permission("settings:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    name = payload.name.strip()
    description = payload.description.strip()
    if session.scalar(select(Department.id).where(func.lower(Department.name) == name.lower())):
        raise HTTPException(status_code=409, detail="A department with this name already exists.")
    item = Department(name=name, description=description)
    session.add(item)
    session.flush()
    _audit(session, request, actor, "department_created", item.id, {"name": name})
    session.commit()
    return {"id": item.id, "name": item.name, "description": item.description, "is_active": item.is_active}


@router.get("/designations")
def list_designations(
    _: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
    department_id: str | None = None,
) -> list[dict[str, Any]]:
    query = select(Designation).where(Designation.is_active.is_(True))
    if department_id:
        query = query.where(Designation.department_id == department_id)
    return [
        {"id": item.id, "name": item.name, "department_id": item.department_id}
        for item in session.scalars(query.order_by(Designation.name))
    ]


@router.post("/designations", status_code=201)
def create_designation(
    request: Request,
    payload: DesignationCreate,
    actor: Annotated[User, Depends(require_permission("settings:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    name = payload.name.strip()
    if payload.department_id and session.get(Department, payload.department_id) is None:
        raise HTTPException(status_code=422, detail="Department does not exist.")
    if session.scalar(
        select(Designation.id).where(
            func.lower(Designation.name) == name.lower(),
            Designation.department_id == payload.department_id,
        )
    ):
        raise HTTPException(status_code=409, detail="Designation already exists in this department.")
    item = Designation(name=name, department_id=payload.department_id)
    session.add(item)
    session.flush()
    _audit(session, request, actor, "designation_created", item.id, {"name": name})
    session.commit()
    return {"id": item.id, "name": item.name, "department_id": item.department_id}


@router.get("/settings/work-schedules")
def list_work_schedules(
    _: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    return [
        {
            "id": item.id,
            "weekday": item.weekday,
            "start_time": item.start_time,
            "end_time": item.end_time,
            "late_after_minutes": item.late_after_minutes,
            "department_id": item.department_id,
            "is_active": item.is_active,
        }
        for item in session.scalars(
            select(WorkSchedule)
            .where(WorkSchedule.is_active.is_(True))
            .order_by(WorkSchedule.department_id, WorkSchedule.weekday)
        )
    ]


@router.post("/settings/work-schedules", status_code=201)
def save_work_schedule(
    request: Request,
    payload: WorkScheduleCreate,
    actor: Annotated[User, Depends(require_permission("settings:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    if payload.department_id and session.get(Department, payload.department_id) is None:
        raise HTTPException(status_code=422, detail="Department does not exist.")
    item = session.scalar(
        select(WorkSchedule).where(
            WorkSchedule.weekday == payload.weekday,
            WorkSchedule.department_id == payload.department_id,
            WorkSchedule.is_active.is_(True),
        )
    )
    old_value = (
        {
            "start_time": item.start_time,
            "end_time": item.end_time,
            "late_after_minutes": item.late_after_minutes,
        }
        if item
        else None
    )
    if item is None:
        item = WorkSchedule(
            weekday=payload.weekday,
            department_id=payload.department_id,
            start_time=payload.start_time.strftime("%H:%M"),
            end_time=payload.end_time.strftime("%H:%M"),
            late_after_minutes=payload.late_after_minutes,
        )
        session.add(item)
    else:
        item.start_time = payload.start_time.strftime("%H:%M")
        item.end_time = payload.end_time.strftime("%H:%M")
        item.late_after_minutes = payload.late_after_minutes
    session.flush()
    _audit(
        session,
        request,
        actor,
        "work_schedule_updated",
        item.id,
        old_value,
        {
            "weekday": item.weekday,
            "department_id": item.department_id,
            "start_time": item.start_time,
            "end_time": item.end_time,
            "late_after_minutes": item.late_after_minutes,
        },
    )
    session.commit()
    return {
        "id": item.id,
        "weekday": item.weekday,
        "start_time": item.start_time,
        "end_time": item.end_time,
        "late_after_minutes": item.late_after_minutes,
        "department_id": item.department_id,
        "is_active": item.is_active,
    }


@router.get("/roles")
def list_role_permissions(
    _: Annotated[User, Depends(require_permission("roles:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    roles = session.scalars(select(Role).order_by(Role.name)).all()
    permissions = session.scalars(select(Permission).order_by(Permission.module, Permission.action)).all()
    assigned = session.execute(
        select(role_permissions.c.role_id, Permission.module, Permission.action)
        .join(Permission, Permission.id == role_permissions.c.permission_id)
    ).all()
    by_role: dict[str, list[str]] = {}
    for role_id, module, action in assigned:
        by_role.setdefault(role_id, []).append(f"{module}:{action}")
    return {
        "roles": [
            {
                "id": role.id,
                "name": role.name,
                "is_system": role.is_system,
                "permissions": sorted(by_role.get(role.id, [])),
            }
            for role in roles
        ],
        "permissions": [
            {
                "key": f"{permission.module}:{permission.action}",
                "description": permission.description,
            }
            for permission in permissions
        ],
    }


@router.put("/roles/{role_id}/permissions")
def update_employee_role_permissions(
    role_id: str,
    request: Request,
    payload: RolePermissionsUpdate,
    actor: Annotated[User, Depends(require_permission("roles:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    role = session.get(Role, role_id)
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found.")
    if role.name != "employee":
        raise HTTPException(
            status_code=403,
            detail="Built-in Admin and CEO permissions are read-only and cannot be changed here.",
        )
    allowed = ROLE_PERMISSION_MATRIX["employee"] | frozenset({"documents:view_own"})
    requested = set(payload.permissions)
    if len(requested) != len(payload.permissions):
        raise HTTPException(status_code=422, detail="Duplicate permissions are not allowed.")
    if "auth:login" not in requested or not requested.issubset(allowed):
        raise HTTPException(status_code=422, detail="Employee role permissions exceed the approved safe access set.")
    permission_rows = session.scalars(select(Permission)).all()
    ids_by_key = {f"{item.module}:{item.action}": item.id for item in permission_rows}
    if requested - ids_by_key.keys():
        raise HTTPException(status_code=422, detail="One or more permissions are not configured.")
    old_permissions = sorted(
        f"{module}:{action}"
        for module, action in session.execute(
            select(Permission.module, Permission.action)
            .join(role_permissions, role_permissions.c.permission_id == Permission.id)
            .where(role_permissions.c.role_id == role.id)
        )
    )
    session.execute(role_permissions.delete().where(role_permissions.c.role_id == role.id))
    session.execute(
        role_permissions.insert(),
        [{"role_id": role.id, "permission_id": ids_by_key[key]} for key in sorted(requested)],
    )
    _audit(
        session,
        request,
        actor,
        "employee_role_permissions_updated",
        role.id,
        {"permissions": old_permissions},
        {"permissions": sorted(requested)},
    )
    session.commit()
    return {"role_id": role.id, "name": role.name, "permissions": sorted(requested)}


@router.put("/settings/company")
def update_company_settings(
    request: Request,
    payload: CompanySettingsUpdate,
    actor: Annotated[User, Depends(require_permission("settings:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    values = payload.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=422, detail="Provide at least one setting to change.")
    response = {}
    for key, value in values.items():
        if key == "company_name" and (not isinstance(value, str) or not value.strip() or len(value) > 180):
            raise HTTPException(status_code=422, detail="Company name must be 1-180 characters.")
        if key == "timezone" and (not isinstance(value, str) or len(value) > 100):
            raise HTTPException(status_code=422, detail="Timezone setting is invalid.")
        if key == "timezone":
            try:
                ZoneInfo(value)
            except ZoneInfoNotFoundError as exc:
                raise HTTPException(status_code=422, detail="Timezone must be a valid IANA timezone.") from exc
        item = session.get(CompanySetting, key)
        old = item.value if item else None
        if item is None:
            item = CompanySetting(key=key, value=value, updated_by=actor.id)
            session.add(item)
        else:
            item.value = value
            item.updated_by = actor.id
        _audit(session, request, actor, "company_setting_updated", key, {"value": old}, {"value": value})
        response[key] = value
    session.commit()
    return response


@router.get("/settings/company")
def get_company_settings(
    _: Annotated[User, Depends(require_permission("settings:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    return {
        item.key: item.value
        for item in session.scalars(select(CompanySetting).order_by(CompanySetting.key))
    }


@router.get("/audit-logs")
def list_audit_logs(
    _: Annotated[User, Depends(require_permission("roles:manage"))],
    session: Annotated[Session, Depends(get_db)],
    module: str | None = Query(default=None, max_length=60),
    actor_id: str | None = Query(default=None, max_length=36),
    start_date: date | None = None,
    end_date: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    query = select(AuditLog)
    if module:
        query = query.where(AuditLog.module == module)
    if actor_id:
        query = query.where(AuditLog.actor_id == actor_id)
    if start_date:
        query = query.where(AuditLog.created_at >= start_date)
    if end_date:
        query = query.where(AuditLog.created_at < date.fromordinal(end_date.toordinal() + 1))
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    rows = session.scalars(
        query.order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "actor_id": row.actor_id,
                "action": row.action,
                "module": row.module,
                "record_id": row.record_id,
                "old_value": row.old_value,
                "new_value": row.new_value,
                "ip_address": row.ip_address,
                "result": row.result,
                "request_id": row.request_id,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def _audit(
    session: Session,
    request: Request,
    actor: User,
    action: str,
    record_id: str,
    old_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
) -> None:
    client = request.client
    session.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            module="settings",
            record_id=record_id,
            old_value=old_value,
            new_value=new_value,
            ip_address=client.host if client else None,
            request_id=request.headers.get("x-request-id", "")[:64] or None,
            result="success",
        )
    )
