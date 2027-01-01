from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from jose import jwt
from pwdlib import PasswordHash
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import JWT_SECRET_KEY
from app.database import get_db
from app.dependencies.auth import ALGORITHM
from app.models import DoctorProfile, User
from app.schemas.user import (
    DoctorRegister,
    DoctorRegisterResponse,
    LoginRequest,
    LoginResponse,
    UserRegister,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

password_hash = PasswordHash.recommended()

SECRET_KEY = JWT_SECRET_KEY
ACCESS_TOKEN_EXPIRE_MINUTES = 60

if not SECRET_KEY:
    raise RuntimeError(
        "JWT_SECRET_KEY is missing. Add it to your backend .env file."
    )


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def create_access_token(user: User):
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user.id),
        "role": user.role,
        "exp": expire,
    }

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


# =====================================================
# PATIENT REGISTRATION
# =====================================================

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    user_data: UserRegister,
    db: Session = Depends(get_db),
):
    normalized_email = _normalize_email(str(user_data.email))

    existing_user = db.query(User).filter(
        User.email == normalized_email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered.",
        )

    hashed_password = password_hash.hash(user_data.password)

    new_user = User(
        full_name=user_data.full_name.strip(),
        email=normalized_email,
        phone=user_data.phone.strip(),
        date_of_birth=user_data.date_of_birth,
        gender=user_data.gender,
        role="patient",
        hashed_password=hashed_password,
        is_active=True,
    )

    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered.",
        )

    return new_user


# =====================================================
# DOCTOR REGISTRATION (PENDING ADMIN VERIFICATION)
# =====================================================

@router.post(
    "/register-doctor",
    response_model=DoctorRegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_doctor(
    doctor_data: DoctorRegister,
    db: Session = Depends(get_db),
):
    normalized_email = _normalize_email(str(doctor_data.email))
    normalized_reg_no = doctor_data.medical_registration_number.strip().upper()

    existing_user = db.query(User).filter(
        User.email == normalized_email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered.",
        )

    existing_reg = db.query(DoctorProfile).filter(
        DoctorProfile.medical_registration_number == normalized_reg_no
    ).first()

    if existing_reg:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Medical registration number is already registered.",
        )

    hashed_password = password_hash.hash(doctor_data.password)

    # Doctor accounts remain inactive until explicitly approved by an administrator.
    new_user = User(
        full_name=doctor_data.full_name.strip(),
        email=normalized_email,
        phone=doctor_data.phone.strip(),
        date_of_birth=None,
        gender=None,
        role="doctor",
        hashed_password=hashed_password,
        is_active=False,
    )

    try:
        db.add(new_user)
        db.flush()

        profile = DoctorProfile(
            user_id=new_user.id,
            specialization=doctor_data.specialization.strip(),
            qualification=doctor_data.qualification.strip(),
            medical_registration_number=normalized_reg_no,
            verification_status="pending",
        )
        db.add(profile)
        db.commit()
        db.refresh(new_user)
        db.refresh(profile)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or medical registration number is already registered.",
        )

    return {
        "message": (
            "Doctor registration submitted successfully. "
            "Your account is pending verification by an administrator "
            "and cannot be used to log in until approved."
        ),
        "verification_status": profile.verification_status,
        "user": new_user,
        "specialization": profile.specialization,
        "qualification": profile.qualification,
        "medical_registration_number": profile.medical_registration_number,
    }


# =====================================================
# PATIENT AND DOCTOR LOGIN
# =====================================================

@router.post(
    "/login",
    response_model=LoginResponse,
)
def login_user(
    login_data: LoginRequest,
    db: Session = Depends(get_db),
):
    normalized_email = _normalize_email(str(login_data.email))

    user = db.query(User).filter(
        User.email == normalized_email
    ).first()

    # Use a generic message to avoid revealing whether
    # a particular email address has an account.
    if not user or not password_hash.verify(
        login_data.password,
        user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if user.role != login_data.role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This account is not registered as a {login_data.role}.",
        )

    if not user.is_active:
        if user.role == "doctor":
            profile = db.query(DoctorProfile).filter(
                DoctorProfile.user_id == user.id
            ).first()
            if profile and profile.verification_status == "pending":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        "Your doctor account is pending administrator verification. "
                        "Please wait for approval before logging in."
                    ),
                )
            if profile and profile.verification_status == "rejected":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your doctor registration was not approved. Please contact support.",
                )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is inactive. Please contact support.",
        )

    access_token = create_access_token(user)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user,
    }
