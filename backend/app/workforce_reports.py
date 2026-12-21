import csv
import io
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import CORS_ORIGINS
from .csv_security import neutralize_spreadsheet_formula
from .database import get_db
from .models import (
    Announcement,
    Attendance,
    AuditLog,
    Employee,
    ExportLog,
    Intern,
    LeaveRequest,
    Meeting,
    Notification,
    Project,
    Task,
    User,
    project_members,
)
from .permissions import has_permission
from .workforce_dependencies import get_workforce_user, require_permission
from .workforce_people_modules import _role
from .workforce_scope import managed_employee_ids, managed_team_ids, managed_user_ids


router = APIRouter(prefix="/api/workforce", tags=["Workforce reports"])


def _origin(request: Request) -> None:
    value = request.headers.get("origin")
    if value and value not in CORS_ORIGINS:
        raise HTTPException(status_code=403, detail="Request origin is not allowed.")


def _own_employee(session: Session, user: User) -> Employee | None:
    return session.scalar(select(Employee).where(Employee.user_id == user.id))


@router.get("/reports/summary")
def workforce_report_summary(
    user: Annotated[User, Depends(require_permission("reports:view"))],
    session: Annotated[Session, Depends(get_db)],
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="Start date must be on or before end date.")
    role = _role(session, user)
    if role == "employee":
        employee = _own_employee(session, user)
        if employee is None:
            intern = session.scalar(select(Intern).where(Intern.user_id == user.id))
            if intern is None:
                raise HTTPException(status_code=404, detail="Workforce profile not found.")
            tasks = select(func.count(Task.id)).where(Task.assigned_to == user.id)
            if start_date:
                tasks = tasks.where(Task.due_date.is_(None) | (Task.due_date >= start_date))
            if end_date:
                tasks = tasks.where(Task.due_date.is_(None) | (Task.due_date <= end_date))
            return {
                "scope": "personal",
                "internship_status": intern.status,
                "internship_start": intern.start_date.isoformat(),
                "internship_end": intern.end_date.isoformat(),
                "assigned_tasks": int(session.scalar(tasks) or 0),
                "completed_tasks": int(
                    session.scalar(
                        select(func.count(Task.id)).where(
                            Task.assigned_to == user.id, Task.status == "completed"
                        )
                    )
                    or 0
                ),
            }
        attendance = select(func.count(Attendance.id)).where(Attendance.employee_id == employee.id)
        leaves = select(func.count(LeaveRequest.id)).where(LeaveRequest.employee_id == employee.id)
        tasks = select(func.count(Task.id)).where(Task.assigned_to == user.id)
        if start_date:
            attendance = attendance.where(Attendance.date >= start_date)
            leaves = leaves.where(LeaveRequest.end_date >= start_date)
        if end_date:
            attendance = attendance.where(Attendance.date <= end_date)
            leaves = leaves.where(LeaveRequest.start_date <= end_date)
        return {
            "scope": "personal",
            "attendance_records": int(session.scalar(attendance) or 0),
            "leave_requests": int(session.scalar(leaves) or 0),
            "assigned_tasks": int(session.scalar(tasks) or 0),
            "completed_tasks": int(
                session.scalar(
                    select(func.count(Task.id)).where(
                        Task.assigned_to == user.id, Task.status == "completed"
                    )
                ) or 0
            ),
        }

    if role == "team_lead":
        employee_ids = managed_employee_ids(session, user)
        team_ids = managed_team_ids(session, user)
        user_ids = managed_user_ids(session, user)
        attendance_query = select(Attendance.status, func.count(Attendance.id)).join(
            Employee, Employee.id == Attendance.employee_id
        )
        leave_query = select(LeaveRequest.status, func.count(LeaveRequest.id)).where(
            LeaveRequest.employee_id.in_(employee_ids)
        ) if employee_ids else select(LeaveRequest.status, func.count(LeaveRequest.id)).where(False)
        task_query = select(Task.status, func.count(Task.id)).where(
            Task.assigned_to.in_(user_ids)
        ) if user_ids else select(Task.status, func.count(Task.id)).where(False)
        if team_ids:
            attendance_query = attendance_query.where(Employee.team_id.in_(team_ids))
        else:
            attendance_query = attendance_query.where(False)
        if start_date:
            attendance_query = attendance_query.where(Attendance.date >= start_date)
            leave_query = leave_query.where(LeaveRequest.end_date >= start_date)
            task_query = task_query.where(Task.due_date.is_(None) | (Task.due_date >= start_date))
        if end_date:
            attendance_query = attendance_query.where(Attendance.date <= end_date)
            leave_query = leave_query.where(LeaveRequest.start_date <= end_date)
            task_query = task_query.where(Task.due_date.is_(None) | (Task.due_date <= end_date))

        attendance_status = {
            name: int(count)
            for name, count in session.execute(
                attendance_query.group_by(Attendance.status)
            )
        }
        leave_status = {
            name: int(count)
            for name, count in session.execute(
                leave_query.group_by(LeaveRequest.status)
            )
        }
        task_status = {
            name: int(count)
            for name, count in session.execute(task_query.group_by(Task.status))
        }
        project_ids = list(
            session.scalars(
                select(project_members.c.project_id)
                .join(Employee, Employee.id == project_members.c.employee_id)
                .where(Employee.id.in_(employee_ids))
                .distinct()
            )
        ) if employee_ids else []
        project_rows = (
            session.scalars(
                select(Project).where(
                    Project.id.in_(project_ids),
                    Project.archived_at.is_(None),
                )
            ).all()
            if project_ids
            else []
        )
        intern_filter = (
            (Intern.team_id.in_(team_ids) if team_ids else False)
            | (Intern.mentor_id.in_(employee_ids) if employee_ids else False)
        )
        return {
            "scope": "team",
            "employees": len(employee_ids),
            "active_interns": int(
                session.scalar(
                    select(func.count(Intern.id)).where(
                        Intern.status == "active",
                        intern_filter,
                    )
                )
                or 0
            ),
            "active_projects": sum(
                1 for project in project_rows if project.status in {"planned", "active", "on_hold"}
            ),
            "overdue_projects": sum(
                1
                for project in project_rows
                if project.deadline
                and project.deadline < date.today()
                and project.status != "completed"
            ),
            "pending_approvals": leave_status.get("pending", 0),
            "attendance_by_status": attendance_status,
            "leave_by_status": leave_status,
            "tasks_by_status": task_status,
            "department_headcount": [],
        }

    attendance_query = select(Attendance.status, func.count(Attendance.id))
    leave_query = select(LeaveRequest.status, func.count(LeaveRequest.id))
    if start_date:
        attendance_query = attendance_query.where(Attendance.date >= start_date)
        leave_query = leave_query.where(LeaveRequest.end_date >= start_date)
    if end_date:
        attendance_query = attendance_query.where(Attendance.date <= end_date)
        leave_query = leave_query.where(LeaveRequest.start_date <= end_date)
    attendance_status = {
        name: int(count)
        for name, count in session.execute(
            attendance_query.group_by(Attendance.status)
        )
    }
    leave_status = {
        name: int(count)
        for name, count in session.execute(leave_query.group_by(LeaveRequest.status))
    }
    task_status = {
        name: int(count)
        for name, count in session.execute(
            select(Task.status, func.count(Task.id)).group_by(Task.status)
        )
    }
    from .models import Department

    department_headcount = [
        {"department": department or "Unassigned", "employees": int(count)}
        for department, count in session.execute(
            select(Department.name, func.count(Employee.id))
            .select_from(Employee)
            .outerjoin(Department, Department.id == Employee.department_id)
            .where(Employee.status == "active")
            .group_by(Department.name)
            .order_by(Department.name)
        )
    ]
    employees_total = int(
        session.scalar(select(func.count(Employee.id)).where(Employee.status == "active"))
        or 0
    )
    active_interns = int(
        session.scalar(select(func.count(Intern.id)).where(Intern.status == "active"))
        or 0
    )
    active_projects = int(
        session.scalar(
            select(func.count(Project.id)).where(
                Project.status.in_(("planned", "active", "on_hold")),
                Project.archived_at.is_(None),
            )
        ) or 0
    )
    projects_query = select(Project).where(Project.archived_at.is_(None))
    if role == "ceo":
        project_rows = session.scalars(projects_query.order_by(Project.deadline)).all()
    else:
        project_rows = session.scalars(projects_query.order_by(Project.deadline)).all()
    return {
        "scope": "executive" if role == "ceo" else "operational",
        "employees": employees_total,
        "active_interns": active_interns,
        "active_projects": active_projects,
        "overdue_projects": sum(
            1
            for item in project_rows
            if item.deadline and item.deadline < date.today() and item.status != "completed"
        ),
        "attendance_by_status": attendance_status,
        "leave_by_status": leave_status,
        "tasks_by_status": task_status,
        "department_headcount": department_headcount,
    }


@router.get("/reports/export/{resource}")
def export_workforce_csv(
    resource: str,
    request: Request,
    actor: Annotated[User, Depends(require_permission("data:export"))],
    session: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    allowed = {"attendance", "projects", "tasks", "leave"}
    if resource not in allowed:
        raise HTTPException(status_code=404, detail="Export resource not found.")
    _origin(request)
    role = _role(session, actor)
    if role == "ceo" and not has_permission(session, actor.role_id, "data:export"):
        raise HTTPException(status_code=403, detail="Export is not permitted.")
    if resource == "attendance":
        rows = [
            {
                "date": row.date.isoformat(),
                "employee_id": row.employee_id,
                "check_in": row.check_in.isoformat() if row.check_in else "",
                "check_out": row.check_out.isoformat() if row.check_out else "",
                "status": row.status,
            }
            for row in session.scalars(select(Attendance).order_by(Attendance.date.desc()))
        ]
    elif resource == "projects":
        rows = [
            {"id": row.id, "name": row.name, "client": row.client, "status": row.status, "deadline": row.deadline.isoformat() if row.deadline else ""}
            for row in session.scalars(select(Project).where(Project.archived_at.is_(None)))
        ]
    elif resource == "tasks":
        rows = [
            {"id": row.id, "title": row.title, "assigned_to": row.assigned_to, "priority": row.priority, "due_date": row.due_date.isoformat() if row.due_date else "", "status": row.status, "progress": row.progress}
            for row in session.scalars(select(Task).where(Task.archived_at.is_(None)))
        ]
    else:
        rows = [
            {"id": row.id, "employee_id": row.employee_id, "leave_type_id": row.leave_type_id, "start_date": row.start_date.isoformat(), "end_date": row.end_date.isoformat(), "requested_days": float(row.requested_days), "status": row.status}
            for row in session.scalars(select(LeaveRequest).order_by(LeaveRequest.created_at.desc()))
        ]
    output = io.StringIO()
    fieldnames = list(rows[0]) if rows else ["id"]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(
        {
            key: neutralize_spreadsheet_formula(value)
            for key, value in row.items()
        }
        for row in rows
    )
    session.add(
        ExportLog(user_id=actor.id, data_scope=resource, filters={}, status="success")
    )
    client = request.client
    session.add(
        AuditLog(
            actor_id=actor.id,
            action="workforce_export",
            module="exports",
            record_id=None,
            new_value={"resource": resource, "row_count": len(rows)},
            ip_address=client.host if client else None,
            request_id=request.headers.get("x-request-id", "")[:64] or None,
            result="success",
        )
    )
    session.commit()
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="deepvision-{resource}.csv"'},
    )


@router.get("/notifications")
def list_notifications(
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    return [
        {
            "id": item.id,
            "kind": item.kind,
            "title": item.title,
            "body": item.body,
            "record_type": item.record_type,
            "record_id": item.record_id,
            "read_at": item.read_at.isoformat() if item.read_at else None,
            "created_at": item.created_at.isoformat(),
        }
        for item in session.scalars(
            select(Notification)
            .where(Notification.user_id == user.id)
            .order_by(Notification.created_at.desc())
            .limit(50)
        )
    ]


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    item = session.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if item.read_at is None:
        from datetime import datetime, timezone

        item.read_at = datetime.now(timezone.utc)
        session.commit()
    return {"id": item.id, "read_at": item.read_at.isoformat()}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, int]:
    from datetime import datetime, timezone
    from sqlalchemy import update

    result = session.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(timezone.utc))
    )
    session.commit()
    return {"marked_read": int(result.rowcount or 0)}
