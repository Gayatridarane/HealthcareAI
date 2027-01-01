"""Live retrieval regression over the configured sample diabetes report.

Run from `backend` with its configured MySQL and local Ollama services.
"""

from unittest.mock import patch

from app.database import SessionLocal
from app.models import DocumentPage, MedicalDocument
from app.rag.qa_service import answer_medical_question
from app.rag.retrieval_service import search_medical_chunks


REPORT_NAME = "Sample_Patient_Medical_Report_Diabetes.pdf"

SECTION_QUESTIONS = (
    ("What are the patient's name and report number?", 1, "aarav r. kulkarni"),
    ("What has been bothering Aarav?", 1, "increased thirst"),
    ("What diagnosis is documented for Aarav?", 1, "type 2 diabetes mellitus"),
    ("How high was Aarav's fasting sugar result?", 2, "142 mg/dl"),
    ("What pressure reading was taken at the visit?", 1, "128/82 mmhg"),
    ("How much haemoglobin was measured?", 2, "14.2 g/dl"),
    ("What was the total cholesterol result?", 2, "212 mg/dl"),
    ("Which medicine had an evening-meal instruction?", 2, "metformin 500 mg tablet"),
    ("Did the report record any drug allergies?", 1, "no known drug allergies"),
    ("Who was the clinician at the visit?", 1, "dr. meera deshpande"),
    ("Were previous conditions or operations recorded?", 3, "past surgeries no past surgery recorded"),
    ("When should Aarav return and what should be repeated?", 3, "review in 4 weeks"),
)


def run_sample_report_regression():
    db = SessionLocal()
    try:
        document = (
            db.query(MedicalDocument)
            .filter(MedicalDocument.original_filename == REPORT_NAME)
            .order_by(MedicalDocument.id.desc())
            .first()
        )
        assert document is not None, f"Missing uploaded fixture: {REPORT_NAME}"

        pages = (
            db.query(DocumentPage)
            .filter(DocumentPage.document_id == document.id)
            .order_by(DocumentPage.page_number)
            .all()
        )
        assert [page.page_number for page in pages] == [1, 2, 3]
        complete_text = " ".join(page.extracted_text or "" for page in pages).casefold()
        assert "vitamin d" not in complete_text

        for question, expected_page, expected_text in SECTION_QUESTIONS:
            results = search_medical_chunks(
                db,
                patient_id=document.patient_id,
                question=question,
                top_k=5,
            )
            matched = [
                chunk for chunk in results
                if chunk["document_id"] == document.id
                and chunk["page_number"] == expected_page
                and expected_text in chunk["chunk_text"].casefold()
            ]
            assert matched, (
                f"{question!r} did not retrieve its page {expected_page} evidence; "
                f"got pages {[chunk['page_number'] for chunk in results]}"
            )

        cross_page_results = search_medical_chunks(
            db,
            patient_id=document.patient_id,
            question="Summarize Aarav's diagnosis, blood test results, and review plan.",
            top_k=5,
        )
        cross_page_numbers = {
            chunk["page_number"]
            for chunk in cross_page_results
            if chunk["document_id"] == document.id
        }
        assert {1, 2, 3}.issubset(cross_page_numbers), cross_page_numbers

        isolated_results = search_medical_chunks(
            db,
            patient_id=7 if document.patient_id != 7 else 8,
            question="What symptoms did Aarav report?",
            top_k=5,
        )
        assert document.id not in {chunk["document_id"] for chunk in isolated_results}

        with patch(
            "app.rag.qa_service.generate_answer",
            return_value="The uploaded report does not state a vitamin D result. [Source 1]",
        ):
            missing = answer_medical_question(
                db,
                patient_id=document.patient_id,
                question="What was Aarav's vitamin D result?",
            )
        assert "does not state a vitamin D result" in missing["answer"]
        assert missing["sources"]
        assert all(source["document_id"] == document.id for source in missing["sources"])

        print(f"PASS: {REPORT_NAME} sections, paraphrase, and cross-page retrieval.")
        print("PASS: Missing-information response includes only patient-scoped sources.")
        print("PASS: A different patient cannot retrieve the sample report.")
    finally:
        db.close()


if __name__ == "__main__":
    run_sample_report_regression()
