"""Add team organization and team lead role.

Revision ID: d69fa2e8143c
Revises: c84b64f1ab35
"""
from typing import Sequence, Union
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision: str = "d69fa2e8143c"
down_revision: Union[str, None] = "c84b64f1ab35"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TEAM_LEAD_PERMISSIONS = (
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
)


def upgrade() -> None:
    op.create_table(
        "teams",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("department_id", sa.String(length=36), nullable=True),
        sa.Column("lead_user_id", sa.String(length=36), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["lead_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("department_id", "name", name="uq_team_department_name"),
    )
    op.create_index("ix_teams_lead_user", "teams", ["lead_user_id"], unique=False)
    op.add_column("employees", sa.Column("team_id", sa.String(length=36), nullable=True))
    op.create_foreign_key(
        "fk_employees_team_id_teams",
        "employees",
        "teams",
        ["team_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_employees_team_status", "employees", ["team_id", "status"], unique=False
    )
    op.add_column("interns", sa.Column("team_id", sa.String(length=36), nullable=True))
    op.create_foreign_key(
        "fk_interns_team_id_teams",
        "interns",
        "teams",
        ["team_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_interns_team_status", "interns", ["team_id", "status"], unique=False
    )
    op.create_table(
        "task_time_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=False),
        sa.Column(
            "logged_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_task_time_logs_task_created",
        "task_time_logs",
        ["task_id", "logged_at"],
        unique=False,
    )
    op.create_index(
        "ix_task_time_logs_user_created",
        "task_time_logs",
        ["user_id", "logged_at"],
        unique=False,
    )

    connection = op.get_bind()
    role_id = connection.execute(
        sa.text("SELECT id FROM roles WHERE name = 'team_lead'")
    ).scalar_one_or_none()
    if role_id is None:
        role_id = str(uuid4())
        connection.execute(
            sa.text(
                "INSERT INTO roles (id, name, description, is_system, created_at, updated_at) "
                "VALUES (:id, 'team_lead', :description, true, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {
                "id": role_id,
                "description": "Manage delivery and approvals for assigned teams",
            },
        )

    permission_rows = (
        ("teams", "view", "View teams within the assigned management scope"),
        ("teams", "manage", "Create and configure company teams"),
        ("tasks", "create_own", "Create personal tasks assigned only to oneself"),
    )
    for module, action, description in permission_rows:
        exists = connection.execute(
            sa.text(
                "SELECT id FROM permissions WHERE module = :module AND action = :action"
            ),
            {"module": module, "action": action},
        ).scalar_one_or_none()
        if exists is None:
            connection.execute(
                sa.text(
                    "INSERT INTO permissions (id, module, action, description) "
                    "VALUES (:id, :module, :action, :description)"
                ),
                {
                    "id": str(uuid4()),
                    "module": module,
                    "action": action,
                    "description": description,
                },
            )

    for key in TEAM_LEAD_PERMISSIONS:
        module, action = key.split(":", maxsplit=1)
        permission_id = connection.execute(
            sa.text(
                "SELECT id FROM permissions WHERE module = :module AND action = :action"
            ),
            {"module": module, "action": action},
        ).scalar_one_or_none()
        if permission_id is None:
            raise RuntimeError(f"Required permission was not found: {key}")
        if connection.execute(
            sa.text(
                "SELECT 1 FROM role_permissions "
                "WHERE role_id = :role_id AND permission_id = :permission_id"
            ),
            {"role_id": role_id, "permission_id": permission_id},
        ).scalar_one_or_none() is None:
            connection.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "VALUES (:role_id, :permission_id)"
                ),
                {"role_id": role_id, "permission_id": permission_id},
            )

    employee_role_id = connection.execute(
        sa.text("SELECT id FROM roles WHERE name = 'employee'")
    ).scalar_one_or_none()
    employee_permission_id = connection.execute(
        sa.text(
            "SELECT id FROM permissions WHERE module = 'tasks' AND action = 'create_own'"
        )
    ).scalar_one_or_none()
    if employee_role_id is not None and employee_permission_id is not None:
        if connection.execute(
            sa.text(
                "SELECT 1 FROM role_permissions "
                "WHERE role_id = :role_id AND permission_id = :permission_id"
            ),
            {
                "role_id": employee_role_id,
                "permission_id": employee_permission_id,
            },
        ).scalar_one_or_none() is None:
            connection.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "VALUES (:role_id, :permission_id)"
                ),
                {
                    "role_id": employee_role_id,
                    "permission_id": employee_permission_id,
                },
            )


def downgrade() -> None:
    raise RuntimeError(
        "Schema downgrades are disabled to preserve workforce permission history."
    )
