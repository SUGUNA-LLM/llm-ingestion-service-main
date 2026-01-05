from sqlalchemy.orm import Session
from app import models
from typing import List, Dict, Optional


def insert_document_chunk(
    db: Session,
    text: str,
    embedding: List[float],
    metadata: Optional[Dict] = None
):
    """Insert a new document chunk with embedding."""
    metadata = metadata or {}
    
    # Extract individual fields from metadata to populate model columns
    chunk = models.DocumentChunk(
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

