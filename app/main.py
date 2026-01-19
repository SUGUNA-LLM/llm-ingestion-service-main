"""
LLM Ingestion Service - Main Application
Handles document upload, processing, and ingestion into the database.
"""

from contextlib import asynccontextmanager
import os
import logging

from fastapi import FastAPI
from sqlalchemy import text
from sentence_transformers import SentenceTransformer

from app.database import engine
from app.models import DocumentChunk, IngestionRun

from app.routes import main as main_routes
from app.routes import upload as upload_routes
from app.routes import admin as admin_routes
from app.database import Base
from app import models  # VERY IMPORTANT

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("fintax")

# -------------------------------------------------
# LOAD EMBEDDING MODEL (CPU SAFE)
# -------------------------------------------------
embedding_model = SentenceTransformer("all-MiniLM-L6-v2")


# -------------------------------------------------
# APP STATE INITIALIZATION
# -------------------------------------------------
def init_app_state(app: FastAPI):
    """Initialize application state."""
    # Database availability
    app.state.DB_AVAILABLE = True
    # Embedding model (shared across routes)
    app.state.embedding_model = embedding_model


# -------------------------------------------------
# APP LIFESPAN
# -------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print("🚀 LLM Ingestion Service starting with PostgreSQL + pgvector")
    
    # Initialize app state
    init_app_state(app)
    
    try:
        with engine.connect() as conn:
            # Basic DB connectivity check
            conn.execute(text("SELECT 1"))
            print("✅ PostgreSQL connection successful")

            # Check required table
            result = conn.execute(
                text("""
                    SELECT EXISTS (
                        SELECT 1
                        FROM information_schema.tables
                        WHERE table_name = :table_name
                    )
                """),
                {"table_name": "document_chunks"}
            )
            exists = result.scalar()

            if exists:
                print("✅ Table found: document_chunks")
            else:
                print("❌ Table MISSING: document_chunks")

            print("🚀 Database check completed successfully")

    except Exception as e:
        print("❌ DATABASE STARTUP CHECK FAILED")
        print(str(e))
        app.state.DB_AVAILABLE = False
    
    # Startup complete
    yield
    
    # Shutdown
    print("🛑 LLM Ingestion Service shutting down")


# -------------------------------------------------
# FASTAPI APP
# -------------------------------------------------
app = FastAPI(
    title="LLM Ingestion Service",
    description="Document ingestion and processing service for RAG system",
    lifespan=lifespan
)
@app.on_event("startup")
def create_tables():
    Base.metadata.create_all(bind=engine)


# -------------------------------------------------
# INCLUDE ROUTERS
# -------------------------------------------------
# Keep old prefixes for backwards compatibility and add service-specific prefix
app.include_router(main_routes.router, prefix="/api/ingestion")
app.include_router(main_routes.router, prefix="/api")

# upload router originally mounted at /upload
app.include_router(upload_routes.router, prefix="/api/ingestion")
app.include_router(upload_routes.router)

# admin router originally mounted at /admin
app.include_router(admin_routes.router, prefix="/api/ingestion")
app.include_router(admin_routes.router)

# -------------------------------------------------
# UPLOAD DIRECTORY
# -------------------------------------------------
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

