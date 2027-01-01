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
        value = value.strip()
        if not value.isdigit():
            raise ValueError("Phone must contain digits only")
        return value


class DoctorRegister(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str = Field(min_length=10, max_length=15)
    specialization: str = Field(min_length=2, max_length=150)
    qualification: str = Field(min_length=2, max_length=200)
    medical_registration_number: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        value = value.strip()
        if not value.isdigit():
            raise ValueError("Phone must contain digits only")
        return value

    @field_validator("full_name", "specialization", "qualification", "medical_registration_number")
    @classmethod
    def validate_non_blank(cls, value):
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank")
        return cleaned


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


class DoctorRegisterResponse(BaseModel):
    message: str
    verification_status: str
    user: UserResponse
    specialization: str
    qualification: str
    medical_registration_number: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse