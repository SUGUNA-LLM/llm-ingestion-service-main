# LLM Ingestion Service

Document ingestion service for cleaned CSV files. Processes CSV files, generates embeddings, and stores them in PostgreSQL with pgvector for semantic search.

## Description

This service ingests cleaned CSV files (from `llm-cleaning-service`), extracts text content from the `remaining` column, generates embeddings, and stores them in PostgreSQL with pgvector for use in the RAG pipeline.

## Run

1. Create a `.env` file with your database connection:

```bash
cp .env.example .env
# Edit .env and set your DATABASE_URL
```

The `.env.example` file contains example formats for local and AWS RDS connections.

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Start the service:

```bash
python run.py
```

Or with uvicorn directly:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Service runs on `http://localhost:8000`

## Check Health

```bash
curl http://localhost:8000/api/health
```

Expected response:

```json
{ "status": "healthy", "database_connected": true }
```

## CSV Format

The service expects CSV files with the following columns:

- `remaining` - The cleaned text content to be ingested (required)
- `notice_type` - Type of notice (optional)
- `assessment_year` - Assessment year (optional)
- `section` - Section reference (optional)
- `original_filename` - Original filename (optional)
- `processed_at` - Processing timestamp (optional)

## Test API Endpoints

**Note:** All endpoints are available under both `/api/ingestion/*` (service-specific prefix) and legacy paths for backward compatibility.

### 1. Get Service Info

```bash
curl http://localhost:8000/api/info
# or
curl http://localhost:8000/api/ingestion/info
```

Expected response:

```json
{
  "service": "LLM Ingestion Service",
  "status": "running",
  "description": "Document ingestion and processing service"
}
```

### 2. Health Check

```bash
curl http://localhost:8000/api/health
# or
curl http://localhost:8000/api/ingestion/health
```

Expected response:

```json
{
  "status": "healthy",
  "database_connected": true
}
```

### 3. Diagnostics

```bash
curl http://localhost:8000/api/diagnostics
# or
curl http://localhost:8000/api/ingestion/diagnostics
```

Expected response includes system information, platform details, and component status.

### 4. List Ingested Sources

```bash
curl http://localhost:8000/admin/ingested-sources
# or
curl http://localhost:8000/api/ingestion/admin/ingested-sources
```

Expected response (empty if no documents ingested yet):

```json
{ "status": "success", "sources": [] }
```

### 5. Upload CSV File

First, ensure you have a cleaned CSV file (e.g., `cleaned_data.csv`).

```bash
curl -X POST http://localhost:8000/upload/csv \
  -H "accept: application/json" \
  -F "file=@./cleaned_data.csv"
# or
curl -X POST http://localhost:8000/api/ingestion/upload/csv \
  -H "accept: application/json" \
  -F "file=@./cleaned_data.csv"
```

Expected response:

```json
{
  "success": true,
  "filename": "cleaned_data.csv",
  "rows_inserted": 100,
  "ingested_at": "2024-01-01T12:00:00Z"
}
```

### 6. Bulk CSV Ingestion (requires file paths on the server)

This endpoint expects file paths accessible by the server. For local testing, place files in the `uploads` directory or provide absolute paths.

```bash
curl -X POST http://localhost:8000/admin/ingest-csv \
  -H "Content-Type: application/json" \
  -d '{"csv_paths": ["/path/to/your/uploads/file1.csv", "/path/to/your/uploads/file2.csv"]}'
# or
curl -X POST http://localhost:8000/api/ingestion/admin/ingest-csv \
  -H "Content-Type: application/json" \
  -d '{"csv_paths": ["/path/to/your/uploads/file1.csv", "/path/to/your/uploads/file2.csv"]}'
```

Expected response:

```json
{"status": "success", "csv_count": 2, "total_rows_inserted": 200, "files": [...], "sources": [...]}
```

## Features

- Upload and process cleaned CSV files
- Extract text content from CSV rows
- Generate embeddings and store in PostgreSQL
- Admin endpoints for bulk CSV ingestion

## API Endpoints

All endpoints are available under both `/api/ingestion/*` (service-specific prefix) and legacy paths.

### Main Routes

- `GET /api/info` or `GET /api/ingestion/info` - Get service information
- `GET /api/health` or `GET /api/ingestion/health` - Health check endpoint
- `GET /api/diagnostics` or `GET /api/ingestion/diagnostics` - System diagnostics

### Upload Routes

- `POST /upload/csv` or `POST /api/ingestion/upload/csv` - Upload and ingest CSV file

### Admin Routes

- `POST /admin/ingest-csv` or `POST /api/ingestion/admin/ingest-csv` - Bulk CSV ingestion from file paths
- `GET /admin/ingested-sources` or `GET /api/ingestion/admin/ingested-sources` - List all ingested sources
