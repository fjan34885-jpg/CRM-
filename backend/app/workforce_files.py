from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .config import CORS_ORIGINS
from .database import get_db
from .models import (
    AuditLog,
    Employee,
    EmployeeDocument,
    Project,
    ProjectDocument,
    Task,
    TaskAttachment,
    User,
    project_members,
)
from .permissions import has_permission
from .workforce_dependencies import get_workforce_user, require_permission
from .workforce_file_storage import delete_stored_file, safe_filename, store_upload, stored_path


router = APIRouter(prefix="/api/workforce", tags=["Private documents"])


def _check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in CORS_ORIGINS:
        raise HTTPException(status_code=403, detail="Request origin is not allowed.")


def _audit(
    session: Session,
    request: Request,
    actor: User,
    module: str,
    action: str,
    record_id: str,
    filename: str,
) -> None:
    client = request.client
    session.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            module=module,
            record_id=record_id,
            new_value={"filename": filename},
            ip_address=client.host if client else None,
            request_id=request.headers.get("x-request-id", "")[:64] or None,
            result="success",
        )
    )


def _document_result(item: Any) -> dict[str, Any]:
    return {
        "id": item.id,
        "filename": item.original_filename,
        "content_type": item.content_type,
        "size_bytes": item.size_bytes,
        "created_at": item.created_at.isoformat(),
    }


def _employee_access(session: Session, employee_id: str, user: User) -> Employee:
    employee = session.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee record not found.")
    if has_permission(session, user.role_id, "documents:manage"):
        return employee
    if (
        has_permission(session, user.role_id, "documents:view_own")
        and employee.user_id == user.id
    ):
        return employee
    raise HTTPException(status_code=404, detail="Employee record not found.")


def _project_access(session: Session, project_id: str, user: User) -> Project:
    project = session.get(Project, project_id)
    if project is None or project.archived_at is not None:
        raise HTTPException(status_code=404, detail="Project not found.")
    if has_permission(session, user.role_id, "projects:manage"):
        return project
    employee = session.scalar(select(Employee).where(Employee.user_id == user.id))
    if employee and session.scalar(
        select(project_members.c.project_id).where(
            project_members.c.project_id == project.id,
            project_members.c.employee_id == employee.id,
        )
    ):
        return project
    raise HTTPException(status_code=404, detail="Project not found.")


def _task_access(session: Session, task_id: str, user: User) -> Task:
    task = session.get(Task, task_id)
    if task is None or task.archived_at is not None:
        raise HTTPException(status_code=404, detail="Task not found.")
    if task.assigned_to == user.id or has_permission(
        session, user.role_id, "tasks:view_all"
    ):
        return task
    raise HTTPException(status_code=404, detail="Task not found.")


def _download(path: Path, filename: str, content_type: str) -> FileResponse:
    return FileResponse(
        path,
        media_type=content_type,
        filename=safe_filename(filename),
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/employees/{employee_id}/documents")
def list_employee_documents(
    employee_id: str,
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    employee = _employee_access(session, employee_id, user)
    documents = session.scalars(
        select(EmployeeDocument)
        .where(EmployeeDocument.employee_id == employee.id)
        .order_by(EmployeeDocument.created_at.desc())
    )
    return [_document_result(item) for item in documents]


@router.post("/employees/{employee_id}/documents", status_code=201)
async def upload_employee_document(
    employee_id: str,
    request: Request,
    upload: Annotated[UploadFile, File()],
    actor: Annotated[User, Depends(require_permission("documents:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    employee = session.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee record not found.")
    key, filename, size, content_type = await store_upload(upload)
    document = EmployeeDocument(
        employee_id=employee.id,
        uploaded_by=actor.id,
        original_filename=filename,
        storage_key=key,
        content_type=content_type,
        size_bytes=size,
    )
    try:
        session.add(document)
        session.flush()
        _audit(session, request, actor, "employees", "employee_document_uploaded", document.id, filename)
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        delete_stored_file(key)
        raise
    return _document_result(document)


@router.get("/employees/{employee_id}/documents/{document_id}")
def download_employee_document(
    employee_id: str,
    document_id: str,
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    employee = _employee_access(session, employee_id, user)
    document = session.scalar(
        select(EmployeeDocument).where(
            EmployeeDocument.id == document_id,
            EmployeeDocument.employee_id == employee.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return _download(stored_path(document.storage_key), document.original_filename, document.content_type)


@router.get("/projects/{project_id}/documents")
def list_project_documents(
    project_id: str,
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    project = _project_access(session, project_id, user)
    documents = session.scalars(
        select(ProjectDocument)
        .where(ProjectDocument.project_id == project.id)
        .order_by(ProjectDocument.created_at.desc())
    )
    return [_document_result(item) for item in documents]


@router.post("/projects/{project_id}/documents", status_code=201)
async def upload_project_document(
    project_id: str,
    request: Request,
    upload: Annotated[UploadFile, File()],
    actor: Annotated[User, Depends(require_permission("projects:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    project = session.get(Project, project_id)
    if project is None or project.archived_at is not None:
        raise HTTPException(status_code=404, detail="Project not found.")
    key, filename, size, content_type = await store_upload(upload)
    document = ProjectDocument(
        project_id=project.id,
        uploaded_by=actor.id,
        original_filename=filename,
        storage_key=key,
        content_type=content_type,
        size_bytes=size,
    )
    try:
        session.add(document)
        session.flush()
        _audit(session, request, actor, "projects", "project_document_uploaded", document.id, filename)
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        delete_stored_file(key)
        raise
    return _document_result(document)


@router.get("/projects/{project_id}/documents/{document_id}")
def download_project_document(
    project_id: str,
    document_id: str,
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    project = _project_access(session, project_id, user)
    document = session.scalar(
        select(ProjectDocument).where(
            ProjectDocument.id == document_id,
            ProjectDocument.project_id == project.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return _download(stored_path(document.storage_key), document.original_filename, document.content_type)


@router.get("/tasks/{task_id}/attachments")
def list_task_attachments(
    task_id: str,
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    task = _task_access(session, task_id, user)
    attachments = session.scalars(
        select(TaskAttachment)
        .where(TaskAttachment.task_id == task.id)
        .order_by(TaskAttachment.created_at.desc())
    )
    return [_document_result(item) for item in attachments]


@router.post("/tasks/{task_id}/attachments", status_code=201)
async def upload_task_attachment(
    task_id: str,
    request: Request,
    upload: Annotated[UploadFile, File()],
    actor: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _check_origin(request)
    task = _task_access(session, task_id, actor)
    if task.assigned_to != actor.id and not has_permission(
        session, actor.role_id, "tasks:create_assign"
    ):
        raise HTTPException(status_code=403, detail="You cannot upload to this task.")
    key, filename, size, content_type = await store_upload(upload)
    attachment = TaskAttachment(
        task_id=task.id,
        uploaded_by=actor.id,
        original_filename=filename,
        storage_key=key,
        content_type=content_type,
        size_bytes=size,
    )
    try:
        session.add(attachment)
        session.flush()
        _audit(session, request, actor, "tasks", "task_attachment_uploaded", attachment.id, filename)
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        delete_stored_file(key)
        raise
    return _document_result(attachment)


@router.get("/tasks/{task_id}/attachments/{attachment_id}")
def download_task_attachment(
    task_id: str,
    attachment_id: str,
    user: Annotated[User, Depends(get_workforce_user)],
    session: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    task = _task_access(session, task_id, user)
    attachment = session.scalar(
        select(TaskAttachment).where(
            TaskAttachment.id == attachment_id,
            TaskAttachment.task_id == task.id,
        )
    )
    if attachment is None:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    return _download(stored_path(attachment.storage_key), attachment.original_filename, attachment.content_type)
