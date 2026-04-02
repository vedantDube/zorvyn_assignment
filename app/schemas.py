from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator


Role = Literal["viewer", "analyst", "admin"]
RecordKind = Literal["income", "expense"]


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
            raise ValueError("Enter a valid email address")
        return normalized


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserPublic(BaseModel):
    id: int
    email: str
    role: Role
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: Role = "viewer"

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
            raise ValueError("Enter a valid email address")
        return normalized


class UserUpdate(BaseModel):
    email: str | None = Field(default=None, min_length=3, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    role: Role | None = None
    is_active: bool | None = None

    @field_validator("email")
    @classmethod
    def normalize_optional_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
            raise ValueError("Enter a valid email address")
        return normalized


class RecordCreate(BaseModel):
    amount: Annotated[float, Field(gt=0)]
    kind: RecordKind
    category: str = Field(min_length=1, max_length=80)
    record_date: date
    note: str | None = Field(default=None, max_length=500)

    @field_validator("category")
    @classmethod
    def clean_category(cls, value: str) -> str:
        return value.strip()

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()


class RecordUpdate(BaseModel):
    amount: Annotated[float | None, Field(gt=0)] = None
    kind: RecordKind | None = None
    category: str | None = Field(default=None, min_length=1, max_length=80)
    record_date: date | None = None
    note: str | None = Field(default=None, max_length=500)

    @field_validator("category")
    @classmethod
    def clean_category(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()


class RecordOut(BaseModel):
    id: int
    amount: float
    kind: RecordKind
    category: str
    record_date: date
    note: str | None
    created_by: int
    is_deleted: bool
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class RecordListResponse(BaseModel):
    items: list[RecordOut]
    total: int
    page: int
    page_size: int


class CategoryTotal(BaseModel):
    category: str
    total: float


class KindTotal(BaseModel):
    kind: RecordKind
    total: float


class SummaryResponse(BaseModel):
    period_start: date | None
    period_end: date | None
    record_count: int
    income_total: float
    expense_total: float
    net_total: float
    categories: list[CategoryTotal]
    kinds: list[KindTotal]


class MessageResponse(BaseModel):
    message: str
