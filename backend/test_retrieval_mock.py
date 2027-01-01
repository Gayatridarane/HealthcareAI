from types import SimpleNamespace as S
from unittest.mock import patch

from app.rag.embedding_service import EMBEDDING_IDENTITY
from app.rag.retrieval_service import search_medical_chunks

embedding = [1.0] + [0.0] * 767

chunk = S(
    id=101,
    document_id=20,
    page_id=30,
    chunk_text="Patient prescribed Metformin 500mg daily.",
    embedding=embedding,
    embedding_model=EMBEDDING_IDENTITY,
)

page = S(id=30, page_number=1)

document = S(
    id=20,
    patient_id=7,
    original_filename="synthetic_report.pdf"
)

records = [(chunk, page, document)]


class FakeQuery:
    def __init__(self):
        self.filters = []

    def join(self, *args, **kwargs):
        return self

    def filter(self, *conditions):
        self.filters.extend(conditions)
        return self

    def all(self):
        return records


class FakeDB:
    def __init__(self):
        self.query_object = FakeQuery()

    def query(self, *args):
        return self.query_object


db = FakeDB()

with patch(
    "app.rag.retrieval_service.generate_embedding",
    return_value=embedding
), patch(
    "app.rag.retrieval_service.expand_search_query",
    return_value=None,
):
    results = search_medical_chunks(
        db=db,
        patient_id=7,
        question="What is my Metformin 500mg dosage?"
    )

assert len(results) == 1
assert results[0]["document_id"] == 20
assert results[0]["retrieval_method"] == "hybrid"
assert results[0]["similarity_score"] == 1.0

filter_sql = [
    str(condition.compile(compile_kwargs={"literal_binds": True}))
    for condition in db.query_object.filters
]

assert any("patient_id = 7" in sql for sql in filter_sql)

print("PASS: Synthetic retrieval returned the expected chunk.")
print("PASS: Semantic similarity calculated correctly.")
print("PASS: Hybrid retrieval metadata generated.")
print("PASS: Patient isolation filter applied.")
print("Retrieved source:", results[0]["original_filename"])
print("Hybrid score:", results[0]["hybrid_score"])


# Test patient isolation when document_id is supplied.

db2 = FakeDB()

with patch(
    "app.rag.retrieval_service.generate_embedding",
    return_value=embedding
), patch(
    "app.rag.retrieval_service.expand_search_query",
    return_value=None,
):
    search_medical_chunks(
        db=db2,
        patient_id=8,
        question="What is my Metformin dosage?",
        document_id=20
    )

security_filters = [
    str(condition.compile(compile_kwargs={"literal_binds": True}))
    for condition in db2.query_object.filters
]

assert any("patient_id = 8" in sql for sql in security_filters)
assert any("medical_documents.id = 20" in sql for sql in security_filters)

print("PASS: Patient isolation remains applied with document filtering.")
print("PASS: Both patient_id and document_id filters are present.")


# Query expansion can add a semantically relevant chunk while retaining
# candidates retrieved by the original question.
expanded_vector = [0.0, 1.0] + [0.0] * 766
original_low_vector = [0.4, 0.0, (1 - 0.4**2) ** 0.5] + [0.0] * 765
expanded_records = [
    (
        S(id=201, document_id=31, page_id=41, chunk_text="Aarav clinic registration details.", embedding=original_low_vector, embedding_model=EMBEDDING_IDENTITY),
        S(id=41, page_number=1),
        S(id=31, patient_id=7, original_filename="patient_report.pdf"),
    ),
    (
        S(id=202, document_id=31, page_id=42, chunk_text="Reason for visit: reported symptoms and complaints.", embedding=expanded_vector, embedding_model=EMBEDDING_IDENTITY),
        S(id=42, page_number=1),
        S(id=31, patient_id=7, original_filename="patient_report.pdf"),
    ),
]


class ExpandedQuery:
    def query(self, *args):
        return self

    def join(self, *args, **kwargs):
        return self

    def filter(self, *conditions):
        return self

    def all(self):
        return expanded_records


with patch(
    "app.rag.retrieval_service.generate_embedding",
    side_effect=[embedding, expanded_vector],
), patch(
    "app.rag.retrieval_service.expand_search_query",
    return_value="Aarav symptoms and complaints",
):
    expanded_results = search_medical_chunks(
        db=ExpandedQuery(),
        patient_id=7,
        question="What has been bothering Aarav?",
        top_k=5,
    )

assert {result["chunk_id"] for result in expanded_results} == {201, 202}
assert any("symptoms" in result["chunk_text"] for result in expanded_results)
print("PASS: Query expansion merges candidates without dropping original-query results.")

