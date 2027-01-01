from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import DoctorPatientConsent, User


def require_active_patient_consent(
    db: Session,
    doctor_id: int,
    patient_id: int,
) -> User:
    consent = (
        db.query(DoctorPatientConsent.id)
        .filter(
            DoctorPatientConsent.doctor_id == doctor_id,
            DoctorPatientConsent.patient_id == patient_id,
            DoctorPatientConsent.is_active.is_(True),
        )
        .first()
    )
    patient = (
        db.query(User)
        .filter(User.id == patient_id, User.role == "patient", User.is_active.is_(True))
        .first()
        if consent
        else None
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found or access has not been granted.")
    return patient
