import copy
import os
from datetime import date

os.environ.setdefault("JWT_SECRET", "test-only-jwt-secret-that-is-long-enough-for-tests")
os.environ.setdefault("ENABLE_LEGACY_DEMO_API", "true")

import pyotp
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.storage import (
    ACTIVITY_LOG,
    CUSTOMERS,
    DEALS,
    LEADS,
    MEETINGS,
    PENDING_SECRETS,
    SETTINGS,
    TASKS,
    USERS,
)


client = TestClient(app)
INITIAL_RECORDS = {
    "customers": copy.deepcopy(CUSTOMERS),
    "leads": copy.deepcopy(LEADS),
    "deals": copy.deepcopy(DEALS),
    "tasks": copy.deepcopy(TASKS),
    "meetings": copy.deepcopy(MEETINGS),
}


@pytest.fixture(autouse=True)
def reset_demo_state():
    for key, records in INITIAL_RECORDS.items():
        target = {
            "customers": CUSTOMERS,
            "leads": LEADS,
            "deals": DEALS,
            "tasks": TASKS,
            "meetings": MEETINGS,
        }[key]
        target.clear()
        target.update(copy.deepcopy(records))
    for user in USERS.values():
        if user["role"] != "Administrator" and user["id"] != "usr_employee":
            continue
        user["active"] = True
        user["session_version"] = 0
        user["totp_secret"] = None
    for user_id in list(USERS):
        if user_id not in {"usr_admin", "usr_employee"}:
            del USERS[user_id]
    PENDING_SECRETS.clear()
    ACTIVITY_LOG.clear()
    SETTINGS.update(
        organization_name="DeepVision",
        default_currency="USD",
        reminders_enabled=True,
    )
    yield


def enroll(email: str, password: str, role: str) -> tuple[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": password, "role": role},
    )
    assert response.status_code == 200
    challenge = response.json()
    assert challenge["enrollment_required"] is True
    assert "totp_secret" not in str(challenge).lower()
    enrollment_token = challenge["enrollment_token"]
    qr = client.get(
        "/api/auth/enroll/qr",
        headers={"Authorization": f"Bearer {enrollment_token}"},
    )
    assert qr.status_code == 200
    assert qr.headers["content-type"] == "image/png"
    assert b"otpauth://" not in qr.content
    manual_key = client.get(
        "/api/auth/enroll/manual-key",
        headers={"Authorization": f"Bearer {enrollment_token}"},
    )
    assert manual_key.status_code == 200
    assert manual_key.headers["cache-control"] == "no-store"
    assert manual_key.text == PENDING_SECRETS[challenge["user"]["id"]]
    user_id = challenge["user"]["id"]
    code = pyotp.TOTP(manual_key.text).now()
    verified = client.post(
        "/api/auth/enroll/verify",
        headers={"Authorization": f"Bearer {enrollment_token}"},
        json={"code": code},
    )
    assert verified.status_code == 200
    assert "totp_secret" not in verified.text
    return verified.json()["access_token"], user_id


def test_manual_enrollment_key_requires_enrollment_session():
    response = client.get("/api/auth/enroll/manual-key")
    assert response.status_code == 401


def test_demo_administrator_enrollment_and_totp_login():
    token, _ = enroll("admin@deepvision.demo", "AdminDemo!2026", "Administrator")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    login = client.post(
        "/api/auth/login",
        json={
            "email": "admin@deepvision.demo",
            "password": "AdminDemo!2026",
            "role": "Administrator",
        },
    )
    challenge = login.json()
    assert challenge["verification_required"] is True
    assert challenge["enrollment_token"] is None

    headers = {"Authorization": f"Bearer {challenge['verification_token']}"}
    rejected = client.post("/api/auth/verify", headers=headers, json={"code": "000000"})
    assert rejected.status_code == 401

    code = pyotp.TOTP(USERS["usr_admin"]["totp_secret"]).now()
    verified = client.post("/api/auth/verify", headers=headers, json={"code": code})
    assert verified.status_code == 200


def test_login_checks_role_and_protected_apis():
    wrong_password = client.post(
        "/api/auth/login",
        json={
            "email": "admin@deepvision.demo",
            "password": "wrong",
            "role": "Administrator",
        },
    )
    assert wrong_password.status_code == 401

    wrong_role = client.post(
        "/api/auth/login",
        json={
            "email": "admin@deepvision.demo",
            "password": "AdminDemo!2026",
            "role": "Employee",
        },
    )
    assert wrong_role.status_code == 403
    assert client.get("/api/customers").status_code == 401


def test_employee_access_is_scoped_and_admin_only_routes_are_denied():
    employee_token, _ = enroll(
        "employee@deepvision.demo", "EmployeeDemo!2026", "Employee"
    )
    headers = {"Authorization": f"Bearer {employee_token}"}
    customers = client.get("/api/customers?page_size=100", headers=headers).json()
    assert {record["id"] for record in customers["items"]} == {
        "cus_northstar",
        "cus_apex",
    }
    assert client.get("/api/users", headers=headers).status_code == 403
    assert client.get("/api/activity", headers=headers).status_code == 403
    assert client.get("/api/settings", headers=headers).status_code == 403
    assert client.get("/api/customers/cus_meridian", headers=headers).status_code == 404

    other_owner = client.post(
        "/api/tasks",
        headers=headers,
        json={
            "title": "Unauthorized assignment",
            "deadline": "2026-11-20T10:00:00Z",
            "assigned_to": "usr_admin",
        },
    )
    assert other_owner.status_code == 403


def test_employee_can_create_and_manage_assigned_records_and_export_scope():
    employee_token, _ = enroll(
        "employee@deepvision.demo", "EmployeeDemo!2026", "Employee"
    )
    headers = {"Authorization": f"Bearer {employee_token}"}
    created = client.post(
        "/api/leads",
        headers=headers,
        json={
            "name": "Jamie Chen",
            "company": "Orchard Systems",
            "email": "jamie@orchard.example",
            "source": "Website",
        },
    )
    assert created.status_code == 201
    assert created.json()["assigned_to"] == "usr_employee"

    export = client.get("/api/reports/export/customers", headers=headers)
    assert export.status_code == 200
    assert "Northstar Labs" in export.text
    assert "Meridian Health" not in export.text

    forbidden = client.get(
        "/api/reports/export/employees",
        headers=headers,
    )
    assert forbidden.status_code == 404


def test_crud_validation_and_admin_employee_management():
    admin_token, _ = enroll("admin@deepvision.demo", "AdminDemo!2026", "Administrator")
    headers = {"Authorization": f"Bearer {admin_token}"}
    customer = client.post(
        "/api/customers",
        headers=headers,
        json={
            "name": "Alex Kim",
            "company": "New Company",
            "email": "ALEX@EXAMPLE.COM",
            "phone": "+1 415 555 0100",
            "assigned_to": "usr_employee",
        },
    )
    assert customer.status_code == 201
    assert customer.json()["email"] == "alex@example.com"
    customer_id = customer.json()["id"]
    assert client.get(f"/api/customers/{customer_id}", headers=headers).status_code == 200
    assert client.put(
        f"/api/customers/{customer_id}",
        headers=headers,
        json={
            "name": "Alex Kim",
            "company": "Updated Company",
            "email": "alex@example.com",
            "status": "Active",
            "assigned_to": "usr_employee",
        },
    ).json()["company"] == "Updated Company"

    invalid = client.post(
        "/api/meetings",
        headers=headers,
        json={
            "title": "Invalid meeting",
            "starts_at": "2026-11-20T11:00:00Z",
            "ends_at": "2026-11-20T10:00:00Z",
        },
    )
    assert invalid.status_code == 422

    employee = client.post(
        "/api/users",
        headers=headers,
        json={
            "name": "Ari Employee",
            "email": "ari@example.com",
            "password": "AriEmployee2026!",
        },
    )
    assert employee.status_code == 201
    assert employee.json()["role"] == "Employee"
    assert "password" not in employee.text.lower()
    assert "password_hash" not in employee.text.lower()


def test_task_meeting_sort_filter_pagination_and_reports():
    admin_token, _ = enroll("admin@deepvision.demo", "AdminDemo!2026", "Administrator")
    headers = {"Authorization": f"Bearer {admin_token}"}

    task = client.post(
        "/api/tasks",
        headers=headers,
        json={
            "title": "Prepare quarterly review",
            "description": "Gather account updates.",
            "deadline": "2026-11-20T14:00:00Z",
            "assigned_to": "usr_employee",
        },
    )
    assert task.status_code == 201
    task_id = task.json()["id"]
    changed_task = client.put(
        f"/api/tasks/{task_id}",
        headers=headers,
        json={
            "title": task.json()["title"],
            "description": task.json()["description"],
            "priority": task.json()["priority"],
            "deadline": task.json()["deadline"],
            "status": "Completed",
            "assigned_to": task.json()["assigned_to"],
        },
    )
    assert changed_task.status_code == 200
    assert changed_task.json()["status"] == "Completed"

    meeting = client.post(
        "/api/meetings",
        headers=headers,
        json={
            "title": "Quarterly account review",
            "agenda": "Review goals.",
            "starts_at": "2026-11-20T11:00:00Z",
            "ends_at": "2026-11-20T11:45:00Z",
            "participants": ["usr_employee"],
            "organizer_id": "usr_admin",
        },
    )
    assert meeting.status_code == 201
    meeting_id = meeting.json()["id"]
    updated_meeting = client.put(
        f"/api/meetings/{meeting_id}",
        headers=headers,
        json={
            "title": "Updated account review",
            "agenda": "Review goals.",
            "starts_at": meeting.json()["starts_at"],
            "ends_at": meeting.json()["ends_at"],
            "participants": ["usr_employee"],
            "organizer_id": "usr_admin",
            "status": "Scheduled",
            "link": "",
        },
    )
    assert updated_meeting.status_code == 200, updated_meeting.text
    assert updated_meeting.json()["title"] == "Updated account review"

    page = client.get(
        "/api/tasks?page=1&page_size=1&sort_by=title&sort_dir=asc&status=Completed",
        headers=headers,
    ).json()
    assert page["total"] == 1
    assert len(page["items"]) == 1
    assert page["items"][0]["id"] == task_id

    filtered = client.get(
        f"/api/reports/summary?start_date={date.today().isoformat()}&end_date={date.today().isoformat()}",
        headers=headers,
    )
    assert filtered.status_code == 200
    assert filtered.json()["tasks"] >= 1
    assert client.get(
        "/api/reports/summary?start_date=2026-12-01&end_date=2026-11-01",
        headers=headers,
    ).status_code == 422


def test_customer_history_and_authenticator_reset_revokes_existing_session():
    admin_token, _ = enroll("admin@deepvision.demo", "AdminDemo!2026", "Administrator")
    headers = {"Authorization": f"Bearer {admin_token}"}

    customer = client.put(
        "/api/customers/cus_northstar",
        headers=headers,
        json={
            "name": "Avery Morgan",
            "company": "Northstar Labs",
            "email": "avery@northstar.example",
            "status": "Active",
            "assigned_to": "usr_employee",
            "notes": "Follow-up completed.",
        },
    )
    assert customer.status_code == 200
    history = client.get("/api/customers/cus_northstar/activity", headers=headers)
    assert history.status_code == 200
    assert history.json()[0]["actor"] == "Olivia Chen"

    employee_token, employee_id = enroll(
        "employee@deepvision.demo", "EmployeeDemo!2026", "Employee"
    )
    reset = client.post(
        f"/api/users/{employee_id}/reset-authenticator",
        headers=headers,
    )
    assert reset.status_code == 200
    assert client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {employee_token}"}
    ).status_code == 401


def test_password_change_requires_totp_and_revokes_old_token():
    admin_token, _ = enroll("admin@deepvision.demo", "AdminDemo!2026", "Administrator")
    user = USERS["usr_admin"]
    code = pyotp.TOTP(user["totp_secret"]).now()
    headers = {"Authorization": f"Bearer {admin_token}"}
    changed = client.post(
        "/api/auth/password",
        headers=headers,
        json={
            "current_password": "AdminDemo!2026",
            "new_password": "ChangedPassword2026!",
            "code": code,
        },
    )
    assert changed.status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    new_token = changed.json()["access_token"]
    assert client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {new_token}"}
    ).status_code == 200
