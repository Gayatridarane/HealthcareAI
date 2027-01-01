
from sqlalchemy import (
    Column, Integer, Text, DateTime,
    ForeignKey, UniqueConstraint
)
from sqlalchemy.sql import func

from app.database import Base


class DocumentPage(Base):
    __tablename__ = "document_pages"

    id = Column(Integer, primary_key=True, index=True)

    document_id = Column(
        Integer,
        ForeignKey("medical_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    page_number = Column(Integer, nullable=False)

    extracted_text = Column(Text, nullable=True)

    created_at = Column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "page_number",
            name="unique_document_page"
        ),
    )
