"""
Admin routes (FastAPI) - CSV ingestion only
- ingest CSV files
- list ingested sources
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Dict, Any
import logging
import os
import csv
from datetime import datetime
from sqlalchemy.orm import Session

from app.crud import insert_document
from app.database import get_db
from sentence_transformers import SentenceTransformer

logger = logging.getLogger("fintax")

router = APIRouter(prefix="/admin", tags=["Admin"])


# ---------------------------
# Schemas
# ---------------------------

class CSVIngestRequest(BaseModel):
    csv_paths: List[str]


# ---------------------------
# Helper Functions
# ---------------------------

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


# ---------------------------
# Routes
# ---------------------------

@router.post("/ingest-csv")
def ingest_csv(req: CSVIngestRequest, db: Session = Depends(get_db)):
    """
    Ingest CSV files into PostgreSQL (pgvector)
    CSV should have columns: remaining, notice_type, assessment_year, section, original_filename, processed_at
    """
    if not req.csv_paths:
        raise HTTPException(status_code=400, detail="No CSV paths provided")

    embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    results = []
    
    try:
        for csv_path in req.csv_paths:
            # Get the actual filename for unique tracking
            csv_filename = os.path.basename(csv_path)
            
            result = ingest_cleaned_csv(
                csv_file_path=csv_path,
                db=db,
                embedding_model=embedding_model,
                source_file_name=csv_filename  # Pass filename for unique file counting
            )
            results.append(result)
    except Exception as e:
        logger.exception("CSV processing failed")
        raise HTTPException(status_code=500, detail=str(e))

    if not results:
        raise HTTPException(status_code=400, detail="No content extracted from CSV files")

    # Get sources from database
    from app.models import DocumentChunk
    from sqlalchemy import distinct, func
    sources = db.query(
        func.distinct(DocumentChunk.source_name).label('source_name')
    ).filter(
        DocumentChunk.source_name.isnot(None)
    ).all()
    source_list = [s.source_name for s in sources if s.source_name]

    total_rows = sum(r["rows"] for r in results)
    
    return {
        "status": "success",
        "csv_count": len(req.csv_paths),
        "total_rows_inserted": total_rows,
        "files": results,
        "sources": source_list
    }


@router.get("/ingested-sources")
def list_ingested_sources(db: Session = Depends(get_db)):
    """
    List all ingested sources
    """
    try:
        from app.models import DocumentChunk
        from sqlalchemy import distinct, func
        
        # Get unique sources from database
        sources = db.query(
            func.distinct(DocumentChunk.source_name).label('source_name')
        ).filter(
            DocumentChunk.source_name.isnot(None)
        ).all()
        
        source_list = [s.source_name for s in sources if s.source_name]
        
        return {
            "status": "success",
            "sources": source_list
        }
    except Exception as e:
        logger.exception("Failed to list sources")
        raise HTTPException(status_code=500, detail=str(e))
