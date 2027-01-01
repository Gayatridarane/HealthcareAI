import re
import tempfile
import uuid
from pathlib import Path, PurePosixPath
from typing import Optional

import pymupdf
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.adapters.storage import (
    UPLOAD_RELATIVE_PREFIX,
    get_storage_adapter,
    is_s3_storage_enabled,
)
from app.config import BASE_DIR
from app.database import get_db
from app.dependencies.auth import require_patient
from app.models import DocumentChunk, DocumentPage, MedicalDocument, User
from app.services.chunking_service import is_valid_embedding


router = APIRouter(prefix="/documents", tags=["Medical Documents"])

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
CHUNK_SIZE = 1024 * 1024  # 1 MB

UPLOAD_DIR = BASE_DIR / "uploads" / "medical_documents"

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f\"\\;]")


def _sanitize_filename(raw_filename: str) -> str:
    basename = PurePosixPath(raw_filename.replace("\\", "/")).name
    cleaned = _CONTROL_CHARS_RE.sub("", basename).strip()
    if len(cleaned) > 255:
        stem = Path(cleaned).stem[:251]
        suffix = Path(cleaned).suffix[:4]
        cleaned = f"{stem}{suffix}"
    return cleaned


def resolve_document_path(file_path: str) -> Path:
    """
    Resolve a stored document path relative to BASE_DIR and enforce that it
    stays strictly inside UPLOAD_DIR to prevent path traversal.
    """
    if not file_path or not file_path.strip():
        raise HTTPException(
            status_code=400,
            detail="Invalid document file path."
        )

    normalized = file_path.replace("\\", "/")
    candidate = Path(normalized)
    if not candidate.is_absolute():
        candidate = BASE_DIR / candidate

    upload_root = UPLOAD_DIR.resolve()
    try:
        resolved = candidate.resolve()
    except OSError:
        raise HTTPException(
            status_code=400,
            detail="Invalid document file path."
        )

    if not resolved.is_relative_to(upload_root) or resolved == upload_root:
        raise HTTPException(
            status_code=400,
            detail="Invalid document file path."
        )

    return resolved


def _get_owned_document(
    document_id: int,
    patient_id: int,
    db: Session,
) -> MedicalDocument:
    document = (
        db.query(MedicalDocument)
        .filter(
            MedicalDocument.id == document_id,
            MedicalDocument.patient_id == patient_id,
        )
        .first()
    )
    if not document:
        raise HTTPException(
            status_code=404,
            detail="Medical document not found."
        )
    return document


def _validate_pdf_structure(pdf_path: Path) -> None:
    try:
        # Validate from bytes so PyMuPDF never holds a Windows file lock
        # on corrupt files that need immediate cleanup.
        pdf_bytes = pdf_path.read_bytes()
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
            if pdf.is_encrypted:
                raise HTTPException(
                    status_code=400,
                    detail="Encrypted PDFs are not supported."
                )
            if pdf.page_count == 0:
                raise HTTPException(
                    status_code=400,
                    detail="The uploaded PDF contains no pages."
                )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid readable PDF."
        )


def _get_document_counts(
    db: Session,
    document_ids: list[int],
) -> tuple[dict[int, int], dict[int, int], dict[int, int]]:
    if not document_ids:
        return {}, {}, {}

    page_rows = (
        db.query(DocumentPage.document_id, func.count(DocumentPage.id))
        .filter(DocumentPage.document_id.in_(document_ids))
        .group_by(DocumentPage.document_id)
        .all()
    )
    page_counts = {doc_id: int(count) for doc_id, count in page_rows}

    chunk_rows = (
        db.query(DocumentChunk.document_id, DocumentChunk.embedding)
        .filter(DocumentChunk.document_id.in_(document_ids))
        .all()
    )
    chunk_counts: dict[int, int] = {}
    embedded_counts: dict[int, int] = {}
    for doc_id, embedding in chunk_rows:
        chunk_counts[doc_id] = chunk_counts.get(doc_id, 0) + 1
        if is_valid_embedding(embedding):
            embedded_counts[doc_id] = embedded_counts.get(doc_id, 0) + 1

    return page_counts, chunk_counts, embedded_counts


@router.post("/upload")
async def upload_medical_document(
    file: UploadFile = File(...),
    current_patient: User = Depends(require_patient),
    db: Session = Depends(get_db)
):
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Please select a file."
        )

    original_filename = _sanitize_filename(file.filename)

    if not original_filename or not original_filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed."
        )

    # Verify actual PDF file signature.
    file_header = await file.read(5)
    await file.seek(0)

    if file_header != b"%PDF-":
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid PDF."
        )

    use_s3 = is_s3_storage_enabled()
    stored_filename = f"{uuid.uuid4().hex}.pdf"
    relative_path = f"{UPLOAD_RELATIVE_PREFIX}/{stored_filename}"

    if use_s3:
        temp_fd = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        destination = Path(temp_fd.name)
        temp_fd.close()
    else:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        destination = UPLOAD_DIR / stored_filename
        relative_path = destination.relative_to(BASE_DIR).as_posix()

    total_size = 0
    uploaded_to_s3 = False
    storage = get_storage_adapter() if use_s3 else None

    try:
        with destination.open("wb") as output_file:
            while True:
                chunk = await file.read(CHUNK_SIZE)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="PDF size must not exceed 10 MB."
                    )

                output_file.write(chunk)

        if total_size == 0:
            raise HTTPException(
                status_code=400,
                detail="The uploaded PDF is empty."
            )

        # Verify PDF structure, encryption status, and page count.
        _validate_pdf_structure(destination)

        if use_s3 and storage is not None:
            storage.save_pdf_bytes(relative_path, destination.read_bytes())
            uploaded_to_s3 = True

        document = MedicalDocument(
            patient_id=current_patient.id,
            original_filename=original_filename,
            stored_filename=stored_filename,
            file_path=relative_path,
            file_type="application/pdf",
            processing_status="pending"
        )

        db.add(document)
        db.commit()
        db.refresh(document)

        return {
            "message": "Medical document uploaded successfully.",
            "document": {
                "id": document.id,
                "patient_id": document.patient_id,
                "original_filename": document.original_filename,
                "stored_filename": document.stored_filename,
                "file_type": document.file_type,
                "processing_status": document.processing_status,
                "upload_date": document.upload_date
            }
        }

    except HTTPException:
        if uploaded_to_s3 and storage is not None:
            storage.delete(relative_path)
        if destination.exists():
            destination.unlink()
        raise

    except Exception:
        db.rollback()

        if uploaded_to_s3 and storage is not None:
            storage.delete(relative_path)
        if destination.exists():
            destination.unlink()

        raise HTTPException(
            status_code=500,
            detail="Unable to upload the medical document."
        )

    finally:
        if use_s3 and destination.exists():
            destination.unlink()
        await file.close()


@router.get("")
def list_medical_documents(
    status: Optional[str] = Query(default=None, max_length=30),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_patient: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    query = db.query(MedicalDocument).filter(
        MedicalDocument.patient_id == current_patient.id
    )

    if status:
        query = query.filter(
            MedicalDocument.processing_status == status.strip().lower()
        )

    total = query.count()
    documents = (
        query.order_by(MedicalDocument.upload_date.desc(), MedicalDocument.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    doc_ids = [doc.id for doc in documents]
    page_counts, chunk_counts, embedded_counts = _get_document_counts(db, doc_ids)

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "documents": [
            {
                "id": doc.id,
                "original_filename": doc.original_filename,
                "file_type": doc.file_type,
                "processing_status": doc.processing_status,
                "upload_date": doc.upload_date,
                "page_count": page_counts.get(doc.id, 0),
                "chunk_count": chunk_counts.get(doc.id, 0),
                "embedded_chunk_count": embedded_counts.get(doc.id, 0),
            }
            for doc in documents
        ],
    }


@router.get("/{document_id}")
def get_medical_document_details(
    document_id: int,
    current_patient: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    document = _get_owned_document(document_id, current_patient.id, db)

    page_rows = (
        db.query(DocumentPage.extracted_text)
        .filter(DocumentPage.document_id == document.id)
        .all()
    )
    page_count = len(page_rows)
    non_empty_page_count = sum(
        1 for (text,) in page_rows if text and text.strip()
    )

    _, chunk_counts, embedded_counts = _get_document_counts(db, [document.id])
    chunk_count = chunk_counts.get(document.id, 0)
    embedded_chunk_count = embedded_counts.get(document.id, 0)

    return {
        "id": document.id,
        "original_filename": document.original_filename,
        "file_type": document.file_type,
        "processing_status": document.processing_status,
        "upload_date": document.upload_date,
        "page_count": page_count,
        "non_empty_page_count": non_empty_page_count,
        "chunk_count": chunk_count,
        "embedded_chunk_count": embedded_chunk_count,
        "is_searchable": embedded_chunk_count > 0,
    }


@router.get("/{document_id}/pages")
def get_medical_document_pages(
    document_id: int,
    current_patient: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    document = _get_owned_document(document_id, current_patient.id, db)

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
                "char_count": len(page.extracted_text or ""),
                "created_at": page.created_at,
            }
            for page in pages
        ],
    }


@router.get("/{document_id}/file")
def download_medical_document_file(
    document_id: int,
    current_patient: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    document = _get_owned_document(document_id, current_patient.id, db)
    safe_filename = _sanitize_filename(document.original_filename) or "document.pdf"
    headers = {
        "Content-Disposition": f'inline; filename="{safe_filename}"'
    }

    if is_s3_storage_enabled():
        pdf_bytes = get_storage_adapter().read_pdf_bytes(document.file_path)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers=headers,
        )

    file_path = resolve_document_path(document.file_path)

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Uploaded PDF file not found on server."
        )

    return FileResponse(
        path=str(file_path),
        media_type="application/pdf",
        headers=headers,
    )


@router.delete("/{document_id}")
def delete_medical_document(
    document_id: int,
    current_patient: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    document = _get_owned_document(document_id, current_patient.id, db)
    stored_file_path = document.file_path
    use_s3 = is_s3_storage_enabled()
    file_path = None if use_s3 else resolve_document_path(stored_file_path)

    try:
        deleted_chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == document.id)
            .delete(synchronize_session="fetch")
        )
        deleted_pages = (
            db.query(DocumentPage)
            .filter(DocumentPage.document_id == document.id)
            .delete(synchronize_session="fetch")
        )
        db.delete(document)
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to delete the medical document."
        )

    if use_s3:
        file_deleted = get_storage_adapter().delete(stored_file_path)
    else:
        file_deleted = False
        if file_path is not None and file_path.is_file():
            try:
                file_path.unlink()
                file_deleted = True
            except OSError:
                file_deleted = False

    return {
        "message": "Medical document deleted successfully.",
        "document_id": document_id,
        "deleted_chunks": deleted_chunks,
        "deleted_pages": deleted_pages,
        "file_deleted": file_deleted,
    }
