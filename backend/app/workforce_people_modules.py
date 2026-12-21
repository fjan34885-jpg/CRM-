from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .config import CORS_ORIGINS
from .database import get_db
from .models import (
    Announcement,
    AuditLog,
    Department,
    Employee,
    Intern,
    InternCertificate,
    InternEvaluation,
    Meeting,
    MeetingActionItem,
    MeetingNote,
    Notification,
    Role,
    Team,
    User,
    meeting_participants,
)
from .permissions import has_permission
from .workforce_dependencies import require_permission
from .workforce_schemas import (
    AnnouncementCreate,
    InternCreate,
    InternEvaluationCreate,
    InternUpdate,
    MeetingActionCreate,
    MeetingActionUpdate,
    MeetingCreate,
    MeetingNotesUpdate,
    MeetingRequestCreate,
)
from .workforce_security import hash_password, require_strong_password
from .workforce_scope import (
    managed_employee_ids,
    managed_team_ids,
    managed_user_ids,
    role_name,
)


router = APIRouter(prefix="/api/workforce", tags=["Interns, meetings, announcements"])


def _origin(request: Request) -> None:
    value = request.headers.get("origin")
    if value and value not in CORS_ORIGINS:
        raise HTTPException(status_code=403, detail="Request origin is not allowed.")


def _role(session: Session, user: User) -> str:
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
    record_id: str | None,
    new_value: dict[str, Any] | None = None,
    old_value: dict[str, Any] | None = None,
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


def _intern_result(session: Session, item: Intern, role: str) -> dict[str, Any]:
    user = session.get(User, item.user_id)
    department = session.get(Department, item.department_id) if item.department_id else None
    mentor = session.get(Employee, item.mentor_id) if item.mentor_id else None
    mentor_user = session.get(User, mentor.user_id) if mentor else None
    result = {
        "id": item.id,
        "user_id": item.user_id,
        "name": user.name if user else "",
        "email": user.email if user else "",
        "intern_code": item.intern_code,
        "department_id": item.department_id,
        "department": department.name if department else None,
        "mentor_id": item.mentor_id,
        "mentor": mentor_user.name if mentor_user else None,
        "start_date": item.start_date.isoformat(),
        "end_date": item.end_date.isoformat(),
        "status": item.status,
        "certificate_status": item.certificate_status,
    }
    if role == "admin":
        result["stipend"] = float(item.stipend) if item.stipend is not None else None
    return result


@router.get("/interns")
def list_interns(
    user: Annotated[User, Depends(require_permission("interns:view_own"))],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    role = _role(session, user)
    if role == "ceo" and not has_permission(session, user.role_id, "reports:view"):
        raise HTTPException(status_code=403, detail="Intern reports are not permitted.")
    if role == "admin" and not has_permission(session, user.role_id, "interns:manage"):
        raise HTTPException(status_code=403, detail="Intern management is not permitted.")
    query = select(Intern).join(User, User.id == Intern.user_id)
    if role == "employee":
        query = query.where(Intern.user_id == user.id)
    elif role == "team_lead":
        team_ids = managed_team_ids(session, user)
        employee_ids = managed_employee_ids(session, user)
        if team_ids or employee_ids:
            query = query.where(
                (Intern.team_id.in_(team_ids) if team_ids else False)
                | (Intern.mentor_id.in_(employee_ids) if employee_ids else False)
            )
        else:
            query = query.where(False)
    elif role not in {"admin", "ceo"}:
        raise HTTPException(status_code=403, detail="Intern records are unavailable.")
    return [
        _intern_result(session, item, role)
        for item in session.scalars(query.order_by(Intern.start_date.desc()))
    ]


@router.post("/interns", status_code=status.HTTP_201_CREATED)
def create_intern(
    request: Request,
    payload: InternCreate,
    actor: Annotated[User, Depends(require_permission("interns:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _origin(request)
    require_strong_password(payload.password)
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=422, detail="Internship end date cannot precede start date.")
    if session.scalar(select(User.id).where(func.lower(User.email) == payload.email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    if session.scalar(select(Intern.id).where(Intern.intern_code == payload.intern_code)):
        raise HTTPException(status_code=409, detail="Intern code is already in use.")
    if payload.department_id and session.get(Department, payload.department_id) is None:
        raise HTTPException(status_code=422, detail="Department does not exist.")
    if payload.mentor_id:
        mentor = session.get(Employee, payload.mentor_id)
        if mentor is None or mentor.status != "active":
            raise HTTPException(status_code=422, detail="Mentor must be an active employee.")
    if payload.team_id and session.get(Team, payload.team_id) is None:
        raise HTTPException(status_code=422, detail="Team does not exist.")
    if role_name(session, actor) == "team_lead":
        if payload.mentor_id not in managed_employee_ids(session, actor):
            raise HTTPException(
                status_code=403,
                detail="Interns must be assigned a mentor in your team.",
            )
    employee_role = session.scalar(select(Role).where(Role.name == "employee"))
    if employee_role is None:
        raise RuntimeError("The employee role has not been seeded.")
    account = User(
        name=payload.name.strip(),
        email=payload.email,
        password_hash=hash_password(payload.password),
        role_id=employee_role.id,
        status="active",
    )
    session.add(account)
    session.flush()
    intern = Intern(
        user_id=account.id,
        intern_code=payload.intern_code,
        department_id=payload.department_id,
        team_id=(
            session.get(Employee, payload.mentor_id).team_id
            if role_name(session, actor) == "team_lead"
            else payload.team_id
            or (
                session.get(Employee, payload.mentor_id).team_id
                if payload.mentor_id
                else None
            )
        ),
        mentor_id=payload.mentor_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        stipend=payload.stipend,
        status="active",
    )
    session.add(intern)
    session.flush()
    session.add(
        InternCertificate(intern_id=intern.id, status="pending")
    )
    _audit(
        session,
        request,
        actor,
        "interns",
        "intern_created",
        intern.id,
        {
            "intern_code": intern.intern_code,
            "department_id": intern.department_id,
            "mentor_id": intern.mentor_id,
        },
    )
    session.commit()
    return _intern_result(session, intern, "admin")


@router.patch("/interns/{intern_id}")
def update_intern(
    intern_id: str,
    request: Request,
    payload: InternUpdate,
    actor: Annotated[User, Depends(require_permission("interns:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _origin(request)
    item = session.get(Intern, intern_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Intern record not found.")
    if role_name(session, actor) == "team_lead" and item.team_id not in managed_team_ids(session, actor):
        raise HTTPException(status_code=404, detail="Intern record not found.")
    changes = payload.model_dump(exclude_unset=True)
    start = changes.get("start_date", item.start_date)
    end = changes.get("end_date", item.end_date)
    if end < start:
        raise HTTPException(status_code=422, detail="Internship end date cannot precede start date.")
    if changes.get("department_id") and session.get(Department, changes["department_id"]) is None:
        raise HTTPException(status_code=422, detail="Department does not exist.")
    if changes.get("mentor_id"):
        mentor = session.get(Employee, changes["mentor_id"])
        if mentor is None or mentor.status != "active":
            raise HTTPException(status_code=422, detail="Mentor must be an active employee.")
        if role_name(session, actor) == "team_lead" and mentor.id not in managed_employee_ids(session, actor):
            raise HTTPException(status_code=403, detail="Mentor must belong to your team.")
    if role_name(session, actor) == "team_lead":
        changes.pop("team_id", None)
    elif changes.get("team_id") and session.get(Team, changes["team_id"]) is None:
        raise HTTPException(status_code=422, detail="Team does not exist.")
    old = {
        "status": item.status,
        "department_id": item.department_id,
        "mentor_id": item.mentor_id,
        "certificate_status": item.certificate_status,
    }
    for key, value in changes.items():
        setattr(item, key, value)
    certificate = session.scalar(
        select(InternCertificate).where(InternCertificate.intern_id == item.id)
    )
    if certificate and item.certificate_status != certificate.status:
        certificate.status = item.certificate_status
        if item.certificate_status == "issued":
            certificate.issued_at = datetime.now(timezone.utc)
    _audit(
        session,
        request,
        actor,
        "interns",
        "intern_updated",
        item.id,
        new_value={
            "status": item.status,
            "department_id": item.department_id,
            "mentor_id": item.mentor_id,
            "certificate_status": item.certificate_status,
        },
        old_value=old,
    )
    session.commit()
    return _intern_result(session, item, "admin")


@router.get("/interns/{intern_id}/evaluations")
def list_intern_evaluations(
    intern_id: str,
    user: Annotated[User, Depends(require_permission("interns:view_own"))],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    intern = session.get(Intern, intern_id)
    if intern is None:
        raise HTTPException(status_code=404, detail="Intern record not found.")
    role = _role(session, user)
    if role == "employee" and intern.user_id != user.id:
        raise HTTPException(status_code=404, detail="Intern record not found.")
    if role not in {"employee", "admin", "ceo", "team_lead"}:
        raise HTTPException(status_code=403, detail="Evaluation access is unavailable.")
    if role == "ceo" and not has_permission(session, user.role_id, "reports:view"):
        raise HTTPException(status_code=403, detail="Intern reports are not permitted.")
    if role == "admin" and not has_permission(session, user.role_id, "interns:manage"):
        raise HTTPException(status_code=403, detail="Intern management is not permitted.")
    if role == "team_lead" and intern.team_id not in managed_team_ids(session, user):
        raise HTTPException(status_code=404, detail="Intern record not found.")
    return [
        {
            "id": row.id,
            "score": float(row.score),
            "feedback": row.feedback,
            "evaluated_at": row.evaluated_at.isoformat(),
        }
        for row in session.scalars(
            select(InternEvaluation)
            .where(InternEvaluation.intern_id == intern.id)
            .order_by(InternEvaluation.evaluated_at.desc())
        )
    ]


@router.post("/interns/{intern_id}/evaluations", status_code=status.HTTP_201_CREATED)
def create_intern_evaluation(
    intern_id: str,
    request: Request,
    payload: InternEvaluationCreate,
    actor: Annotated[User, Depends(require_permission("interns:manage"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _origin(request)
    intern = session.get(Intern, intern_id)
    if intern is None:
        raise HTTPException(status_code=404, detail="Intern record not found.")
    if role_name(session, actor) == "team_lead" and intern.team_id not in managed_team_ids(session, actor):
        raise HTTPException(status_code=404, detail="Intern record not found.")
    evaluation = InternEvaluation(
        intern_id=intern.id,
        evaluator_id=actor.id,
        score=payload.score,
        feedback=payload.feedback.strip(),
    )
    session.add(evaluation)
    session.flush()
    _audit(
        session,
        request,
        actor,
        "interns",
        "intern_evaluation_created",
        intern.id,
        {"score": float(evaluation.score)},
    )
    session.commit()
    return {
        "id": evaluation.id,
        "score": float(evaluation.score),
        "feedback": evaluation.feedback,
        "evaluated_at": evaluation.evaluated_at.isoformat(),
    }


def _meeting_result(session: Session, meeting: Meeting) -> dict[str, Any]:
    participants = session.execute(
        select(User.id, User.name)
        .join(meeting_participants, meeting_participants.c.user_id == User.id)
        .where(meeting_participants.c.meeting_id == meeting.id)
    ).all()
    note = session.scalar(select(MeetingNote).where(MeetingNote.meeting_id == meeting.id))
    actions = session.scalars(
        select(MeetingActionItem)
        .where(MeetingActionItem.meeting_id == meeting.id)
        .order_by(MeetingActionItem.due_date)
    ).all()
    return {
        "id": meeting.id,
        "title": meeting.title,
        "agenda": meeting.agenda,
        "scheduled_at": meeting.scheduled_at.isoformat(),
        "ends_at": meeting.ends_at.isoformat() if meeting.ends_at else None,
        "organizer_id": meeting.created_by,
        "status": meeting.status,
        "link": meeting.link,
        "is_request": meeting.is_request,
        "participants": [{"id": user_id, "name": name} for user_id, name in participants],
        "notes": note.body if note and note.published_at else None,
        "action_items": [
            {
                "id": action.id,
                "title": action.title,
                "assigned_to": action.assigned_to,
                "due_date": action.due_date.isoformat() if action.due_date else None,
                "status": action.status,
            }
            for action in actions
        ],
    }


def _validate_participants(session: Session, ids: list[str], actor_id: str) -> list[str]:
    unique_ids = set(ids) | {actor_id}
    users = session.scalars(
        select(User).where(User.id.in_(unique_ids), User.status == "active")
    ).all()
    if len(users) != len(unique_ids):
        raise HTTPException(status_code=422, detail="All meeting participants must be active accounts.")
    return sorted(unique_ids)


def _validate_meeting_team_scope(
    session: Session, actor: User, user_ids: list[str]
) -> None:
    allowed_user_ids = set(managed_user_ids(session, actor)) | {actor.id}
    if _role(session, actor) == "team_lead" and not set(user_ids).issubset(
        allowed_user_ids
    ):
        raise HTTPException(
            status_code=403,
            detail="Team Leads may only invite people in their managed teams.",
        )


def _insert_participants(session: Session, meeting_id: str, user_ids: list[str]) -> None:
    session.execute(
        meeting_participants.insert(),
        [{"meeting_id": meeting_id, "user_id": item} for item in user_ids],
    )


@router.get("/meetings")
def list_meetings(
    user: Annotated[User, Depends(require_permission("meetings:view_notes"))],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    role = _role(session, user)
    query = select(Meeting).where(Meeting.status != "cancelled")
    if role not in {"admin", "ceo"}:
        query = query.join(
            meeting_participants, meeting_participants.c.meeting_id == Meeting.id
        ).where(meeting_participants.c.user_id == user.id, Meeting.is_request.is_(False))
    elif role == "admin":
        query = query.where(Meeting.is_request.is_(False))
    return [
        _meeting_result(session, item)
        for item in session.scalars(query.order_by(Meeting.scheduled_at))
    ]


@router.get("/meetings/requests")
def list_meeting_requests(
    user: Annotated[User, Depends(require_permission("meetings:schedule"))],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    if _role(session, user) not in {"admin", "team_lead"}:
        raise HTTPException(status_code=403, detail="Only administrators and Team Leads may review meeting requests.")
    query = select(Meeting).where(Meeting.is_request.is_(True))
    if _role(session, user) == "team_lead":
        user_ids = managed_user_ids(session, user)
        query = (
            query.join(
                meeting_participants,
                meeting_participants.c.meeting_id == Meeting.id,
            ).where(
                meeting_participants.c.user_id.in_(set(user_ids) | {user.id})
            )
            if user_ids
            else query.where(Meeting.created_by == user.id)
        )
    return [
        _meeting_result(session, item)
        for item in session.scalars(query.order_by(Meeting.scheduled_at)).unique()
    ]


@router.post("/meetings/requests", status_code=status.HTTP_201_CREATED)
def request_meeting(
    request: Request,
    payload: MeetingRequestCreate,
    actor: Annotated[User, Depends(require_permission("meetings:schedule"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _origin(request)
    if payload.ends_at and payload.ends_at <= payload.scheduled_at:
        raise HTTPException(status_code=422, detail="Meeting end must be after its start.")
    meeting = Meeting(
        title=payload.title.strip(),
        agenda=payload.agenda.strip(),
        scheduled_at=payload.scheduled_at,
        ends_at=payload.ends_at,
        created_by=actor.id,
        status="requested",
        is_request=True,
    )
    session.add(meeting)
    session.flush()
    user_ids = _validate_participants(session, payload.participant_ids, actor.id)
    _validate_meeting_team_scope(session, actor, user_ids)
    _insert_participants(session, meeting.id, user_ids)
    _audit(session, request, actor, "meetings", "meeting_requested", meeting.id)
    session.commit()
    return _meeting_result(session, meeting)


@router.post("/meetings", status_code=status.HTTP_201_CREATED)
def create_meeting(
    request: Request,
    payload: MeetingCreate,
    actor: Annotated[User, Depends(require_permission("meetings:schedule"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _origin(request)
    if _role(session, actor) not in {"admin", "team_lead"}:
        raise HTTPException(status_code=403, detail="Only administrators and Team Leads can schedule meetings.")
    if payload.ends_at and payload.ends_at <= payload.scheduled_at:
        raise HTTPException(status_code=422, detail="Meeting end must be after its start.")
    meeting = Meeting(
        title=payload.title.strip(),
        agenda=payload.agenda.strip(),
        scheduled_at=payload.scheduled_at,
        ends_at=payload.ends_at,
        created_by=actor.id,
        link=payload.link.strip(),
        status="scheduled",
    )
    session.add(meeting)
    session.flush()
    user_ids = _validate_participants(session, payload.participant_ids, actor.id)
    _validate_meeting_team_scope(session, actor, user_ids)
    _insert_participants(session, meeting.id, user_ids)
    for user_id in user_ids:
        session.add(
            Notification(
                user_id=user_id,
                kind="meeting_scheduled",
                title="A meeting was scheduled",
                body=meeting.title,
                record_type="meeting",
                record_id=meeting.id,
            )
        )
    _audit(session, request, actor, "meetings", "meeting_scheduled", meeting.id)
    session.commit()
    return _meeting_result(session, meeting)


@router.post("/meetings/requests/{meeting_id}/schedule")
def schedule_meeting_request(
    meeting_id: str,
    request: Request,
    actor: Annotated[User, Depends(require_permission("meetings:schedule"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _origin(request)
    meeting = session.get(Meeting, meeting_id)
    if meeting is None or not meeting.is_request or meeting.status != "requested":
        raise HTTPException(status_code=404, detail="Meeting request not found.")
    if _role(session, actor) not in {"admin", "team_lead"}:
        raise HTTPException(status_code=403, detail="Only administrators and Team Leads can approve meeting requests.")
    participant_ids = list(
        session.scalars(
            select(meeting_participants.c.user_id).where(
                meeting_participants.c.meeting_id == meeting.id
            )
        )
    )
    _validate_meeting_team_scope(session, actor, participant_ids)
    meeting.is_request = False
    meeting.status = "scheduled"
    _audit(session, request, actor, "meetings", "meeting_request_scheduled", meeting.id)
    session.commit()
    return _meeting_result(session, meeting)


@router.put("/meetings/{meeting_id}/notes")
def update_meeting_notes(
    meeting_id: str,
    request: Request,
    payload: MeetingNotesUpdate,
    actor: Annotated[User, Depends(require_permission("meetings:view_notes"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _origin(request)
    meeting = session.get(Meeting, meeting_id)
    if meeting is None or meeting.is_request:
        raise HTTPException(status_code=404, detail="Scheduled meeting not found.")
    role = _role(session, actor)
    participant = session.scalar(
        select(meeting_participants.c.user_id).where(
            meeting_participants.c.meeting_id == meeting.id,
            meeting_participants.c.user_id == actor.id,
        )
    )
    if role == "ceo":
        raise HTTPException(status_code=403, detail="CEO meeting access is read-only.")
    if role != "admin" and not participant:
        raise HTTPException(status_code=403, detail="Only meeting participants may update notes.")
    note = session.scalar(select(MeetingNote).where(MeetingNote.meeting_id == meeting.id))
    if note is None:
        note = MeetingNote(meeting_id=meeting.id, author_id=actor.id, body=payload.body.strip())
        session.add(note)
    else:
        if note.author_id != actor.id and role != "admin":
            raise HTTPException(status_code=403, detail="Only the note author or an admin may edit these notes.")
        note.body = payload.body.strip()
        note.author_id = actor.id
    note.published_at = datetime.now(timezone.utc) if payload.publish else None
    _audit(session, request, actor, "meetings", "meeting_notes_updated", meeting.id)
    session.commit()
    return {"meeting_id": meeting.id, "body": note.body, "published": note.published_at is not None}


@router.post("/meetings/{meeting_id}/actions", status_code=status.HTTP_201_CREATED)
def create_meeting_action(
    meeting_id: str,
    request: Request,
    payload: MeetingActionCreate,
    actor: Annotated[User, Depends(require_permission("meetings:view_notes"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _origin(request)
    meeting = session.get(Meeting, meeting_id)
    if meeting is None or meeting.is_request:
        raise HTTPException(status_code=404, detail="Scheduled meeting not found.")
    role = _role(session, actor)
    participant = session.scalar(
        select(meeting_participants.c.user_id).where(
            meeting_participants.c.meeting_id == meeting.id,
            meeting_participants.c.user_id == actor.id,
        )
    )
    if role == "ceo":
        raise HTTPException(status_code=403, detail="CEO meeting access is read-only.")
    if role != "admin" and not participant:
        raise HTTPException(status_code=403, detail="Only meeting participants may add action items.")
    if payload.assigned_to and session.get(User, payload.assigned_to) is None:
        raise HTTPException(status_code=422, detail="Action item assignee does not exist.")
    if payload.assigned_to and not session.scalar(
        select(meeting_participants.c.user_id).where(
            meeting_participants.c.meeting_id == meeting.id,
            meeting_participants.c.user_id == payload.assigned_to,
        )
    ):
        raise HTTPException(status_code=422, detail="Action item assignee must be a meeting participant.")
    action = MeetingActionItem(
        meeting_id=meeting.id,
        assigned_to=payload.assigned_to,
        title=payload.title.strip(),
        due_date=payload.due_date,
    )
    session.add(action)
    session.flush()
    _audit(session, request, actor, "meetings", "meeting_action_created", action.id)
    session.commit()
    return {"id": action.id, "title": action.title, "assigned_to": action.assigned_to, "status": action.status}


@router.patch("/meetings/{meeting_id}/actions/{action_id}")
def update_meeting_action(
    meeting_id: str,
    action_id: str,
    request: Request,
    payload: MeetingActionUpdate,
    actor: Annotated[User, Depends(require_permission("meetings:view_notes"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _origin(request)
    meeting = session.get(Meeting, meeting_id)
    action = session.scalar(
        select(MeetingActionItem).where(
            MeetingActionItem.id == action_id,
            MeetingActionItem.meeting_id == meeting_id,
        )
    )
    if meeting is None or meeting.is_request or action is None:
        raise HTTPException(status_code=404, detail="Meeting action item not found.")
    role = _role(session, actor)
    if role == "ceo":
        raise HTTPException(status_code=403, detail="CEO meeting access is read-only.")
    is_admin = role == "admin"
    if not is_admin and action.assigned_to != actor.id:
        raise HTTPException(status_code=403, detail="Only the assignee or an administrator may update this action.")
    changes = payload.model_dump(exclude_unset=True)
    if not is_admin and set(changes) - {"status"}:
        raise HTTPException(status_code=403, detail="Assignees may only update action status.")
    if is_admin and changes.get("assigned_to"):
        if session.get(User, changes["assigned_to"]) is None or not session.scalar(
            select(meeting_participants.c.user_id).where(
                meeting_participants.c.meeting_id == meeting.id,
                meeting_participants.c.user_id == changes["assigned_to"],
            )
        ):
            raise HTTPException(status_code=422, detail="Action item assignee must be a meeting participant.")
    old_value = {"status": action.status, "assigned_to": action.assigned_to}
    for key, value in changes.items():
        setattr(action, key, value)
    _audit(
        session,
        request,
        actor,
        "meetings",
        "meeting_action_updated",
        action.id,
        new_value={"status": action.status, "assigned_to": action.assigned_to},
        old_value=old_value,
    )
    session.commit()
    return {
        "id": action.id,
        "title": action.title,
        "assigned_to": action.assigned_to,
        "due_date": action.due_date.isoformat() if action.due_date else None,
        "status": action.status,
    }


@router.get("/announcements")
def list_announcements(
    user: Annotated[User, Depends(require_permission("announcements:view"))],
    session: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    role = _role(session, user)
    query = select(Announcement).where(
        Announcement.archived_at.is_(None),
        Announcement.published_at.is_not(None),
        or_(Announcement.expires_at.is_(None), Announcement.expires_at >= datetime.now(timezone.utc)),
    )
    if role not in {"admin", "ceo"}:
        employee = session.scalar(select(Employee).where(Employee.user_id == user.id))
        intern = session.scalar(select(Intern).where(Intern.user_id == user.id))
        department_id = employee.department_id if employee else intern.department_id if intern else None
        query = query.where(
            Announcement.department_id.is_(None)
            | (Announcement.department_id == department_id)
        )
    return [
        {
            "id": item.id,
            "title": item.title,
            "body": item.body,
            "category": item.category,
            "priority": item.priority,
            "department_id": item.department_id,
            "published_at": item.published_at.isoformat(),
            "expires_at": item.expires_at.isoformat() if item.expires_at else None,
        }
        for item in session.scalars(query.order_by(Announcement.priority.desc(), Announcement.published_at.desc()))
    ]


@router.post("/announcements", status_code=status.HTTP_201_CREATED)
def publish_announcement(
    request: Request,
    payload: AnnouncementCreate,
    actor: Annotated[User, Depends(require_permission("announcements:publish"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _origin(request)
    if payload.department_id and session.get(Department, payload.department_id) is None:
        raise HTTPException(status_code=422, detail="Department does not exist.")
    item = Announcement(
        author_id=actor.id,
        department_id=payload.department_id,
        title=payload.title.strip(),
        body=payload.body.strip(),
        category=payload.category.strip(),
        priority=payload.priority,
        published_at=datetime.now(timezone.utc),
        expires_at=payload.expires_at,
    )
    session.add(item)
    session.flush()
    if payload.department_id:
        recipients = session.scalars(
            select(User)
            .join(Employee, Employee.user_id == User.id)
            .where(Employee.department_id == payload.department_id, User.status == "active")
        ).all()
        intern_recipients = session.scalars(
            select(User)
            .join(Intern, Intern.user_id == User.id)
            .where(Intern.department_id == payload.department_id, User.status == "active")
        ).all()
        recipient_ids = {recipient.id for recipient in [*recipients, *intern_recipients]}
    else:
        recipient_ids = set(
            session.scalars(select(User.id).where(User.status == "active"))
        )
    for user_id in recipient_ids:
        session.add(
            Notification(
                user_id=user_id,
                kind="announcement",
                title=item.title,
                body=item.body[:500],
                record_type="announcement",
                record_id=item.id,
            )
        )
    _audit(session, request, actor, "announcements", "announcement_published", item.id)
    session.commit()
    return {
        "id": item.id,
        "title": item.title,
        "body": item.body,
        "category": item.category,
        "priority": item.priority,
        "department_id": item.department_id,
        "published_at": item.published_at.isoformat(),
    }


@router.post("/announcements/{announcement_id}/archive")
def archive_announcement(
    announcement_id: str,
    request: Request,
    actor: Annotated[User, Depends(require_permission("announcements:publish"))],
    session: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _origin(request)
    item = session.get(Announcement, announcement_id)
    if item is None or item.archived_at is not None:
        raise HTTPException(status_code=404, detail="Announcement not found.")
    item.archived_at = datetime.now(timezone.utc)
    _audit(session, request, actor, "announcements", "announcement_archived", item.id)
    session.commit()
    return {"id": item.id, "archived": True}
