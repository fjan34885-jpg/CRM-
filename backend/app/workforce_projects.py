from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import CORS_ORIGINS
from .database import get_db
from .models import (
    AuditLog,
    Employee,
    Notification,
    Project,
    Task,
    TaskComment,
    TaskHistory,
    TaskTimeLog,
    Team,
    User,
    project_members,
)
from .workforce_dependencies import get_workforce_user, require_permission
from .permissions import has_permission
from .workforce_scope import managed_employee_ids, managed_team_ids, managed_user_ids
from .workforce_schemas import (
    ConfirmSensitiveAction,
    ProjectCreate,
    ProjectMembersUpdate,
    ProjectUpdate,
    TaskCommentCreate,
    TaskCreate,
    TaskStatusUpdate,
    TaskTimeLogCreate,
)


router = APIRouter(prefix="/api/workforce", tags=["Projects and tasks"])


def _check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in CORS_ORIGINS:
        raise HTTPException(status_code=403, detail="Request origin is not allowed.")


def _role_name(session: Session, user: User) -> str:
    from .models import Role

    role = session.get(Role, user.role_id)
    if role is None:
        raise HTTPException(status_code=403, detail="User role is not available.")
    return role.name


def _audit(
    session: Session,
    request: Request,
    actor: User,
    module: str,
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
            module=module,
            record_id=record_id,
            old_value=old_value,
            new_value=new_value,
            ip_address=client.host if client else None,
            request_id=request.headers.get("x-request-id", "")[:64] or None,
            result="success",
        )
    )


def _project_result(session: Session, project: Project) -> dict[str, Any]:
    member_count = session.scalar(
        select(func.count())
        .select_from(project_members)
        .where(project_members.c.project_id == project.id)
    ) or 0
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "client": project.client,
        "start_date": project.start_date.isoformat() if project.start_date else None,
        "deadline": project.deadline.isoformat() if project.deadline else None,
        "status": project.status,
        "member_count": int(member_count),
    }


def _task_result(session: Session, task: Task) -> dict[str, Any]:
    assigned = session.get(User, task.assigned_to) if task.assigned_to else None
    project = session.get(Project, task.project_id) if task.project_id else None
    return {
        "id": task.id,
        "project_id": task.project_id,
        "project_name": project.name if project else None,
        "assigned_to": task.assigned_to,
        "assignee": assigned.name if assigned else None,
        "title": task.title,
        "description": task.description,
        "priority": task.priority,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "status": task.status,
        "progress": task.progress,
        "time_minutes": int(
            session.scalar(
                select(func.coalesce(func.sum(TaskTimeLog.minutes), 0)).where(
                    TaskTimeLog.task_id == task.id
                )
            )
            or 0
        ),
    }


def _accessible_task(session: Session, task_id: str, user: User) -> Task:
    task = session.get(Task, task_id)
    if task is None or task.archived_at is not None:
        raise HTTPException(status_code=404, detail="Task not found.")
    role = _role_name(session, user)
    can_view_all = role == "admin" and has_permission(
        session, user.role_id, "tasks:view_all"
    )
    can_view_team = (
        role == "team_lead"
        and has_permission(session, user.role_id, "tasks:view_all")
        and task.assigned_to in managed_user_ids(session, user)
    )
    if task.assigned_to != user.id and not can_view_all and not can_view_team:
        raise HTTPException(status_code=404, detail="Task not found.")
    return task


def _team_lead_project_ids(session: Session, user: User) -> list[str]:
    employee_ids = managed_employee_ids(session, user)
    query = select(project_members.c.project_id).join(
        Employee, Employee.id == project_members.c.employee_id
    )
    if employee_ids:
        query = query.where(Employee.id.in_(employee_ids))
    else:
        query = query.where(False)
    return list(
        session.scalars(
            query.union(select(Project.id).where(Project.created_by == user.id))
        )
    )


def _require_project_scope(session: Session, project: Project, user: User) -> None:
    if _role_name(session, user) == "team_lead" and project.id not in _team_lead_project_ids(session, user):
        raise HTTPException(status_code=404, detail="Project not found.")


def _validate_team_members(
    session: Session, user: User, employee_ids: list[str]
) -> None:
    if _role_name(session, user) != "team_lead":
        return
    allowed = set(managed_employee_ids(session, user))
    if not employee_ids or not set(employee_ids).issubset(allowed):
        raise HTTPException(
            status_code=403,
            detail="Projects may only be assigned to employees in your teams.",
        )


@router.get("/projects")
def list_projects(
    user: Annotated[User, Depends(require_permission("projects:view_assigned"))],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    query = select(Project).where(Project.archived_at.is_(None))
    role = _role_name(session, user)
    can_manage = role == "admin" and has_permission(
        session, user.role_id, "projects:manage"
    )
    if not can_manage:
        employee = session.scalar(select(Employee).where(Employee.user_id == user.id))
        if role == "team_lead":
            project_ids = _team_lead_project_ids(session, user)
            query = query.where(Project.id.in_(project_ids)) if project_ids else query.where(False)
        else:
            if employee is None:
                return []
            query = query.join(
                project_members, project_members.c.project_id == Project.id
            ).where(project_members.c.employee_id == employee.id)
    projects = session.scalars(query.order_by(Project.deadline, Project.name)).all()
    return [_project_result(session, item) for item in projects]


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    request: Request,
    payload: ProjectCreate,
    actor: Annotated[User, Depends(require_permission("projects:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    if payload.start_date and payload.deadline and payload.deadline < payload.start_date:
        raise HTTPException(status_code=422, detail="Project deadline cannot precede its start date.")
    _validate_team_members(session, actor, payload.member_employee_ids)
    project = Project(
        name=payload.name.strip(),
        description=payload.description.strip(),
        client=payload.client.strip(),
        start_date=payload.start_date,
        deadline=payload.deadline,
        status=payload.status,
        created_by=actor.id,
    )
    session.add(project)
    session.flush()
    if payload.member_employee_ids:
        _replace_members(session, project.id, payload.member_employee_ids)
    _audit(
        session, request, actor, "projects", "project_created", project.id, new_value={
            "name": project.name,
            "client": project.client,
            "status": project.status,
        }
    )
    session.commit()
    return _project_result(session, project)


@router.patch("/projects/{project_id}")
def update_project(
    project_id: str,
    request: Request,
    payload: ProjectUpdate,
    actor: Annotated[User, Depends(require_permission("projects:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    project = session.get(Project, project_id)
    if project is None or project.archived_at is not None:
        raise HTTPException(status_code=404, detail="Project not found.")
    _require_project_scope(session, project, actor)
    data = payload.model_dump(exclude_unset=True)
    start_date = data.get("start_date", project.start_date)
    deadline = data.get("deadline", project.deadline)
    if start_date and deadline and deadline < start_date:
        raise HTTPException(status_code=422, detail="Project deadline cannot precede its start date.")
    old = {"name": project.name, "client": project.client, "status": project.status}
    for key, value in data.items():
        if key in {"name", "client", "description"} and value is not None:
            value = value.strip()
        setattr(project, key, value)
    new = {"name": project.name, "client": project.client, "status": project.status}
    _audit(session, request, actor, "projects", "project_updated", project.id, old, new)
    session.commit()
    return _project_result(session, project)


@router.put("/projects/{project_id}/members")
def update_project_members(
    project_id: str,
    request: Request,
    payload: ProjectMembersUpdate,
    actor: Annotated[User, Depends(require_permission("projects:assign_members"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    project = session.get(Project, project_id)
    if project is None or project.archived_at is not None:
        raise HTTPException(status_code=404, detail="Project not found.")
    _require_project_scope(session, project, actor)
    _validate_team_members(session, actor, payload.employee_ids)
    _replace_members(session, project.id, payload.employee_ids)
    _audit(
        session,
        request,
        actor,
        "projects",
        "project_members_updated",
        project.id,
        new_value={"employee_ids": payload.employee_ids},
    )
    session.commit()
    return _project_result(session, project)


@router.post("/projects/{project_id}/archive", dependencies=[Depends(require_permission("sensitive_data:delete"))])
def archive_project(
    project_id: str,
    request: Request,
    payload: ConfirmSensitiveAction,
    actor: Annotated[User, Depends(require_permission("projects:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Project archive confirmation is required.")
    project = session.get(Project, project_id)
    if project is None or project.archived_at is not None:
        raise HTTPException(status_code=404, detail="Project not found.")
    project.archived_at = datetime.now(timezone.utc)
    old = {"status": project.status, "archived_at": None}
    project.status = "completed"
    _audit(
        session,
        request,
        actor,
        "projects",
        "project_archived",
        project.id,
        old,
        {"status": project.status, "reason": payload.reason.strip()},
    )
    session.commit()
    return {"id": project.id, "status": project.status, "archived": True}


def _replace_members(session: Session, project_id: str, employee_ids: list[str]) -> None:
    unique_ids = set(employee_ids)
    employees = session.scalars(
        select(Employee).where(Employee.id.in_(unique_ids), Employee.status == "active")
    ).all() if unique_ids else []
    if len(employees) != len(unique_ids):
        raise HTTPException(status_code=422, detail="All project members must be active employees.")
    session.execute(
        project_members.delete().where(project_members.c.project_id == project_id)
    )
    session.execute(
        project_members.insert(),
        [
            {"project_id": project_id, "employee_id": employee_id, "role_in_project": "member"}
            for employee_id in sorted(unique_ids)
        ],
    ) if unique_ids else None


@router.get("/tasks")
def list_tasks(
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    role = _role_name(session, user)
    if role == "admin" and has_permission(session, user.role_id, "tasks:view_all"):
        query = select(Task).where(Task.archived_at.is_(None))
    elif role == "team_lead" and has_permission(
        session, user.role_id, "tasks:view_all"
    ):
        user_ids = managed_user_ids(session, user)
        query = (
            select(Task).where(
                Task.assigned_to.in_(user_ids),
                Task.archived_at.is_(None),
            )
            if user_ids
            else select(Task).where(False)
        )
    else:
        query = select(Task).where(
            Task.assigned_to == user.id,
            Task.archived_at.is_(None),
        )
    tasks = session.scalars(query.order_by(Task.due_date, Task.priority.desc())).all()
    return [_task_result(session, item) for item in tasks]


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(
    request: Request,
    payload: TaskCreate,
    actor: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    role = _role_name(session, actor)
    if role == "employee":
        if not has_permission(session, actor.role_id, "tasks:create_own"):
            raise HTTPException(status_code=403, detail="You are not allowed to create tasks.")
        if payload.assigned_to not in (None, actor.id):
            raise HTTPException(status_code=403, detail="You may only create tasks for yourself.")
        assignee_id = actor.id
    else:
        if not has_permission(session, actor.role_id, "tasks:create_assign"):
            raise HTTPException(status_code=403, detail="You are not allowed to assign tasks.")
        assignee_id = payload.assigned_to
    assignee = session.get(User, assignee_id) if assignee_id else None
    if assignee is None or assignee.status != "active":
        raise HTTPException(status_code=422, detail="Task assignee must be an active user.")
    if _role_name(session, actor) == "team_lead":
        if assignee.id not in managed_user_ids(session, actor):
            raise HTTPException(
                status_code=403,
                detail="Tasks may only be assigned to employees in your teams.",
            )
    if payload.project_id:
        project = session.get(Project, payload.project_id)
        if project is None or project.archived_at is not None:
            raise HTTPException(status_code=422, detail="Select an active project.")
        _require_project_scope(session, project, actor)
        if role == "employee":
            employee = session.scalar(
                select(Employee).where(Employee.user_id == actor.id)
            )
            if employee is None or session.scalar(
                select(project_members.c.project_id).where(
                    project_members.c.project_id == project.id,
                    project_members.c.employee_id == employee.id,
                )
            ) is None:
                raise HTTPException(
                    status_code=403,
                    detail="You may only add personal tasks to projects you belong to.",
                )
    task = Task(
        project_id=payload.project_id,
        assigned_to=assignee.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        priority=payload.priority,
        due_date=payload.due_date,
        created_by=actor.id,
    )
    session.add(task)
    session.flush()
    session.add(
        TaskHistory(
            task_id=task.id,
            actor_id=actor.id,
            new_value={"status": task.status, "progress": task.progress},
        )
    )
    session.add(
        Notification(
            user_id=assignee.id,
            kind="task_assigned",
            title="A task was assigned to you",
            body=task.title,
            record_type="task",
            record_id=task.id,
        )
    )
    _audit(
        session,
        request,
        actor,
        "tasks",
        "task_created",
        task.id,
        new_value={"assigned_to": assignee.id, "title": task.title},
    )
    session.commit()
    return _task_result(session, task)


@router.patch("/tasks/{task_id}/status")
def update_task_status(
    task_id: str,
    request: Request,
    payload: TaskStatusUpdate,
    actor: Annotated[User, Depends(require_permission("tasks:update_own_status"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    task = _accessible_task(session, task_id, actor)
    old = {"status": task.status, "progress": task.progress}
    task.status = payload.status
    task.progress = 100 if payload.status == "completed" else payload.progress
    new = {"status": task.status, "progress": task.progress}
    session.add(TaskHistory(task_id=task.id, actor_id=actor.id, old_value=old, new_value=new))
    _audit(session, request, actor, "tasks", "task_status_updated", task.id, old, new)
    session.commit()
    return _task_result(session, task)


@router.get("/tasks/{task_id}/comments")
def list_task_comments(
    task_id: str,
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    task = _accessible_task(session, task_id, user)
    rows = session.execute(
        select(TaskComment, User.name)
        .join(User, User.id == TaskComment.author_id)
        .where(TaskComment.task_id == task.id)
        .order_by(TaskComment.created_at)
    )
    return [
        {
            "id": comment.id,
            "author": author_name,
            "body": comment.body,
            "created_at": comment.created_at.isoformat(),
        }
        for comment, author_name in rows
    ]


@router.post("/tasks/{task_id}/comments", status_code=status.HTTP_201_CREATED)
def add_task_comment(
    task_id: str,
    request: Request,
    payload: TaskCommentCreate,
    actor: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    task = _accessible_task(session, task_id, actor)
    comment = TaskComment(task_id=task.id, author_id=actor.id, body=payload.body.strip())
    session.add(comment)
    session.flush()
    _audit(session, request, actor, "tasks", "task_comment_added", task.id)
    session.commit()
    return {
        "id": comment.id,
        "author": actor.name,
        "body": comment.body,
        "created_at": comment.created_at.isoformat(),
    }


@router.get("/tasks/{task_id}/time-logs")
def list_task_time_logs(
    task_id: str,
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    task = _accessible_task(session, task_id, user)
    return [
        {
            "id": item.id,
            "user_id": item.user_id,
            "user_name": session.get(User, item.user_id).name,
            "minutes": item.minutes,
            "description": item.description,
            "logged_at": item.logged_at.isoformat(),
        }
        for item in session.scalars(
            select(TaskTimeLog)
            .where(TaskTimeLog.task_id == task.id)
            .order_by(TaskTimeLog.logged_at.desc())
        )
    ]


@router.post("/tasks/{task_id}/time-logs", status_code=status.HTTP_201_CREATED)
def create_task_time_log(
    task_id: str,
    request: Request,
    payload: TaskTimeLogCreate,
    actor: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    task = _accessible_task(session, task_id, actor)
    if task.assigned_to != actor.id:
        raise HTTPException(
            status_code=403,
            detail="Only the task assignee may log time against this task.",
        )
    entry = TaskTimeLog(
        task_id=task.id,
        user_id=actor.id,
        minutes=payload.minutes,
        description=payload.description.strip(),
    )
    session.add(entry)
    session.flush()
    _audit(
        session,
        request,
        actor,
        "tasks",
        "task_time_logged",
        task.id,
        new_value={"minutes": entry.minutes, "description": entry.description},
    )
    session.commit()
    return {
        "id": entry.id,
        "user_id": actor.id,
        "user_name": actor.name,
        "minutes": entry.minutes,
        "description": entry.description,
        "logged_at": entry.logged_at.isoformat(),
    }
