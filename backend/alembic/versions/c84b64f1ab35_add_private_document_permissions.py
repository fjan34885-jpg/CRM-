"""Add permissions for private workforce documents.

Revision ID: c84b64f1ab35
Revises: ff31bffdc78f
"""
from typing import Sequence, Union
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision: str = "c84b64f1ab35"
down_revision: Union[str, None] = "ff31bffdc78f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    connection = op.get_bind()
    permissions = (
        ("documents", "view_own", "View documents attached to one's own employee record"),
        ("documents", "manage", "Upload and view employee and project documents"),
    )
    permission_ids: dict[str, str] = {}
    for module, action, description in permissions:
        permission_id = connection.execute(
            sa.text("SELECT id FROM permissions WHERE module = :module AND action = :action"),
            {"module": module, "action": action},
        ).scalar_one_or_none()
        if permission_id is None:
            permission_id = str(uuid4())
            connection.execute(
                sa.text(
                    "INSERT INTO permissions (id, module, action, description) "
                    "VALUES (:id, :module, :action, :description)"
                ),
                {
                    "id": permission_id,
                    "module": module,
                    "action": action,
                    "description": description,
                },
            )
        permission_ids[action] = permission_id

    role_ids = dict(
        connection.execute(sa.text("SELECT name, id FROM roles WHERE name IN ('employee', 'admin')")).all()
    )
    for role_name, actions in (
        ("employee", ("view_own",)),
        ("admin", ("view_own", "manage")),
    ):
        role_id = role_ids.get(role_name)
        if role_id is None:
            continue
        for action in actions:
            connection.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "SELECT :role_id, :permission_id "
                    "WHERE NOT EXISTS (SELECT 1 FROM role_permissions "
                    "WHERE role_id = :role_id AND permission_id = :permission_id)"
                ),
                {"role_id": role_id, "permission_id": permission_ids[action]},
            )


def downgrade() -> None:
    raise RuntimeError(
        "Schema downgrades are disabled to preserve workforce permission history."
    )
