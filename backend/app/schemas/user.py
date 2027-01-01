from datetime import date
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class UserRegister(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str = Field(min_length=10, max_length=15)
    date_of_birth: date
    gender: str
    password: str = Field(min_length=8, max_length=128)

    @field_validator("gender")
    @classmethod
    def validate_gender(cls, value):
        if value not in ["Male", "Female", "Other"]:
            raise ValueError("Invalid gender")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        if not value.isdigit():
            raise ValueError("Phone must contain digits only")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    role: str

    @field_validator("role")
    @classmethod
    def validate_role(cls, value):
        value = value.lower().strip()

        if value not in ["patient", "doctor"]:
            raise ValueError("Role must be patient or doctor")

        return value


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    phone: str
    date_of_birth: Optional[date] = None
    gender: Optional[str] = None
    role: str
    is_active: bool

    class Config:
        from_attributes = True


class LoginResponse(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse