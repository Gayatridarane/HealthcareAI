import pymupdf
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import DocumentChunk, MedicalDocument, User
from app.rag import retrieval_service
from app.routes import chunking, extraction, graph
from app.routes.qa import QuestionRequest


def _vector_for(text: str) -> list[float]:
    vector = [0.0] * 768
    vector[0 if "hba1c" in text.casefold() else 1] = 1.0
    return vector


def _make_pdf(path, text: str) -> None:
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), text)
    pdf.save(path)
    pdf.close()


def test_pdf_to_graph_answer_is_patient_scoped_and_reindexes_legacy_vectors(
    tmp_path, monkeypatch
):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()

    patient = User(
        full_name="Synthetic Patient One",
        email="patient-one@example.test",
        phone="5550000001",
        role="patient",
        hashed_password="not-a-real-password-hash",
    )
    other_patient = User(
        full_name="Synthetic Patient Two",
        email="patient-two@example.test",
        phone="5550000002",
        role="patient",
        hashed_password="not-a-real-password-hash",
    )
    session.add_all([patient, other_patient])
    session.flush()

    patient_pdf = tmp_path / "synthetic-hba1c.pdf"
    other_pdf = tmp_path / "synthetic-vitamin-d.pdf"
    _make_pdf(patient_pdf, "Synthetic report. HbA1c: 7.2%.")
    _make_pdf(other_pdf, "Synthetic report. Vitamin D: 31 ng/mL.")

    patient_doc = MedicalDocument(
        patient_id=patient.id,
        original_filename="synthetic-hba1c.pdf",
        stored_filename="synthetic-hba1c.pdf",
        file_path="unused.pdf",
        file_type="application/pdf",
        processing_status="pending",
    )
    other_doc = MedicalDocument(
        patient_id=other_patient.id,
        original_filename="synthetic-vitamin-d.pdf",
        stored_filename="synthetic-vitamin-d.pdf",
        file_path="unused-other.pdf",
        file_type="application/pdf",
        processing_status="pending",
    )
    session.add_all([patient_doc, other_doc])
    session.commit()

    active_identity = "cloudflare:@cf/baai/bge-base-en-v1.5:pooling=cls"
    monkeypatch.setattr(extraction, "EMBEDDING_IDENTITY", active_identity)
    monkeypatch.setattr(extraction, "EMBEDDING_MODEL_NAME", "@cf/baai/bge-base-en-v1.5")
    monkeypatch.setattr(extraction, "generate_embedding", _vector_for)
    monkeypatch.setattr(extraction, "is_s3_storage_enabled", lambda: False)
    monkeypatch.setattr(
        extraction,
        "resolve_document_path",
        lambda stored_path: patient_pdf if stored_path == "unused.pdf" else other_pdf,
    )
    monkeypatch.setattr(retrieval_service, "EMBEDDING_IDENTITY", active_identity)
    monkeypatch.setattr(retrieval_service, "generate_embedding", _vector_for)
    monkeypatch.setattr(retrieval_service, "expand_search_query", lambda _question: None)

    patient_result = extraction.extract_document_text(
        patient_doc.id, patient, session
    )
    other_result = extraction.extract_document_text(
        other_doc.id, other_patient, session
    )
    assert patient_result["extracted_pages"] == 1
    assert patient_result["total_chunks"] == patient_result["embedded_chunks"] == 1
    assert other_result["processing_status"] == "completed"

    answer = graph.ask_graph_medical_question(
        QuestionRequest(question="What is my HbA1c?"), session, patient
    )
    assert "7.2%" in answer["answer"]
    assert len(answer["sources"]) == 1
    assert answer["sources"][0]["document_id"] == patient_doc.id
    assert answer["sources"][0]["original_filename"] == "synthetic-hba1c.pdf"
    assert answer["sources"][0]["page_number"] == 1

    other_answer = graph.ask_graph_medical_question(
        QuestionRequest(question="What is my HbA1c?"), session, other_patient
    )
    assert other_answer["sources"] == []
    assert other_answer["sufficient_evidence"] is False

    # Legacy 768-dimensional Ollama vectors must not be compared with the
    # active Cloudflare query vector merely because their dimensions match.
    chunk = session.query(DocumentChunk).filter(
        DocumentChunk.document_id == patient_doc.id
    ).one()
    chunk.embedding_model = "ollama:nomic-embed-text"
    session.commit()
    results = retrieval_service.search_medical_chunks(
        session, patient.id, "What unrelated administrative field is listed?"
    )
    assert results == []

    # The existing patient-scoped chunk endpoint backfills stale provenance
    # without deleting the document/page/chunk or changing its source mapping.
    monkeypatch.setattr(chunking, "EMBEDDING_IDENTITY", active_identity)
    monkeypatch.setattr(chunking, "generate_embedding", _vector_for)
    chunking.chunk_document(patient_doc.id, patient, session)
    reindexed = session.query(DocumentChunk).filter(
        DocumentChunk.document_id == patient_doc.id
    ).one()
    assert reindexed.embedding_model == active_identity
    assert reindexed.page_id == chunk.page_id
    assert reindexed.document_id == patient_doc.id

    session.close()
    engine.dispose()
