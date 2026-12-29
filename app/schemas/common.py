"""Pydantic schemas for authentication, users and shared models."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

Role = Literal["owner", "farmer"]

EXPENSE_CATEGORIES = (
    "Shop Rent",
    "Electricity Bill",
    "Staff Salary",
    "Transportation",
    "Maintenance",
    "Other Expenses",
)

PASSWORD_MIN = 6


class ShopInfo(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    address: str = ""
    city: str = ""
    state: str = ""


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    mobile: str = Field(min_length=10, max_length=15)
    email: EmailStr
    password: str = Field(min_length=PASSWORD_MIN, max_length=128)
    role: Role = "farmer"
    shop: Optional[ShopInfo] = None
    terms: bool = True

    @field_validator("mobile")
    @classmethod
    def validate_mobile(cls, value: str) -> str:
        cleaned = "".join(c for c in value if c.isdigit())
        if len(cleaned) != 10:
            raise ValueError("Mobile number must contain exactly 10 digits")
        return cleaned

    @field_validator("terms")
    @classmethod
    def accept_terms(cls, value: bool) -> bool:
        if not value:
            raise ValueError("You must accept the terms and conditions")
        return value


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    shop: Optional[ShopInfo] = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=PASSWORD_MIN, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict
