from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.adapters.storage import get_storage_adapter, is_s3_storage_enabled
from app.database import get_db
from app.dependencies.auth import require_doctor
from app.models import DoctorPatientConsent, DocumentPage, MedicalDocument, User
from app.routes.documents import resolve_document_path
from app.services.doctor_access import require_active_patient_consent


router = APIRouter(prefix="/doctor", tags=["Doctor Dashboard"])


def _authorized_documents_query(db: Session, doctor_id: int):
    return (
        db.query(MedicalDocument)
        .join(User, User.id == MedicalDocument.patient_id)
        .join(
            DoctorPatientConsent,
            DoctorPatientConsent.patient_id == MedicalDocument.patient_id,
        )
        .filter(
            DoctorPatientConsent.doctor_id == doctor_id,
            DoctorPatientConsent.is_active.is_(True),
            User.role == "patient",
            User.is_active.is_(True),
        )
    )


@router.get("/dashboard")
def doctor_dashboard(
    current_doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    patient_count = (
        db.query(func.count(DoctorPatientConsent.id))
        .join(User, User.id == DoctorPatientConsent.patient_id)
        .filter(
            DoctorPatientConsent.doctor_id == current_doctor.id,
            DoctorPatientConsent.is_active.is_(True),
            User.role == "patient",
            User.is_active.is_(True),
        )
        .scalar()
        or 0
    )
    document_count = _authorized_documents_query(db, current_doctor.id).count()
    recent_reports = (
        db.query(MedicalDocument, User.full_name)
        .join(User, User.id == MedicalDocument.patient_id)
        .join(
            DoctorPatientConsent,
            DoctorPatientConsent.patient_id == MedicalDocument.patient_id,
        )
        .filter(
            DoctorPatientConsent.doctor_id == current_doctor.id,
            DoctorPatientConsent.is_active.is_(True),
            User.role == "patient",
            User.is_active.is_(True),
        )
        .order_by(MedicalDocument.upload_date.desc(), MedicalDocument.id.desc())
        .limit(5)
        .all()
    )
    return {
        "doctor": {
            "id": current_doctor.id,
            "full_name": current_doctor.full_name,
            "email": current_doctor.email,
            "phone": current_doctor.phone,
            "role": current_doctor.role,
        },
        "authorized_patient_count": patient_count,
        "authorized_document_count": document_count,
        "recent_access_history_available": False,
        "recent_reports": [
            {
                "id": document.id,
                "patient_id": document.patient_id,
                "patient_name": patient_name,
                "original_filename": document.original_filename,
                "processing_status": document.processing_status,
                "upload_date": document.upload_date,
            }
            for document, patient_name in recent_reports
        ],
    }


@router.get("/patients")
def list_authorized_patients(
    search: Optional[str] = Query(default=None, max_length=150),
    current_doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    query = (
        db.query(User, DoctorPatientConsent.granted_at)
        .join(DoctorPatientConsent, DoctorPatientConsent.patient_id == User.id)
        .filter(
            DoctorPatientConsent.doctor_id == current_doctor.id,
            DoctorPatientConsent.is_active.is_(True),
            User.role == "patient",
            User.is_active.is_(True),
        )
    )
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))
    rows = query.order_by(User.full_name.asc()).all()
    return {
        "patients": [
            {
                "id": patient.id,
                "full_name": patient.full_name,
                "email": patient.email,
                "granted_at": granted_at,
            }
            for patient, granted_at in rows
        ]
    }


@router.get("/patients/{patient_id}")
def get_authorized_patient(
    patient_id: int,
    current_doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    patient = require_active_patient_consent(db, current_doctor.id, patient_id)
    return {
        "id": patient.id,
        "full_name": patient.full_name,
        "email": patient.email,
        "phone": patient.phone,
        "date_of_birth": patient.date_of_birth,
        "gender": patient.gender,
    }


@router.get("/patients/{patient_id}/documents")
def list_patient_documents(
    patient_id: int,
    current_doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    require_active_patient_consent(db, current_doctor.id, patient_id)
    documents = (
        db.query(MedicalDocument)
        .filter(MedicalDocument.patient_id == patient_id)
        .order_by(MedicalDocument.upload_date.desc(), MedicalDocument.id.desc())
        .all()
    )
    return {
        "documents": [
            {
                "id": document.id,
                "original_filename": document.original_filename,
                "file_type": document.file_type,
                "processing_status": document.processing_status,
                "upload_date": document.upload_date,
            }
            for document in documents
        ]
    }


@router.get("/patients/{patient_id}/documents/{document_id}/pages")
def get_patient_document_pages(
    patient_id: int,
    document_id: int,
    current_doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    require_active_patient_consent(db, current_doctor.id, patient_id)
    document = (
        db.query(MedicalDocument)
        .filter(MedicalDocument.id == document_id, MedicalDocument.patient_id == patient_id)
        .first()
    )
    if not document:
        raise HTTPException(status_code=404, detail="Medical document not found.")
    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == document.id)
        .order_by(DocumentPage.page_number.asc())
        .all()
    )
    return {
        "document_id": document.id,
        "original_filename": document.original_filename,
        "processing_status": document.processing_status,
        "total_pages": len(pages),
        "pages": [
            {
                "page_number": page.page_number,
                "extracted_text": page.extracted_text or "",
            }
            for page in pages
        ],
    }


@router.get("/patients/{patient_id}/documents/{document_id}/file")
def download_patient_document(
    patient_id: int,
    document_id: int,
    current_doctor: User = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    require_active_patient_consent(db, current_doctor.id, patient_id)
    document = (
        db.query(MedicalDocument)
        .filter(MedicalDocument.id == document_id, MedicalDocument.patient_id == patient_id)
        .first()
    )
    if not document:
        raise HTTPException(status_code=404, detail="Medical document not found.")
    if is_s3_storage_enabled():
        pdf_bytes = get_storage_adapter().read_pdf_bytes(document.file_path)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{document.original_filename}"'
            },
        )
    path = resolve_document_path(document.file_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Uploaded PDF file not found on server.")
    return FileResponse(path=path, media_type="application/pdf", filename=document.original_filename)
