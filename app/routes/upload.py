"""
Upload routes - CSV upload (FastAPI).
Stores chunks into PostgreSQL (pgvector).
Supports both S3 auto-ingestion and manual file upload.
"""

from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from sqlalchemy.orm import Session
import logging
import os
import shutil
import uuid
import csv
from datetime import datetime
from typing import Dict, Any

from app.database import get_db
from app.crud import (
    insert_document,
    create_ingestion_run,
    mark_ingestion_success,
    mark_ingestion_failed,
)
from app.s3_utils import fetch_csvs_from_s3, cleanup_temp_files

logger = logging.getLogger("fintax")

router = APIRouter(prefix="/upload", tags=["Upload"])

ALLOWED_EXTENSIONS = {".csv"}
UPLOAD_DIR = "uploads"


def allowed_file(filename: str) -> bool:
    return os.path.splitext(filename.lower())[1] in ALLOWED_EXTENSIONS


# ============================================================
# CSV INGESTION LOGIC
# ============================================================

def ingest_cleaned_csv(
    csv_file_path: str,
    db: Session,
    embedding_model,
    source_file_name: str = None
) -> Dict[str, Any]:

    if not os.path.exists(csv_file_path):
        raise FileNotFoundError(f"CSV file not found: {csv_file_path}")

    if source_file_name is None:
        source_file_name = os.path.basename(csv_file_path)

    logger.info("📥 Starting CSV ingestion: %s", source_file_name)

    row_count = 0

    try:
        with open(csv_file_path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)

            for idx, row in enumerate(reader, start=1):
                content = (row.get("remaining") or "").strip()
                if not content:
                    continue

                embedding = embedding_model.encode(content).tolist()

                insert_document(
                    db=db,
                    content=content,
                    embedding=embedding,
                    metadata={
                        "notice_type": row.get("notice_type", ""),
                        "assessment_year": row.get("assessment_year", ""),
                        "section": row.get("section", ""),
                        "original_filename": row.get("original_filename", ""),
                        "processed_at": row.get("processed_at", ""),
                        "source": "csv_ingestion",
                        "source_name": source_file_name,
                        "row_number": idx,
                        "file_type": "csv",
                        "csv_source_file": source_file_name,
                    }
                )

                row_count += 1

        db.commit()

        logger.info("✅ CSV ingestion complete: %d rows", row_count)

        return {
            "status": "success",
            "rows": row_count,
            "csv": source_file_name,
            "ingested_at": datetime.utcnow().isoformat() + "Z",
        }

    except Exception:
        db.rollback()
        raise


# ============================================================
# S3 AUTO INGESTION
# ============================================================

@router.post("/csv")
def upload_csv_from_s3(db: Session = Depends(get_db)):

    from sentence_transformers import SentenceTransformer
    embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    embedding_dim = embedding_model.get_sentence_embedding_dimension()

    bucket = os.getenv("S3_BUCKET_NAME", "llm-project-dev")
    prefix = os.getenv("S3_CSV_PREFIX", "csv/")

    # 🔹 Create run (filename updated later)
    run = create_ingestion_run(
        db=db,
        source_type="s3",
        csv_filename="pending",
        embedding_model="all-MiniLM-L6-v2",
        embedding_dim=embedding_dim,
        metadata={
            "bucket": bucket,
            "prefix": prefix,
            "trigger": "api"
        }
    )

    csv_files = []

    try:
        logger.info("🚀 Starting S3 CSV ingestion...")

        csv_files, file_count = fetch_csvs_from_s3()

        if file_count == 0:
            return {
                "success": True,
                "files_processed": 0,
                "rows_inserted": 0
            }

        # ✅ update filename properly
        run.csv_filename = os.path.basename(csv_files[0])
        db.commit()

        total_rows = 0
        processed_files = []

        for csv_path in csv_files:
            s3_filename = os.path.basename(csv_path)

            result = ingest_cleaned_csv(
                csv_file_path=csv_path,
                db=db,
                embedding_model=embedding_model,
                source_file_name=s3_filename
            )

            total_rows += result["rows"]
            processed_files.append({
                "filename": s3_filename,
                "rows": result["rows"]
            })

        mark_ingestion_success(
            db=db,
            run_id=run.id,
            files_processed=len(processed_files),
            rows_processed=total_rows
        )

        logger.info(
            "📊 Run %s | file=%s | rows=%s",
            run.id, run.csv_filename, total_rows
        )

        return {
            "success": True,
            "run_id": run.id,
            "files_processed": len(processed_files),
            "rows_inserted": total_rows,
            "files": processed_files
        }

    except Exception as e:
        mark_ingestion_failed(db=db, run_id=run.id, error_message=str(e))
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if csv_files:
            cleanup_temp_files(csv_files)


# ============================================================
# MANUAL CSV UPLOAD
# ============================================================

@router.post("/csv/manual")
def upload_csv_manual(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):

    from sentence_transformers import SentenceTransformer
    embedding_model = SentenceTransformer("all-MiniLM-L6-v2")

    if not file.filename:
        raise HTTPException(status_code=400, detail="No file selected")

    if not allowed_file(file.filename):
        raise HTTPException(status_code=400, detail="Only CSV allowed")

    run = create_ingestion_run(
        db=db,
        source_type="manual",
        csv_filename=file.filename,
        embedding_model="all-MiniLM-L6-v2",
        embedding_dim=384,
        metadata={"trigger": "manual"}
    )

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    file_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}_{file.filename}")

    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        result = ingest_cleaned_csv(
            csv_file_path=file_path,
            db=db,
            embedding_model=embedding_model,
            source_file_name=file.filename
        )

        mark_ingestion_success(
            db=db,
            run_id=run.id,
            files_processed=1,
            rows_inserted=result["rows"]
        )

        return {
            "success": True,
            "filename": file.filename,
            "rows_inserted": result["rows"],
            "run_id": run.id
        }

    except Exception as e:
        mark_ingestion_failed(db=db, run_id=run.id, error_message=str(e))
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        file.file.close()
        if os.path.exists(file_path):
            os.remove(file_path)
