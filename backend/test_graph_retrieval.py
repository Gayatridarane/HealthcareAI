from types import SimpleNamespace as S
from unittest.mock import patch

from fastapi import HTTPException
from types import SimpleNamespace

from app.rag.graph_service import (
    build_patient_graph,
    merge_graph_and_hybrid_chunks,
    search_patient_graph_chunks,
)
from app.models import DocumentChunk, DocumentPage, MedicalDocument
from app.routes import graph as graph_route
from app.routes.qa import QuestionRequest


class FakeQuery:
    def __init__(self, records):
        self.records = records
        self.patient_id = None

    def join(self, *args, **kwargs):
        return self

    def filter(self, *conditions):
        for condition in conditions:
            if getattr(getattr(condition, "left", None), "name", None) == "patient_id":
                self.patient_id = condition.right.value
        return self

    def all(self):
        return [row for row in self.records if row[2].patient_id == self.patient_id]


class FakeDB:
    def __init__(self, records):
        self.query_object = FakeQuery(records)

    def query(self, *args):
        return self.query_object


patient_record = (
    S(id=101, page_id=201, document_id=301, chunk_text=(
        "Patient diagnosed with diabetes. Primary diagnosis: Type 2 diabetes mellitus. "
        "HbA1c: 7.2%. Medication: Metformin 500 mg. "
        "Allergy: Penicillin. Blood pressure: 118/76 mmHg."
    )),
    S(id=201, page_number=2),
    S(id=301, patient_id=7, original_filename="patient_report.pdf"),
)
other_patient_record = (
    S(id=102, page_id=202, document_id=302, chunk_text="Blood pressure: 200/120 mmHg."),
    S(id=202, page_number=1),
    S(id=302, patient_id=8, original_filename="other_report.pdf"),
)


def test_graph_relationships_and_source_traceability():
    graph = build_patient_graph([patient_record], patient_id=7)
    disease = "entity:disease:diabetes"
    medicine = "entity:medicine:metformin 500 mg"
    allergy = "entity:allergy:penicillin"

    assert graph.has_edge("patient:7", disease)
    assert graph.has_edge("patient:7", medicine)
    assert graph.has_edge("patient:7", allergy)
    assert graph.has_edge("report:301", disease)
    assert graph.has_edge("page:201", "chunk:101")
    mention_edges = graph.get_edge_data("chunk:101", disease)
    assert any(edge["page_number"] == 2 and edge["document_id"] == 301 for edge in mention_edges.values())


def test_graph_retrieval_is_patient_scoped_and_returns_page_refs():
    db = FakeDB([patient_record, other_patient_record])
    results = search_patient_graph_chunks(db, 7, "What is my blood pressure?")

    assert len(results) == 1
    assert results[0]["document_id"] == 301
    assert results[0]["original_filename"] == "patient_report.pdf"
    assert results[0]["page_number"] == 2
    assert "measurement: blood pressure" in results[0]["graph_entities"]
    assert db.query_object.patient_id == 7

    other_db = FakeDB([patient_record, other_patient_record])
    other_results = search_patient_graph_chunks(other_db, 8, "What is my blood pressure?")
    assert [result["document_id"] for result in other_results] == [302]
    assert other_db.query_object.patient_id == 8


def test_graph_retrieves_explicit_diagnosis_and_hba1c_with_traceability():
    db = FakeDB([patient_record])
    diagnosis = search_patient_graph_chunks(db, 7, "What disease does Aarav have?")
    hba1c = search_patient_graph_chunks(db, 7, "What is Aarav's HbA1c?")

    assert diagnosis[0]["document_id"] == 301
    assert diagnosis[0]["page_number"] == 2
    assert "disease: Type 2 diabetes mellitus" in diagnosis[0]["graph_entities"]
    assert hba1c[0]["document_id"] == 301
    assert hba1c[0]["page_number"] == 2
    assert "measurement: hba1c" in hba1c[0]["graph_entities"]


def test_hybrid_chunks_cover_general_sections_and_graph_chunks_supplement_them():
    general = {
        "chunk_id": 501,
        "document_id": 301,
        "original_filename": "patient_report.pdf",
        "page_number": 1,
        "chunk_text": "Reason for visit: increased thirst and fatigue.",
        "hybrid_score": 0.62,
    }
    graph = {
        "chunk_id": 502,
        "document_id": 301,
        "original_filename": "patient_report.pdf",
        "page_number": 2,
        "chunk_text": "Primary diagnosis: Type 2 diabetes mellitus.",
        "graph_entities": ["disease: Type 2 diabetes mellitus"],
        "graph_score": 1.0,
    }

    merged = merge_graph_and_hybrid_chunks([graph], [general])

    assert [item["chunk_id"] for item in merged] == [501, 502]
    assert merged[0]["page_number"] == 1
    assert merged[1]["graph_entities"] == ["disease: Type 2 diabetes mellitus"]


def test_graph_route_returns_safe_error_when_retrieval_is_unavailable():
    with patch(
        "app.routes.graph.search_patient_graph_chunks",
        side_effect=RuntimeError("private retrieval diagnostic"),
    ), patch("app.routes.graph.logger.warning"):
        try:
            graph_route._answer_graph_question(None, 7, "What is documented?")
        except HTTPException as error:
            assert error.status_code == 503
            assert "temporarily unavailable" in error.detail
            assert "private retrieval diagnostic" not in error.detail
        else:
            raise AssertionError("Retrieval failure should return HTTP 503")


def test_graph_route_returns_safe_error_when_answer_generation_is_unavailable():
    evidence = {
        "chunk_id": 501,
        "document_id": 301,
        "original_filename": "patient_report.pdf",
        "page_number": 1,
        "chunk_text": "The report describes a follow-up visit and ongoing symptoms.",
        "similarity_score": 0.7,
        "keyword_score": 0.5,
        "hybrid_score": 0.64,
    }
    with patch("app.routes.graph.search_patient_graph_chunks", return_value=[]), patch(
        "app.routes.graph.search_medical_chunks", return_value=[evidence]
    ), patch(
        "app.routes.graph.generate_answer",
        side_effect=RuntimeError("private model diagnostic"),
    ), patch("app.routes.graph.logger.warning"):
        try:
            graph_route._answer_graph_question(None, 7, "What is documented about the follow-up?")
        except HTTPException as error:
            assert error.status_code == 503
            assert "AI answer generation" in error.detail
            assert "private model diagnostic" not in error.detail
        else:
            raise AssertionError("Answer generation failure should return HTTP 503")


def test_comprehensive_summary_is_enabled_only_for_patient_question_route():
    with patch("app.routes.graph.search_all_patient_chunks", return_value=[]):
        patient_result = graph_route.ask_graph_medical_question(
            QuestionRequest(question="Summarize my medical history from all reports"),
            None,
            SimpleNamespace(id=7),
        )
    assert patient_result["retrieval_mode"] == "patient_scoped_summary"

    with patch(
        "app.routes.graph.search_patient_graph_chunks", return_value=[]
    ), patch("app.routes.graph.search_medical_chunks", return_value=[]):
        doctor_result = graph_route._answer_graph_question(
            None, 7, "Summarize the patient's medical history from all reports"
        )
    assert doctor_result["retrieval_mode"] == "graph"


if __name__ == "__main__":
    test_graph_relationships_and_source_traceability()
    test_graph_retrieval_is_patient_scoped_and_returns_page_refs()
    test_graph_retrieves_explicit_diagnosis_and_hba1c_with_traceability()
    test_hybrid_chunks_cover_general_sections_and_graph_chunks_supplement_them()
    test_graph_route_returns_safe_error_when_retrieval_is_unavailable()
    test_graph_route_returns_safe_error_when_answer_generation_is_unavailable()
    test_comprehensive_summary_is_enabled_only_for_patient_question_route()
    print("PASS: Medical entities and patient/report/page/chunk relationships are mapped.")
    print("PASS: Graph retrieval is patient-scoped and retains document/page traceability.")
    print("PASS: Explicit diagnosis and HbA1c facts are available to GraphRAG.")
    print("PASS: General hybrid evidence can supplement graph-linked chunks.")
    print("PASS: Retrieval and model failures return safe, actionable service errors.")
    print("PASS: Comprehensive summaries are isolated to the patient question route.")
