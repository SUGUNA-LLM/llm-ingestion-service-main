from sqlalchemy.orm import Session
from app.models import DocumentChunk, IngestionRun

from typing import List, Dict, Optional
from datetime import datetime
from app.models.ingestion_run import IngestionRun
from datetime import datetime

def insert_document_chunk(
    db: Session,
    text: str,
    embedding: List[float],
    metadata: Optional[Dict] = None
):
    """Insert a new document chunk with embedding."""
    metadata = metadata or {}
    
    # Extract individual fields from metadata to populate model columns
    chunk = DocumentChunk(
        chunk_text=text,
        embedding=embedding,
        source_name=metadata.get("source") or metadata.get("source_name"),
        file_path=metadata.get("file_path"),
        page_number=metadata.get("page_number"),
        chunk_index=metadata.get("chunk_index"),
        section=metadata.get("section"),
        file_type=metadata.get("file_type"),
        chunk_metadata=metadata  # Store full metadata as JSON for flexibility
    )
    db.add(chunk)
    db.commit()
    db.refresh(chunk)
    return chunk


def insert_document(
    db: Session,
    content: str,
    embedding: List[float],
    metadata: Optional[Dict] = None
):
    """Insert a document chunk (alias for insert_document_chunk)."""
    return insert_document_chunk(db, content, embedding, metadata)

# def create_ingestion_run(
#     db,
#     source: str,
#     csv_name: str,
#     embedding_model: str,
#     embedding_dim: int,
#     metadata: dict = None,
# ):
#     run = IngestionRun(
#         source=source,
#         csv_name=csv_name,
#         status="started",
#         embedding_model=embedding_model,
#         embedding_dim=embedding_dim,
#         run_metadata=metadata or {},
#     )
#     db.add(run)
#     db.commit()
#     db.refresh(run)
#     return run

def create_ingestion_run(
    db,
    source_type: str,
    csv_filename: str,
    embedding_model: str,
    embedding_dim: int,
    metadata: dict = None,
):
    run = IngestionRun(
        source_type=source_type,
        csv_filename=csv_filename,
        status="started",
        embedding_model=embedding_model,
        embedding_dim=embedding_dim,
        run_metadata=metadata or {},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def mark_ingestion_success(
    db,
    run_id: int,
    files_processed: int,
    rows_processed: int,
):
    run = db.query(IngestionRun).filter(IngestionRun.id == run_id).first()
    if not run:
        return

    run.status = "success"
    run.files_processed = files_processed
    run.rows_processed = rows_processed
    run.completed_at = datetime.utcnow()
    db.commit()


def mark_ingestion_failed(
    db,
    run_id: int,
    error_message: str,
):
    run = db.query(IngestionRun).filter(IngestionRun.id == run_id).first()
    if not run:
        return

    run.status = "failed"
    run.error_message = error_message[:2000]
    run.completed_at = datetime.utcnow()
    db.commit()
