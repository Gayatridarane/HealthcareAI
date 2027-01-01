from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_patient
from app.models import DoctorPatientConsent, User


router = APIRouter(prefix="/access", tags=["Patient Access Consent"])


class DoctorConsentRequest(BaseModel):
    doctor_email: EmailStr


@router.get("/doctors")
def list_consented_doctors(
    current_patient: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(DoctorPatientConsent, User)
        .join(User, User.id == DoctorPatientConsent.doctor_id)
        .filter(DoctorPatientConsent.patient_id == current_patient.id)
        .order_by(DoctorPatientConsent.granted_at.desc())
        .all()
    )
    return {
        "doctors": [
            {
                "id": doctor.id,
                "full_name": doctor.full_name,
                "email": doctor.email,
                "is_active": consent.is_active,
                "granted_at": consent.granted_at,
                "revoked_at": consent.revoked_at,
            }
            for consent, doctor in rows
        ]
    }


@router.post("/doctors", status_code=status.HTTP_201_CREATED)
def grant_doctor_access(
    request: DoctorConsentRequest,
    current_patient: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    doctor = (
        db.query(User)
        .filter(User.email == str(request.doctor_email).lower(), User.role == "doctor", User.is_active.is_(True))
        .first()
    )
    if not doctor:
        raise HTTPException(status_code=404, detail="No active doctor account was found for that email.")

    consent = (
        db.query(DoctorPatientConsent)
        .filter(
            DoctorPatientConsent.doctor_id == doctor.id,
            DoctorPatientConsent.patient_id == current_patient.id,
        )
        .first()
    )
    if consent:
        consent.is_active = True
        consent.revoked_at = None
        consent.granted_at = datetime.utcnow()
    else:
        consent = DoctorPatientConsent(
            doctor_id=doctor.id,
            patient_id=current_patient.id,
            is_active=True,
        )
        db.add(consent)

    try:
        db.commit()
        db.refresh(consent)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Doctor access could not be granted. Please retry.")

    return {
        "id": doctor.id,
        "full_name": doctor.full_name,
        "email": doctor.email,
        "is_active": consent.is_active,
        "granted_at": consent.granted_at,
    }


@router.delete("/doctors/{doctor_id}")
def revoke_doctor_access(
    doctor_id: int,
    current_patient: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    consent = (
        db.query(DoctorPatientConsent)
        .filter(
            DoctorPatientConsent.doctor_id == doctor_id,
            DoctorPatientConsent.patient_id == current_patient.id,
            DoctorPatientConsent.is_active.is_(True),
        )
        .first()
    )
    if not consent:
        raise HTTPException(status_code=404, detail="Active doctor access was not found.")

    consent.is_active = False
    consent.revoked_at = datetime.utcnow()
    db.commit()
    return {"doctor_id": doctor_id, "is_active": False}
