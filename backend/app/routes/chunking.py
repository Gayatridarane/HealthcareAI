from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_patient
from app.models import User, MedicalDocument, DocumentPage, DocumentChunk
from app.rag.embedding_service import EMBEDDING_IDENTITY, generate_embedding
from app.services.chunking_service import (
    EXPECTED_EMBEDDING_DIM,
    create_text_chunk_spans,
    create_text_chunks,
    is_valid_embedding,
    normalize_chunk_text,
)

router = APIRouter(
    prefix="/documents",
    tags=["Text Chunking"]
)

MIN_UNCOVERED_RATIO = 0.15


def _generate_validated_embedding(chunk_text: str) -> list[float]:
    embedding = generate_embedding(chunk_text)

    if not is_valid_embedding(embedding, EXPECTED_EMBEDDING_DIM):
        raise ValueError(
            "Invalid embedding dimensions returned by the configured AI provider."
        )

    return embedding


def _best_uncovered_span(
    page_norm: str,
    covered: list[bool],
    chunk_norm: str,
) -> tuple[int, int] | None:
    """
    Find the occurrence of chunk_norm in page_norm with the most uncovered chars.
    Handles repeated/periodic text accurately.
    """
    if not chunk_norm or not page_norm:
        return None

    best_span: tuple[int, int] | None = None
    best_uncovered = -1
    search_from = 0

    while True:
        pos = page_norm.find(chunk_norm, search_from)
        if pos == -1:
            break

        end = pos + len(chunk_norm)
        uncovered = sum(1 for flag in covered[pos:end] if not flag)
        if uncovered > best_uncovered:
            best_uncovered = uncovered
            best_span = (pos, end)

        search_from = pos + 1

    return best_span


def _uncovered_ratio(covered: list[bool], span: tuple[int, int]) -> float:
    start, end = span
    length = end - start
    if length <= 0:
        return 0.0

    uncovered = sum(1 for flag in covered[start:end] if not flag)
    return uncovered / length


def _mark_covered(covered: list[bool], span: tuple[int, int]) -> None:
    start, end = span
    for i in range(start, end):
        covered[i] = True


@router.post("/{document_id}/chunk")
def chunk_document(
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

    pages = db.query(DocumentPage).filter(
        DocumentPage.document_id == document.id
    ).order_by(DocumentPage.page_number).all()

    if not pages:
        raise HTTPException(
            status_code=400,
            detail="Extract PDF text before creating chunks."
        )

    try:
        existing_chunks = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document.id
        ).order_by(DocumentChunk.page_id, DocumentChunk.chunk_index, DocumentChunk.id).all()

        chunks_by_page: dict[int, list[DocumentChunk]] = defaultdict(list)
        for chunk in existing_chunks:
            chunks_by_page[chunk.page_id].append(chunk)

        total_chunks = 0
        preserved_chunks = 0
        newly_created_chunks = 0
        newly_embedded_chunks = 0

        for page in pages:
            page_existing = chunks_by_page.get(page.id, [])

            # Fast path: if every existing chunk on this page already has a valid
            # embedding, leave the page untouched (no deletes, no duplicates, no API calls).
            if page_existing and all(
                is_valid_embedding(chunk.embedding)
                and chunk.embedding_model == EMBEDDING_IDENTITY
                for chunk in page_existing
            ):
                preserved_chunks += len(page_existing)
                total_chunks += len(page_existing)
                continue

            page_norm = normalize_chunk_text(page.extracted_text)
            covered = [False] * len(page_norm)
            target_spans = create_text_chunk_spans(page.extracted_text)

            valid_by_text: dict[str, list[DocumentChunk]] = defaultdict(list)
            unembedded_by_text: dict[str, list[DocumentChunk]] = defaultdict(list)
            preserved_valid_ids: set[int] = set()
            reused_unembedded_ids: set[int] = set()

            # Pass 1: preserve every valid existing chunk and mark its page coverage.
            for chunk in page_existing:
                key = normalize_chunk_text(chunk.chunk_text)
                if (
                    is_valid_embedding(chunk.embedding)
                    and chunk.embedding_model == EMBEDDING_IDENTITY
                ):
                    valid_by_text[key].append(chunk)
                    preserved_valid_ids.add(chunk.id)
                    span = _best_uncovered_span(page_norm, covered, key)
                    if span:
                        _mark_covered(covered, span)
                else:
                    unembedded_by_text[key].append(chunk)

            preserved_chunks += len(preserved_valid_ids)
            total_chunks += len(preserved_valid_ids)

            next_index = (
                max((chunk.chunk_index for chunk in page_existing), default=-1) + 1
                if page_existing
                else 0
            )

            # Pass 2a: match target chunks verbatim against existing rows using exact spans.
            unmatched_targets: list[tuple[int, str, tuple[int, int]]] = []
            for chunk_index, (span_start, span_end, chunk_text) in enumerate(target_spans):
                key = normalize_chunk_text(chunk_text)
                span = (span_start, span_end)

                if valid_by_text.get(key):
                    valid_by_text[key].pop(0)
                    _mark_covered(covered, span)
                    continue

                if unembedded_by_text.get(key):
                    existing_chunk = unembedded_by_text[key].pop(0)
                    existing_chunk.embedding = _generate_validated_embedding(chunk_text)
                    existing_chunk.embedding_model = EMBEDDING_IDENTITY
                    reused_unembedded_ids.add(existing_chunk.id)
                    newly_embedded_chunks += 1
                    total_chunks += 1
                    _mark_covered(covered, span)
                    continue

                unmatched_targets.append((chunk_index, chunk_text, span))

            # Pass 2b: backfill remaining unembedded legacy chunks that match page text
            # and cover uncovered regions (avoids duplicating shifted-boundary chunks).
            for chunk in page_existing:
                if (
                    chunk.id in preserved_valid_ids
                    or chunk.id in reused_unembedded_ids
                ):
                    continue

                key = normalize_chunk_text(chunk.chunk_text)
                span = _best_uncovered_span(page_norm, covered, key)
                if span and _uncovered_ratio(covered, span) >= MIN_UNCOVERED_RATIO:
                    chunk.embedding = _generate_validated_embedding(chunk.chunk_text)
                    chunk.embedding_model = EMBEDDING_IDENTITY
                    reused_unembedded_ids.add(chunk.id)
                    newly_embedded_chunks += 1
                    total_chunks += 1
                    _mark_covered(covered, span)

            # Pass 3: only insert new chunks for target spans with genuine uncovered text.
            for chunk_index, chunk_text, span in unmatched_targets:
                if page_existing and _uncovered_ratio(covered, span) < MIN_UNCOVERED_RATIO:
                    continue

                embedding = _generate_validated_embedding(chunk_text)
                assigned_index = next_index if page_existing else chunk_index
                if page_existing:
                    next_index += 1

                db.add(
                    DocumentChunk(
                        document_id=document.id,
                        page_id=page.id,
                        chunk_index=assigned_index,
                        chunk_text=chunk_text,
                        embedding=embedding,
                        embedding_model=EMBEDDING_IDENTITY,
                    )
                )
                newly_created_chunks += 1
                newly_embedded_chunks += 1
                total_chunks += 1
                _mark_covered(covered, span)

            # Remove only obsolete chunks that do NOT have valid embeddings.
            for chunk in page_existing:
                if (
                    chunk.id not in preserved_valid_ids
                    and chunk.id not in reused_unembedded_ids
                ):
                    db.delete(chunk)

        if total_chunks == 0:
            raise ValueError("No text chunks could be created.")

        db.commit()

        return {
            "message": "Document chunking completed successfully.",
            "document_id": document.id,
            "total_pages": len(pages),
            "total_chunks": total_chunks,
            "embedded_chunks": total_chunks,
            "preserved_chunks": preserved_chunks,
            "newly_created_chunks": newly_created_chunks,
            "newly_embedded_chunks": newly_embedded_chunks,
        }

    except Exception as error:
        db.rollback()

        if isinstance(error, HTTPException):
            raise

        raise HTTPException(
            status_code=500,
            detail=f"Chunking failed: {str(error)}"
        )
