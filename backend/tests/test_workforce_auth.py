import csv
from io import BytesIO, StringIO
import os
import time
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

os.environ.setdefault(
    "JWT_SECRET", "test-only-jwt-secret-that-is-long-enough-for-tests"
)

from cryptography.fernet import Fernet
import pyotp
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.config import session_cookie_secure
from backend.app.csv_security import neutralize_spreadsheet_formula
from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.models import (
    Attendance,
    AuditLog,
    Department,
    Employee,
    Holiday,
    Intern,
    LeaveType,
    Notification,
    Task,
    Role,
    Team,
    User,
)
from backend.app.permissions import seed_default_rbac
from backend.app.rate_limit import limiter
from backend.app.workforce_security import hash_password


@pytest.mark.parametrize(
    "value",
    [
        "=1+1",
        " +SUM(1,1)",
        "\t@SUM(1,1)",
        "\r\n=1+1",
        "\x00=1+1",
    ],
)
def test_spreadsheet_formula_prefix_is_neutralized(value: str):
    assert neutralize_spreadsheet_formula(value) == f"'{value}"


def test_spreadsheet_safe_values_are_preserved():
    assert neutralize_spreadsheet_formula("ordinary text") == "ordinary text"
    assert neutralize_spreadsheet_formula(123) == 123


def test_production_requires_secure_session_cookies(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SESSION_COOKIE_SECURE", raising=False)
    with pytest.raises(RuntimeError, match="SESSION_COOKIE_SECURE=true"):
        session_cookie_secure()

    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")
    with pytest.raises(RuntimeError, match="SESSION_COOKIE_SECURE=true"):
        session_cookie_secure()


def test_production_session_cookie_is_secure(
    workforce_client: tuple[TestClient, sessionmaker],
    monkeypatch: pytest.MonkeyPatch,
):
    client, _ = workforce_client
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    response = client.post(
        "/api/workforce/auth/login",
        json={
            "email": "employee@deepvn.com",
            "password": "EmployeePassword123!",
            "role": "employee",
        },
    )
    assert response.status_code == 200
    assert "secure" in response.headers["set-cookie"].lower()


def test_api_responses_include_security_headers(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, _ = workforce_client
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["permissions-policy"] == (
        "camera=(), geolocation=(), microphone=()"
    )
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert "strict-transport-security" not in response.headers


def test_https_response_includes_hsts(
    workforce_client: tuple[TestClient, sessionmaker],
):
    _, _ = workforce_client
    with TestClient(app, base_url="https://testserver") as https_client:
        response = https_client.get("/api/health")
    assert response.headers["strict-transport-security"] == "max-age=31536000"


def test_cross_site_state_changing_requests_are_rejected(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, _ = workforce_client
    response = client.post(
        "/api/workforce/auth/login",
        headers={
            "Origin": "https://untrusted.example",
            "Sec-Fetch-Site": "cross-site",
        },
        json={
            "email": "employee@deepvn.com",
            "password": "EmployeePassword123!",
            "role": "employee",
        },
    )
    assert response.status_code == 403
    assert response.headers["x-content-type-options"] == "nosniff"


def test_allowed_same_origin_auth_request_reaches_login_handler(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, _ = workforce_client
    response = client.post(
        "/api/workforce/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Sec-Fetch-Site": "same-site",
        },
        json={
            "email": "employee@deepvn.com",
            "password": "incorrect",
            "role": "employee",
        },
    )
    assert response.status_code == 401


@pytest.fixture
def workforce_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, sessionmaker]]:
    monkeypatch.setenv("MFA_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, expire_on_commit=False)

    with test_sessions() as session:
        seed_default_rbac(session)
        role = session.query(Role).filter_by(name="employee").one()
        employee_user = User(
            name="Example Employee",
            email="employee@deepvn.com",
            password_hash=hash_password("EmployeePassword123!"),
            role_id=role.id,
        )
        session.add(employee_user)
        session.flush()
        session.add(Employee(user_id=employee_user.id, employee_code="EMP-1001"))
        admin_role = session.query(Role).filter_by(name="admin").one()
        session.add(
            User(
                name="Example Admin",
                email="admin@deepvn.com",
                password_hash=hash_password("AdminPassword123!"),
                role_id=admin_role.id,
            )
        )
        session.commit()

    def override_get_db() -> Iterator[Session]:
        with test_sessions() as session:
            yield session

    previous_limiter_state = limiter.enabled
    limiter.enabled = False
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, test_sessions
    finally:
        app.dependency_overrides.pop(get_db, None)
        limiter.enabled = previous_limiter_state
        engine.dispose()


def enroll(
    client: TestClient,
    existing_secret: str | None = None,
    use_future_step: bool = False,
    step_offset: int = 1,
    recovery_codes: list[str] | None = None,
) -> tuple[str, str]:
    login = client.post(
        "/api/workforce/auth/login",
        json={
            "email": "employee@deepvn.com",
            "password": "EmployeePassword123!",
            "role": "employee",
        },
    )
    assert login.status_code == 200, login.text
    enrollment_required = login.json()["enrollment_required"]
    assert "access_token" not in login.text

    if enrollment_required:
        qr = client.get("/api/workforce/auth/enroll/qr")
        assert qr.status_code == 200
        assert qr.headers["content-type"] == "image/png"
        assert qr.headers["cache-control"] == "no-store"
        assert qr.content.startswith(b"\x89PNG")
        image_size = Image.open(BytesIO(qr.content)).size
        assert image_size[0] == image_size[1]
        assert image_size[0] >= 300

        manual_key = client.get("/api/workforce/auth/enroll/manual-key")
        assert manual_key.status_code == 200
        secret = manual_key.text
    else:
        assert existing_secret is not None
        secret = existing_secret

    totp = pyotp.TOTP(secret)
    if use_future_step:
        step = int(time.time() // totp.interval) + step_offset
        code = totp.at(step * totp.interval)
    else:
        code = totp.now()
    verified = client.post(
        "/api/workforce/auth/verify",
        json={"code": code},
    )
    assert verified.status_code == 200
    assert verified.json()["authenticated"] is True
    assert len(verified.json()["recovery_codes"]) == (10 if enrollment_required else 0)
    assert "totp_secret" not in verified.text
    if recovery_codes is not None:
        recovery_codes.extend(verified.json()["recovery_codes"])
    return secret, code


def enroll_account(
    client: TestClient, email: str, password: str, role: str
) -> str:
    response = client.post(
        "/api/workforce/auth/login",
        json={"email": email, "password": password, "role": role},
    )
    assert response.status_code == 200, response.text
    enrollment = response.json()["enrollment_required"]
    if enrollment:
        key_response = client.get("/api/workforce/auth/enroll/manual-key")
        assert key_response.status_code == 200
        secret = key_response.text
    else:
        raise AssertionError("This test account is expected to enroll MFA.")
    verified = client.post(
        "/api/workforce/auth/verify",
        json={"code": pyotp.TOTP(secret).now()},
    )
    assert verified.status_code == 200, verified.text
    return secret


def login_with_totp(
    client: TestClient, email: str, password: str, role: str, secret: str
) -> None:
    response = client.post(
        "/api/workforce/auth/login",
        json={"email": email, "password": password, "role": role},
    )
    assert response.status_code == 200, response.text
    assert response.json()["enrollment_required"] is False
    totp = pyotp.TOTP(secret)
    step = int(time.time() // totp.interval) + 1
    verified = client.post(
        "/api/workforce/auth/verify",
        json={"code": totp.at(step * totp.interval)},
    )
    assert verified.status_code == 200, verified.text


def test_workforce_login_enrolls_totp_and_issues_http_only_session(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, _ = workforce_client
    secret, code = enroll(client)

    session_cookie = client.cookies.get("deepvn_session")
    assert session_cookie
    assert client.cookies.jar
    assert client.get("/api/workforce/auth/me").json()["role"] == "employee"

    replay_login = client.post(
        "/api/workforce/auth/login",
        json={
            "email": "employee@deepvn.com",
            "password": "EmployeePassword123!",
            "role": "employee",
        },
    )
    assert replay_login.status_code == 200
    assert replay_login.json()["enrollment_required"] is False
    replayed = client.post("/api/workforce/auth/verify", json={"code": code})
    assert replayed.status_code == 401
    assert pyotp.TOTP(secret).now().isdigit()


def test_workforce_login_rejects_bad_credentials_and_wrong_selected_role(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, _ = workforce_client
    bad_password = client.post(
        "/api/workforce/auth/login",
        json={
            "email": "employee@deepvn.com",
            "password": "wrong",
            "role": "employee",
        },
    )
    assert bad_password.status_code == 401

    wrong_role = client.post(
        "/api/workforce/auth/login",
        json={
            "email": "employee@deepvn.com",
            "password": "EmployeePassword123!",
            "role": "ceo",
        },
    )
    assert wrong_role.status_code == 403


def test_team_lead_is_limited_to_assigned_team_and_cannot_change_settings(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, test_sessions = workforce_client
    private_task_id = ""
    with test_sessions.begin() as session:
        employee = session.query(Employee).filter_by(employee_code="EMP-1001").one()
        employee_user = session.get(User, employee.user_id)
        employee_role = session.query(Role).filter_by(name="employee").one()
        lead_role = session.query(Role).filter_by(name="team_lead").one()
        lead_user = User(
            name="Example Team Lead",
            email="lead@deepvn.com",
            password_hash=hash_password("TeamLeadPassword123!"),
            role_id=lead_role.id,
        )
        outside_user = User(
            name="Outside Employee",
            email="outside@deepvn.com",
            password_hash=hash_password("OutsidePassword123!"),
            role_id=employee_role.id,
        )
        session.add_all([lead_user, outside_user])
        session.flush()
        lead_employee = Employee(user_id=lead_user.id, employee_code="LEAD-1")
        outside_employee = Employee(user_id=outside_user.id, employee_code="OUT-1")
        session.add_all([lead_employee, outside_employee])
        session.flush()
        team = Team(name="Product", lead_user_id=lead_user.id)
        session.add(team)
        session.flush()
        employee.team_id = team.id

        session.add_all([
            Task(assigned_to=employee_user.id, title="Team task"),
            Task(assigned_to=outside_user.id, title="Private task"),
        ])
        session.flush()
        private_task_id = session.query(Task.id).filter_by(title="Private task").scalar()

    secret = enroll_account(
        client,
        "lead@deepvn.com",
        "TeamLeadPassword123!",
        "team_lead",
    )
    login_with_totp(
        client,
        "lead@deepvn.com",
        "TeamLeadPassword123!",
        "team_lead",
        secret,
    )

    employees = client.get("/api/workforce/employees?page_size=100")
    assert employees.status_code == 200
    assert [item["employee_code"] for item in employees.json()["items"]] == ["EMP-1001"]

    tasks = client.get("/api/workforce/tasks")
    assert tasks.status_code == 200
    assert [item["title"] for item in tasks.json()] == ["Team task"]

    private_task = client.get(
        f"/api/workforce/tasks/{private_task_id}/comments"
    )
    assert private_task.status_code == 404

    teams = client.get("/api/workforce/teams")
    assert teams.status_code == 200
    assert [item["name"] for item in teams.json()] == ["Product"]

    assert client.get("/api/workforce/settings/company").status_code == 403
    assert client.get("/api/workforce/roles").status_code == 403


def test_logout_and_account_deactivation_revoke_workforce_sessions(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, test_sessions = workforce_client
    secret, _ = enroll(client)
    assert client.post("/api/workforce/auth/logout").status_code == 204
    assert client.get("/api/workforce/auth/me").status_code == 401

    enroll(client, secret, use_future_step=True)
    with test_sessions() as session:
        user = session.query(User).filter_by(email="employee@deepvn.com").one()
        user.status = "inactive"
        session.commit()

    assert client.get("/api/workforce/auth/me").status_code == 401


def test_employee_profile_directory_and_attendance_are_scoped_and_persistent(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, _ = workforce_client
    enroll(client)

    profile = client.get("/api/workforce/profile")
    assert profile.status_code == 200
    employee_id = profile.json()["employee"]["id"]
    updated = client.patch(
        "/api/workforce/profile",
        json={"phone": "555-0101", "address": "12 Example Road"},
    )
    assert updated.status_code == 200
    assert updated.json()["employee"]["phone"] == "555-0101"
    updated = client.patch(
        "/api/workforce/profile",
        json={
            "emergency_contact_name": "Trusted Contact",
            "emergency_contact_phone": "555-0109",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["employee"]["emergency_contact_name"] == "Trusted Contact"
    assert updated.json()["employee"]["emergency_contact_phone"] == "555-0109"

    directory = client.get("/api/workforce/directory")
    assert directory.status_code == 200
    assert directory.json()["items"][0]["email"] == "employee@deepvn.com"
    assert "phone" not in directory.json()["items"][0]
    assert client.get("/api/workforce/employees").status_code == 403
    assert (
        client.post(
            f"/api/workforce/employees/{employee_id}/deactivate",
            json={"confirm": True, "reason": "Not authorized"},
        ).status_code
        == 403
    )

    denied_cross_origin = client.patch(
        "/api/workforce/profile",
        headers={"Origin": "https://untrusted.example"},
        json={"phone": "555-0102"},
    )
    assert denied_cross_origin.status_code == 403

    checked_in = client.post("/api/workforce/attendance/check-in")
    assert checked_in.status_code == 201
    assert checked_in.json()["status"] in {"present", "late"}
    assert client.post("/api/workforce/attendance/check-in").status_code == 409
    checked_out = client.post("/api/workforce/attendance/check-out")
    assert checked_out.status_code == 200
    assert checked_out.json()["check_out"] is not None
    assert client.post("/api/workforce/attendance/check-out").status_code == 409

    history = client.get("/api/workforce/attendance/me")
    assert history.status_code == 200
    assert history.json()["total"] == 1
    assert history.json()["items"][0]["id"] == checked_in.json()["id"]


def test_leave_request_holiday_balance_approval_and_audit_are_transactional(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, test_sessions = workforce_client
    with test_sessions() as session:
        leave_type = LeaveType(
            name="Annual leave",
            annual_allowance=Decimal("5"),
            requires_approval=True,
        )
        session.add(leave_type)
        session.commit()
        leave_type_id = leave_type.id
        next_monday = date.today() + timedelta(days=(7 - date.today().weekday()))
        if next_monday - timedelta(days=3) <= date.today():
            next_monday += timedelta(days=7)
        session.add(Holiday(date=next_monday, name="Test company holiday"))
        session.commit()
        friday = next_monday - timedelta(days=3)

    enroll(client)
    applied = client.post(
        "/api/workforce/leave/requests",
        json={
            "leave_type_id": leave_type_id,
            "start_date": friday.isoformat(),
            "end_date": next_monday.isoformat(),
            "reason": "Personal appointment",
        },
    )
    assert applied.status_code == 201, applied.text
    assert applied.json()["requested_days"] == 1
    assert applied.json()["status"] == "pending"

    duplicate = client.post(
        "/api/workforce/leave/requests",
        json={
            "leave_type_id": leave_type_id,
            "start_date": friday.isoformat(),
            "end_date": next_monday.isoformat(),
            "reason": "Overlapping request",
        },
    )
    assert duplicate.status_code == 409
    assert client.get("/api/workforce/leave/requests").json()["total"] == 1
    assert client.get("/api/workforce/leave/balances/me").status_code == 200
    assert client.post(
        f"/api/workforce/leave/requests/{applied.json()['id']}/decision",
        json={"decision": "approved"},
    ).status_code == 403

    client.cookies.clear()
    admin_secret = enroll_account(client, "admin@deepvn.com", "AdminPassword123!", "admin")
    admin_requests = client.get("/api/workforce/leave/requests")
    assert admin_requests.status_code == 200
    assert admin_requests.json()["items"][0]["employee_name"] == "Example Employee"
    approved = client.post(
        f"/api/workforce/leave/requests/{applied.json()['id']}/decision",
        json={"decision": "approved", "comment": "Approved"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert client.post(
        f"/api/workforce/leave/requests/{applied.json()['id']}/decision",
        json={"decision": "approved"},
    ).status_code == 409

    with test_sessions() as session:
        balance = session.query(LeaveType).filter_by(id=leave_type_id).one()
        employee = session.query(Employee).one()
        from backend.app.models import LeaveBalance

        leave_balance = (
            session.query(LeaveBalance)
            .filter_by(employee_id=employee.id, leave_type_id=balance.id)
            .one()
        )
        assert leave_balance.used_days == Decimal("1")
        actions = {
            entry.action
            for entry in session.query(AuditLog).filter_by(module="leave").all()
        }
        assert {"leave_requested", "leave_approved"} <= actions


def test_leave_access_is_scoped_and_employee_can_cancel_pending_request(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, test_sessions = workforce_client
    with test_sessions() as session:
        leave_type = LeaveType(
            name="Personal leave",
            annual_allowance=Decimal("3"),
            requires_approval=True,
        )
        session.add(leave_type)
        session.commit()
        leave_type_id = leave_type.id
    enroll(client)

    next_workday = date.today() + timedelta(days=1)
    while next_workday.weekday() >= 5:
        next_workday += timedelta(days=1)
    request_result = client.post(
        "/api/workforce/leave/requests",
        json={
            "leave_type_id": leave_type_id,
            "start_date": next_workday.isoformat(),
            "end_date": next_workday.isoformat(),
            "reason": "Personal matter",
        },
    )
    assert request_result.status_code == 201, request_result.text
    request_id = request_result.json()["id"]
    assert client.post(
        f"/api/workforce/leave/requests/{request_id}/cancel"
    ).json()["status"] == "cancelled"
    assert client.get("/api/workforce/leave/requests?status=pending").json()["total"] == 0


def test_project_membership_and_task_permissions_cover_workflow(
    workforce_client: tuple[TestClient, sessionmaker],
):
    employee_client, test_sessions = workforce_client
    with test_sessions() as session:
        employee = session.query(Employee).one()
        employee_id = employee.id
        employee_user_id = employee.user_id
        admin_user_id = session.query(User.id).filter_by(email="admin@deepvn.com").scalar()

    enroll_account(employee_client, "admin@deepvn.com", "AdminPassword123!", "admin")
    project = employee_client.post(
        "/api/workforce/projects",
        json={
            "name": "Assignment project",
            "client": "University",
            "status": "active",
            "member_employee_ids": [employee_id],
        },
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]
    assert project.json()["member_count"] == 1
    unassigned_project = employee_client.post(
        "/api/workforce/projects",
        json={"name": "Unassigned project", "client": "Internal"},
    )
    assert unassigned_project.status_code == 201, unassigned_project.text
    unassigned_project_id = unassigned_project.json()["id"]
    task = employee_client.post(
        "/api/workforce/tasks",
        json={
            "project_id": project_id,
            "assigned_to": employee_user_id,
            "title": "Prepare project brief",
            "priority": "high",
        },
    )
    assert task.status_code == 201, task.text
    assert employee_client.get("/api/workforce/tasks").json()[0]["id"] == task.json()["id"]
    employee_client.cookies.clear()
    enroll(employee_client)
    employee_projects = employee_client.get("/api/workforce/projects")
    assert employee_projects.status_code == 200
    assert [item["id"] for item in employee_projects.json()] == [project_id]
    assert employee_client.post(
        "/api/workforce/tasks",
        json={"project_id": unassigned_project_id, "title": "Cross-project task"},
    ).status_code == 403
    employee_tasks = employee_client.get("/api/workforce/tasks")
    assert employee_tasks.status_code == 200
    task_id = employee_tasks.json()[0]["id"]
    updated = employee_client.patch(
        f"/api/workforce/tasks/{task_id}/status",
        json={"status": "in_progress", "progress": 35},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["progress"] == 35
    comment = employee_client.post(
        f"/api/workforce/tasks/{task_id}/comments",
        json={"body": "The project brief is underway."},
    )
    assert comment.status_code == 201
    assert employee_client.get(
        f"/api/workforce/tasks/{task_id}/comments"
    ).json()[0]["body"] == "The project brief is underway."
    assert employee_client.get(
        "/api/workforce/tasks/not-a-task/comments"
    ).status_code == 404
    personal_task = employee_client.post(
        "/api/workforce/tasks",
        json={"title": "Plan my workday"},
    )
    assert personal_task.status_code == 201, personal_task.text
    assert personal_task.json()["assigned_to"] == employee_user_id
    assert employee_client.post(
        "/api/workforce/tasks",
        json={"title": "Assign someone else's task", "assigned_to": admin_user_id},
    ).status_code == 403
    task_id = personal_task.json()["id"]
    logged_time = employee_client.post(
        f"/api/workforce/tasks/{task_id}/time-logs",
        json={"minutes": 45, "description": "Completed initial planning"},
    )
    assert logged_time.status_code == 201, logged_time.text
    assert logged_time.json()["minutes"] == 45
    task_rows = employee_client.get("/api/workforce/tasks").json()
    assert next(item for item in task_rows if item["id"] == task_id)["time_minutes"] == 45
    assert employee_client.post(
        f"/api/workforce/tasks/{task_id}/time-logs",
        json={"minutes": 1441},
    ).status_code == 422


def test_admin_settings_and_audit_endpoints_are_rbac_protected(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, _ = workforce_client
    enroll(client)
    assert client.get("/api/workforce/audit-logs").status_code == 403
    assert client.put(
        "/api/workforce/settings/company",
        json={"company_name": "DeepVision"},
    ).status_code == 403

    client.cookies.clear()
    enroll_account(client, "admin@deepvn.com", "AdminPassword123!", "admin")
    department = client.post(
        "/api/workforce/departments",
        json={"name": "Engineering", "description": "Product engineering"},
    )
    assert department.status_code == 201, department.text
    assert department.json()["is_active"] is True
    setting = client.put(
        "/api/workforce/settings/company",
        json={"company_name": "DeepVision CRM", "timezone": "Asia/Karachi"},
    )
    assert setting.status_code == 200, setting.text
    assert client.get("/api/workforce/settings/company").json()["company_name"] == "DeepVision CRM"
    logs = client.get("/api/workforce/audit-logs?module=settings")
    assert logs.status_code == 200
    assert logs.json()["total"] >= 2
    assert {row["action"] for row in logs.json()["items"]} >= {
        "department_created",
        "company_setting_updated",
    }


def test_intern_access_hides_stipend_and_update_audit_tracks_old_and_new_values(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, test_sessions = workforce_client
    enroll_account(client, "admin@deepvn.com", "AdminPassword123!", "admin")
    start = date.today()
    end = start + timedelta(days=90)
    created = client.post(
        "/api/workforce/interns",
        json={
            "name": "Intern Example",
            "email": "intern@deepvn.com",
            "password": "InternPassword123!",
            "intern_code": "INT-1001",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "stipend": "25000",
        },
    )
    assert created.status_code == 201, created.text
    intern_id = created.json()["id"]
    assert created.json()["stipend"] == 25000

    updated = client.patch(
        f"/api/workforce/interns/{intern_id}",
        json={"status": "completed", "certificate_status": "eligible"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "completed"
    with test_sessions() as session:
        log = (
            session.query(AuditLog)
            .filter_by(module="interns", action="intern_updated")
            .one()
        )
        assert log.old_value["status"] == "active"
        assert log.new_value["status"] == "completed"

    client.cookies.clear()
    enroll_account(client, "intern@deepvn.com", "InternPassword123!", "employee")
    own_record = client.get("/api/workforce/interns")
    assert own_record.status_code == 200
    assert len(own_record.json()) == 1
    assert own_record.json()[0]["id"] == intern_id
    assert "stipend" not in own_record.json()[0]
    assert client.get("/api/workforce/reports/summary").json()["scope"] == "personal"


def test_bulk_absence_respects_department_holidays(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, test_sessions = workforce_client
    attendance_date = date.today()
    while attendance_date.weekday() >= 5:
        attendance_date -= timedelta(days=1)

    with test_sessions() as session:
        employee = session.query(Employee).one()
        holiday_department = Department(name="Holiday Department")
        working_department = Department(name="Working Department")
        session.add_all([holiday_department, working_department])
        session.flush()
        employee.department_id = holiday_department.id
        employee_role = session.query(Role).filter_by(name="employee").one()
        account = User(
            name="Working Employee",
            email="working@deepvn.com",
            password_hash=hash_password("WorkingPassword123!"),
            role_id=employee_role.id,
        )
        session.add(account)
        session.flush()
        working_employee = Employee(
            user_id=account.id,
            employee_code="EMP-2002",
            department_id=working_department.id,
        )
        session.add(working_employee)
        session.add(
            Holiday(
                date=attendance_date,
                name="Department Holiday",
                department_id=holiday_department.id,
            )
        )
        session.commit()
        expected_employee_id = working_employee.id

    enroll_account(client, "admin@deepvn.com", "AdminPassword123!", "admin")
    response = client.post(
        "/api/workforce/attendance/mark-absent",
        params={"attendance_date": attendance_date.isoformat()},
    )
    assert response.status_code == 200, response.text
    assert response.json()["marked_absent"] == 1
    with test_sessions() as session:
        records = session.query(Attendance).filter_by(date=attendance_date).all()
        assert len(records) == 1
        assert records[0].employee_id == expected_employee_id
        assert records[0].status == "absent"


def test_meeting_request_announcement_and_report_permissions(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, test_sessions = workforce_client
    employee_secret, _ = enroll(client)
    scheduled_at = datetime.now(timezone.utc) + timedelta(days=1)
    requested = client.post(
        "/api/workforce/meetings/requests",
        json={
            "title": "Project check-in",
            "agenda": "Review milestones",
            "scheduled_at": scheduled_at.isoformat(),
            "participant_ids": [],
        },
    )
    assert requested.status_code == 201, requested.text
    assert client.get("/api/workforce/meetings").json() == []
    assert client.post(
        "/api/workforce/announcements",
        json={"title": "Not allowed", "body": "Employee cannot publish this."},
    ).status_code == 403
    personal_report = client.get("/api/workforce/reports/summary")
    assert personal_report.status_code == 200
    assert personal_report.json()["scope"] == "personal"
    assert client.get("/api/workforce/reports/export/attendance").status_code == 403

    client.cookies.clear()
    admin_secret = enroll_account(client, "admin@deepvn.com", "AdminPassword123!", "admin")
    with test_sessions() as session:
        admin = session.query(User).filter_by(email="admin@deepvn.com").one()
        employee = session.query(User).filter_by(email="employee@deepvn.com").one()
        session.add(
            Task(
                title="=1+1",
                assigned_to=employee.id,
                created_by=admin.id,
            )
        )
        session.commit()
    requests = client.get("/api/workforce/meetings/requests")
    assert requests.status_code == 200
    assert requests.json()[0]["id"] == requested.json()["id"]
    approved = client.post(
        f"/api/workforce/meetings/requests/{requested.json()['id']}/schedule"
    )
    assert approved.status_code == 200, approved.text

    announcement = client.post(
        "/api/workforce/announcements",
        json={"title": "Company update", "body": "An authorized company notice."},
    )
    assert announcement.status_code == 201, announcement.text
    report = client.get("/api/workforce/reports/summary")
    assert report.status_code == 200
    assert report.json()["scope"] == "operational"
    export = client.get("/api/workforce/reports/export/projects")
    assert export.status_code == 200
    assert "text/csv" in export.headers["content-type"]
    task_export = client.get("/api/workforce/reports/export/tasks")
    assert task_export.status_code == 200
    exported_tasks = list(csv.DictReader(StringIO(task_export.text)))
    assert exported_tasks[0]["title"] == "'=1+1"
    with test_sessions() as session:
        assert session.query(AuditLog).filter_by(module="exports").count() == 2

    client.cookies.clear()
    enroll(client, employee_secret, use_future_step=True)
    assert client.get("/api/workforce/meetings").json()[0]["id"] == requested.json()["id"]
    announcements = client.get("/api/workforce/announcements")
    assert announcements.status_code == 200
    assert [item["title"] for item in announcements.json()] == ["Company update"]


def test_private_employee_and_task_documents_enforce_owner_scope(
    workforce_client: tuple[TestClient, sessionmaker],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
):
    client, test_sessions = workforce_client
    monkeypatch.setenv("WORKFORCE_UPLOAD_DIR", str(tmp_path / "private"))
    enroll_account(client, "admin@deepvn.com", "AdminPassword123!", "admin")
    with test_sessions() as session:
        employee = session.query(Employee).one()
        owner_id = employee.id
        owner_user_id = employee.user_id
        role_id = session.query(Role).filter_by(name="employee").one().id
        other_user = User(
            name="Other Employee",
            email="other@deepvn.com",
            password_hash=hash_password("OtherEmployeePassword123!"),
            role_id=role_id,
        )
        session.add(other_user)
        session.flush()
        other_employee = Employee(user_id=other_user.id, employee_code="EMP-3003")
        session.add(other_employee)
        session.commit()
        other_employee_id = other_employee.id

    project = client.post(
        "/api/workforce/projects",
        json={
            "name": "Private documents project",
            "member_employee_ids": [owner_id],
        },
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]
    project_upload = client.post(
        f"/api/workforce/projects/{project_id}/documents",
        files={"upload": ("project-note.txt", b"Private project note", "text/plain")},
    )
    assert project_upload.status_code == 201, project_upload.text

    upload = client.post(
        f"/api/workforce/employees/{owner_id}/documents",
        files={"upload": ("contract.pdf", b"%PDF-1.7 private employee document", "application/pdf")},
    )
    assert upload.status_code == 201, upload.text
    assert upload.json()["filename"] == "contract.pdf"
    invalid = client.post(
        f"/api/workforce/employees/{owner_id}/documents",
        files={"upload": ("script.exe", b"MZ", "application/octet-stream")},
    )
    assert invalid.status_code == 415
    assert client.get(
        f"/api/workforce/employees/{other_employee_id}/documents"
    ).json() == []

    task = client.post(
        "/api/workforce/tasks",
        json={"assigned_to": owner_user_id, "title": "Attach signed brief"},
    )
    assert task.status_code == 201, task.text
    task_id = task.json()["id"]
    client.cookies.clear()
    enroll(client)
    employee_documents = client.get(f"/api/workforce/employees/{owner_id}/documents")
    assert employee_documents.status_code == 200
    employee_document_id = employee_documents.json()[0]["id"]
    downloaded = client.get(
        f"/api/workforce/employees/{owner_id}/documents/{employee_document_id}"
    )
    assert downloaded.status_code == 200
    assert downloaded.content.startswith(b"%PDF-")
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    project_documents = client.get(f"/api/workforce/projects/{project_id}/documents")
    assert project_documents.status_code == 200
    project_document_id = project_documents.json()[0]["id"]
    assert client.get(
        f"/api/workforce/projects/{project_id}/documents/{project_document_id}"
    ).text == "Private project note"

    task_attachment = client.post(
        f"/api/workforce/tasks/{task_id}/attachments",
        files={"upload": ("brief.txt", "Private task attachment".encode(), "text/plain")},
    )
    assert task_attachment.status_code == 201, task_attachment.text
    attachment_id = task_attachment.json()["id"]
    assert client.get(f"/api/workforce/tasks/{task_id}/attachments/{attachment_id}").text == "Private task attachment"
    assert client.get(f"/api/workforce/tasks/{task_id}/attachments").status_code == 200

    client.cookies.clear()
    enroll_account(client, "other@deepvn.com", "OtherEmployeePassword123!", "employee")
    assert client.get(
        f"/api/workforce/tasks/{task_id}/attachments/{attachment_id}"
    ).status_code == 404
    assert client.get(
        f"/api/workforce/employees/{owner_id}/documents/{employee_document_id}"
    ).status_code == 404
    assert client.get(
        f"/api/workforce/projects/{project_id}/documents/{project_document_id}"
    ).status_code == 404


def test_meeting_actions_and_notification_read_state_are_user_scoped(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, test_sessions = workforce_client
    employee_recovery_codes: list[str] = []
    employee_secret, _ = enroll(client, recovery_codes=employee_recovery_codes)
    employee_id = client.get("/api/workforce/profile").json()["id"]
    request = client.post(
        "/api/workforce/meetings/requests",
        json={
            "title": "Design review",
            "agenda": "Review feature work",
            "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
        },
    )
    assert request.status_code == 201
    client.cookies.clear()
    admin_secret = enroll_account(client, "admin@deepvn.com", "AdminPassword123!", "admin")
    assert client.post(
        f"/api/workforce/meetings/requests/{request.json()['id']}/schedule"
    ).status_code == 200
    action = client.post(
        f"/api/workforce/meetings/{request.json()['id']}/actions",
        json={"title": "Send the reviewed design", "assigned_to": employee_id},
    )
    assert action.status_code == 201, action.text

    client.cookies.clear()
    enroll(client, employee_secret, use_future_step=True, step_offset=1)
    meeting = client.get("/api/workforce/meetings").json()[0]
    assert meeting["action_items"][0]["id"] == action.json()["id"]
    updated = client.patch(
        f"/api/workforce/meetings/{request.json()['id']}/actions/{action.json()['id']}",
        json={"status": "completed"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "completed"
    assert client.patch(
        f"/api/workforce/meetings/{request.json()['id']}/actions/{action.json()['id']}",
        json={"title": "Unauthorized edit"},
    ).status_code == 403

    client.cookies.clear()
    login_with_totp(client, "admin@deepvn.com", "AdminPassword123!", "admin", admin_secret)
    announcement = client.post(
        "/api/workforce/announcements",
        json={"title": "Inbox update", "body": "Read state is per-user."},
    )
    assert announcement.status_code == 201
    client.cookies.clear()
    employee_login = client.post(
        "/api/workforce/auth/login",
        json={
            "email": "employee@deepvn.com",
            "password": "EmployeePassword123!",
            "role": "employee",
        },
    )
    assert employee_login.status_code == 200
    assert not employee_login.json()["enrollment_required"]
    employee_verified = client.post(
        "/api/workforce/auth/verify",
        json={"code": employee_recovery_codes[0]},
    )
    assert employee_verified.status_code == 200, employee_verified.text
    notifications = client.get("/api/workforce/notifications")
    item = next(row for row in notifications.json() if row["record_id"] == announcement.json()["id"])
    marked = client.patch(f"/api/workforce/notifications/{item['id']}/read")
    assert marked.status_code == 200
    assert client.get("/api/workforce/notifications").json()
    client.cookies.clear()
    with test_sessions() as session:
        employee_role = session.query(Role).filter_by(name="employee").one()
        session.add(
            User(
                name="Other Employee",
                email="other@deepvn.com",
                password_hash=hash_password("OtherEmployeePassword123!"),
                role_id=employee_role.id,
            )
        )
        session.commit()
    enroll_account(client, "other@deepvn.com", "OtherEmployeePassword123!", "employee")
    assert client.patch(f"/api/workforce/notifications/{item['id']}/read").status_code == 404
    assert client.post("/api/workforce/notifications/read-all").status_code == 200
    with test_sessions() as session:
        assert session.query(AuditLog).filter_by(action="meeting_action_updated").count() == 1


def test_settings_work_schedules_designations_and_safe_role_review(
    workforce_client: tuple[TestClient, sessionmaker],
):
    client, test_sessions = workforce_client
    enroll_account(client, "admin@deepvn.com", "AdminPassword123!", "admin")
    department = client.post(
        "/api/workforce/departments",
        json={"name": "Operations"},
    )
    assert department.status_code == 201
    designation = client.post(
        "/api/workforce/designations",
        json={"name": "Coordinator", "department_id": department.json()["id"]},
    )
    assert designation.status_code == 201
    assert client.get(
        f"/api/workforce/designations?department_id={department.json()['id']}"
    ).json()[0]["name"] == "Coordinator"

    hours = client.post(
        "/api/workforce/settings/work-schedules",
        json={
            "weekday": 0,
            "start_time": "09:00:00",
            "end_time": "17:00:00",
            "late_after_minutes": 10,
            "department_id": department.json()["id"],
        },
    )
    assert hours.status_code == 201, hours.text
    updated_hours = client.post(
        "/api/workforce/settings/work-schedules",
        json={
            "weekday": 0,
            "start_time": "09:30:00",
            "end_time": "17:30:00",
            "late_after_minutes": 5,
            "department_id": department.json()["id"],
        },
    )
    assert updated_hours.status_code == 201
    assert client.get("/api/workforce/settings/work-schedules").json()[0]["start_time"] == "09:30"

    access = client.get("/api/workforce/roles")
    assert access.status_code == 200
    employee_role = next(role for role in access.json()["roles"] if role["name"] == "employee")
    grants = set(employee_role["permissions"])
    grants.discard("employees:directory_basic")
    changed = client.put(
        f"/api/workforce/roles/{employee_role['id']}/permissions",
        json={"permissions": sorted(grants)},
    )
    assert changed.status_code == 200, changed.text
    assert "employees:directory_basic" not in changed.json()["permissions"]
    assert client.put(
        f"/api/workforce/roles/{employee_role['id']}/permissions",
        json={"permissions": ["auth:login", "employees:manage"]},
    ).status_code == 422
    admin_role = next(role for role in access.json()["roles"] if role["name"] == "admin")
    assert client.put(
        f"/api/workforce/roles/{admin_role['id']}/permissions",
        json={"permissions": []},
    ).status_code == 403
    with test_sessions() as session:
        assert session.query(AuditLog).filter_by(action="employee_role_permissions_updated").count() == 1
        assert session.query(AuditLog).filter_by(action="work_schedule_updated").count() == 2
