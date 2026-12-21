import os
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from .config import CORS_ORIGINS
from .database import get_db
from .models import (
    Attendance,
    Department,
    Designation,
    Employee,
    EmployeeHistory,
    Holiday,
    LeaveRequest,
    Role,
    Team,
    User,
    UserSession,
    WorkSchedule,
)
from .workforce_dependencies import get_workforce_user, require_permission
from .workforce_schemas import (
    AttendanceCorrection,
    ConfirmSensitiveAction,
    EmployeeCreate,
    EmployeeProfileUpdate,
    EmployeeUpdate,
)
from .workforce_security import hash_password, require_strong_password
from .workforce_scope import managed_team_ids, role_name


router = APIRouter(prefix="/api/workforce", tags=["Employees and attendance"])


def _check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in CORS_ORIGINS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Request origin is not allowed.",
        )


def _employee_for_user(session: Session, user: User) -> Employee:
    employee = session.scalar(select(Employee).where(Employee.user_id == user.id))
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee profile not found.")
    return employee


def _directory_item(
    employee: Employee,
    user: User,
    department_name: str | None,
    designation_name: str | None,
    *,
    full: bool,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": employee.id,
        "name": user.name,
        "email": user.email,
        "department": department_name,
    }
    if full:
        result.update(
            {
                "user_id": user.id,
                "employee_code": employee.employee_code,
                "designation": designation_name,
                "joining_date": employee.joining_date.isoformat()
                if employee.joining_date
                else None,
                "status": employee.status,
                "phone": employee.phone,
                "address": employee.address,
            }
        )
    return result


def _profile(session: Session, user: User, employee: Employee | None) -> dict[str, Any]:
    role = session.get(Role, user.role_id)
    if role is None:
        raise RuntimeError("The user's assigned role no longer exists.")
    department = (
        session.get(Department, employee.department_id)
        if employee and employee.department_id
        else None
    )
    designation = (
        session.get(Designation, employee.designation_id)
        if employee and employee.designation_id
        else None
    )
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": role.name,
        "employee": (
            {
                "id": employee.id,
                "employee_code": employee.employee_code,
                "department": department.name if department else None,
                "designation": designation.name if designation else None,
                "joining_date": employee.joining_date.isoformat()
                if employee.joining_date
                else None,
                "status": employee.status,
                "phone": employee.phone,
                "address": employee.address,
                "emergency_contact_name": employee.emergency_contact_name,
                "emergency_contact_phone": employee.emergency_contact_phone,
            }
            if employee
            else None
        ),
    }


def _audit(
    session: Session,
    request: Request,
    actor: User,
    action: str,
    module: str,
    record_id: str,
    old_value: dict[str, Any] | None,
    new_value: dict[str, Any] | None,
) -> None:
    from .models import AuditLog

    client = request.client
    session.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            module=module,
            record_id=record_id,
            old_value=old_value,
            new_value=new_value,
            ip_address=client.host if client else None,
            request_id=request.headers.get("x-request-id", "")[:64] or None,
            result="success",
        )
    )


def _employee_snapshot(employee: Employee, user: User) -> dict[str, Any]:
    return {
        "name": user.name,
        "employee_code": employee.employee_code,
        "department_id": employee.department_id,
        "team_id": employee.team_id,
        "designation_id": employee.designation_id,
        "joining_date": employee.joining_date.isoformat()
        if employee.joining_date
        else None,
        "status": employee.status,
        "phone": employee.phone,
        "address": employee.address,
    }


def _validate_department_designation(
    session: Session,
    department_id: str | None,
    designation_id: str | None,
) -> None:
    if department_id and session.get(Department, department_id) is None:
        raise HTTPException(status_code=422, detail="Department does not exist.")
    if designation_id:
        designation = session.get(Designation, designation_id)
        if designation is None:
            raise HTTPException(status_code=422, detail="Designation does not exist.")
        if designation.department_id != department_id:
            raise HTTPException(
                status_code=422,
                detail="Designation must belong to the selected department.",
            )


def _current_work_time(now: datetime) -> tuple[date, time, int]:
    timezone_name = os.getenv("COMPANY_TIMEZONE", "UTC").strip()
    try:
        local_now = now.astimezone(ZoneInfo(timezone_name))
    except ZoneInfoNotFoundError as exc:
        raise RuntimeError("COMPANY_TIMEZONE must be a valid IANA timezone.") from exc
    return local_now.date(), local_now.timetz().replace(tzinfo=None), local_now.weekday()


def _attendance_for_date(
    session: Session, employee_id: str, attendance_date: date
) -> Attendance | None:
    return session.scalar(
        select(Attendance).where(
            Attendance.employee_id == employee_id,
            Attendance.date == attendance_date,
        )
    )


def _attendance_result(record: Attendance) -> dict[str, Any]:
    return {
        "id": record.id,
        "date": record.date.isoformat(),
        "check_in": record.check_in.isoformat() if record.check_in else None,
        "check_out": record.check_out.isoformat() if record.check_out else None,
        "status": record.status,
        "remarks": record.remarks,
    }


def _utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@router.get("/profile")
def get_profile(
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    employee = session.scalar(select(Employee).where(Employee.user_id == user.id))
    return _profile(session, user, employee)


@router.patch("/profile")
def update_own_profile(
    request: Request,
    payload: EmployeeProfileUpdate,
    user: Annotated[User, Depends(require_permission("profile:edit_own"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    employee = _employee_for_user(session, user)
    old_value = {
        "phone": employee.phone,
        "address": employee.address,
        "emergency_contact_name": employee.emergency_contact_name,
        "emergency_contact_phone": employee.emergency_contact_phone,
    }
    if "phone" in payload.model_fields_set and payload.phone is not None:
        employee.phone = payload.phone.strip()
    if "address" in payload.model_fields_set and payload.address is not None:
        employee.address = payload.address.strip()
    if (
        "emergency_contact_name" in payload.model_fields_set
        and payload.emergency_contact_name is not None
    ):
        employee.emergency_contact_name = payload.emergency_contact_name.strip()
    if (
        "emergency_contact_phone" in payload.model_fields_set
        and payload.emergency_contact_phone is not None
    ):
        employee.emergency_contact_phone = payload.emergency_contact_phone.strip()
    new_value = {
        "phone": employee.phone,
        "address": employee.address,
        "emergency_contact_name": employee.emergency_contact_name,
        "emergency_contact_phone": employee.emergency_contact_phone,
    }
    _audit(
        session,
        request,
        user,
        "profile_updated",
        "employees",
        employee.id,
        old_value,
        new_value,
    )
    session.commit()
    return _profile(session, user, employee)


@router.get("/directory")
def employee_directory(
    user: Annotated[User, Depends(require_permission("employees:directory_basic"))],
    session: Annotated[Session, Depends(get_db)],
    search: str = Query(default="", max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    statement = (
        select(Employee, User, Department.name, Designation.name)
        .join(User, User.id == Employee.user_id)
        .outerjoin(Department, Department.id == Employee.department_id)
        .outerjoin(Designation, Designation.id == Employee.designation_id)
        .where(Employee.status == "active", User.status == "active")
    )
    term = search.strip()
    if term:
        pattern = f"%{term}%"
        statement = statement.where(
            or_(
                User.name.ilike(pattern),
                User.email.ilike(pattern),
                Department.name.ilike(pattern),
            )
        )
    total = session.scalar(
        select(func.count()).select_from(statement.order_by(None).subquery())
    ) or 0
    rows = session.execute(
        statement.order_by(User.name.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    full = user.role_id and session.scalar(
        select(Role.name).where(Role.id == user.role_id)
    ) in {"admin", "ceo"}
    return {
        "items": [
            _directory_item(employee, account, department, designation, full=full)
            for employee, account, department, designation in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/employees")
def list_employees(
    actor: Annotated[User, Depends(require_permission("employees:view_full"))],
    session: Annotated[Session, Depends(get_db)],
    search: str = Query(default="", max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    statement = (
        select(Employee, User, Department.name, Designation.name)
        .join(User, User.id == Employee.user_id)
        .outerjoin(Department, Department.id == Employee.department_id)
        .outerjoin(Designation, Designation.id == Employee.designation_id)
    )
    term = search.strip()
    if term:
        pattern = f"%{term}%"
        statement = statement.where(
            or_(
                User.name.ilike(pattern),
                User.email.ilike(pattern),
                Employee.employee_code.ilike(pattern),
                Department.name.ilike(pattern),
            )
        )
    if role_name(session, actor) == "team_lead":
        team_ids = managed_team_ids(session, actor)
        statement = (
            statement.where(Employee.team_id.in_(team_ids))
            if team_ids
            else statement.where(False)
        )
    total = session.scalar(
        select(func.count()).select_from(statement.order_by(None).subquery())
    ) or 0
    rows = session.execute(
        statement.order_by(User.name.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [
            _directory_item(employee, account, department, designation, full=True)
            for employee, account, department, designation in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/employees", status_code=status.HTTP_201_CREATED)
def create_employee(
    request: Request,
    payload: EmployeeCreate,
    actor: Annotated[User, Depends(require_permission("employees:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    require_strong_password(payload.password)
    if session.scalar(select(User.id).where(func.lower(User.email) == payload.email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    if session.scalar(
        select(Employee.id).where(Employee.employee_code == payload.employee_code)
    ):
        raise HTTPException(status_code=409, detail="Employee code is already in use.")
    _validate_department_designation(
        session, payload.department_id, payload.designation_id
    )
    role = session.scalar(select(Role).where(Role.name == payload.role))
    if role is None:
        raise RuntimeError(f"The {payload.role} role has not been seeded.")
    if payload.team_id:
        team = session.get(Team, payload.team_id)
        if (
            team is None
            or not team.is_active
            or (team.department_id and team.department_id != payload.department_id)
        ):
            raise HTTPException(
                status_code=422,
                detail="Select an active team in the employee's department.",
            )
    account = User(
        name=payload.name.strip(),
        email=payload.email,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        status="active",
    )
    session.add(account)
    session.flush()
    employee = Employee(
        user_id=account.id,
        employee_code=payload.employee_code,
        department_id=payload.department_id,
        team_id=payload.team_id,
        designation_id=payload.designation_id,
        joining_date=payload.joining_date,
        phone=payload.phone.strip(),
        address=payload.address.strip(),
    )
    session.add(employee)
    session.flush()
    snapshot = _employee_snapshot(employee, account)
    session.add(
        EmployeeHistory(
            employee_id=employee.id,
            actor_id=actor.id,
            event_type="created",
            new_value=snapshot,
        )
    )
    _audit(
        session,
        request,
        actor,
        "employee_created",
        "employees",
        employee.id,
        None,
        snapshot,
    )
    session.commit()
    return _profile(session, account, employee)


@router.patch("/employees/{employee_id}")
def update_employee(
    employee_id: str,
    request: Request,
    payload: EmployeeUpdate,
    actor: Annotated[User, Depends(require_permission("employees:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    employee = session.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found.")
    account = session.get(User, employee.user_id)
    if account is None:
        raise RuntimeError("Employee account is missing.")
    old_value = _employee_snapshot(employee, account)
    data = payload.model_dump(exclude_unset=True)
    department_id = data.get("department_id", employee.department_id)
    team_id = data.get("team_id", employee.team_id)
    designation_id = data.get("designation_id", employee.designation_id)
    _validate_department_designation(session, department_id, designation_id)
    if team_id:
        team = session.get(Team, team_id)
        if (
            team is None
            or not team.is_active
            or (team.department_id and team.department_id != department_id)
        ):
            raise HTTPException(
                status_code=422,
                detail="Select an active team in the employee's department.",
            )

    previous_department = employee.department_id
    for field in ("department_id", "team_id", "designation_id", "joining_date", "phone", "address"):
        if field in data:
            value = data[field]
            setattr(employee, field, value.strip() if field in {"phone", "address"} and value else value)
    if "name" in data and data["name"] is not None:
        account.name = data["name"].strip()
    new_value = _employee_snapshot(employee, account)
    if previous_department != employee.department_id:
        session.add(
            EmployeeHistory(
                employee_id=employee.id,
                actor_id=actor.id,
                event_type="department_transferred",
                old_value={"department_id": previous_department},
                new_value={"department_id": employee.department_id},
            )
        )
    session.add(
        EmployeeHistory(
            employee_id=employee.id,
            actor_id=actor.id,
            event_type="updated",
            old_value=old_value,
            new_value=new_value,
        )
    )
    _audit(
        session,
        request,
        actor,
        "employee_updated",
        "employees",
        employee.id,
        old_value,
        new_value,
    )
    session.commit()
    return _profile(session, account, employee)


@router.post(
    "/employees/{employee_id}/deactivate",
    dependencies=[Depends(require_permission("sensitive_data:delete"))],
)
def deactivate_employee(
    employee_id: str,
    request: Request,
    payload: ConfirmSensitiveAction,
    actor: Annotated[User, Depends(require_permission("employees:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    _check_origin(request)
    if not payload.confirm:
        raise HTTPException(status_code=422, detail="Explicit confirmation is required.")
    employee = session.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found.")
    account = session.get(User, employee.user_id)
    if account is None:
        raise RuntimeError("Employee account is missing.")
    now = datetime.now(timezone.utc)
    old_value = {"employee_status": employee.status, "account_status": account.status}
    employee.status = "inactive"
    account.status = "inactive"
    account.session_version += 1
    session.execute(
        update(UserSession)
        .where(
            UserSession.user_id == account.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    new_value = {
        "employee_status": employee.status,
        "account_status": account.status,
        "reason": payload.reason,
    }
    session.add(
        EmployeeHistory(
            employee_id=employee.id,
            actor_id=actor.id,
            event_type="deactivated",
            old_value=old_value,
            new_value=new_value,
            reason=payload.reason,
        )
    )
    _audit(
        session,
        request,
        actor,
        "employee_deactivated",
        "employees",
        employee.id,
        old_value,
        new_value,
    )
    session.commit()
    return {"id": employee.id, "status": "inactive"}


@router.post("/employees/{employee_id}/reactivate")
def reactivate_employee(
    employee_id: str,
    request: Request,
    actor: Annotated[User, Depends(require_permission("employees:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    _check_origin(request)
    employee = session.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found.")
    account = session.get(User, employee.user_id)
    if account is None:
        raise RuntimeError("Employee account is missing.")
    old_value = {"employee_status": employee.status, "account_status": account.status}
    employee.status = "active"
    account.status = "active"
    account.session_version += 1
    new_value = {"employee_status": employee.status, "account_status": account.status}
    session.add(
        EmployeeHistory(
            employee_id=employee.id,
            actor_id=actor.id,
            event_type="reactivated",
            old_value=old_value,
            new_value=new_value,
        )
    )
    _audit(
        session,
        request,
        actor,
        "employee_reactivated",
        "employees",
        employee.id,
        old_value,
        new_value,
    )
    session.commit()
    return {"id": employee.id, "status": "active"}


@router.get("/attendance/me")
def my_attendance(
    user: Annotated[User, Depends(require_permission("attendance_leave:view_own"))],
    session: Annotated[Session, Depends(get_db)],
    start_date: date | None = None,
    end_date: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=31, ge=1, le=100),
) -> dict[str, Any]:
    employee = _employee_for_user(session, user)
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="Start date must be on or before end date.")
    statement = select(Attendance).where(Attendance.employee_id == employee.id)
    if start_date:
        statement = statement.where(Attendance.date >= start_date)
    if end_date:
        statement = statement.where(Attendance.date <= end_date)
    total = session.scalar(
        select(func.count()).select_from(statement.order_by(None).subquery())
    ) or 0
    rows = session.scalars(
        statement.order_by(Attendance.date.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [_attendance_result(record) for record in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/attendance/check-in", status_code=status.HTTP_201_CREATED)
def check_in(
    request: Request,
    user: Annotated[User, Depends(require_permission("attendance:mark_own"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    employee = _employee_for_user(session, user)
    now = datetime.now(timezone.utc)
    attendance_date, local_time, weekday = _current_work_time(now)
    record = _attendance_for_date(session, employee.id, attendance_date)
    if record and record.check_in is not None:
        raise HTTPException(status_code=409, detail="You have already checked in today.")

    schedule = session.scalar(
        select(WorkSchedule)
        .where(
            WorkSchedule.weekday == weekday,
            WorkSchedule.is_active.is_(True),
            or_(
                WorkSchedule.department_id == employee.department_id,
                WorkSchedule.department_id.is_(None),
            ),
        )
        .order_by(WorkSchedule.department_id.is_(None).asc())
        .limit(1)
    )
    status_value = "present"
    if schedule:
        expected_start = time.fromisoformat(schedule.start_time) + timedelta(
            minutes=schedule.late_after_minutes
        )
        if local_time > expected_start:
            status_value = "late"

    if record is None:
        record = Attendance(
            employee_id=employee.id,
            date=attendance_date,
            check_in=now,
            status=status_value,
        )
        session.add(record)
    else:
        record.check_in = now
        record.status = status_value

    session.flush()
    _audit(
        session,
        request,
        user,
        "attendance_checked_in",
        "attendance",
        record.id,
        None,
        {"date": attendance_date.isoformat(), "status": status_value},
    )
    session.commit()
    return _attendance_result(record)


@router.post("/attendance/check-out")
def check_out(
    request: Request,
    user: Annotated[User, Depends(require_permission("attendance:mark_own"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    employee = _employee_for_user(session, user)
    now = datetime.now(timezone.utc)
    attendance_date, _, _ = _current_work_time(now)
    record = _attendance_for_date(session, employee.id, attendance_date)
    if record is None or record.check_in is None:
        raise HTTPException(status_code=409, detail="Check in before checking out.")
    if record.check_out is not None:
        raise HTTPException(status_code=409, detail="You have already checked out today.")
    if now <= _utc_datetime(record.check_in):
        raise HTTPException(status_code=409, detail="Check-out time must be after check-in.")
    record.check_out = now
    _audit(
        session,
        request,
        user,
        "attendance_checked_out",
        "attendance",
        record.id,
        None,
        {"date": attendance_date.isoformat()},
    )
    session.commit()
    return _attendance_result(record)


@router.get("/attendance/summary")
def attendance_summary(
    actor: Annotated[User, Depends(require_permission("attendance_leave:view_all"))],
    session: Annotated[Session, Depends(get_db)],
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="Start date must be on or before end date.")
    statement = select(
        Attendance.date,
        Attendance.status,
        func.count(Attendance.id).label("total"),
    )
    if role_name(session, actor) == "team_lead":
        team_ids = managed_team_ids(session, actor)
        statement = (
            statement.join(Employee, Employee.id == Attendance.employee_id).where(
                Employee.team_id.in_(team_ids)
            )
            if team_ids
            else statement.where(False)
        )
    if start_date:
        statement = statement.where(Attendance.date >= start_date)
    if end_date:
        statement = statement.where(Attendance.date <= end_date)
    rows = session.execute(
        statement.group_by(Attendance.date, Attendance.status).order_by(Attendance.date)
    )
    return [
        {"date": day.isoformat(), "status": attendance_status, "total": total}
        for day, attendance_status, total in rows
    ]


@router.get("/attendance")
def list_attendance(
    actor: Annotated[User, Depends(require_permission("attendance:edit_others"))],
    session: Annotated[Session, Depends(get_db)],
    attendance_date: date | None = None,
    department_id: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
) -> dict[str, Any]:
    statement = (
        select(Attendance, Employee, User, Department.name)
        .join(Employee, Employee.id == Attendance.employee_id)
        .join(User, User.id == Employee.user_id)
        .outerjoin(Department, Department.id == Employee.department_id)
    )
    if attendance_date:
        statement = statement.where(Attendance.date == attendance_date)
    if department_id:
        statement = statement.where(Employee.department_id == department_id)
    if role_name(session, actor) == "team_lead":
        team_ids = managed_team_ids(session, actor)
        statement = (
            statement.where(Employee.team_id.in_(team_ids))
            if team_ids
            else statement.where(False)
        )
    total = session.scalar(
        select(func.count()).select_from(statement.order_by(None).subquery())
    ) or 0
    rows = session.execute(
        statement.order_by(Attendance.date.desc(), User.name.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [
            {
                **_attendance_result(record),
                "employee_id": employee.id,
                "employee_code": employee.employee_code,
                "employee_name": account.name,
                "department": department,
            }
            for record, employee, account, department in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.patch("/attendance/{attendance_id}")
def correct_attendance(
    attendance_id: str,
    request: Request,
    payload: AttendanceCorrection,
    actor: Annotated[User, Depends(require_permission("attendance:edit_others"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    record = session.get(Attendance, attendance_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Attendance record not found.")
    if role_name(session, actor) == "team_lead":
        employee = session.get(Employee, record.employee_id)
        if employee is None or employee.team_id not in managed_team_ids(session, actor):
            raise HTTPException(status_code=404, detail="Attendance record not found.")
    old_value = _attendance_result(record)
    if "check_in" in payload.model_fields_set:
        record.check_in = payload.check_in
    if "check_out" in payload.model_fields_set:
        record.check_out = payload.check_out
    record.status = payload.status
    record.correction_reason = payload.reason.strip()
    record.corrected_by = actor.id
    if (
        record.check_in
        and record.check_out
        and _utc_datetime(record.check_out) <= _utc_datetime(record.check_in)
    ):
        raise HTTPException(status_code=422, detail="Check-out time must be after check-in.")
    if record.check_out and not record.check_in:
        raise HTTPException(status_code=422, detail="A check-out requires a check-in time.")
    new_value = {**_attendance_result(record), "reason": payload.reason.strip()}
    _audit(
        session,
        request,
        actor,
        "attendance_corrected",
        "attendance",
        record.id,
        old_value,
        new_value,
    )
    session.commit()
    return _attendance_result(record)


@router.post("/attendance/mark-absent")
def mark_absent(
    request: Request,
    attendance_date: date,
    actor: Annotated[User, Depends(require_permission("attendance:edit_others"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    today, _, _ = _current_work_time(datetime.now(timezone.utc))
    if attendance_date > today:
        raise HTTPException(status_code=422, detail="Absence can only be marked for today or an earlier date.")
    if attendance_date.weekday() >= 5:
        raise HTTPException(status_code=409, detail="Weekend dates are not marked absent.")
    holiday_departments = set(
        session.scalars(
            select(Holiday.department_id).where(
                Holiday.date == attendance_date,
                Holiday.department_id.is_not(None),
            )
        )
    )
    if session.scalar(
        select(Holiday.id).where(
            Holiday.date == attendance_date,
            Holiday.department_id.is_(None),
        )
    ):
        raise HTTPException(status_code=409, detail="The selected date is a company or department holiday.")
    existing_leave = set(
        session.scalars(
            select(LeaveRequest.employee_id).where(
                LeaveRequest.status == "approved",
                LeaveRequest.start_date <= attendance_date,
                LeaveRequest.end_date >= attendance_date,
            )
        )
    )
    employees = session.scalars(
        select(Employee).where(Employee.status == "active")
    ).all()
    existing = set(
        session.scalars(
            select(Attendance.employee_id).where(Attendance.date == attendance_date)
        )
    )
    marked = []
    for employee in employees:
        if (
            employee.id in existing
            or employee.id in existing_leave
            or employee.department_id in holiday_departments
        ):
            continue
        record = Attendance(
            employee_id=employee.id,
            date=attendance_date,
            status="absent",
            remarks="System absence marking",
            correction_reason="Admin bulk mark absent",
            corrected_by=actor.id,
        )
        session.add(record)
        session.flush()
        marked.append(record.id)
    _audit(
        session,
        request,
        actor,
        "attendance_absences_marked",
        "attendance",
        attendance_date.isoformat(),
        None,
        {"created_count": len(marked)},
    )
    session.commit()
    return {"date": attendance_date.isoformat(), "marked_absent": len(marked)}
