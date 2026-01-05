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

### 1. Get Service Info

```bash
curl http://localhost:8000/api/info
```

Expected response:

```json
{
  "service": "LLM Ingestion Service",
  "status": "running",
  "description": "Document ingestion and processing service"
}
```

### 2. List Ingested Sources

```bash
curl http://localhost:8000/admin/ingested-sources
```

Expected response (empty if no documents ingested yet):

```json
{ "status": "success", "sources": [] }
```

### 3. Upload CSV File

First, ensure you have a cleaned CSV file (e.g., `cleaned_data.csv`).

```bash
curl -X POST http://localhost:8000/upload/csv \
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

### 4. Bulk CSV Ingestion (requires file paths on the server)

This endpoint expects file paths accessible by the server. For local testing, place files in the `uploads` directory or provide absolute paths.

```bash
curl -X POST http://localhost:8000/admin/ingest-csv \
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

- `POST /upload/csv` - Upload CSV file
- `POST /admin/ingest-csv` - Bulk CSV ingestion
- `GET /admin/ingested-sources` - List ingested sources
- `GET /api/health` - Health check
- `GET /api/info` - Service info
