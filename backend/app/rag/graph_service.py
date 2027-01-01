import re
import logging
from typing import Any

import networkx as nx
from sqlalchemy.orm import Session

from app.models import DocumentChunk, DocumentPage, MedicalDocument

logger = logging.getLogger(__name__)


# These patterns deliberately require an explicit report label or an explicit
# clinical relation. They do not infer diagnoses, drugs, allergies, or values.
_FACT_PATTERNS = (
    (
        "measurement",
        "blood pressure",
        re.compile(r"\b(?:blood\s+pressure|bp)\s*[:=]\s*(\d{2,3}\s*/\s*\d{2,3}(?:\s*mm\s*hg)?)", re.I),
    ),
    (
        "measurement",
        "blood sugar",
        re.compile(r"\b(?:fasting\s+)?(?:blood\s+sugar|blood\s+glucose|glucose)\s*[:=]\s*(\d+(?:\.\d+)?\s*(?:mg\s*/\s*d[lL]|mmol\s*/\s*l))", re.I),
    ),
    (
        "measurement",
        "haemoglobin",
        re.compile(r"\b(?:haemoglobin|hemoglobin|hgb)\s*[:=]\s*(\d+(?:\.\d+)?\s*(?:g\s*/\s*d[lL]))", re.I),
    ),
    (
        "measurement",
        "hba1c",
        re.compile(r"\b(?:hba1c|a1c|glycated\s+ha?emoglobin)\s*[:=]\s*(\d+(?:\.\d+)?\s*%?)", re.I),
    ),
)

_NONE_VALUES = {"none", "nil", "n/a", "not listed", "no known allergies", "unknown"}
_FIELD_BOUNDARY = re.compile(
    r"\s+(?=(?:medications?|medicines?|drugs?|allerg(?:y|ies)|"
    r"diagnos(?:is|ed)?|condition|prescription)\s*[:=])",
    re.I,
)


def _clean_value(value: str) -> str:
    value = _FIELD_BOUNDARY.split(value, maxsplit=1)[0]
    return re.sub(r"\s+", " ", value).strip(" \t,;:-")[:120]


def extract_medical_entities(text: str) -> list[dict[str, str]]:
    """Extract only labelled values and explicit relations from one chunk."""
    entities: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(entity_type: str, name: str, evidence: str) -> None:
        name = _clean_value(name)
        if not name or name.lower() in _NONE_VALUES:
            return
        key = (entity_type, name.casefold())
        if key not in seen:
            seen.add(key)
            entities.append({
                "entity_type": entity_type,
                "name": name,
                "evidence_text": re.sub(r"\s+", " ", evidence).strip(),
            })

    for entity_type, name, pattern in _FACT_PATTERNS:
        for match in pattern.finditer(text or ""):
            add(entity_type, name, match.group(0))

    medication_patterns = (
        re.compile(r"\b(?:medications?|medicines?|drugs?)\s*[:=]\s*([^.;\n]+)", re.I),
        re.compile(r"\b(?:prescribed|taking|takes|started on)\s+([A-Za-z][A-Za-z0-9-]*(?:\s+\d+(?:\.\d+)?\s*(?:mg|mcg|ug|g|ml|mL))?)", re.I),
    )
    for index, pattern in enumerate(medication_patterns):
        for match in pattern.finditer(text or ""):
            value = _clean_value(match.group(1))
            if value.lower() in _NONE_VALUES:
                continue
            add("medicine", value, match.group(0))
            if index == 1:
                add("prescription", value, match.group(0))

    allergy_pattern = re.compile(
        r"\b(?:allerg(?:y|ies)(?:\s+to)?|allergic\s+to)\s*[:=]?\s*([^.;\n]+)",
        re.I,
    )
    for match in allergy_pattern.finditer(text or ""):
        add("allergy", match.group(1), match.group(0))

    disease_patterns = (
        re.compile(r"\bdiagnosed\s+with\s+([^.;\n]+)", re.I),
        re.compile(r"\b(?:diagnosis(?:\s+of)?|disease|condition)\s*[:=]\s*([^.;\n]+)", re.I),
    )
    for pattern in disease_patterns:
        for match in pattern.finditer(text or ""):
            add("disease", match.group(1), match.group(0))

    return entities


def build_patient_graph(records: list[tuple[Any, Any, Any]], patient_id: int) -> nx.MultiDiGraph:
    """Map a patient-scoped set of saved chunks into a traceable graph."""
    graph = nx.MultiDiGraph(patient_id=patient_id)
    patient_node = f"patient:{patient_id}"
    graph.add_node(patient_node, node_type="patient", patient_id=patient_id)

    relation_by_type = {
        "disease": "has_disease",
        "medicine": "takes_medicine",
        "prescription": "has_prescription",
        "allergy": "has_allergy",
        "measurement": "has_measurement",
    }

    for chunk, page, document in records:
        report_node = f"report:{document.id}"
        page_node = f"page:{page.id}"
        chunk_node = f"chunk:{chunk.id}"
        graph.add_node(
            report_node,
            node_type="report",
            document_id=document.id,
            filename=document.original_filename,
        )
        graph.add_node(
            page_node,
            node_type="page",
            document_id=document.id,
            page_id=page.id,
            page_number=page.page_number,
        )
        graph.add_node(
            chunk_node,
            node_type="chunk",
            chunk_id=chunk.id,
            document_id=document.id,
            filename=document.original_filename,
            page_id=page.id,
            page_number=page.page_number,
            chunk_text=chunk.chunk_text or "",
        )
        graph.add_edge(patient_node, report_node, relation="owns_report")
        graph.add_edge(
            report_node, page_node, relation="has_page",
            document_id=document.id, page_number=page.page_number,
        )
        graph.add_edge(
            page_node, chunk_node, relation="contains_chunk",
            document_id=document.id, page_number=page.page_number,
        )

        for entity in extract_medical_entities(chunk.chunk_text or ""):
            entity_key = f"entity:{entity['entity_type']}:{entity['name'].casefold()}"
            graph.add_node(
                entity_key,
                node_type="medical_entity",
                entity_type=entity["entity_type"],
                name=entity["name"],
            )
            source = {
                "document_id": document.id,
                "filename": document.original_filename,
                "page_id": page.id,
                "page_number": page.page_number,
                "chunk_id": chunk.id,
                "evidence_text": entity["evidence_text"],
            }
            graph.add_edge(
                patient_node, entity_key,
                relation=relation_by_type[entity["entity_type"]], **source,
            )
            graph.add_edge(
                report_node, entity_key, relation="reports", **source,
            )
            graph.add_edge(
                chunk_node, entity_key, relation="mentions", **source,
            )

    return graph


def _intent_matches(question: str, entity_type: str, entity_name: str) -> bool:
    query = question.casefold()
    name = entity_name.casefold()

    if re.search(r"\b(?:blood\s+pressure|bp)\b", query):
        return entity_type == "measurement" and name == "blood pressure"
    if re.search(r"\b(?:blood\s+sugar|blood\s+glucose|glucose)\b", query):
        return entity_type == "measurement" and name == "blood sugar"
    if re.search(r"\b(?:haemoglobin|hemoglobin|hgb)\b", query):
        return entity_type == "measurement" and name == "haemoglobin"
    if re.search(r"\b(?:hba1c|a1c|glycated\s+ha?emoglobin)\b", query):
        return entity_type == "measurement" and name == "hba1c"
    if re.search(r"\b(?:medicine|medication|drug|prescription|tablet)\w*\b", query):
        return entity_type in {"medicine", "prescription"}
    if re.search(r"\ballerg\w*\b", query):
        return entity_type == "allergy"
    if re.search(r"\b(?:disease|condition|diagnos\w*|illness)\b", query):
        return entity_type == "disease"
    if re.search(r"\bblood\s+(?:group|type)\b", query):
        return entity_type == "measurement" and name == "blood group"

    query_tokens = set(re.findall(r"[a-z0-9]+", query))
    name_tokens = set(re.findall(r"[a-z0-9]+", name))
    return len(query_tokens.intersection(name_tokens)) >= 2


def search_patient_graph_chunks(
    db: Session,
    patient_id: int,
    question: str,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Retrieve graph-linked evidence, always scoped to one patient."""
    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")
    if top_k < 1 or top_k > 10:
        raise ValueError("top_k must be between 1 and 10.")

    records = (
        db.query(DocumentChunk, DocumentPage, MedicalDocument)
        .join(DocumentPage, DocumentChunk.page_id == DocumentPage.id)
        .join(MedicalDocument, DocumentChunk.document_id == MedicalDocument.id)
        .filter(MedicalDocument.patient_id == patient_id)
        .all()
    )
    graph = build_patient_graph(records, patient_id)

    matched: dict[int, dict[str, Any]] = {}
    for node, attrs in graph.nodes(data=True):
        if attrs.get("node_type") != "medical_entity":
            continue
        if not _intent_matches(question, attrs["entity_type"], attrs["name"]):
            continue

        for chunk_node in graph.predecessors(node):
            chunk_attrs = graph.nodes[chunk_node]
            if chunk_attrs.get("node_type") != "chunk":
                continue
            chunk_id = chunk_attrs["chunk_id"]
            item = matched.setdefault(chunk_id, {
                "chunk_id": chunk_id,
                "document_id": chunk_attrs["document_id"],
                "original_filename": chunk_attrs["filename"],
                "page_id": chunk_attrs["page_id"],
                "page_number": chunk_attrs["page_number"],
                "chunk_text": chunk_attrs["chunk_text"],
                "similarity_score": 0.0,
                "keyword_score": 0.0,
                "hybrid_score": 0.5,
                "graph_score": 1.0,
                "retrieval_method": "graph",
                "graph_entities": [],
            })
            entity_label = f"{attrs['entity_type']}: {attrs['name']}"
            if entity_label not in item["graph_entities"]:
                item["graph_entities"].append(entity_label)

    results = sorted(
        matched.values(),
        key=lambda item: (item["document_id"], item["page_number"], item["chunk_id"]),
    )[:top_k]
    logger.info(
        "Graph retrieval: patient_chunks=%d graph_entities=%d matched_chunks=%d",
        len(records),
        sum(1 for _node, attrs in graph.nodes(data=True) if attrs.get("node_type") == "medical_entity"),
        len(results),
    )
    return results


def merge_graph_and_hybrid_chunks(
    graph_chunks: list[dict[str, Any]],
    hybrid_chunks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Use semantic/hybrid evidence for general sections and add graph matches."""
    merged: dict[int, dict[str, Any]] = {}
    ordered_ids: list[int] = []

    for chunk in hybrid_chunks:
        chunk_id = chunk["chunk_id"]
        if chunk_id not in merged:
            merged[chunk_id] = dict(chunk)
            ordered_ids.append(chunk_id)

    for chunk in graph_chunks:
        chunk_id = chunk["chunk_id"]
        if chunk_id in merged:
            merged[chunk_id]["graph_entities"] = chunk.get("graph_entities", [])
            merged[chunk_id]["graph_score"] = chunk.get("graph_score", 0.0)
        else:
            merged[chunk_id] = dict(chunk)
            ordered_ids.append(chunk_id)

    return [merged[chunk_id] for chunk_id in ordered_ids]
