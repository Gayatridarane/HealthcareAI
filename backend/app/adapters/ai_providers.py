"""AI provider adapter for embeddings and text generation.

Supports:
- ``ollama`` (default): exact local Ollama HTTP API (nomic-embed-text + llama3.2:3b).
- ``cloudflare``: Cloudflare Workers AI REST API (free tier: 10,000 Neurons/day,
  no credit card required). Defaults to 768-dim ``@cf/baai/bge-base-en-v1.5`` and
  ``@cf/google/gemma-4-26b-a4b-it``.

Note: ``nomic-embed-text`` and ``bge-base-en-v1.5`` both output 768-dimensional
vectors, but their vector spaces are incompatible. Do not mix embeddings from
different providers inside the same database.
"""

from __future__ import annotations

import logging

import requests

from app.config import (
    AI_PROVIDER,
    CLOUDFLARE_ACCOUNT_ID,
    CLOUDFLARE_API_TOKEN,
    CLOUDFLARE_EMBED_MODEL,
    CLOUDFLARE_EMBED_POOLING,
    CLOUDFLARE_LLM_MODEL,
    OLLAMA_BASE_URL,
    OLLAMA_EMBED_MODEL,
    OLLAMA_LLM_MODEL,
)

logger = logging.getLogger(__name__)


def _raise_cloudflare_http_error(response: requests.Response, model: str) -> None:
    """Log only provider status and error codes, never request or response data."""
    if response.ok:
        return

    error_codes: list[int] = []
    try:
        errors = response.json().get("errors", [])
        if isinstance(errors, list):
            error_codes = [
                item["code"] for item in errors
                if isinstance(item, dict) and isinstance(item.get("code"), int)
            ][:5]
    except (ValueError, AttributeError):
        pass

    logger.warning(
        "Cloudflare Workers AI request failed: status=%d model=%s error_codes=%s",
        response.status_code,
        model,
        error_codes,
    )
    response.raise_for_status()


def get_ai_provider_name() -> str:
    return (AI_PROVIDER or "ollama").strip().lower()


def get_active_embedding_model_name() -> str:
    provider = get_ai_provider_name()
    if provider == "cloudflare":
        return CLOUDFLARE_EMBED_MODEL
    return OLLAMA_EMBED_MODEL


def get_active_embedding_identity() -> str:
    """Identify the complete vector space, including BGE pooling mode."""
    provider = get_ai_provider_name()
    if provider == "cloudflare":
        return f"cloudflare:{CLOUDFLARE_EMBED_MODEL}:pooling={CLOUDFLARE_EMBED_POOLING}"
    return f"ollama:{OLLAMA_EMBED_MODEL}"


def get_active_llm_model_name() -> str:
    provider = get_ai_provider_name()
    if provider == "cloudflare":
        return CLOUDFLARE_LLM_MODEL
    return OLLAMA_LLM_MODEL


def _cloudflare_endpoint(model_name: str) -> str:
    if not CLOUDFLARE_ACCOUNT_ID or not CLOUDFLARE_API_TOKEN:
        raise RuntimeError(
            "Cloudflare Workers AI configuration is incomplete. "
            "Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN."
        )
    return (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{CLOUDFLARE_ACCOUNT_ID}/ai/run/{model_name}"
    )


def _cloudflare_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}",
        "Content-Type": "application/json",
    }


def _generate_embedding_ollama(
    text: str,
    url: str | None = None,
    model: str | None = None,
    timeout_seconds: int = 120,
) -> list[float]:
    target_url = url or f"{OLLAMA_BASE_URL}/api/embeddings"
    target_model = model or OLLAMA_EMBED_MODEL
    response = requests.post(
        target_url,
        json={
            "model": target_model,
            "prompt": text,
        },
        timeout=timeout_seconds,
    )
    response.raise_for_status()
    embedding = response.json().get("embedding")
    if not embedding:
        raise RuntimeError("Ollama returned an empty embedding.")
    return embedding


def _generate_embedding_cloudflare(
    text: str,
    model: str | None = None,
    timeout_seconds: int = 120,
) -> list[float]:
    target_model = model or CLOUDFLARE_EMBED_MODEL
    payload: dict = {"text": [text]}
    if "bge-" in target_model.lower():
        payload["pooling"] = CLOUDFLARE_EMBED_POOLING

    response = requests.post(
        _cloudflare_endpoint(target_model),
        headers=_cloudflare_headers(),
        json=payload,
        timeout=timeout_seconds,
    )
    _raise_cloudflare_http_error(response, target_model)
    body = response.json()
    if not body.get("success", False):
        raise RuntimeError("Cloudflare Workers AI returned an unsuccessful embedding response.")
    data = (body.get("result") or {}).get("data") or []
    if not data or not isinstance(data[0], list):
        raise RuntimeError("Cloudflare Workers AI returned an empty embedding.")
    return data[0]


def generate_embedding_raw(
    text: str,
    ollama_url: str | None = None,
    model_name: str | None = None,
    timeout_seconds: int = 120,
) -> list[float]:
    provider = get_ai_provider_name()
    if provider == "ollama":
        return _generate_embedding_ollama(
            text=text,
            url=ollama_url,
            model=model_name,
            timeout_seconds=timeout_seconds,
        )
    if provider == "cloudflare":
        return _generate_embedding_cloudflare(
            text=text,
            model=CLOUDFLARE_EMBED_MODEL if model_name in (None, OLLAMA_EMBED_MODEL) else model_name,
            timeout_seconds=timeout_seconds,
        )
    raise RuntimeError(
        f"Unsupported AI_PROVIDER '{provider}'. Expected 'ollama' or 'cloudflare'."
    )


def _generate_text_ollama(
    prompt: str,
    url: str | None = None,
    model: str | None = None,
    temperature: float = 0,
    num_predict: int | None = None,
    timeout_seconds: int = 180,
) -> str:
    target_url = url or f"{OLLAMA_BASE_URL}/api/generate"
    target_model = model or OLLAMA_LLM_MODEL
    options: dict = {"temperature": temperature}
    if num_predict is not None:
        options["num_predict"] = num_predict

    response = requests.post(
        target_url,
        json={
            "model": target_model,
            "prompt": prompt,
            "stream": False,
            "options": options,
        },
        timeout=timeout_seconds,
    )
    response.raise_for_status()
    return response.json().get("response", "").strip()


def _generate_text_cloudflare(
    prompt: str,
    model: str | None = None,
    temperature: float = 0,
    num_predict: int | None = None,
    timeout_seconds: int = 180,
) -> str:
    target_model = model or CLOUDFLARE_LLM_MODEL
    payload: dict = {
        "messages": [
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
    }
    if num_predict is not None:
        payload["max_tokens"] = num_predict

    response = requests.post(
        _cloudflare_endpoint(target_model),
        headers=_cloudflare_headers(),
        json=payload,
        timeout=timeout_seconds,
    )
    _raise_cloudflare_http_error(response, target_model)
    body = response.json()
    if not body.get("success", False):
        raise RuntimeError("Cloudflare Workers AI returned an unsuccessful generation response.")
    result = body.get("result") or {}
    # Workers AI models may return either the legacy response field or the
    # standard chat-completions choices shape.
    text = result.get("response")
    if not text:
        choices = result.get("choices") or []
        if choices and isinstance(choices[0], dict):
            message = choices[0].get("message") or {}
            if isinstance(message, dict):
                text = message.get("content")
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("Cloudflare Workers AI returned an empty generation response.")
    return text.strip()


def generate_text_raw(
    prompt: str,
    ollama_url: str | None = None,
    model_name: str | None = None,
    temperature: float = 0,
    num_predict: int | None = None,
    timeout_seconds: int = 180,
) -> str:
    provider = get_ai_provider_name()
    if provider == "ollama":
        return _generate_text_ollama(
            prompt=prompt,
            url=ollama_url,
            model=model_name,
            temperature=temperature,
            num_predict=num_predict,
            timeout_seconds=timeout_seconds,
        )
    if provider == "cloudflare":
        return _generate_text_cloudflare(
            prompt=prompt,
            model=CLOUDFLARE_LLM_MODEL if model_name in (None, OLLAMA_LLM_MODEL) else model_name,
            temperature=temperature,
            num_predict=num_predict,
            timeout_seconds=timeout_seconds,
        )
    raise RuntimeError(
        f"Unsupported AI_PROVIDER '{provider}'. Expected 'ollama' or 'cloudflare'."
    )
