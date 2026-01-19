from sqlalchemy import Column, Integer, String, TIMESTAMP, JSON
from sqlalchemy.sql import func
from app.database import Base

class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id = Column(Integer, primary_key=True)
    source_type = Column(String(50))     # s3 / manual
    csv_filename = Column(String(500))

    embedding_model = Column(String(200))
    embedding_dim = Column(Integer)

    status = Column(String(50))           # started / success / failed
    rows_processed = Column(Integer)
    error_message = Column(String(2000))

    started_at = Column(TIMESTAMP, server_default=func.now())
    completed_at = Column(TIMESTAMP)

    run_metadata = Column(JSON)           # NOT metadata (reserved word)
