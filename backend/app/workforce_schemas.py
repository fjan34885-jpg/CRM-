from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, ValidationInfo, field_validator


class WorkforceLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    role: Literal["employee", "team_lead", "admin", "ceo"]

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class MfaCode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=6, max_length=64)


class WorkforcePasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)
    code: str = Field(min_length=6, max_length=64)


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class PasswordResetComplete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class EmployeeProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=500)
    emergency_contact_name: str | None = Field(default=None, max_length=120)
    emergency_contact_phone: str | None = Field(default=None, max_length=40)


class EmployeeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)
    role: Literal["employee", "team_lead"] = "employee"
    employee_code: str = Field(min_length=2, max_length=40)
    department_id: str | None = None
    team_id: str | None = None
    designation_id: str | None = None
    joining_date: date | None = None
    phone: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=500)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("employee_code")
    @classmethod
    def normalize_employee_code(cls, value: str) -> str:
        return value.strip().upper()


class EmployeeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    department_id: str | None = None
    team_id: str | None = None
    designation_id: str | None = None
    joining_date: date | None = None
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=500)


class ConfirmSensitiveAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: bool
    reason: str = Field(min_length=8, max_length=1000)


class AttendanceCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_in: datetime | None = None
    check_out: datetime | None = None
    status: Literal["present", "late", "absent"]
    reason: str = Field(min_length=8, max_length=1000)


class LeaveRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    leave_type_id: str = Field(min_length=36, max_length=36)
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=2000)


class LeaveDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    comment: str = Field(default="", max_length=2000)


class LeaveTypeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=100)
    annual_allowance: Decimal = Field(ge=0, le=366)
    requires_approval: bool = True


class HolidayCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    name: str = Field(min_length=2, max_length=120)
    department_id: str | None = None


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=10000)
    client: str = Field(default="", max_length=180)
    start_date: date | None = None
    deadline: date | None = None
    status: Literal["planned", "active", "on_hold", "completed"] = "planned"
    member_employee_ids: list[str] = Field(default_factory=list, max_length=100)


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=10000)
    client: str | None = Field(default=None, max_length=180)
    start_date: date | None = None
    deadline: date | None = None
    status: Literal["planned", "active", "on_hold", "completed"] | None = None


class ProjectMembersUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_ids: list[str] = Field(max_length=100)


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    assigned_to: str | None = None
    title: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=10000)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    due_date: date | None = None


class TaskStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["pending", "in_progress", "blocked", "completed"]
    progress: int = Field(ge=0, le=100)


class TaskCommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=5000)


class TaskTimeLogCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minutes: int = Field(ge=1, le=1440)
    description: str = Field(default="", max_length=1000)


class DepartmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=4000)


class TeamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=4000)
    department_id: str | None = None
    lead_user_id: str | None = None


class TeamUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=4000)
    department_id: str | None = None
    lead_user_id: str | None = None
    is_active: bool | None = None


class TeamMembersUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_ids: list[str] = Field(max_length=250)


class DesignationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=100)
    department_id: str | None = None


class WorkScheduleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    late_after_minutes: int = Field(default=0, ge=0, le=240)
    department_id: str | None = None

    @field_validator("end_time")
    @classmethod
    def validate_order(cls, value: time, info: ValidationInfo) -> time:
        start = info.data.get("start_time")
        if start is not None and value <= start:
            raise ValueError("End time must be after start time.")
        return value


class RolePermissionsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    permissions: list[str] = Field(max_length=100)


class CompanySettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str | None = Field(default=None, min_length=1, max_length=180)
    timezone: str | None = Field(default=None, min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=1000)
    working_hours: dict[str, str] | None = None


class InternCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)
    intern_code: str = Field(min_length=2, max_length=40)
    department_id: str | None = None
    team_id: str | None = None
    mentor_id: str | None = None
    start_date: date
    end_date: date
    stipend: Decimal | None = Field(default=None, ge=0, le=100000000)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("intern_code")
    @classmethod
    def normalize_intern_code(cls, value: str) -> str:
        return value.strip().upper()


class InternUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    department_id: str | None = None
    team_id: str | None = None
    mentor_id: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    stipend: Decimal | None = Field(default=None, ge=0, le=100000000)
    status: Literal["active", "completed", "withdrawn"] | None = None
    certificate_status: Literal["pending", "eligible", "issued", "not_eligible"] | None = None


class InternEvaluationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: Decimal = Field(ge=0, le=100)
    feedback: str = Field(default="", max_length=5000)


class MeetingRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=180)
    agenda: str = Field(default="", max_length=10000)
    scheduled_at: datetime
    ends_at: datetime | None = None
    participant_ids: list[str] = Field(default_factory=list, max_length=100)


class MeetingCreate(MeetingRequestCreate):
    link: str = Field(default="", max_length=500)


class MeetingNotesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=20000)
    publish: bool = True


class MeetingActionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=180)
    assigned_to: str | None = None
    due_date: date | None = None


class MeetingActionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=2, max_length=180)
    assigned_to: str | None = None
    due_date: date | None = None
    status: Literal["pending", "in_progress", "completed"] | None = None


class AnnouncementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=180)
    body: str = Field(min_length=1, max_length=20000)
    category: str = Field(default="general", min_length=2, max_length=60)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    department_id: str | None = None
    expires_at: datetime | None = None


class ProvisionAdmin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()
