from unittest.mock import patch

from app.rag.qa_service import answer_medical_question, answer_patient_history_summary


CHUNK = {
    "chunk_id": 101,
    "document_id": 20,
    "original_filename": "synthetic_scanned_medical_report.pdf",
    "page_number": 1,
    "chunk_text": (
        "Blood pressure: 118/76 mmHg. Fasting glucose: 92 mg/dL. "
        "Hemoglobin: 13.8 g/dL."
    ),
    "similarity_score": 0.59,
    "keyword_score": 1.0,
    "hybrid_score": 0.71,
    "retrieval_method": "hybrid",
}


def test_labelled_facts_are_returned_without_llm_guessing():
    expected = {
        "What is my blood pressure?": "118/76 mmHg",
        "What is my blood sugar level?": "92 mg/dL",
        "What is my haemoglobin level?": "13.8 g/dL",
    }

    for question, value in expected.items():
        with patch(
            "app.rag.qa_service.search_medical_chunks",
            return_value=[CHUNK],
        ), patch(
            "app.rag.qa_service.generate_answer",
            side_effect=AssertionError("LLM should not rewrite labelled values"),
        ):
            result = answer_medical_question(None, 7, question)

        assert value in result["answer"]
        assert "[Source 1]" in result["answer"]
        assert result["sufficient_evidence"] is True
        assert result["sources"][0]["original_filename"] == CHUNK["original_filename"]
        assert result["sources"][0]["page_number"] == 1
        assert result["sources"][0]["cited"] is True


def test_unmatched_question_still_uses_grounded_llm_fallback():
    with patch(
        "app.rag.qa_service.search_medical_chunks",
        return_value=[CHUNK],
    ), patch(
        "app.rag.qa_service.generate_answer",
        return_value="The report does not state the blood group. [Source 1]",
    ) as generate:
        result = answer_medical_question(None, 7, "What is my blood group?")

    generate.assert_called_once()
    assert "does not state the blood group" in result["answer"]
    assert result["sources"][0]["page_number"] == 1


DIAGNOSIS_CHUNK = {
    **CHUNK,
    "chunk_text": (
        "FICTIONAL SAMPLE REPORT. Patient Name: Aarav. "
        "Primary diagnosis: Type 2 diabetes mellitus. HbA1c: 7.2%."
    ),
}


def test_explicit_diagnosis_answers_from_fictional_document_with_citation():
    with patch(
        "app.rag.qa_service.search_medical_chunks",
        return_value=[DIAGNOSIS_CHUNK],
    ), patch(
        "app.rag.qa_service.generate_answer",
        side_effect=AssertionError("Explicit diagnosis must not use LLM fallback"),
    ):
        result = answer_medical_question(None, 7, "What disease does Aarav have?")

    assert "Type 2 diabetes mellitus" in result["answer"]
    assert "fictional/sample" in result["answer"]
    assert "fictional" in result["answer"]
    assert (
        "not a real patient fact" in result["answer"]
        or "not a real patient record" in result["answer"]
    )
    assert "[Source 1]" in result["answer"]
    assert result["sources"][0]["original_filename"] == DIAGNOSIS_CHUNK["original_filename"]
    assert result["sources"][0]["page_number"] == 1
    assert result["sources"][0]["document_id"] == DIAGNOSIS_CHUNK["document_id"]
    assert result["sources"][0]["cited"] is True


def test_hba1c_answers_from_explicit_label_with_citation():
    with patch(
        "app.rag.qa_service.search_medical_chunks",
        return_value=[DIAGNOSIS_CHUNK],
    ), patch(
        "app.rag.qa_service.generate_answer",
        side_effect=AssertionError("Explicit HbA1c must not use LLM fallback"),
    ):
        result = answer_medical_question(None, 7, "What is Aarav's HbA1c?")

    assert "7.2%" in result["answer"]
    assert "fictional/sample" in result["answer"]
    assert "[Source 1]" in result["answer"]
    assert result["sources"][0]["page_number"] == 1
    assert result["sources"][0]["cited"] is True


def test_absent_facts_use_grounded_llm_answer():
    chunk_without_diagnosis = {**CHUNK, "chunk_text": "Patient Name: Aarav. Pulse: 72 bpm."}
    for question in (
        "What disease does Aarav have?",
        "What is Aarav's HbA1c?",
    ):
        with patch(
            "app.rag.qa_service.search_medical_chunks",
            return_value=[chunk_without_diagnosis],
        ), patch(
            "app.rag.qa_service.generate_answer",
            return_value="The uploaded page does not state this information. [Source 1]",
        ) as generate:
            result = answer_medical_question(None, 7, question)

        generate.assert_called_once()
        assert "does not state this information" in result["answer"]
        assert result["sources"][0]["document_id"] == chunk_without_diagnosis["document_id"]


def test_only_cited_sources_are_returned_and_fictional_note_is_preserved():
    unused_chunk = {
        **CHUNK,
        "chunk_id": 102,
        "document_id": 21,
        "original_filename": "other_report.pdf",
        "page_number": 3,
        "chunk_text": "Follow-up: Review in 4 weeks.",
    }
    with patch(
        "app.rag.qa_service.search_medical_chunks",
        return_value=[CHUNK, unused_chunk],
    ), patch(
        "app.rag.qa_service.generate_answer",
        return_value="The report lists the blood pressure as 118/76 mmHg. [Source 1]",
    ):
        result = answer_medical_question(None, 7, "What is the recorded blood pressure?")

    assert len(result["sources"]) == 1
    assert result["sources"][0]["document_id"] == CHUNK["document_id"]
    assert result["sources"][0]["cited"] is True
    assert "fictional" in result["answer"]
    assert "not a real patient record" in result["answer"]


def test_uncited_non_numeric_model_answer_is_rejected_as_insufficient():
    with patch(
        "app.rag.qa_service.search_medical_chunks",
        return_value=[CHUNK],
    ), patch(
        "app.rag.qa_service.generate_answer",
        return_value="The report says Aarav experienced fatigue.",
    ):
        result = answer_medical_question(None, 7, "What symptom is noted?")

    assert result["sufficient_evidence"] is False
    assert result["sources"] == []
    assert "could not find sufficient relevant information" in result["answer"]


def test_numeric_claim_is_cited_to_the_chunk_that_contains_its_value():
    pulse_chunk = {
        **CHUNK,
        "chunk_text": "Pulse: 72 beats per minute.",
    }
    unrelated_chunk = {
        **CHUNK,
        "chunk_id": 103,
        "document_id": 22,
        "page_number": 3,
        "original_filename": "another_sample.pdf",
        "chunk_text": "Follow-up visit in 4 weeks.",
    }
    with patch(
        "app.rag.qa_service.search_medical_chunks",
        return_value=[pulse_chunk, unrelated_chunk],
    ), patch(
        "app.rag.qa_service.generate_answer",
        return_value="The pulse was 72 beats per minute. [Source 2]",
    ):
        result = answer_medical_question(None, 7, "What pulse was recorded?")

    assert "72 beats per minute" in result["answer"]
    assert "[Source 1]" in result["answer"]
    assert "[Source 2]" not in result["answer"]
    assert [source["chunk_id"] for source in result["sources"]] == [pulse_chunk["chunk_id"]]


def test_numeric_claim_missing_from_all_evidence_is_rejected():
    with patch(
        "app.rag.qa_service.search_medical_chunks",
        return_value=[CHUNK],
    ), patch(
        "app.rag.qa_service.generate_answer",
        return_value="The report records a pulse of 999 bpm. [Source 1]",
    ):
        result = answer_medical_question(None, 7, "What was the pulse?")

    assert result["sufficient_evidence"] is False
    assert result["sources"] == []
    assert "could not find sufficient relevant information" in result["answer"]


def test_contradictory_generated_comparison_is_removed_without_losing_value():
    report_chunk = {
        **DIAGNOSIS_CHUNK,
        "chunk_text": "HbA1c: 7.2%. Reference value: below 5.7%. Flag: High.",
    }
    with patch(
        "app.rag.qa_service.search_medical_chunks",
        return_value=[report_chunk],
    ), patch(
        "app.rag.qa_service.generate_answer",
        return_value=(
            "According to [Source 1], Aarav's HbA1c is 7.2%, "
            "which is below the normal range of 5.7%. [Source 1]"
        ),
    ):
        result = answer_medical_question(None, 7, "How was Aarav's HbA1c reported?")

    assert "7.2%" in result["answer"]
    assert "below the normal range" not in result["answer"]
    assert "According to ," not in result["answer"]
    assert "is." not in result["answer"]
    assert "[Source 1]" in result["answer"]
    assert result["sufficient_evidence"] is True


def test_patient_history_summary_covers_every_report_page_when_model_omits_citations():
    chunks = [
        {"chunk_id": 1, "document_id": 20, "original_filename": "report_a.pdf", "page_number": 1, "chunk_text": "Documented history on report A, page one."},
        {"chunk_id": 2, "document_id": 20, "original_filename": "report_a.pdf", "page_number": 2, "chunk_text": "Documented history on report A, page two."},
        {"chunk_id": 3, "document_id": 21, "original_filename": "report_b.pdf", "page_number": 1, "chunk_text": "Documented history on report B, page one."},
    ]
    with patch(
        "app.rag.qa_service.generate_answer",
        return_value="The records contain some history.",
    ):
        result = answer_patient_history_summary(
            "Summarize my medical history from all uploaded reports", chunks
        )

    assert result["sufficient_evidence"] is True
    assert {(source["document_id"], source["page_number"]) for source in result["sources"]} == {
        (20, 1), (20, 2), (21, 1)
    }
    assert all(f"[Source {index}]" in result["answer"] for index in (1, 2, 3))
    assert "Documented history on report B, page one." in result["answer"]


def test_patient_history_summary_uses_only_supplied_patient_evidence():
    result = answer_patient_history_summary(
        "Summarize my medical history from all uploaded reports", []
    )
    assert result["sufficient_evidence"] is False
    assert result["sources"] == []


def test_patient_history_summary_fallback_extracts_only_explicit_medical_facts():
    chunk = {
        "chunk_id": 8,
        "document_id": 22,
        "original_filename": "report.pdf",
        "page_number": 3,
        "chunk_text": "Diagnosis: Type 2 diabetes mellitus. Allergy: Penicillin.",
    }
    with patch(
        "app.rag.qa_service.generate_answer",
        return_value="No citation was returned.",
    ):
        result = answer_patient_history_summary("Summarize my medical history", [chunk])

    assert result["sufficient_evidence"] is True
    assert "Diagnosis: Type 2 diabetes mellitus" in result["answer"]
    assert "Allergy: Penicillin" in result["answer"]
    assert "[Source 1]" in result["answer"]
    assert result["sources"][0]["original_filename"] == "report.pdf"
    assert result["sources"][0]["document_id"] == 22
    assert result["sources"][0]["page_number"] == 3


if __name__ == "__main__":
    test_labelled_facts_are_returned_without_llm_guessing()
    test_unmatched_question_still_uses_grounded_llm_fallback()
    test_explicit_diagnosis_answers_from_fictional_document_with_citation()
    test_hba1c_answers_from_explicit_label_with_citation()
    test_absent_facts_use_grounded_llm_answer()
    test_only_cited_sources_are_returned_and_fictional_note_is_preserved()
    test_uncited_non_numeric_model_answer_is_rejected_as_insufficient()
    test_numeric_claim_is_cited_to_the_chunk_that_contains_its_value()
    test_numeric_claim_missing_from_all_evidence_is_rejected()
    test_contradictory_generated_comparison_is_removed_without_losing_value()
    test_patient_history_summary_covers_every_report_page_when_model_omits_citations()
    test_patient_history_summary_uses_only_supplied_patient_evidence()
    test_patient_history_summary_fallback_extracts_only_explicit_medical_facts()
    print("PASS: Labelled medical facts are returned with source citations.")
    print("PASS: Unmatched questions retain the grounded LLM fallback.")
    print("PASS: Explicit fictional diagnosis and HbA1c facts retain citations.")
    print("PASS: Absent diagnosis/HbA1c questions use grounded evidence context.")
    print("PASS: Only cited sources are returned and fictional sources are disclosed.")
    print("PASS: Uncited factual output without verifiable values is rejected.")
    print("PASS: Numeric facts cite supporting chunks or are rejected.")
    print("PASS: Contradictory numeric comparisons are removed while cited values remain.")
    print("PASS: Summary fallback covers every supplied report/page with source citations.")
    print("PASS: Summary fallback reports only explicitly extracted medical facts.")
