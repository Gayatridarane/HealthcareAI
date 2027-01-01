"""One-time, read-only-from-local migration helper for online free-tier stack.

Copies data from local MySQL + local ``uploads/`` into:
- Target TiDB Cloud Starter (MySQL-compatible, TLS)
- Target private S3-compatible bucket (Backblaze B2)
- Regenerates 768-d chunk embeddings on the TARGET copy using Cloudflare
  Workers AI (``@cf/baai/bge-base-en-v1.5``).

SAFETY GUARANTEES:
- NEVER modifies or deletes the local database or local uploaded PDFs.
- Refuses to run unless ``--confirm-target`` is explicitly passed.
- Refuses to run if target DB host matches source DB host (safety guard).
- Supports ``--dry-run`` to verify counts and connectivity without writing.

Required environment variables:
  Source (read-only): existing local DB_* vars in .env
  Target DB:
    TARGET_DB_HOST, TARGET_DB_PORT, TARGET_DB_USER, TARGET_DB_PASSWORD, TARGET_DB_NAME
    TARGET_DB_SSL_REQUIRED=true (default true)
    TARGET_DB_SSL_CA (optional)
  Target Storage (Backblaze B2 S3):
    S3_ENDPOINT_URL, S3_BUCKET, S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY, S3_REGION
  Target AI (Cloudflare Workers AI):
    CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN, CLOUDFLARE_EMBED_MODEL
"""

from __future__ import annotations

import argparse
import os
import ssl
import sys
from pathlib import Path

import requests
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.adapters.storage import LocalStorageAdapter, S3StorageAdapter  # noqa: E402
from app.config import (  # noqa: E402
    BASE_DIR,
    CLOUDFLARE_ACCOUNT_ID,
    CLOUDFLARE_API_TOKEN,
    CLOUDFLARE_EMBED_MODEL,
    DB_HOST,
    DB_NAME,
    DB_PASSWORD,
    DB_PORT,
    DB_USER,
    S3_ACCESS_KEY_ID,
    S3_BUCKET,
    S3_ENDPOINT_URL,
    S3_REGION,
    S3_SECRET_ACCESS_KEY,
)
from app.database import Base  # noqa: E402
from app.models import (  # noqa: E402
    DoctorPatientConsent,
    DocumentChunk,
    DocumentPage,
    MedicalDocument,
    User,
)
from app.services.chunking_service import EXPECTED_EMBEDDING_DIM, is_valid_embedding  # noqa: E402


def _make_target_engine():
    host = os.getenv("TARGET_DB_HOST", "").strip()
    port = int(os.getenv("TARGET_DB_PORT", "4000"))
    user = os.getenv("TARGET_DB_USER", "").strip()
    password = os.getenv("TARGET_DB_PASSWORD", "")
    name = os.getenv("TARGET_DB_NAME", "").strip()
    ssl_required = os.getenv("TARGET_DB_SSL_REQUIRED", "true").strip().lower() in {
        "1", "true", "yes"
    }
    ssl_ca = os.getenv("TARGET_DB_SSL_CA", "").strip()

    if not all([host, user, name]):
        raise RuntimeError(
            "Missing target DB env vars: TARGET_DB_HOST, TARGET_DB_USER, TARGET_DB_NAME"
        )
    if host.lower() == DB_HOST.lower() and name.lower() == DB_NAME.lower():
        raise RuntimeError(
            "Safety stop: TARGET_DB matches source DB. Aborting to protect local data."
        )

    url = URL.create(
        drivername="mysql+pymysql",
        username=user,
        password=password,
        host=host,
        port=port,
        database=name,
    )
    connect_args = {}
    if ssl_ca:
        connect_args["ssl"] = ssl.create_default_context(cafile=ssl_ca)
    elif ssl_required:
        connect_args["ssl"] = ssl.create_default_context()

    return create_engine(url, pool_pre_ping=True, connect_args=connect_args)


def _cloudflare_embed(text_value: str) -> list[float]:
    if not CLOUDFLARE_ACCOUNT_ID or not CLOUDFLARE_API_TOKEN:
        raise RuntimeError("Missing CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN")

    endpoint = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{CLOUDFLARE_ACCOUNT_ID}/ai/run/{CLOUDFLARE_EMBED_MODEL}"
    )
    payload: dict = {"text": [text_value]}
    if "bge-" in CLOUDFLARE_EMBED_MODEL.lower():
        payload["pooling"] = "cls"

    resp = requests.post(
        endpoint,
        headers={
            "Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=120,
    )
    resp.raise_for_status()
    body = resp.json()
    vec = ((body.get("result") or {}).get("data") or [None])[0]
    if not is_valid_embedding(vec, EXPECTED_EMBEDDING_DIM):
        raise RuntimeError(f"Invalid {EXPECTED_EMBEDDING_DIM}-d embedding returned.")
    return vec


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only local -> cloud migration helper")
    parser.add_argument("--dry-run", action="store_true", help="Report counts only; write nothing.")
    parser.add_argument(
        "--confirm-target",
        action="store_true",
        help="Required flag to write to target TiDB, Backblaze B2, and regenerate embeddings.",
    )
    args = parser.parse_args()

    if not args.dry_run and not args.confirm_target:
        print("Refusing to write without --confirm-target (use --dry-run to inspect first).")
        return 1

    src_url = URL.create(
        drivername="mysql+pymysql",
        username=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
    )
    src_engine = create_engine(src_url, pool_pre_ping=True)
    SrcSession = sessionmaker(bind=src_engine)
    local_storage = LocalStorageAdapter(base_dir=BASE_DIR)

    with SrcSession() as sdb:
        users = sdb.query(User).order_by(User.id).all()
        docs = sdb.query(MedicalDocument).order_by(MedicalDocument.id).all()
        pages = sdb.query(DocumentPage).order_by(DocumentPage.id).all()
        chunks = sdb.query(DocumentChunk).order_by(DocumentChunk.id).all()
        consents = sdb.query(DoctorPatientConsent).order_by(DoctorPatientConsent.id).all()

    print(
        f"SOURCE_COUNTS: users={len(users)}, docs={len(docs)}, "
        f"pages={len(pages)}, chunks={len(chunks)}, consents={len(consents)}"
    )

    missing_files = [d.id for d in docs if not local_storage.exists(d.file_path)]
    print(f"LOCAL_PDFS_MISSING: {missing_files}")

    if args.dry_run:
        print("DRY_RUN complete. Zero writes performed.")
        return 0

    tgt_engine = _make_target_engine()
    with tgt_engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    Base.metadata.create_all(bind=tgt_engine)
    TgtSession = sessionmaker(bind=tgt_engine)

    s3 = S3StorageAdapter(
        endpoint_url=S3_ENDPOINT_URL,
        bucket=S3_BUCKET,
        access_key_id=S3_ACCESS_KEY_ID,
        secret_access_key=S3_SECRET_ACCESS_KEY,
        region=S3_REGION,
    )

    # Upload PDFs first (non-destructive; never touches local files)
    uploaded = 0
    for d in docs:
        if not local_storage.exists(d.file_path):
            print(f"SKIP_MISSING_PDF: doc_id={d.id}")
            continue
        if not s3.exists(d.file_path):
            s3.save_pdf_bytes(d.file_path, local_storage.read_pdf_bytes(d.file_path))
            uploaded += 1
    print(f"PDFS_UPLOADED_TO_S3: {uploaded}")

    # Copy rows preserving original IDs + regenerate embeddings ONLY on target copy
    with TgtSession() as tdb:
        for u in users:
            tdb.merge(User(
                id=u.id, full_name=u.full_name, email=u.email, phone=u.phone,
                date_of_birth=u.date_of_birth, gender=u.gender, role=u.role,
                hashed_password=u.hashed_password, is_active=u.is_active,
                created_at=u.created_at,
            ))
        tdb.flush()

        for d in docs:
            tdb.merge(MedicalDocument(
                id=d.id, patient_id=d.patient_id, original_filename=d.original_filename,
                stored_filename=d.stored_filename, file_path=d.file_path.replace("\\", "/"),
                file_type=d.file_type, processing_status=d.processing_status,
                upload_date=d.upload_date,
            ))
        tdb.flush()

        for p in pages:
            tdb.merge(DocumentPage(
                id=p.id, document_id=p.document_id, page_number=p.page_number,
                extracted_text=p.extracted_text, created_at=p.created_at,
            ))
        tdb.flush()

        for c in consents:
            tdb.merge(DoctorPatientConsent(
                id=c.id, doctor_id=c.doctor_id, patient_id=c.patient_id,
                is_active=c.is_active, granted_at=c.granted_at, revoked_at=c.revoked_at,
            ))
        tdb.flush()

        reembedded = 0
        for ch in chunks:
            new_vec = _cloudflare_embed(ch.chunk_text)
            tdb.merge(DocumentChunk(
                id=ch.id, document_id=ch.document_id, page_id=ch.page_id,
                chunk_index=ch.chunk_index, chunk_text=ch.chunk_text,
                created_at=ch.created_at, embedding=new_vec,
            ))
            reembedded += 1
        tdb.commit()

    print(f"MIGRATION_COMPLETE: chunks_reembedded={reembedded} using {CLOUDFLARE_EMBED_MODEL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
