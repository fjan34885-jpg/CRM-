import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.database import Base, _database_url
from backend.app.models import Permission, Role, role_permissions
from backend.app.permissions import (
    CSV_PERMISSION_ROWS,
    PERMISSIONS,
    has_permission,
    seed_default_rbac,
)


def test_production_database_requires_postgresql_with_verified_tls(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        _database_url()

    monkeypatch.setenv("DATABASE_URL", "sqlite:///local.db")
    with pytest.raises(RuntimeError, match="sslmode=verify-full"):
        _database_url()

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example/app")
    with pytest.raises(RuntimeError, match="sslmode=verify-full"):
        _database_url()

    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://user:pass@db.example/app?sslmode=verify-full",
    )
    url = _database_url()
    assert url is not None
    assert url.drivername == "postgresql+psycopg"
    assert url.query["sslmode"] == "verify-full"


def test_development_database_keeps_local_sqlite_support(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///local.db")
    url = _database_url()
    assert url is not None
    assert url.get_backend_name() == "sqlite"


def make_session() -> Session:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_default_rbac_seeds_all_roles_and_denies_privileged_ceo_and_team_lead_actions():
    with make_session() as session:
        seed_default_rbac(session)
        roles = {role.name: role for role in session.query(Role).all()}

        assert set(roles) == {"employee", "admin", "ceo", "team_lead"}
        assert session.query(Permission).count() == len(PERMISSIONS)
        assert has_permission(session, roles["admin"].id, "roles:manage")
        assert not has_permission(session, roles["employee"].id, "roles:manage")
        assert not has_permission(session, roles["ceo"].id, "roles:manage")
        assert not has_permission(session, roles["ceo"].id, "projects:manage")
        assert has_permission(session, roles["ceo"].id, "reports:view")
        assert has_permission(session, roles["team_lead"].id, "leave:approve")
        assert has_permission(session, roles["team_lead"].id, "projects:manage")
        assert has_permission(session, roles["team_lead"].id, "teams:view")
        assert not has_permission(session, roles["team_lead"].id, "employees:manage")
        assert not has_permission(session, roles["team_lead"].id, "settings:manage")
        assert not has_permission(session, roles["team_lead"].id, "roles:manage")


def test_default_rbac_seeding_is_idempotent():
    with make_session() as session:
        seed_default_rbac(session)
        before = session.query(role_permissions).count()
        seed_default_rbac(session)

        assert session.query(Role).count() == 4
        assert session.query(Permission).count() == len(PERMISSIONS)
        assert session.query(role_permissions).count() == before


def test_unknown_permission_is_denied():
    with make_session() as session:
        seed_default_rbac(session)
        admin = session.query(Role).filter_by(name="admin").one()

        assert not has_permission(session, admin.id, "unknown:permission")
        assert not has_permission(session, admin.id, "malformed")


def test_csv_permission_rows_are_mapped_to_database_permissions():
    permission_keys = {permission.key for permission in PERMISSIONS}

    assert len(CSV_PERMISSION_ROWS) == 29
    assert all(
        key in permission_keys
        for mapped_keys in CSV_PERMISSION_ROWS.values()
        for key in mapped_keys
    )
