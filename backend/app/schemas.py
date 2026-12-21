from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginRequest(StrictModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    role: Literal["Administrator", "Employee"] | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class TotpRequest(StrictModel):
    code: str = Field(pattern=r"^\d{6}$")


class ProfileUpdate(StrictModel):
    name: str = Field(min_length=2, max_length=100)


class PasswordChange(StrictModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)
    code: str = Field(pattern=r"^\d{6}$")


class CustomerIn(StrictModel):
    name: str = Field(min_length=2, max_length=120)
    company: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(default="", max_length=40)
    status: Literal["Active", "Prospect", "At risk", "Inactive"] = "Prospect"
    assigned_to: str | None = None
    notes: str = Field(default="", max_length=4000)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class LeadIn(StrictModel):
    name: str = Field(min_length=2, max_length=120)
    company: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(default="", max_length=40)
    source: Literal["Referral", "Website", "Conference", "Outbound", "Other"] = "Other"
    status: Literal["New", "Qualified", "Proposal", "Negotiation", "Won", "Lost"] = "New"
    priority: Literal["Low", "Normal", "High"] = "Normal"
    assigned_to: str | None = None
    notes: str = Field(default="", max_length=4000)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class DealIn(StrictModel):
    title: str = Field(min_length=2, max_length=160)
    company: str = Field(min_length=2, max_length=120)
    value: float = Field(ge=0, le=1_000_000_000)
    stage: Literal["New", "Qualified", "Proposal", "Negotiation", "Won", "Lost"] = "New"
    expected_close: datetime
    assigned_to: str | None = None


class TaskIn(StrictModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=4000)
    priority: Literal["Low", "Normal", "High"] = "Normal"
    deadline: datetime
    status: Literal["Pending", "In progress", "Completed"] = "Pending"
    assigned_to: str | None = None


class MeetingIn(StrictModel):
    title: str = Field(min_length=2, max_length=160)
    agenda: str = Field(default="", max_length=4000)
    starts_at: datetime
    ends_at: datetime
    participants: list[str] = Field(default_factory=list, max_length=30)
    organizer_id: str | None = None
    status: Literal["Scheduled", "Completed", "Cancelled"] = "Scheduled"
    link: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def end_after_start(self) -> "MeetingIn":
        if self.ends_at <= self.starts_at:
            raise ValueError("Meeting end time must be later than its start time.")
        return self


class EmployeeCreate(StrictModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class EmployeeStatus(StrictModel):
    active: bool


class SettingsUpdate(StrictModel):
    organization_name: str = Field(min_length=2, max_length=100)
    default_currency: Literal["USD", "EUR", "GBP", "CAD", "AUD"]
    reminders_enabled: bool
