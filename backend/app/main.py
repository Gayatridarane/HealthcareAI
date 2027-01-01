
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from app.config import CORS_ORIGINS
from app.database import engine, Base
from app.models import DocumentChunk
from app.models import DoctorPatientConsent
from app.routes.chunking import router as chunking_router

# Import all models so SQLAlchemy registers their tables
from app.models import (
    User,
    MedicalDocument,
    DocumentPage,
    DocumentChunk,
    DoctorPatientConsent,
    DoctorProfile,
)

from app.routes.documents import router as documents_router
from app.routes.extraction import router as extraction_router
from app.routes.auth import router as auth_router
from app.routes.qa import router as qa_router
from app.routes.graph import router as graph_router
from app.routes.access import router as access_router
from app.routes.doctor import router as doctor_router


# Allowed origins for local Expo / web development (no wildcard with credentials)
ALLOWED_ORIGINS = [
    "http://localhost:8081",
    "http://127.0.0.1:8081",
    "http://localhost:19000",
    "http://127.0.0.1:19000",
    "http://localhost:19006",
    "http://127.0.0.1:19006",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://10.0.2.2:8081",
    "http://10.0.2.2:8000",
]

for _origin in CORS_ORIGINS:
    if _origin not in ALLOWED_ORIGINS:
        ALLOWED_ORIGINS.append(_origin)


# Create missing database tables
Base.metadata.create_all(bind=engine)

# create_all creates missing tables but does not add columns to an existing
# TiDB table. Add the nullable provenance column safely for existing installs;
# old vectors remain untouched and are treated as unknown until re-embedded.
if "document_chunks" in inspect(engine).get_table_names():
    chunk_columns = {
        column["name"]
        for column in inspect(engine).get_columns("document_chunks")
    }
    if "embedding_model" not in chunk_columns:
        with engine.begin() as connection:
            connection.execute(text(
                "ALTER TABLE document_chunks "
                "ADD COLUMN embedding_model VARCHAR(255) NULL"
            ))


app = FastAPI(
    title="Healthcare AI API",
    description="AI-Powered Medical History Management System",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


# Register routes
app.include_router(documents_router)
app.include_router(auth_router)
app.include_router(extraction_router)
app.include_router(chunking_router)
app.include_router(qa_router)
app.include_router(graph_router)
app.include_router(access_router)
app.include_router(doctor_router)

@app.get("/")
def home():
    return {
        "message": "Healthcare AI Backend is running!"
    }


@app.get("/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {
            "status": "healthy",
            "database": "connected",
        }
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "database": "disconnected",
            },
        )
