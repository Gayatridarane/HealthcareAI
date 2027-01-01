
import os
from pathlib import Path

from dotenv import load_dotenv

# Locate the .env file inside the backend folder
BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

load_dotenv(ENV_FILE)

# MySQL database configuration
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "healthcare_ai")
DB_SSL_REQUIRED = os.getenv("DB_SSL_REQUIRED", "false").strip().lower() in {
    "1",
    "true",
    "yes",
}
DB_SSL_CA = os.getenv("DB_SSL_CA", "").strip()
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")

# Optional additional CORS origins (comma-separated) for online deployments
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
]

# File storage configuration ("local" for dev, "s3" for Backblaze B2 / S3-compatible)
STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local").strip().lower() or "local"
S3_ENDPOINT_URL = os.getenv("S3_ENDPOINT_URL", "").strip()
S3_BUCKET = os.getenv("S3_BUCKET", "").strip()
S3_ACCESS_KEY_ID = os.getenv("S3_ACCESS_KEY_ID", "").strip()
S3_SECRET_ACCESS_KEY = os.getenv("S3_SECRET_ACCESS_KEY", "").strip()
S3_REGION = os.getenv("S3_REGION", "").strip()

# AI provider configuration ("ollama" for local dev, "cloudflare" for Workers AI)
AI_PROVIDER = os.getenv("AI_PROVIDER", "ollama").strip().lower() or "ollama"
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text").strip()
OLLAMA_LLM_MODEL = os.getenv("OLLAMA_LLM_MODEL", "llama3.2:3b").strip()

CLOUDFLARE_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
CLOUDFLARE_EMBED_MODEL = os.getenv(
    "CLOUDFLARE_EMBED_MODEL",
    "@cf/baai/bge-base-en-v1.5",
).strip()
CLOUDFLARE_EMBED_POOLING = os.getenv(
    "CLOUDFLARE_EMBED_POOLING",
    "cls",
).strip().lower()
CLOUDFLARE_LLM_MODEL = os.getenv(
    "CLOUDFLARE_LLM_MODEL",
    "@cf/google/gemma-4-26b-a4b-it",
).strip()
