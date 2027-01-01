import logging
import re

from fastapi import APIRouter, Depends
from fastapi import HTTPException
from pydantic import Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_doctor, require_patient
from app.models import User
from app.rag.graph_service import (
    merge_graph_and_hybrid_chunks,
    search_patient_graph_chunks,
)
from app.rag.llm_service import generate_answer
from app.rag.retrieval_service import search_all_patient_chunks, search_medical_chunks
from app.rag.qa_service import (
    INSUFFICIENT_EVIDENCE_MESSAGE,
    _answer_from_labelled_evidence,
    answer_patient_history_summary,
    build_evidence_context,
    select_cited_sources,
)
from app.routes.qa import QuestionRequest
from app.services.doctor_access import require_active_patient_consent


router = APIRouter(prefix="/qa", tags=["GraphRAG"])
logger = logging.getLogger(__name__)
SUMMARY_QUESTION = re.compile(
    r"\b(?:summari[sz](?:e|ation)|summary|overview|medical history|"
    r"all (?:my )?(?:uploaded )?(?:reports|documents)|across all reports)\b",
    re.IGNORECASE,
)


class DoctorQuestionRequest(QuestionRequest):
    patient_id: int = Field(gt=0)


def _answer_graph_question(
    db: Session,
    patient_id: int,
    question: str,
    *,
    allow_comprehensive_summary: bool = False,
):
    if allow_comprehensive_summary and SUMMARY_QUESTION.search(question):
        try:
            chunks = search_all_patient_chunks(db=db, patient_id=patient_id)
        except Exception as error:
            logger.warning(
                "Patient summary retrieval failed: error_type=%s", type(error).__name__
            )
            raise HTTPException(
                status_code=503,
                detail="Medical record search is temporarily unavailable. Please try again shortly.",
            ) from error
        return answer_patient_history_summary(question, chunks)

    try:
        graph_chunks = search_patient_graph_chunks(
            db=db,
            patient_id=patient_id,
            question=question,
        )
        hybrid_chunks = search_medical_chunks(
            db=db,
            patient_id=patient_id,
            question=question,
        )
    except Exception as error:
        logger.warning("GraphRAG retrieval failed: error_type=%s", type(error).__name__)
        raise HTTPException(
            status_code=503,
            detail="Medical record search is temporarily unavailable. Please try again shortly.",
        ) from error
    chunks = merge_graph_and_hybrid_chunks(graph_chunks, hybrid_chunks)
    logger.info(
        "GraphRAG evidence: graph_matches=%d hybrid_matches=%d merged=%d top_scores=%s",
        len(graph_chunks),
        len(hybrid_chunks),
        len(chunks),
        [
            (
                chunk.get("similarity_score", 0.0),
                chunk.get("keyword_score", 0.0),
                chunk.get("graph_score", 0.0),
                chunk.get("retrieval_method", "unknown"),
            )
            for chunk in chunks[:5]
        ],
    )
    if not chunks:
        return {
            "question": question,
            "answer": INSUFFICIENT_EVIDENCE_MESSAGE,
            "sources": [],
            "sufficient_evidence": False,
            "retrieval_mode": "graph",
            "disclaimer": "This is informational support, not a medical diagnosis.",
        }

    context, included_chunks = build_evidence_context(chunks)
    answer = _answer_from_labelled_evidence(question, included_chunks)
    if answer is None:
        try:
            answer = generate_answer(question, context)
        except Exception as error:
            logger.warning("GraphRAG answer generation failed: error_type=%s", type(error).__name__)
            raise HTTPException(
                status_code=503,
                detail="AI answer generation is temporarily unavailable. Please try again shortly.",
            ) from error
    answer, cited_chunks, sufficient_evidence = select_cited_sources(
        answer, included_chunks
    )

    sources = []
    for index, chunk in cited_chunks:
        sources.append({
            "source_label": f"Source {index}",
            "document_id": chunk["document_id"],
            "original_filename": chunk["original_filename"],
            "page_number": chunk["page_number"],
            "chunk_id": chunk["chunk_id"],
            "snippet": chunk["chunk_text"][:500],
            "graph_entities": chunk.get("graph_entities", []),
            "graph_score": chunk.get("graph_score", 0.0),
            "cited": True,
        })

    return {
        "question": question,
        "answer": answer,
        "sources": sources,
        "sufficient_evidence": sufficient_evidence,
        "retrieval_mode": "graph",
        "disclaimer": "This is informational support, not a medical diagnosis.",
    }


@router.post("/graph-ask")
def ask_graph_medical_question(
    request: QuestionRequest,
    db: Session = Depends(get_db),
    current_patient: User = Depends(require_patient),
):
    return _answer_graph_question(
        db,
        current_patient.id,
        request.question,
        allow_comprehensive_summary=True,
    )


@router.post("/doctor-graph-ask")
def ask_doctor_graph_question(
    request: DoctorQuestionRequest,
    db: Session = Depends(get_db),
    current_doctor: User = Depends(require_doctor),
):
    require_active_patient_consent(db, current_doctor.id, request.patient_id)
    return _answer_graph_question(db, request.patient_id, request.question)
