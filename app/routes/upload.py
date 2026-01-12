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
from app.crud import insert_document
from app.s3_utils import fetch_csvs_from_s3, cleanup_temp_files

logger = logging.getLogger("fintax")

router = APIRouter(prefix="/upload", tags=["Upload"])

ALLOWED_EXTENSIONS = {".csv"}
UPLOAD_DIR = "uploads"


def allowed_file(filename: str) -> bool:
    return os.path.splitext(filename.lower())[1] in ALLOWED_EXTENSIONS


def ingest_cleaned_csv(
    csv_file_path: str,
    db: Session,
    embedding_model,
    source_file_name: str = None
) -> Dict[str, Any]:
    """
    Ingest cleaned CSV file into PostgreSQL (pgvector).
    CSV should have columns: remaining, notice_type, assessment_year, section, original_filename, processed_at
    
    Args:
        csv_file_path: Path to the CSV file to ingest
        db: Database session
        embedding_model: Model for generating embeddings
        source_file_name: The actual source filename (for file counting). If None, uses basename of csv_file_path
    """
    if not os.path.exists(csv_file_path):
        raise FileNotFoundError(f"CSV file not found: {csv_file_path}")

    # Use the actual CSV filename as source_name for unique file tracking
    if source_file_name is None:
        source_file_name = os.path.basename(csv_file_path)
    
    logger.info("📥 Starting CSV ingestion: %s (source: %s)", csv_file_path, source_file_name)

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
                        "source_name": source_file_name,  # Use actual CSV filename for unique tracking
                        "row_number": idx,
                        "file_type": "csv",
                        "csv_source_file": source_file_name,  # Track the CSV file this row came from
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
def upload_csv_from_s3(db: Session = Depends(get_db)):
    """
    Automatically fetch and ingest CSV files from AWS S3.
    Connects to S3, downloads all CSV files from configured bucket/prefix,
    processes them, generates embeddings, and stores in PostgreSQL.
    
    Returns:
        JSON response with processing summary including files processed and rows inserted
    """
    from sentence_transformers import SentenceTransformer
    embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    
    csv_files = []
    try:
        logger.info("🚀 Starting S3 CSV ingestion...")
        
        # Fetch CSV files from S3
        csv_files, file_count = fetch_csvs_from_s3()
        
        if file_count == 0:
            return {
                "success": True,
                "source": "s3",
                "message": "No CSV files found in S3 bucket",
                "files_processed": 0,
                "rows_inserted": 0
            }
        
        # Process each CSV file
        total_rows = 0
        processed_files = []
        
        for csv_path in csv_files:
            try:
                # Get the actual S3 filename for unique tracking
                s3_filename = os.path.basename(csv_path)
                
                result = ingest_cleaned_csv(
                    csv_file_path=csv_path,
                    db=db,
                    embedding_model=embedding_model,
                    source_file_name=s3_filename  # Pass S3 filename for unique file counting
                )
                total_rows += result["rows"]
                processed_files.append({
                    "filename": os.path.basename(csv_path),
                    "rows": result["rows"]
                })
                logger.info(
                    f"✅ Processed {os.path.basename(csv_path)}: {result['rows']} rows"
                )
            except Exception as e:
                logger.error(
                    f"❌ Failed to process {os.path.basename(csv_path)}: {str(e)}"
                )
                # Continue processing other files
                continue
        
        logger.info(
            f"✅ S3 ingestion complete: {len(processed_files)} files, {total_rows} total rows"
        )
        
        return {
            "success": True,
            "source": "s3",
            "files_processed": len(processed_files),
            "rows_inserted": total_rows,
            "files": processed_files
        }
        
    except ValueError as e:
        # Configuration or credential errors
        logger.error(f"❌ Configuration error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("S3 ingestion failed")
        raise HTTPException(
            status_code=500,
            detail=f"S3 ingestion failed: {str(e)}"
        )
    finally:
        # Clean up temporary files
        if csv_files:
            cleanup_temp_files(csv_files)
            logger.info("🧹 Temporary files cleaned up")


@router.post("/csv/manual")
def upload_csv_manual(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """
    Manual CSV upload endpoint.
    Upload cleaned CSV via multipart/form-data → extract rows → embed → store in PostgreSQL.
    CSV should have columns: remaining, notice_type, assessment_year, section, original_filename, processed_at.
    
    Use this endpoint when you want to manually upload a specific CSV file.
    For automatic S3 ingestion, use POST /upload/csv instead.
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
