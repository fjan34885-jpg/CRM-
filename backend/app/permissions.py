from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Permission, Role, role_permissions


@dataclass(frozen=True)
class PermissionSpec:
    module: str
    action: str
    description: str

    @property
    def key(self) -> str:
        return f"{self.module}:{self.action}"


PERMISSIONS = (
    PermissionSpec("auth", "login", "Sign in to an assigned dashboard"),
    PermissionSpec("profile", "view_own", "View the current user's profile"),
    PermissionSpec("profile", "edit_own", "Edit permitted fields on the current profile"),
    PermissionSpec("employees", "directory_basic", "View basic colleague directory data"),
    PermissionSpec("employees", "view_full", "View authorized employee profiles"),
    PermissionSpec("employees", "manage", "Create, update, and deactivate employee records"),
    PermissionSpec("documents", "view_own", "View documents attached to one's own employee record"),
    PermissionSpec("documents", "manage", "Upload and view employee and project documents"),
    PermissionSpec("attendance", "mark_own", "Check in and check out for oneself"),
    PermissionSpec("attendance", "edit_others", "Correct another employee's attendance"),
    PermissionSpec("leave", "apply_own", "Apply for leave for oneself"),
    PermissionSpec("leave", "approve", "Approve or reject leave requests"),
    PermissionSpec("attendance_leave", "view_own", "View personal attendance and leave"),
    PermissionSpec("attendance_leave", "view_all", "View operational attendance and leave"),
    PermissionSpec("projects", "view_assigned", "View assigned projects"),
    PermissionSpec("projects", "manage", "Create, edit, close, and archive projects"),
    PermissionSpec("projects", "assign_members", "Assign employees to projects"),
    PermissionSpec("tasks", "view_own", "View assigned tasks"),
    PermissionSpec("tasks", "create_own", "Create personal tasks assigned only to oneself"),
    PermissionSpec("tasks", "create_assign", "Create tasks and assign them to users"),
    PermissionSpec("tasks", "update_own_status", "Update the status of assigned tasks"),
    PermissionSpec("tasks", "view_all", "View all tasks or permitted summaries"),
    PermissionSpec("interns", "view_own", "View one's own internship record"),
    PermissionSpec("interns", "manage", "Manage intern records and evaluations"),
    PermissionSpec("interns", "assign_mentor_tasks", "Assign intern mentors and tasks"),
    PermissionSpec("meetings", "schedule", "Schedule or request meetings"),
    PermissionSpec("meetings", "view_notes", "View notes for permitted meetings"),
    PermissionSpec("announcements", "view", "View company or department notices"),
    PermissionSpec("announcements", "publish", "Publish company or department notices"),
    PermissionSpec("reports", "view", "View reports permitted for the user's role"),
    PermissionSpec("roles", "manage", "Manage roles and permissions"),
    PermissionSpec("sensitive_data", "delete", "Perform confirmed, audited sensitive deletion"),
    PermissionSpec("data", "export", "Export permitted data with audit logging"),
    PermissionSpec("settings", "manage", "Manage operational company settings"),
    PermissionSpec("teams", "view", "View teams within the assigned management scope"),
    PermissionSpec("teams", "manage", "Create and configure company teams"),
)

ROLE_PERMISSION_MATRIX: dict[str, frozenset[str]] = {
    "employee": frozenset(
        {
            "auth:login",
            "profile:view_own",
            "profile:edit_own",
            "employees:directory_basic",
            "documents:view_own",
            "attendance:mark_own",
            "leave:apply_own",
            "attendance_leave:view_own",
            "projects:view_assigned",
            "tasks:view_own",
            "tasks:create_own",
            "tasks:update_own_status",
            "interns:view_own",
            "meetings:schedule",
            "meetings:view_notes",
            "announcements:view",
            "reports:view",
        }
    ),
    "admin": frozenset(permission.key for permission in PERMISSIONS),
    "ceo": frozenset(
        {
            "auth:login",
            "profile:view_own",
            "profile:edit_own",
            "employees:directory_basic",
            "employees:view_full",
            "attendance:mark_own",
            "leave:apply_own",
            "attendance_leave:view_own",
            "attendance_leave:view_all",
            "projects:view_assigned",
            "tasks:view_own",
            "tasks:view_all",
            "interns:view_own",
            "meetings:view_notes",
            "announcements:view",
            "announcements:publish",
            "reports:view",
            "data:export",
        }
    ),
    "team_lead": frozenset(
        {
            "auth:login",
            "profile:view_own",
            "profile:edit_own",
            "employees:directory_basic",
            "employees:view_full",
            "attendance:mark_own",
            "attendance:edit_others",
            "leave:apply_own",
            "leave:approve",
            "attendance_leave:view_own",
            "attendance_leave:view_all",
            "projects:view_assigned",
            "projects:manage",
            "projects:assign_members",
            "tasks:view_own",
            "tasks:create_assign",
            "tasks:update_own_status",
            "tasks:view_all",
            "interns:view_own",
            "interns:manage",
            "interns:assign_mentor_tasks",
            "meetings:schedule",
            "meetings:view_notes",
            "announcements:view",
            "reports:view",
            "teams:view",
        }
    ),
}

ROLE_DESCRIPTIONS = {
    "employee": "Personal workforce access and basic colleague directory",
    "admin": "Operational management access subject to audit and confirmation",
    "ceo": "Executive reporting and approved read-only company insights",
    "team_lead": "Manage delivery and approvals for assigned teams",
}

CSV_PERMISSION_ROWS: dict[str, tuple[str, ...]] = {
    "Login to own dashboard": ("auth:login",),
    "View own profile": ("profile:view_own",),
    "Edit own basic profile": ("profile:edit_own",),
    "View other employees": ("employees:directory_basic", "employees:view_full"),
    "Add/edit/delete employees": ("employees:manage", "sensitive_data:delete"),
    "Mark own attendance": ("attendance:mark_own",),
    "Edit others' attendance": ("attendance:edit_others",),
    "Apply for leave": ("leave:apply_own",),
    "Approve leave": ("leave:approve",),
    "View own attendance/leave": ("attendance_leave:view_own",),
    "View all attendance/leave": ("attendance_leave:view_all",),
    "View assigned projects": ("projects:view_assigned",),
    "Create/edit/delete projects": ("projects:manage", "sensitive_data:delete"),
    "Assign project members": ("projects:assign_members",),
    "View own tasks": ("tasks:view_own",),
    "Create personal tasks": ("tasks:create_own",),
    "Create/assign tasks": ("tasks:create_assign",),
    "Update own task status": ("tasks:update_own_status",),
    "View all tasks": ("tasks:view_all",),
    "Manage interns": ("interns:view_own", "interns:manage", "reports:view"),
    "Assign intern mentor/tasks": ("interns:assign_mentor_tasks",),
    "Schedule meetings": ("meetings:schedule",),
    "View meeting notes": ("meetings:view_notes",),
    "Post announcements": ("announcements:publish",),
    "View reports": ("reports:view",),
    "Manage roles/permissions": ("roles:manage",),
    "Delete sensitive data": ("sensitive_data:delete",),
    "Export data": ("data:export",),
    "System settings": ("settings:manage",),
}


def seed_default_rbac(session: Session) -> None:
    role_records: dict[str, Role] = {}
    for role_name, description in ROLE_DESCRIPTIONS.items():
        role = session.scalar(select(Role).where(Role.name == role_name))
        if role is None:
            role = Role(name=role_name, description=description, is_system=True)
            session.add(role)
        role_records[role_name] = role

    permission_records: dict[str, Permission] = {}
    for spec in PERMISSIONS:
        permission = session.scalar(
            select(Permission).where(
                Permission.module == spec.module,
                Permission.action == spec.action,
            )
        )
        if permission is None:
            permission = Permission(
                module=spec.module,
                action=spec.action,
                description=spec.description,
            )
            session.add(permission)
        permission_records[spec.key] = permission

    session.flush()
    existing = set(
        session.execute(
            select(role_permissions.c.role_id, role_permissions.c.permission_id)
        ).all()
    )
    for role_name, permission_keys in ROLE_PERMISSION_MATRIX.items():
        role = role_records[role_name]
        for key in permission_keys:
            permission = permission_records[key]
            relation = (role.id, permission.id)
            if relation not in existing:
                session.execute(
                    role_permissions.insert().values(
                        role_id=role.id, permission_id=permission.id
                    )
                )
                existing.add(relation)
    session.commit()


def has_permission(session: Session, role_id: str, permission_key: str) -> bool:
    try:
        module, action = permission_key.split(":", maxsplit=1)
    except ValueError:
        return False
    statement = (
        select(Permission.id)
        .join(role_permissions, role_permissions.c.permission_id == Permission.id)
        .where(
            role_permissions.c.role_id == role_id,
            Permission.module == module,
            Permission.action == action,
        )
    )
    return session.scalar(statement) is not None
