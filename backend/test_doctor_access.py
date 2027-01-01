from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException

from app.database import Base
from app.models import DoctorPatientConsent, User
from app.services.doctor_access import require_active_patient_consent


def _database():
    engine = create_engine("sqlite:///:memory:")
    User.__table__.create(engine)
    DoctorPatientConsent.__table__.create(engine)
    return sessionmaker(bind=engine)()


def test_active_consent_allows_doctor_to_resolve_patient():
    db = _database()
    doctor = User(full_name="Doctor", email="doctor@example.com", phone="1234567890", role="doctor", hashed_password="x")
    patient = User(full_name="Patient", email="patient@example.com", phone="1234567891", role="patient", hashed_password="x", date_of_birth=date(1990, 1, 1))
    db.add_all([doctor, patient])
    db.flush()
    db.add(DoctorPatientConsent(doctor_id=doctor.id, patient_id=patient.id, is_active=True))
    db.commit()

    assert require_active_patient_consent(db, doctor.id, patient.id).id == patient.id


def test_missing_and_revoked_consent_do_not_resolve_patient():
    db = _database()
    doctor = User(full_name="Doctor", email="doctor@example.com", phone="1234567890", role="doctor", hashed_password="x")
    patient = User(full_name="Patient", email="patient@example.com", phone="1234567891", role="patient", hashed_password="x")
    db.add_all([doctor, patient])
    db.flush()
    consent = DoctorPatientConsent(doctor_id=doctor.id, patient_id=patient.id, is_active=False)
    db.add(consent)
    db.commit()

    for patient_id in (patient.id, patient.id + 1000):
        try:
            require_active_patient_consent(db, doctor.id, patient_id)
        except HTTPException as error:
            assert error.status_code == 404
        else:
            raise AssertionError("Patient access was returned without active consent.")


if __name__ == "__main__":
    test_active_consent_allows_doctor_to_resolve_patient()
    test_missing_and_revoked_consent_do_not_resolve_patient()
    print("PASS: active patient consent allows access.")
    print("PASS: missing and revoked consent deny access without identifying the patient.")
