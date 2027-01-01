
import math
import re
import logging
from collections import Counter
from typing import Optional

from sqlalchemy.orm import Session

from app.models import MedicalDocument, DocumentPage, DocumentChunk
from app.rag.embedding_service import EMBEDDING_IDENTITY, generate_embedding
from app.rag.llm_service import expand_search_query
from app.services.chunking_service import (
    is_valid_embedding,
    normalize_chunk_text,
)

logger = logging.getLogger(__name__)


# Initial settings. These will be calibrated using the synthetic evaluation.
MIN_SIMILARITY_SCORE = 0.35
MIN_HYBRID_SCORE = 0.30
KEYWORD_ONLY_MIN_COVERAGE = 0.50
QUERY_REWRITE_TRIGGER_SCORE = 0.50

SEMANTIC_WEIGHT = 0.70
KEYWORD_WEIGHT = 0.30
MAX_OVERLAP_RATIO = 0.80

STOPWORDS = {
    "what", "which", "when", "where", "who", "why", "how",
    "my", "is", "are", "was", "were", "the", "a", "an",
    "in", "on", "at", "for", "of", "to", "and", "or",
    "do", "does", "did", "i", "me", "have", "has", "had",
    "tell", "show", "give", "please", "about", "with",
    "from", "your", "their", "this", "that", "it",
}


def cosine_similarity(vector_a, vector_b):
    """Calculate cosine similarity between two embeddings."""

    if len(vector_a) != len(vector_b):
        raise ValueError("Embedding dimensions do not match.")

    dot_product = sum(a * b for a, b in zip(vector_a, vector_b))

    magnitude_a = math.sqrt(sum(a * a for a in vector_a))
    magnitude_b = math.sqrt(sum(b * b for b in vector_b))

    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0

    return dot_product / (magnitude_a * magnitude_b)


def tokenize_medical_text(text: str) -> list[str]:
    """
    Preserve medical terms, abbreviations, dosages and measurements.
    Examples: HbA1c, 500mg, TSH, B12, LDL, 120/80.
    """

    if not text:
        return []

    tokens = re.findall(
        r"[a-zA-Z0-9]+(?:[./-][a-zA-Z0-9]+)*",
        text.lower()
    )

    return [
        token for token in tokens
        if token not in STOPWORDS and len(token) > 1
    ]


def calculate_keyword_scores(question: str, records: list) -> dict:
    """
    Calculate patient-local IDF-weighted keyword relevance.
    No statistics are shared across patients.
    """

    query_tokens = set(tokenize_medical_text(question))

    if not query_tokens or not records:
        return {record[0].id: 0.0 for record in records}

    documents = {}

    for chunk, page, document in records:
        documents[chunk.id] = Counter(
            tokenize_medical_text(chunk.chunk_text or "")
        )

    total_documents = max(len(documents), 1)
    document_frequency = Counter()

    for frequencies in documents.values():
        for token in frequencies:
            document_frequency[token] += 1

    idf = {
        token: math.log(
            1 + (total_documents / (1 + document_frequency[token]))
        )
        for token in query_tokens
    }

    max_possible_score = sum(idf.values())

    scores = {}

    for chunk_id, frequencies in documents.items():
        matched_score = sum(
            idf[token]
            for token in query_tokens
            if frequencies.get(token, 0) > 0
        )

        coverage = (
            matched_score / max_possible_score
            if max_possible_score > 0
            else 0.0
        )

        scores[chunk_id] = round(min(coverage, 1.0), 4)

    return scores


def calculate_overlap_ratio(text_a: str, text_b: str) -> float:
    """Calculate token-set overlap using Jaccard similarity."""

    tokens_a = set(tokenize_medical_text(text_a))
    tokens_b = set(tokenize_medical_text(text_b))

    if not tokens_a or not tokens_b:
        return 0.0

    intersection = len(tokens_a.intersection(tokens_b))
    union = len(tokens_a.union(tokens_b))

    return intersection / union if union else 0.0

def remove_duplicate_chunks(results: list) -> list:
    """
    Remove exact duplicates and highly overlapping chunks
    only within the same document and page.
    """

    selected = []
    normalized_texts = set()

    for item in results:
        normalized = normalize_chunk_text(item["chunk_text"] or "")

        if not normalized:
            continue

        location_key = (
            item["document_id"],
            item["page_number"],
        )

        duplicate_key = (location_key, normalized)

        if duplicate_key in normalized_texts:
            continue

        duplicate_overlap = False

        for existing in selected:
            same_location = (
                item["document_id"] == existing["document_id"]
                and item["page_number"] == existing["page_number"]
            )

            if not same_location:
                continue

            overlap = calculate_overlap_ratio(
                item["chunk_text"],
                existing["chunk_text"]
            )

            if overlap > MAX_OVERLAP_RATIO:
                duplicate_overlap = True
                break

        if duplicate_overlap:
            continue

        normalized_texts.add(duplicate_key)
        selected.append(item)

    return selected



def search_medical_chunks(
    db: Session,
    patient_id: int,
    question: str,
    top_k: int = 5,
    document_id: Optional[int] = None,
):
    """
    Hybrid retrieval using semantic similarity and medical keywords.

    All document queries are strictly scoped to the requested patient.
    """

    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    if top_k < 1 or top_k > 10:
        raise ValueError("top_k must be between 1 and 10.")

    # Patient isolation is always applied, including document filtering.
    query = (
        db.query(DocumentChunk, DocumentPage, MedicalDocument)
        .join(
            DocumentPage,
            DocumentChunk.page_id == DocumentPage.id
        )
        .join(
            MedicalDocument,
            DocumentChunk.document_id == MedicalDocument.id
        )
        .filter(
            MedicalDocument.patient_id == patient_id,
            DocumentChunk.embedding.isnot(None),
        )
    )

    if document_id is not None:
        query = query.filter(MedicalDocument.id == document_id)

    records = query.all()

    if not records:
        logger.info("Hybrid retrieval: patient_chunks=0 valid_embeddings=0 returned=0")
        return []

    valid_embedding_count = sum(
        1 for chunk, _page, _document in records
        if (
            is_valid_embedding(chunk.embedding)
            and getattr(chunk, "embedding_model", None) == EMBEDDING_IDENTITY
        )
    )
    incompatible_embedding_count = len(records) - valid_embedding_count

    def retrieve_variant(query_text: str) -> dict[int, dict]:
        question_embedding = generate_embedding(query_text)

        if not is_valid_embedding(question_embedding):
            raise ValueError("Question embedding is invalid.")

        keyword_scores = calculate_keyword_scores(query_text, records)
        variant_results: dict[int, dict] = {}

        for chunk, page, document in records:
            compatible_embedding = (
                is_valid_embedding(chunk.embedding, len(question_embedding))
                and getattr(chunk, "embedding_model", None) == EMBEDDING_IDENTITY
            )
            # Unknown/other vector spaces are never compared. Their text can
            # still be selected by the patient-local lexical retrieval path.
            similarity = (
                cosine_similarity(question_embedding, chunk.embedding)
                if compatible_embedding
                else 0.0
            )
            similarity = max(-1.0, min(1.0, similarity))
            keyword_score = keyword_scores.get(chunk.id, 0.0)
            hybrid_score = (
                SEMANTIC_WEIGHT * max(0.0, similarity)
                + KEYWORD_WEIGHT * keyword_score
            )

            semantic_match = similarity >= MIN_SIMILARITY_SCORE
            hybrid_match = hybrid_score >= MIN_HYBRID_SCORE
            keyword_match = keyword_score >= KEYWORD_ONLY_MIN_COVERAGE

            if not (semantic_match or hybrid_match or keyword_match):
                continue

            if semantic_match and keyword_score > 0:
                retrieval_method = "hybrid"
            elif keyword_match and not semantic_match:
                retrieval_method = (
                    "keyword" if compatible_embedding else "keyword_legacy_embedding"
                )
            else:
                retrieval_method = "semantic"

            item = {
                "chunk_id": chunk.id,
                "document_id": document.id,
                "original_filename": document.original_filename,
                "page_id": page.id,
                "page_number": page.page_number,
                "chunk_text": chunk.chunk_text,
                "similarity_score": round(similarity, 4),
                "keyword_score": round(keyword_score, 4),
                "hybrid_score": round(hybrid_score, 4),
                "retrieval_method": retrieval_method,
            }
            previous = variant_results.get(chunk.id)
            if previous is None or item["hybrid_score"] > previous["hybrid_score"]:
                variant_results[chunk.id] = item
        return variant_results

    results_by_chunk = retrieve_variant(question.strip())
    best_original_score = max(
        (item["hybrid_score"] for item in results_by_chunk.values()),
        default=0.0,
    )
    original_match_count = len(results_by_chunk)
    expanded_match_count = 0

    # Keep the normal path to one embedding call when the question already
    # retrieves strong evidence. Expand lower-confidence wording without
    # changing any semantic, hybrid, or keyword acceptance thresholds.
    if best_original_score < QUERY_REWRITE_TRIGGER_SCORE:
        expanded_query = expand_search_query(question)
        if expanded_query and expanded_query.casefold() != question.strip().casefold():
            expanded_results = retrieve_variant(expanded_query)
            expanded_match_count = len(expanded_results)
            for chunk_id, item in expanded_results.items():
                previous = results_by_chunk.get(chunk_id)
                if previous is None or item["hybrid_score"] > previous["hybrid_score"]:
                    results_by_chunk[chunk_id] = item

    results = list(results_by_chunk.values())

    results.sort(
        key=lambda item: (
            -item["hybrid_score"],
            item["document_id"],
            item["page_number"],
            item["chunk_id"],
        )
    )

    unique_results = remove_duplicate_chunks(results)
    selected = unique_results[:top_k]
    logger.info(
        "Hybrid retrieval: patient_chunks=%d compatible_embeddings=%d incompatible_or_unknown_embeddings=%d original_matches=%d best_score=%.3f rewritten_matches=%d deduplicated=%d returned=%d top_scores=%s thresholds=(similarity:%.2f,hybrid:%.2f,keyword:%.2f) embedding_identity=%s",
        len(records), valid_embedding_count, incompatible_embedding_count,
        original_match_count, best_original_score,
        expanded_match_count, len(unique_results), len(selected),
        [(item["similarity_score"], item["keyword_score"], item["retrieval_method"]) for item in selected[:5]],
        MIN_SIMILARITY_SCORE, MIN_HYBRID_SCORE, KEYWORD_ONLY_MIN_COVERAGE,
        EMBEDDING_IDENTITY,
    )
    return selected


def search_all_patient_chunks(db: Session, patient_id: int) -> list[dict]:
    """Load completed, chunked records for one patient for an explicit summary request."""
    records = (
        db.query(DocumentChunk, DocumentPage, MedicalDocument)
        .join(DocumentPage, DocumentChunk.page_id == DocumentPage.id)
        .join(MedicalDocument, DocumentChunk.document_id == MedicalDocument.id)
        .filter(
            MedicalDocument.patient_id == patient_id,
            MedicalDocument.processing_status == "completed",
        )
        .order_by(MedicalDocument.id, DocumentPage.page_number, DocumentChunk.chunk_index)
        .all()
    )
    chunks = [
        {
            "chunk_id": chunk.id,
            "document_id": document.id,
            "original_filename": document.original_filename,
            "page_id": page.id,
            "page_number": page.page_number,
            "chunk_text": chunk.chunk_text or "",
            "similarity_score": 0.0,
            "keyword_score": 0.0,
            "hybrid_score": 0.0,
            "retrieval_method": "patient_scoped_summary",
        }
        for chunk, page, document in records
        if (chunk.chunk_text or "").strip()
    ]
    logger.info(
        "Patient summary retrieval: completed_chunks=%d documents=%d pages=%d",
        len(chunks),
        len({chunk["document_id"] for chunk in chunks}),
        len({(chunk["document_id"], chunk["page_number"]) for chunk in chunks}),
    )
    return chunks
