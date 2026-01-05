"""
Upload routes - CSV upload (FastAPI).
Stores chunks into PostgreSQL (pgvector).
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
from app.crud import insert_document

logger = logging.getLogger("fintax")

router = APIRouter(prefix="/upload", tags=["Upload"])

ALLOWED_EXTENSIONS = {".csv"}
UPLOAD_DIR = "uploads"


def allowed_file(filename: str) -> bool:
    return os.path.splitext(filename.lower())[1] in ALLOWED_EXTENSIONS


def ingest_cleaned_csv(
    csv_file_path: str,
    db: Session,
    embedding_model
) -> Dict[str, Any]:
    """
    Ingest cleaned CSV file into PostgreSQL (pgvector).
    CSV should have columns: remaining, notice_type, assessment_year, section, original_filename, processed_at
    """
    if not os.path.exists(csv_file_path):
        raise FileNotFoundError(f"CSV file not found: {csv_file_path}")

    logger.info("📥 Starting CSV ingestion: %s", csv_file_path)

    row_count = 0

    try:
        with open(csv_file_path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)

            for idx, row in enumerate(reader, start=1):
                content = (row.get("remaining") or "").strip()
                if not content:
                    continue

                embedding = embedding_model.encode(content).tolist()

                original_filename = row.get("original_filename", "")
                insert_document(
                    db=db,
                    content=content,
                    embedding=embedding,
                    metadata={
                        "notice_type": row.get("notice_type", ""),
                        "assessment_year": row.get("assessment_year", ""),
                        "section": row.get("section", ""),
                        "original_filename": original_filename,
                        "processed_at": row.get("processed_at", ""),
                        "source": "csv_ingestion",
                        "source_name": original_filename or f"csv_row_{idx}",
                        "row_number": idx,
                        "file_type": "csv",
                    }
                )

                row_count += 1

                if row_count % 50 == 0:
                    logger.info("➕ Inserted %d rows", row_count)

        db.commit()

        logger.info(
            "✅ CSV ingestion complete: %d rows indexed",
            row_count
        )

        return {
            "status": "success",
            "rows": row_count,
            "csv": os.path.basename(csv_file_path),
            "ingested_at": datetime.utcnow().isoformat() + "Z",
        }

    except Exception:
        db.rollback()
        raise


@router.post("/csv")
def upload_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """
    Upload cleaned CSV → extract rows → embed → store in PostgreSQL
    CSV should have columns: remaining, notice_type, assessment_year, section, original_filename, processed_at
    """
    from sentence_transformers import SentenceTransformer
    embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file selected")

    if not allowed_file(file.filename):
        raise HTTPException(
            status_code=400,
            detail="Invalid file type. Only CSV files are allowed"
        )

    os.makedirs(UPLOAD_DIR, exist_ok=True)

    file_id = str(uuid.uuid4())
    file_path = os.path.join(UPLOAD_DIR, f"{file_id}_{file.filename}")

    try:
        # Save file
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Process CSV
        result = ingest_cleaned_csv(
            csv_file_path=file_path,
            db=db,
            embedding_model=embedding_model
        )

        logger.info("Uploaded %s with %d rows", file.filename, result["rows"])

        return {
            "success": True,
            "filename": file.filename,
            "rows_inserted": result["rows"],
            "ingested_at": result["ingested_at"]
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Upload failed")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        file.file.close()
        # Clean up uploaded file
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except:
                pass
