
from datetime import date
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


# ==================================================
# AUTHENTICATION SCHEMAS
# ==================================================

class AuthRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    id: int
    email: EmailStr


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ==================================================
# CASE STATUS AND PRIORITY
# ==================================================

CaseStatus = Literal[
    "Open",
    "In Progress",
    "Pending",
    "Under Hearing",
    "Disposed",
    "Closed",
]

CasePriority = Literal[
    "Low",
    "Medium",
    "High",
    "Urgent",
]


# ==================================================
# CASE CREATION SCHEMA
# ==================================================

class CaseCreate(BaseModel):

    title: str = Field(
        min_length=1,
        max_length=200
    )

    case_type: str = Field(
        default="General",
        max_length=80
    )

    description: str = Field(
        default="",
        max_length=10000
    )

    jurisdiction: str = Field(
        default="India",
        max_length=100
    )

    # Court details

    court_name: str | None = Field(
        default=None,
        max_length=200
    )

    court_location: str | None = Field(
        default=None,
        max_length=200
    )

    official_case_number: str | None = Field(
        default=None,
        max_length=100
    )

    cnr_number: str | None = Field(
        default=None,
        max_length=50
    )

    judge_name: str | None = Field(
        default=None,
        max_length=200
    )

    # Parties involved

    complainant_name: str | None = Field(
        default=None,
        max_length=200
    )

    respondent_name: str | None = Field(
        default=None,
        max_length=200
    )

    other_parties: str | None = Field(
        default=None,
        max_length=10000
    )

    # Legal representatives

    advocate_name: str | None = Field(
        default=None,
        max_length=200
    )

    advocate_contact: str | None = Field(
        default=None,
        max_length=200
    )

    assigned_officer: str | None = Field(
        default=None,
        max_length=200
    )

    # Status and priority

    status: CaseStatus = "Open"
    priority: CasePriority = "Medium"

    # Important dates

    filing_date: date | None = None
    next_hearing_date: date | None = None
    deadline_date: date | None = None


# ==================================================
# CASE UPDATE SCHEMA
# ==================================================

class CaseUpdate(BaseModel):

    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=200
    )

    case_type: str | None = Field(
        default=None,
        max_length=80
    )

    description: str | None = Field(
        default=None,
        max_length=10000
    )

    jurisdiction: str | None = Field(
        default=None,
        max_length=100
    )

    court_name: str | None = Field(
        default=None,
        max_length=200
    )

    court_location: str | None = Field(
        default=None,
        max_length=200
    )

    official_case_number: str | None = Field(
        default=None,
        max_length=100
    )

    cnr_number: str | None = Field(
        default=None,
        max_length=50
    )

    judge_name: str | None = Field(
        default=None,
        max_length=200
    )

    complainant_name: str | None = Field(
        default=None,
        max_length=200
    )

    respondent_name: str | None = Field(
        default=None,
        max_length=200
    )

    other_parties: str | None = Field(
        default=None,
        max_length=10000
    )

    advocate_name: str | None = Field(
        default=None,
        max_length=200
    )

    advocate_contact: str | None = Field(
        default=None,
        max_length=200
    )

    assigned_officer: str | None = Field(
        default=None,
        max_length=200
    )

    status: CaseStatus | None = None
    priority: CasePriority | None = None

    filing_date: date | None = None
    next_hearing_date: date | None = None
    deadline_date: date | None = None
