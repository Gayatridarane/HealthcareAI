import logging
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.adapters.storage import get_storage_adapter, is_s3_storage_enabled
from app.database import get_db
from app.dependencies.auth import require_patient
from app.models import DocumentChunk, DocumentPage, MedicalDocument, User
from app.rag.embedding_service import (
    EMBEDDING_IDENTITY,
    MODEL_NAME as EMBEDDING_MODEL_NAME,
    generate_embedding,
)
from app.routes.documents import resolve_document_path
from app.services.chunking_service import (
    EXPECTED_EMBEDDING_DIM,
    create_text_chunks,
    is_valid_embedding,
    normalize_chunk_text,
)
from app.services.pdf_extractor import extract_pdf_pages


router = APIRouter(
    prefix="/documents",
    tags=["PDF Extraction"]
)
logger = logging.getLogger(__name__)


# =====================================================
# EXTRACT PDF, GENERATE EMBEDDINGS AND SAVE
# =====================================================

@router.post("/{document_id}/extract")
def extract_document_text(
    document_id: int,
    current_patient: User = Depends(require_patient),
    db: Session = Depends(get_db)
):
    document = db.query(MedicalDocument).filter(
        MedicalDocument.id == document_id,
        MedicalDocument.patient_id == current_patient.id
    ).first()

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Medical document not found."
        )

    temp_file_path: Path | None = None
    if is_s3_storage_enabled():
        pdf_bytes = get_storage_adapter().read_pdf_bytes(document.file_path)
        temp_fd = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        temp_file_path = Path(temp_fd.name)
        temp_fd.write(pdf_bytes)
        temp_fd.close()
        file_path = temp_file_path
    else:
        file_path = resolve_document_path(document.file_path)

        if not file_path.is_file():
            raise HTTPException(
                status_code=404,
                detail="Uploaded PDF file not found on server."
            )

    try:
        # Step 1: Extract PDF page-wise (with smart OCR fallback).
        pages = extract_pdf_pages(file_path)

        warnings: list[str] = []
        ocr_pages_count = 0
        failed_pages_count = 0

        for page_data in pages:
            if page_data.get("used_ocr"):
                ocr_pages_count += 1
            if page_data.get("extraction_method") == "ocr_failed":
                failed_pages_count += 1
                warnings.append(
                    page_data.get("error")
                    or f"OCR failed on page {page_data['page_number']}."
                )

        if not any(page["extracted_text"].strip() for page in pages):
            if failed_pages_count > 0:
                raise ValueError(
                    "OCR failed and no text could be extracted from this PDF."
                )
            raise ValueError(
                "No text could be extracted from this PDF."
            )

        # Preserve valid embeddings for unchanged page chunks before replacing rows.
        existing_embeddings: dict[tuple[int, str], list[float]] = {}
        existing_rows = (
            db.query(DocumentChunk, DocumentPage.page_number)
            .join(DocumentPage, DocumentChunk.page_id == DocumentPage.id)
            .filter(DocumentChunk.document_id == document.id)
            .all()
        )
        for existing_chunk, page_number in existing_rows:
            if (
                is_valid_embedding(existing_chunk.embedding)
                and existing_chunk.embedding_model == EMBEDDING_IDENTITY
            ):
                key = (page_number, normalize_chunk_text(existing_chunk.chunk_text))
                existing_embeddings.setdefault(key, list(existing_chunk.embedding))

        # Step 2: Replace previous chunks and pages inside this transaction.
        db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document.id
        ).delete(synchronize_session="fetch")

        db.query(DocumentPage).filter(
            DocumentPage.document_id == document.id
        ).delete(synchronize_session="fetch")

        total_chunks = 0
        embedded_chunks = 0
        pending_embedding_chunks = 0
        extracted_pages = 0
        embedding_service_failed = False

        # Step 3: Process every PDF page.
        for page_data in pages:
            extracted_text = page_data["extracted_text"].strip()

            page_record = DocumentPage(
                document_id=document.id,
                page_number=page_data["page_number"],
                extracted_text=extracted_text
            )

            db.add(page_record)
            db.flush()

            if not extracted_text:
                continue

            extracted_pages += 1

            # Step 4: Split page text into chunks using shared service.
            chunks = create_text_chunks(
                extracted_text,
                chunk_size=1000,
                overlap=150
            )

            # Step 5: Reuse valid existing embeddings or generate new ones.
            # If Ollama fails, preserve extracted pages & chunks (embedding=None)
            # so retry via POST /documents/{id}/chunk backfills cleanly.
            for chunk_index, chunk_text in enumerate(chunks):
                emb_key = (
                    page_data["page_number"],
                    normalize_chunk_text(chunk_text),
                )
                embedding = existing_embeddings.get(emb_key)

                if embedding is None and not embedding_service_failed:
                    try:
                        candidate = generate_embedding(chunk_text)
                        if is_valid_embedding(candidate, EXPECTED_EMBEDDING_DIM):
                            embedding = candidate
                        else:
                            embedding_service_failed = True
                            warnings.append(
                                "Embedding service returned invalid embedding dimensions."
                            )
                    except Exception:
                        embedding_service_failed = True
                        warnings.append(
                            "Embedding service unavailable during extraction."
                        )

                if embedding is not None:
                    embedded_chunks += 1
                else:
                    pending_embedding_chunks += 1

                chunk_record = DocumentChunk(
                    document_id=document.id,
                    page_id=page_record.id,
                    chunk_index=chunk_index,
                    chunk_text=chunk_text,
                    embedding=embedding,
                    embedding_model=EMBEDDING_IDENTITY if embedding is not None else None,
                )

                db.add(chunk_record)
                total_chunks += 1

        if pending_embedding_chunks > 0:
            warnings.append(
                f"{pending_embedding_chunks} chunk(s) were saved without embeddings. "
                "Run the document chunk endpoint after the configured AI embedding provider is available to finish indexing."
            )

        # Step 6: Set accurate processing status without losing extracted content.
        if failed_pages_count > 0:
            document.processing_status = "partial"
        elif pending_embedding_chunks == 0:
            document.processing_status = "completed"
        elif embedded_chunks > 0:
            document.processing_status = "partial"
        else:
            document.processing_status = "extracted"

        # Step 7: Commit all data.
        db.commit()

        # Aggregate diagnostics only; no patient, document, filename, or text is logged.
        logger.info(
            "Document indexing: pages=%d chunks=%d embedded=%d pending=%d model=%s",
            extracted_pages,
            total_chunks,
            embedded_chunks,
            pending_embedding_chunks,
            EMBEDDING_IDENTITY,
        )

        if document.processing_status == "completed":
            message = "PDF extraction, chunking and embedding completed successfully."
        elif document.processing_status == "extracted":
            message = "PDF text extracted and chunked, but embeddings could not be generated yet."
        else:
            message = "PDF extraction completed with warnings; some pages or embeddings need attention."

        page_summaries = [
            {
                "page_number": p["page_number"],
                "extraction_method": p.get("extraction_method", "text"),
                "used_ocr": bool(p.get("used_ocr", False)),
                "char_count": len(p["extracted_text"].strip()),
                "error": p.get("error"),
            }
            for p in pages
        ]

        return {
            "message": message,
            "document_id": document.id,
            "total_pages": len(pages),
            "extracted_pages": extracted_pages,
            "ocr_pages_count": ocr_pages_count,
            "failed_pages_count": failed_pages_count,
            "total_chunks": total_chunks,
            "embedded_chunks": embedded_chunks,
            "pending_embedding_chunks": pending_embedding_chunks,
            "embedding_model": EMBEDDING_MODEL_NAME,
            "embedding_dimensions": EXPECTED_EMBEDDING_DIM,
            "processing_status": document.processing_status,
            "warnings": warnings,
            "pages": page_summaries,
        }

    except Exception as error:
        db.rollback()

        if isinstance(error, HTTPException):
            raise error

        document = db.query(MedicalDocument).filter(
            MedicalDocument.id == document_id,
            MedicalDocument.patient_id == current_patient.id
        ).first()

        if document:
            document.processing_status = "failed"
            db.commit()

        detail = (
            str(error)
            if isinstance(error, ValueError)
            else "Unable to extract text from the medical document."
        )
        raise HTTPException(
            status_code=422,
            detail=detail,
        )
    finally:
        if temp_file_path is not None and temp_file_path.exists():
            temp_file_path.unlink()
