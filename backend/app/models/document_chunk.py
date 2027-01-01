from sqlalchemy import Column, Integer, Text, DateTime, ForeignKey, JSON, String
from sqlalchemy.sql import func

from app.database import Base


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)

    document_id = Column(
        Integer,
        ForeignKey("medical_documents.id"),
        nullable=False,
        index=True
    )

    page_id = Column(
        Integer,
        ForeignKey("document_pages.id"),
        nullable=False,
        index=True
    )

    chunk_index = Column(Integer, nullable=False)

    chunk_text = Column(Text, nullable=False)

    created_at = Column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    embedding = Column(JSON, nullable=True)

    # Null identifies legacy vectors whose provider/model cannot be proven.
    # Such vectors must never be compared semantically to a current query vector.
    embedding_model = Column(String(255), nullable=True, index=True)
