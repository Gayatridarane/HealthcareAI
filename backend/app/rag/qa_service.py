
import re
import logging
from sqlalchemy.orm import Session

from app.rag.graph_service import extract_medical_entities
from app.rag.retrieval_service import search_medical_chunks
from app.rag.llm_service import generate_answer


MAX_CONTEXT_CHARS = 6000
MIN_EVIDENCE_SCORE = 0.30

INSUFFICIENT_EVIDENCE_MESSAGE = (
    "I could not find sufficient relevant information "
    "in your uploaded medical records to answer this question."
)

logger = logging.getLogger(__name__)


def build_evidence_context(retrieved_chunks: list) -> tuple[str, list]:
    """
    Build a limited context with stable source labels.
    Only chunks included in the context are returned as sources.
    """

    context_parts = []
    included_chunks = []
    current_length = 0

    for chunk in retrieved_chunks:
        source_number = len(included_chunks) + 1

        source_block = (
            f"[Source {source_number}]\n"
            f"Document: {chunk.get('original_filename') or 'Unknown'}\n"
            f"Document ID: {chunk['document_id']}\n"
            f"Page: {chunk['page_number']}\n"
            f"Chunk ID: {chunk['chunk_id']}\n"
            f"Evidence:\n{chunk['chunk_text']}"
        )

        separator_length = 2 if context_parts else 0
        available = MAX_CONTEXT_CHARS - current_length - separator_length

        if available <= 0:
            break

        # Avoid splitting source labels or metadata.
        if len(source_block) > available:
            continue

        context_parts.append(source_block)
        included_chunks.append(chunk)
        current_length += separator_length + len(source_block)

    return "\n\n".join(context_parts), included_chunks


def _answer_from_labelled_evidence(question: str, chunks: list) -> str | None:
    """Return exact values for clearly labelled report fields when present."""
    normalized_question = question.lower()

    def documented_fact(lead: str, source_numbers: list[int]) -> str:
        citations = " ".join(f"[Source {number}]" for number in source_numbers)
        if any(_is_fictional_source(chunks[number - 1]) for number in source_numbers):
            return (
                f"According to the uploaded document (marked as fictional/sample), "
                f"{lead}. {citations} This is fictional test information, "
                "not a real patient fact."
            )
        return f"According to the uploaded document, {lead}. {citations}"

    if re.search(r"\b(?:disease|condition|diagnos\w*|illness)\b", normalized_question):
        diagnosis_pattern = re.compile(
            r"\b(?:primary\s+diagnosis|diagnosis(?:\s+of)?|disease|condition)"
            r"\s*[:=]\s*([^.;\n]+)|\bdiagnosed\s+with\s+([^.;\n]+)",
            flags=re.IGNORECASE,
        )
        diagnoses: dict[str, list[int]] = {}
        for source_number, chunk in enumerate(chunks, start=1):
            for match in diagnosis_pattern.finditer(chunk.get("chunk_text") or ""):
                diagnosis = (match.group(1) or match.group(2) or "").strip()
                diagnosis = re.sub(r"\s+", " ", diagnosis).strip(" \t,;:-")
                if diagnosis:
                    diagnoses.setdefault(diagnosis, []).append(source_number)

        if not diagnoses:
            return None

        statements = []
        for diagnosis, source_numbers in diagnoses.items():
            statements.append(
                documented_fact(
                    f"the documented diagnosis is {diagnosis}", source_numbers
                )
            )
        return " ".join(statements)

    if re.search(r"\b(?:hba1c|a1c|glycated\s+ha?emoglobin)\b", normalized_question):
        hba1c_pattern = re.compile(
            r"\b(?:hba1c|a1c|glycated\s+ha?emoglobin)\s*[:=]\s*"
            r"(\d+(?:\.\d+)?\s*%?)",
            flags=re.IGNORECASE,
        )
        values: dict[str, list[int]] = {}
        for source_number, chunk in enumerate(chunks, start=1):
            for match in hba1c_pattern.finditer(chunk.get("chunk_text") or ""):
                value = re.sub(r"\s+", "", match.group(1))
                values.setdefault(value, []).append(source_number)
        if not values:
            return None

        statements = []
        for value, source_numbers in values.items():
            statements.append(
                documented_fact(f"the recorded HbA1c is {value}", source_numbers)
            )
        return " ".join(statements)

    if re.search(r"\b(?:blood\s+pressure|bp)\b", normalized_question):
        field_name = "blood pressure"
        value_pattern = re.compile(
            r"\b(?:blood\s+pressure|bp)\s*[:=]\s*("
            r"\d{2,3}\s*/\s*\d{2,3}(?:\s*mm\s*hg)?"
            r")",
            flags=re.IGNORECASE,
        )
    elif re.search(r"\b(?:blood\s+sugar|blood\s+glucose|glucose)\b", normalized_question):
        field_name = "blood sugar"
        value_pattern = re.compile(
            r"\b(?:fasting\s+)?(?:blood\s+sugar|blood\s+glucose|glucose)"
            r"\s*[:=]\s*("
            r"\d+(?:\.\d+)?\s*(?:mg\s*/\s*d[lL]|mmol\s*/\s*l)"
            r")",
            flags=re.IGNORECASE,
        )
    elif re.search(r"\b(?:haemoglobin|hemoglobin|hgb)\b", normalized_question):
        field_name = "haemoglobin"
        value_pattern = re.compile(
            r"\b(?:haemoglobin|hemoglobin|hgb)\s*[:=]\s*("
            r"\d+(?:\.\d+)?\s*(?:g\s*/\s*d[lL])"
            r")",
            flags=re.IGNORECASE,
        )
    else:
        return None

    values: dict[str, list[int]] = {}
    for source_number, chunk in enumerate(chunks, start=1):
        for match in value_pattern.finditer(chunk.get("chunk_text") or ""):
            value = re.sub(r"\s+", " ", match.group(1)).strip()
            values.setdefault(value, []).append(source_number)

    if not values:
        return None

    statements = []
    for value, source_numbers in values.items():
        citations = " ".join(f"[Source {number}]" for number in source_numbers)
        statements.append(f"The report records {field_name} as {value}. {citations}")

    return " ".join(statements)


def _is_fictional_source(chunk: dict) -> bool:
    source_text = (
        f"{chunk.get('original_filename') or ''} {chunk.get('chunk_text') or ''}"
        .replace("_", " ")
        .replace("-", " ")
    )
    return bool(re.search(
        r"\b(?:fictional|synthetic|sample|test\s+data|demo(?:nstration)?)\b",
        source_text,
        flags=re.IGNORECASE,
    ))


def _remove_contradictory_numeric_comparison(answer: str) -> str:
    """Drop a generated below/above claim when its numbers contradict it."""
    comparison = re.compile(
        r"(?P<left>\d+(?:\.\d+)?)(?:\s*%)?\s*,?\s*"
        r"(?:which\s+)?(?:is|was)\s+"
        r"(?P<relation>below|less\s+than|lower\s+than|above|greater\s+than|higher\s+than)"
        r"\s+(?:the\s+)?(?:normal\s+range\s+of\s+)?"
        r"(?P<right>\d+(?:\.\d+)?)",
        re.IGNORECASE,
    )
    while match := comparison.search(answer):
        left = float(match.group("left"))
        right = float(match.group("right"))
        relation = match.group("relation").casefold()
        says_below = relation in {"below", "less than", "lower than"}
        if (left < right) == says_below:
            break

        sentence_end = re.search(r"[.!?]", answer[match.end():])
        suffix_start = (
            match.end() + sentence_end.end()
            if sentence_end
            else len(answer)
        )
        # Keep the documented value and remove only the unsupported comparison
        # clause, which may include a citation after the sentence punctuation.
        value_end = match.start("left") + len(match.group("left"))
        if answer[value_end:value_end + 1] == "%":
            value_end += 1
        answer = answer[:value_end].rstrip() + ". " + answer[suffix_start:].lstrip()
    return answer.strip()


def select_cited_sources(answer: str, chunks: list) -> tuple[str, list[tuple[int, dict]], bool]:
    """Keep only sources explicitly cited by the answer and validate labels."""
    # A small local model can occasionally echo evidence blocks after its
    # answer. Remove those blocks before checking citations or factual values.
    answer = re.split(
        r"\n\s*\[Source\s+\d+\]\s*:\s*\[Source\s+\d+\]\s+Document:",
        answer,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0].strip()
    answer = _remove_contradictory_numeric_comparison(answer)
    valid_numbers = set(range(1, len(chunks) + 1))

    def keep_valid_reference(match: re.Match) -> str:
        number = int(match.group(1))
        return match.group(0) if number in valid_numbers else ""

    answer = re.sub(
        r"\[Source\s+(\d+)\]",
        keep_valid_reference,
        answer,
        flags=re.IGNORECASE,
    )
    cited_numbers = {
        int(number)
        for number in re.findall(r"\[Source\s+(\d+)\]", answer, flags=re.IGNORECASE)
    }

    answer_without_citations = re.sub(r"\[Source\s+\d+\]", "", answer, flags=re.I)
    factual_numbers = [
        re.sub(r"\s*%$", "", match.group(0)).strip()
        for match in re.finditer(
            r"(?<![A-Za-z0-9])\d+(?:[.,/]\d+)*(?:\s*%)?(?![A-Za-z0-9])",
            answer_without_citations,
        )
        if len(re.sub(r"\D", "", match.group(0))) > 1
        or any(mark in match.group(0) for mark in (".", "/"))
    ]

    if factual_numbers:
        supporting_numbers: set[int] = set()
        for value in factual_numbers:
            numeric_value = value.rstrip("%").strip()
            pattern = re.compile(
                rf"(?<!\d){re.escape(numeric_value)}(?!\d)", re.IGNORECASE
            )
            supported_by = {
                index
                for index, chunk in enumerate(chunks, start=1)
                if pattern.search(chunk.get("chunk_text") or "")
            }
            if not supported_by:
                return INSUFFICIENT_EVIDENCE_MESSAGE, [], False
            supporting_numbers.update(supported_by)

        # Numeric facts are cited only to chunks that contain the stated
        # values, even if the model attached a weaker citation elsewhere.
        cited_numbers = supporting_numbers

    if not cited_numbers:
        return INSUFFICIENT_EVIDENCE_MESSAGE, [], False

    cited_chunks = [
        (number, chunks[number - 1])
        for number in sorted(cited_numbers)
        if number in valid_numbers
    ]
    if any(_is_fictional_source(chunk) for _number, chunk in cited_chunks) and not re.search(
        r"\b(?:fictional|synthetic|sample|not a real patient)\b", answer, re.I
    ):
        answer = (
            answer.rstrip()
            + " The cited material is a fictional/sample document, not a real patient record."
        )
    if factual_numbers:
        answer = re.sub(r"\[Source\s+\d+\]", "", answer, flags=re.I).rstrip()
        answer = re.sub(
            r"(?i)\baccording to\s*(?:and\s*)?,?\s*",
            "",
            answer,
        ).strip()
        answer = re.sub(r"(?i)\b(?:is|was|are|were)\s*\.\s*", "", answer)
        answer += " " + " ".join(
            f"[Source {number}]" for number, _chunk in cited_chunks
        )
    return answer, cited_chunks, True


def answer_medical_question(
    db: Session,
    patient_id: int,
    question: str,
    top_k: int = 5
):
    """Generate an evidence-grounded answer from patient records."""

    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    retrieved_chunks = search_medical_chunks(
        db=db,
        patient_id=patient_id,
        question=question,
        top_k=top_k
    )

    if not retrieved_chunks:
        return {
            "question": question,
            "answer": INSUFFICIENT_EVIDENCE_MESSAGE,
            "sources": [],
            "sufficient_evidence": False,
            "retrieval_mode": "hybrid",
            "disclaimer": "This is informational support, not a medical diagnosis."
        }

    context, included_chunks = build_evidence_context(retrieved_chunks)

    if not included_chunks:
        return {
            "question": question,
            "answer": INSUFFICIENT_EVIDENCE_MESSAGE,
            "sources": [],
            "sufficient_evidence": False,
            "retrieval_mode": "hybrid",
            "disclaimer": "This is informational support, not a medical diagnosis."
        }

    best_score = max(
        chunk.get("hybrid_score", 0.0)
        for chunk in included_chunks
    )

    sufficient_evidence = best_score >= MIN_EVIDENCE_SCORE

    if not sufficient_evidence:
        return {
            "question": question,
            "answer": INSUFFICIENT_EVIDENCE_MESSAGE,
            "sources": [],
            "sufficient_evidence": False,
            "retrieval_mode": "hybrid",
            "disclaimer": "This is informational support, not a medical diagnosis."
        }

    answer = _answer_from_labelled_evidence(question, included_chunks)
    if answer is None:
        answer = generate_answer(
            question=question,
            context=context
        )

    answer, cited_chunks, answer_sufficient = select_cited_sources(
        answer, included_chunks
    )

    sources = []

    for index, chunk in cited_chunks:
        source_label = f"Source {index}"

        sources.append({
            "source_label": source_label,
            "document_id": chunk["document_id"],
            "original_filename": chunk["original_filename"],
            "page_number": chunk["page_number"],
            "chunk_id": chunk["chunk_id"],
            "similarity_score": chunk["similarity_score"],
            "keyword_score": chunk.get("keyword_score", 0.0),
            "hybrid_score": chunk.get("hybrid_score", 0.0),
            "retrieval_method": chunk.get("retrieval_method", "semantic"),
            "snippet": chunk["chunk_text"][:500],
            "cited": True
        })

    return {
        "question": question,
        "answer": answer,
        "sources": sources,
        "sufficient_evidence": answer_sufficient,
        "retrieval_mode": "hybrid",
        "disclaimer": "This is informational support, not a medical diagnosis."
    }


def answer_patient_history_summary(question: str, chunks: list[dict]) -> dict:
    """Summarize every supplied patient-scoped chunk with traceable evidence."""
    if not chunks:
        return {
            "question": question,
            "answer": INSUFFICIENT_EVIDENCE_MESSAGE,
            "sources": [],
            "sufficient_evidence": False,
            "retrieval_mode": "patient_scoped_summary",
            "disclaimer": "This is informational support, not a medical diagnosis.",
        }

    # Keep each model request bounded while ensuring every patient chunk is
    # processed. Global labels are assigned after per-batch citation checks.
    batches: list[list[dict]] = []
    current: list[dict] = []
    current_chars = 0
    batch_limit = MAX_CONTEXT_CHARS - 500
    for chunk in chunks:
        estimated_size = len(chunk.get("chunk_text") or "") + 220
        if current and current_chars + estimated_size > batch_limit:
            batches.append(current)
            current = []
            current_chars = 0
        current.append(chunk)
        current_chars += estimated_size
    if current:
        batches.append(current)

    source_indexes = {
        chunk["chunk_id"]: index
        for index, chunk in enumerate(chunks, start=1)
    }
    answer_parts: list[str] = []
    cited_chunks: dict[int, dict] = {}

    for batch_number, batch in enumerate(batches, start=1):
        context, included = build_evidence_context(batch)
        generated = ""
        try:
            generated = generate_answer(
                question=(
                    f"Summarize the documented medical history in this portion of the patient's uploaded reports. "
                    f"This is summary batch {batch_number} of {len(batches)}. "
                    "Use concise bullet points. Every factual bullet must cite the exact supporting [Source N]. "
                    "Only state facts present in the supplied evidence."
                ),
                context=context,
                timeout_seconds=45,
            )
        except Exception as error:
            logger.warning(
                "Patient summary batch generation failed: batch=%d error_type=%s",
                batch_number, type(error).__name__,
            )

        checked_answer = ""
        batch_cited: list[tuple[int, dict]] = []
        if generated:
            checked_answer, batch_cited, _sufficient = select_cited_sources(
                generated, included
            )
            if batch_cited and checked_answer != INSUFFICIENT_EVIDENCE_MESSAGE:
                def remap_label(match: re.Match) -> str:
                    local_index = int(match.group(1))
                    if 1 <= local_index <= len(included):
                        global_index = source_indexes[included[local_index - 1]["chunk_id"]]
                        return f"[Source {global_index}]"
                    return ""

                checked_answer = re.sub(
                    r"\[Source\s+(\d+)\]", remap_label, checked_answer, flags=re.I
                )
                answer_parts.append(checked_answer)
                cited_chunks.update((chunk["chunk_id"], chunk) for _, chunk in batch_cited)

        cited_ids = {chunk_id for chunk_id, _chunk in cited_chunks.items()}
        # Include an exact, cited excerpt for evidence the model left out or
        # failed to cite. This keeps summaries complete without inventing facts.
        for chunk in batch:
            if chunk["chunk_id"] in cited_ids:
                continue
            text = re.sub(r"\s+", " ", chunk.get("chunk_text") or "").strip()
            if not text:
                continue
            global_index = source_indexes[chunk["chunk_id"]]
            explicit_facts = extract_medical_entities(text)
            evidence_lines = list(dict.fromkeys(
                fact["evidence_text"] for fact in explicit_facts if fact["evidence_text"]
            ))
            if evidence_lines:
                answer_parts.extend(
                    f"- Report records: {fact} [Source {global_index}]"
                    for fact in evidence_lines
                )
            else:
                excerpt = text[:450].rstrip()
                if len(text) > len(excerpt):
                    excerpt = excerpt.rsplit(" ", 1)[0].rstrip(" ,;:") + "..."
                answer_parts.append(f'- Report excerpt: "{excerpt}" [Source {global_index}]')
            cited_chunks[chunk["chunk_id"]] = chunk

    sources = [
        {
            "source_label": f"Source {source_indexes[chunk_id]}",
            "document_id": chunk["document_id"],
            "original_filename": chunk["original_filename"],
            "page_number": chunk["page_number"],
            "chunk_id": chunk_id,
            "snippet": chunk["chunk_text"][:500],
            "cited": True,
        }
        for chunk_id, chunk in sorted(
            cited_chunks.items(), key=lambda item: source_indexes[item[0]]
        )
    ]
    logger.info(
        "Patient summary completed: batches=%d evidence_chunks=%d cited_sources=%d",
        len(batches), len(chunks), len(sources),
    )
    return {
        "question": question,
        "answer": "\n\n".join(answer_parts) if answer_parts else INSUFFICIENT_EVIDENCE_MESSAGE,
        "sources": sources,
        "sufficient_evidence": bool(sources),
        "retrieval_mode": "patient_scoped_summary",
        "disclaimer": "This is informational support, not a medical diagnosis.",
    }
