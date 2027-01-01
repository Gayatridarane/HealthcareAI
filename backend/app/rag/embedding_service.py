import requests

from app.adapters.ai_providers import (
    generate_embedding_raw,
    get_active_embedding_identity,
    get_active_embedding_model_name,
)
from app.config import OLLAMA_BASE_URL

OLLAMA_URL = f"{OLLAMA_BASE_URL}/api/embeddings"
MODEL_NAME = get_active_embedding_model_name()
EMBEDDING_IDENTITY = get_active_embedding_identity()


def generate_embedding(text: str) -> list[float]:
    """Generate an embedding for a text using the configured AI provider."""

    if not text or not text.strip():
        raise ValueError("Text cannot be empty.")

    try:
        return generate_embedding_raw(
            text=text,
            ollama_url=OLLAMA_URL,
            model_name=MODEL_NAME,
            timeout_seconds=120,
        )

    except requests.RequestException as error:
        raise RuntimeError(
            f"Could not connect to AI embedding provider: {error}"
        ) from error
