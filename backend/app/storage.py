import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import pyotp

from .config import DEMO_ADMIN_PASSWORD, DEMO_EMPLOYEE_PASSWORD
from .security import hash_password


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


_admin_id = "usr_admin"
_employee_id = "usr_employee"

USERS: dict[str, dict[str, Any]] = {
    _admin_id: {
        "id": _admin_id,
        "name": "Olivia Chen",
        "email": "admin@deepvision.demo",
        "role": "Administrator",
        "active": True,
        "session_version": 0,
        "password_hash": hash_password(DEMO_ADMIN_PASSWORD),
        "totp_secret": None,
        "pending_totp_secret": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    },
    _employee_id: {
        "id": _employee_id,
        "name": "Marcus Lee",
        "email": "employee@deepvision.demo",
        "role": "Employee",
        "active": True,
        "session_version": 0,
        "password_hash": hash_password(DEMO_EMPLOYEE_PASSWORD),
        "totp_secret": None,
        "pending_totp_secret": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    },
}


def _sample_time(days: int, hour: int = 14) -> str:
    value = datetime.now(timezone.utc) + timedelta(days=days)
    return value.replace(hour=hour, minute=0, second=0, microsecond=0).isoformat()


CUSTOMERS: dict[str, dict[str, Any]] = {
    "cus_northstar": {
        "id": "cus_northstar",
        "name": "Avery Morgan",
        "company": "Northstar Labs",
        "email": "avery@northstar.example",
        "phone": "+1 415 555 0140",
        "status": "Active",
        "assigned_to": _employee_id,
        "notes": "Renewal discussion scheduled for next month.",
        "created_at": _sample_time(-45),
    },
    "cus_meridian": {
        "id": "cus_meridian",
        "name": "Jordan Rivera",
        "company": "Meridian Health",
        "email": "jordan@meridian.example",
        "phone": "+1 212 555 0191",
        "status": "Prospect",
        "assigned_to": _admin_id,
        "notes": "Interested in the enterprise analytics package.",
        "created_at": _sample_time(-31),
    },
    "cus_apex": {
        "id": "cus_apex",
        "name": "Taylor Brooks",
        "company": "Apex Commerce",
        "email": "taylor@apex.example",
        "phone": "+1 312 555 0118",
        "status": "Active",
        "assigned_to": _employee_id,
        "notes": "Prefers quarterly business reviews.",
        "created_at": _sample_time(-20),
    },
    "cus_summit": {
        "id": "cus_summit",
        "name": "Casey Patel",
        "company": "Summit Works",
        "email": "casey@summit.example",
        "phone": "+1 206 555 0183",
        "status": "At risk",
        "assigned_to": _admin_id,
        "notes": "Follow up on onboarding feedback.",
        "created_at": _sample_time(-9),
    },
}

LEADS: dict[str, dict[str, Any]] = {
    "lead_helios": {
        "id": "lead_helios",
        "name": "Sam Kim",
        "company": "Helios Energy",
        "email": "sam@helios.example",
        "phone": "+1 512 555 0104",
        "source": "Referral",
        "status": "Qualified",
        "priority": "High",
        "assigned_to": _employee_id,
        "notes": "Needs a multi-team deployment.",
        "created_at": _sample_time(-12),
    },
    "lead_pioneer": {
        "id": "lead_pioneer",
        "name": "Riley Singh",
        "company": "Pioneer Robotics",
        "email": "riley@pioneer.example",
        "phone": "+1 617 555 0162",
        "source": "Website",
        "status": "New",
        "priority": "Normal",
        "assigned_to": _admin_id,
        "notes": "Requested product overview.",
        "created_at": _sample_time(-5),
    },
    "lead_cedar": {
        "id": "lead_cedar",
        "name": "Morgan Diaz",
        "company": "Cedar Financial",
        "email": "morgan@cedar.example",
        "phone": "+1 646 555 0155",
        "source": "Conference",
        "status": "Proposal",
        "priority": "High",
        "assigned_to": _employee_id,
        "notes": "Proposal review due Friday.",
        "created_at": _sample_time(-2),
    },
}

DEALS: dict[str, dict[str, Any]] = {
    "deal_northstar": {
        "id": "deal_northstar",
        "title": "Northstar annual platform",
        "company": "Northstar Labs",
        "value": 48500,
        "stage": "Negotiation",
        "expected_close": _sample_time(18),
        "assigned_to": _employee_id,
        "created_at": _sample_time(-19),
    },
    "deal_meridian": {
        "id": "deal_meridian",
        "title": "Meridian analytics rollout",
        "company": "Meridian Health",
        "value": 72000,
        "stage": "Proposal",
        "expected_close": _sample_time(29),
        "assigned_to": _admin_id,
        "created_at": _sample_time(-16),
    },
    "deal_helios": {
        "id": "deal_helios",
        "title": "Helios team expansion",
        "company": "Helios Energy",
        "value": 26500,
        "stage": "Qualified",
        "expected_close": _sample_time(41),
        "assigned_to": _employee_id,
        "created_at": _sample_time(-8),
    },
    "deal_pioneer": {
        "id": "deal_pioneer",
        "title": "Pioneer discovery package",
        "company": "Pioneer Robotics",
        "value": 15800,
        "stage": "New",
        "expected_close": _sample_time(60),
        "assigned_to": _admin_id,
        "created_at": _sample_time(-3),
    },
}

TASKS: dict[str, dict[str, Any]] = {
    "task_proposal": {
        "id": "task_proposal",
        "title": "Finalize Cedar proposal",
        "description": "Confirm scope and send the revised proposal.",
        "priority": "High",
        "deadline": _sample_time(1, 17),
        "status": "Pending",
        "assigned_to": _employee_id,
        "created_at": _sample_time(-3),
    },
    "task_review": {
        "id": "task_review",
        "title": "Review Q4 account plan",
        "description": "Prepare account notes for the weekly review.",
        "priority": "Normal",
        "deadline": _sample_time(2, 16),
        "status": "In progress",
        "assigned_to": _admin_id,
        "created_at": _sample_time(-2),
    },
    "task_followup": {
        "id": "task_followup",
        "title": "Follow up with Northstar",
        "description": "Check in after the stakeholder demo.",
        "priority": "Normal",
        "deadline": _sample_time(-1, 13),
        "status": "Pending",
        "assigned_to": _employee_id,
        "created_at": _sample_time(-7),
    },
}

MEETINGS: dict[str, dict[str, Any]] = {
    "meet_pipeline": {
        "id": "meet_pipeline",
        "title": "Pipeline review",
        "agenda": "Review open opportunities and next steps.",
        "starts_at": _sample_time(1, 15),
        "ends_at": _sample_time(1, 15).replace("15:00:00", "15:30:00"),
        "participants": [_admin_id, _employee_id],
        "organizer_id": _admin_id,
        "status": "Scheduled",
        "link": "",
        "created_at": _sample_time(-1),
    },
    "meet_northstar": {
        "id": "meet_northstar",
        "title": "Northstar stakeholder demo",
        "agenda": "Demonstrate the reporting workspace.",
        "starts_at": _sample_time(3, 16),
        "ends_at": _sample_time(3, 16).replace("16:00:00", "16:45:00"),
        "participants": [_employee_id],
        "organizer_id": _employee_id,
        "status": "Scheduled",
        "link": "https://meet.example.com/northstar-demo",
        "created_at": _sample_time(-2),
    },
}

SETTINGS: dict[str, Any] = {
    "organization_name": "DeepVision",
    "default_currency": "USD",
    "reminders_enabled": True,
}

ACTIVITY_LOG: list[dict[str, Any]] = [
    {
        "id": _id("act"),
        "actor_id": _employee_id,
        "action": "created",
        "resource": "task",
        "record_id": "task_proposal",
        "summary": "Created task: Finalize Cedar proposal",
        "timestamp": _sample_time(-3),
    },
    {
        "id": _id("act"),
        "actor_id": _admin_id,
        "action": "updated",
        "resource": "deal",
        "record_id": "deal_meridian",
        "summary": "Moved Meridian analytics rollout to Proposal",
        "timestamp": _sample_time(-1),
    },
]

NOTIFICATIONS: list[dict[str, Any]] = []
PENDING_SECRETS: dict[str, str] = {}

RECORDS: dict[str, dict[str, dict[str, Any]]] = {
    "customers": CUSTOMERS,
    "leads": LEADS,
    "deals": DEALS,
    "tasks": TASKS,
    "meetings": MEETINGS,
}


def make_id(prefix: str) -> str:
    return _id(prefix)


def safe_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        key: user[key]
        for key in ("id", "name", "email", "role", "active", "created_at")
        if key in user
    }


def authenticator_uri(user: dict[str, Any], secret: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(
        name=user["email"], issuer_name="DeepVision CRM"
    )
