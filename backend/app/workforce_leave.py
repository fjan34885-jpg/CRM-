from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import CORS_ORIGINS
from .database import get_db
from .models import (
    AuditLog,
    Department,
    Employee,
    Holiday,
    LeaveApproval,
    LeaveBalance,
    LeaveRequest,
    LeaveType,
    Role,
    User,
)
from .workforce_dependencies import get_workforce_user, require_permission
from .workforce_schemas import (
    HolidayCreate,
    LeaveDecision,
    LeaveRequestCreate,
    LeaveTypeCreate,
)
from .workforce_scope import managed_employee_ids, managed_team_ids, role_name
router = APIRouter(prefix="/api/workforce", tags=["Leave management"])


def _check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in CORS_ORIGINS:
        raise HTTPException(status_code=403, detail="Request origin is not allowed.")


def _employee_for_user(session: Session, user: User) -> Employee:
    employee = session.scalar(select(Employee).where(Employee.user_id == user.id))
    if employee is None or employee.status != "active":
        raise HTTPException(status_code=404, detail="Active employee profile not found.")
    return employee


def _business_days(session: Session, employee: Employee, first: date, last: date) -> int:
    holidays = set(
        session.scalars(
            select(Holiday.date).where(
                Holiday.date.between(first, last),
                (Holiday.department_id.is_(None))
                | (Holiday.department_id == employee.department_id),
            )
        )
    )
    count = 0
    current = first
    while current <= last:
        if current.weekday() < 5 and current not in holidays:
            count += 1
        current = date.fromordinal(current.toordinal() + 1)
    return count


def _get_balance(
    session: Session, employee_id: str, leave_type: LeaveType, year: int
) -> LeaveBalance:
    balance = session.scalar(
        select(LeaveBalance)
        .where(
            LeaveBalance.employee_id == employee_id,
            LeaveBalance.leave_type_id == leave_type.id,
            LeaveBalance.year == year,
        )
        .with_for_update()
    )
    if balance is None:
        balance = LeaveBalance(
            employee_id=employee_id,
            leave_type_id=leave_type.id,
            year=year,
            entitled_days=leave_type.annual_allowance,
            used_days=Decimal("0"),
        )
        session.add(balance)
        session.flush()
    return balance


def _reserved_days(
    session: Session, employee_id: str, leave_type_id: str, year: int
) -> Decimal:
    value = session.scalar(
        select(func.coalesce(func.sum(LeaveRequest.requested_days), 0)).where(
            LeaveRequest.employee_id == employee_id,
            LeaveRequest.leave_type_id == leave_type_id,
            LeaveRequest.status == "pending",
            LeaveRequest.start_date >= date(year, 1, 1),
            LeaveRequest.end_date <= date(year, 12, 31),
        )
    )
    return Decimal(value)


def _request_data(
    session: Session, item: LeaveRequest, include_private: bool = True
) -> dict[str, Any]:
    employee = session.get(Employee, item.employee_id)
    leave_type = session.get(LeaveType, item.leave_type_id)
    account = session.get(User, employee.user_id) if employee else None
    result: dict[str, Any] = {
        "id": item.id,
        "employee_id": item.employee_id,
        "employee_name": account.name if account else None,
        "leave_type_id": item.leave_type_id,
        "leave_type": leave_type.name if leave_type else None,
        "start_date": item.start_date.isoformat(),
        "end_date": item.end_date.isoformat(),
        "requested_days": float(item.requested_days),
        "status": item.status,
        "created_at": item.created_at.isoformat(),
    }
    if include_private:
        result["reason"] = item.reason
    return result


def _audit(
    session: Session,
    request: Request,
    actor: User,
    action: str,
    record_id: str,
    old_value: dict[str, Any] | None,
    new_value: dict[str, Any] | None,
) -> None:
    client = request.client
    session.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            module="leave",
            record_id=record_id,
            old_value=old_value,
            new_value=new_value,
            ip_address=client.host if client else None,
            request_id=request.headers.get("x-request-id", "")[:64] or None,
            result="success",
        )
    )


@router.get("/leave/types")
def list_leave_types(
    _: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    return [
        {
            "id": item.id,
            "name": item.name,
            "annual_allowance": float(item.annual_allowance),
            "requires_approval": item.requires_approval,
        }
        for item in session.scalars(
            select(LeaveType).where(LeaveType.is_active.is_(True)).order_by(LeaveType.name)
        )
    ]


@router.post("/leave/types", status_code=status.HTTP_201_CREATED)
def create_leave_type(
    request: Request,
    payload: LeaveTypeCreate,
    actor: Annotated[User, Depends(require_permission("settings:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    name = payload.name.strip()
    if session.scalar(select(LeaveType.id).where(func.lower(LeaveType.name) == name.lower())):
        raise HTTPException(status_code=409, detail="A leave type with this name already exists.")
    item = LeaveType(
        name=name,
        annual_allowance=payload.annual_allowance,
        requires_approval=payload.requires_approval,
    )
    session.add(item)
    session.flush()
    _audit(session, request, actor, "leave_type_created", item.id, None, {
        "name": item.name,
        "annual_allowance": str(item.annual_allowance),
    })
    session.commit()
    return {
        "id": item.id,
        "name": item.name,
        "annual_allowance": float(item.annual_allowance),
        "requires_approval": item.requires_approval,
    }


@router.get("/leave/holidays")
def list_holidays(
    _: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    query = select(Holiday, Department.name).outerjoin(
        Department, Department.id == Holiday.department_id
    )
    if start_date:
        query = query.where(Holiday.date >= start_date)
    if end_date:
        query = query.where(Holiday.date <= end_date)
    return [
        {
            "id": holiday.id,
            "date": holiday.date.isoformat(),
            "name": holiday.name,
            "department_id": holiday.department_id,
            "department": department_name,
        }
        for holiday, department_name in session.execute(
            query.order_by(Holiday.date, Holiday.name)
        )
    ]


@router.post("/leave/holidays", status_code=status.HTTP_201_CREATED)
def create_holiday(
    request: Request,
    payload: HolidayCreate,
    actor: Annotated[User, Depends(require_permission("settings:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    if payload.department_id and session.get(Department, payload.department_id) is None:
        raise HTTPException(status_code=422, detail="Department does not exist.")
    item = Holiday(
        date=payload.date,
        name=payload.name.strip(),
        department_id=payload.department_id,
    )
    session.add(item)
    try:
        session.flush()
        _audit(session, request, actor, "holiday_created", item.id, None, {
            "date": item.date.isoformat(),
            "name": item.name,
            "department_id": item.department_id,
        })
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="A holiday already exists for this date and scope.") from exc
    return {
        "id": item.id,
        "date": item.date.isoformat(),
        "name": item.name,
        "department_id": item.department_id,
    }


@router.get("/leave/balances/me")
def my_leave_balances(
    user: Annotated[User, Depends(require_permission("attendance_leave:view_own"))],
    session: Annotated[Session, Depends(get_db)],
    year: int = Query(default_factory=lambda: date.today().year, ge=2000, le=2200),
) -> list[dict[str, Any]]:
    employee = _employee_for_user(session, user)
    results = []
    for leave_type in session.scalars(
        select(LeaveType).where(LeaveType.is_active.is_(True)).order_by(LeaveType.name)
    ):
        balance = session.scalar(
            select(LeaveBalance).where(
                LeaveBalance.employee_id == employee.id,
                LeaveBalance.leave_type_id == leave_type.id,
                LeaveBalance.year == year,
            )
        )
        entitled = balance.entitled_days if balance else leave_type.annual_allowance
        used = balance.used_days if balance else Decimal("0")
        pending = _reserved_days(session, employee.id, leave_type.id, year)
        results.append(
            {
                "leave_type_id": leave_type.id,
                "leave_type": leave_type.name,
                "year": year,
                "entitled_days": float(entitled),
                "used_days": float(used),
                "pending_days": float(pending),
                "remaining_days": float(entitled - used - pending),
            }
        )
    return results


@router.get("/leave/requests")
def list_leave_requests(
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
    status_filter: str | None = Query(default=None, alias="status", max_length=24),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    role = session.get(Role, user.role_id)
    query = select(LeaveRequest).order_by(LeaveRequest.created_at.desc())
    if role and role.name == "admin":
        if not has_approval_permission(session, user):
            raise HTTPException(status_code=403, detail="You are not allowed to view all leave requests.")
    elif role and role.name == "team_lead":
        employee_ids = managed_employee_ids(session, user)
        query = (
            query.where(LeaveRequest.employee_id.in_(employee_ids))
            if employee_ids
            else query.where(False)
        )
    elif role and role.name == "ceo":
        raise HTTPException(status_code=403, detail="Use executive leave insights.")
    else:
        employee = _employee_for_user(session, user)
        query = query.where(LeaveRequest.employee_id == employee.id)
    if status_filter:
        query = query.where(LeaveRequest.status == status_filter)
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    items = session.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [_request_data(session, item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/leave/summary")
def leave_summary(
    actor: Annotated[User, Depends(require_permission("attendance_leave:view_all"))],
    session: Annotated[Session, Depends(get_db)],
    year: int = Query(default_factory=lambda: date.today().year, ge=2000, le=2200),
) -> dict[str, Any]:
    query = (
        select(LeaveRequest.status, func.count(LeaveRequest.id))
        .where(
            LeaveRequest.start_date <= date(year, 12, 31),
            LeaveRequest.end_date >= date(year, 1, 1),
        )
    )
    if role_name(session, actor) == "team_lead":
        employee_ids = managed_employee_ids(session, actor)
        query = (
            query.where(LeaveRequest.employee_id.in_(employee_ids))
            if employee_ids
            else query.where(False)
        )
    rows = session.execute(query.group_by(LeaveRequest.status))
    pending_query = select(func.count(LeaveRequest.id)).where(
        LeaveRequest.status == "pending"
    )
    if role_name(session, actor) == "team_lead":
        employee_ids = managed_employee_ids(session, actor)
        pending_query = (
            pending_query.where(LeaveRequest.employee_id.in_(employee_ids))
            if employee_ids
            else pending_query.where(False)
        )
    return {
        "year": year,
        "by_status": {key: int(count) for key, count in rows},
        "pending": int(
            session.scalar(pending_query) or 0
        ),
    }


@router.post("/leave/requests", status_code=status.HTTP_201_CREATED)
def apply_for_leave(
    request: Request,
    payload: LeaveRequestCreate,
    user: Annotated[User, Depends(require_permission("leave:apply_own"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    employee = _employee_for_user(session, user)
    employee = session.scalar(
        select(Employee).where(Employee.id == employee.id).with_for_update()
    )
    if employee is None or employee.status != "active":
        raise HTTPException(status_code=404, detail="Active employee profile not found.")
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=422, detail="End date must be on or after start date.")
    if payload.start_date < date.today():
        raise HTTPException(status_code=422, detail="Leave requests cannot start in the past.")
    if payload.start_date.year != payload.end_date.year:
        raise HTTPException(status_code=422, detail="A leave request must stay within one calendar year.")
    leave_type = session.get(LeaveType, payload.leave_type_id)
    if leave_type is None or not leave_type.is_active:
        raise HTTPException(status_code=422, detail="Select an active leave type.")
    requested_days = _business_days(session, employee, payload.start_date, payload.end_date)
    if requested_days == 0:
        raise HTTPException(status_code=422, detail="The selected dates contain no working days.")
    overlaps = session.scalar(
        select(LeaveRequest.id).where(
            LeaveRequest.employee_id == employee.id,
            LeaveRequest.status.in_(("pending", "approved")),
            LeaveRequest.start_date <= payload.end_date,
            LeaveRequest.end_date >= payload.start_date,
        )
    )
    if overlaps:
        raise HTTPException(status_code=409, detail="This request overlaps another pending or approved leave.")
    balance = _get_balance(session, employee.id, leave_type, payload.start_date.year)
    reserved = _reserved_days(
        session, employee.id, leave_type.id, payload.start_date.year
    )
    remaining = balance.entitled_days - balance.used_days - reserved
    if Decimal(requested_days) > remaining:
        raise HTTPException(status_code=409, detail="The request exceeds your remaining leave balance.")
    item = LeaveRequest(
        employee_id=employee.id,
        leave_type_id=leave_type.id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        requested_days=Decimal(requested_days),
        reason=payload.reason.strip(),
        status="pending" if leave_type.requires_approval else "approved",
    )
    session.add(item)
    session.flush()
    if item.status == "approved":
        balance.used_days += item.requested_days
    _audit(session, request, user, "leave_requested", item.id, None, {
        "status": item.status,
        "start_date": item.start_date.isoformat(),
        "end_date": item.end_date.isoformat(),
        "requested_days": requested_days,
    })
    session.commit()
    return _request_data(session, item)


@router.post("/leave/requests/{request_id}/cancel")
def cancel_leave_request(
    request_id: str,
    request: Request,
    user: Annotated[User, Depends(require_permission("leave:apply_own"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    _check_origin(request)
    employee = _employee_for_user(session, user)
    item = session.get(LeaveRequest, request_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Leave request not found.")
    if item.employee_id != employee.id:
        raise HTTPException(status_code=403, detail="You may only cancel your own request.")
    if item.status != "pending":
        raise HTTPException(status_code=409, detail="Only pending requests can be cancelled.")
    item.status = "cancelled"
    item.cancelled_at = datetime.now(timezone.utc)
    _audit(session, request, user, "leave_cancelled", item.id, {"status": "pending"}, {"status": "cancelled"})
    session.commit()
    return {"id": item.id, "status": item.status}


@router.post("/leave/requests/{request_id}/decision")
def decide_leave_request(
    request_id: str,
    request: Request,
    payload: LeaveDecision,
    actor: Annotated[User, Depends(require_permission("leave:approve"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    item = session.scalar(
        select(LeaveRequest).where(LeaveRequest.id == request_id).with_for_update()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Leave request not found.")
    employee = session.get(Employee, item.employee_id)
    if employee is None:
        raise HTTPException(status_code=409, detail="Leave request employee record is unavailable.")
    if employee.user_id == actor.id:
        raise HTTPException(status_code=403, detail="You cannot approve your own leave request.")
    if role_name(session, actor) == "team_lead" and employee.team_id not in managed_team_ids(session, actor):
        raise HTTPException(status_code=404, detail="Leave request not found.")
    if item.status != "pending":
        raise HTTPException(status_code=409, detail="This leave request has already been processed.")
    balance = session.scalar(
        select(LeaveBalance)
        .where(
            LeaveBalance.employee_id == employee.id,
            LeaveBalance.leave_type_id == item.leave_type_id,
            LeaveBalance.year == item.start_date.year,
        )
        .with_for_update()
    )
    if balance is None:
        raise HTTPException(status_code=409, detail="Leave balance record is missing.")
    item.status = payload.decision
    if payload.decision == "approved":
        balance.used_days += item.requested_days
    session.add(
        LeaveApproval(
            request_id=item.id,
            approver_id=actor.id,
            sequence=1,
            decision=payload.decision,
            comment=payload.comment.strip(),
        )
    )
    _audit(
        session,
        request,
        actor,
        f"leave_{payload.decision}",
        item.id,
        {"status": "pending"},
        {"status": payload.decision, "comment": payload.comment.strip()},
    )
    session.commit()
    return _request_data(session, item)


def has_approval_permission(session: Session, user: User) -> bool:
    from .permissions import has_permission

    return has_permission(session, user.role_id, "leave:approve")
