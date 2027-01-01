import math
from typing import Any

EXPECTED_EMBEDDING_DIM = 768


def normalize_chunk_text(text: str | None) -> str:
    """Normalize whitespace for consistent chunking and deduplication."""
    if not text:
        return ""
    return " ".join(text.split())


def is_valid_embedding(
    embedding: Any,
    expected_dim: int = EXPECTED_EMBEDDING_DIM,
) -> bool:
    """Return True if embedding is a list of finite numbers of expected length."""
    if not isinstance(embedding, list) or len(embedding) != expected_dim:
        return False

    return all(
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
        for value in embedding
    )


def create_text_chunk_spans(
    text: str | None,
    chunk_size: int = 1000,
    overlap: int = 150,
) -> list[tuple[int, int, str]]:
    """
    Split normalized PDF text into overlapping (start, end, chunk_text) spans.
    """
    text = normalize_chunk_text(text)

    if not text:
        return []

    if overlap >= chunk_size:
        raise ValueError("Overlap must be smaller than chunk size.")

    spans: list[tuple[int, int, str]] = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = min(start + chunk_size, text_length)

        # Prefer ending at a word boundary.
        if end < text_length:
            boundary = text.rfind(" ", start, end)

            if boundary > start:
                end = boundary

        chunk = text[start:end].strip()

        if chunk:
            leading_trim = len(text[start:end]) - len(text[start:end].lstrip())
            span_start = start + leading_trim
            span_end = span_start + len(chunk)
            spans.append((span_start, span_end, chunk))

        if end >= text_length:
            break

        start = max(end - overlap, start + 1)

    return spans


def create_text_chunks(
    text: str | None,
    chunk_size: int = 1000,
    overlap: int = 150,
) -> list[str]:
    """
    Split extracted PDF text into smaller overlapping chunks.
    """
    return [
        chunk
        for _start, _end, chunk in create_text_chunk_spans(
            text,
            chunk_size=chunk_size,
            overlap=overlap,
        )
    ]
