
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.sql import func

from app.database import Base


class MedicalDocument(Base):
    __tablename__ = "medical_documents"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    original_filename = Column(String(255), nullable=False)

    stored_filename = Column(String(255), unique=True, nullable=False)

    file_path = Column(String(500), nullable=False)

    file_type = Column(String(100), default="application/pdf", nullable=False)

    processing_status = Column(
        String(30),
        default="pending",
        nullable=False
    )

    upload_date = Column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )
