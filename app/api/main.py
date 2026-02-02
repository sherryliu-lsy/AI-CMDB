"""
Layer 1: FastAPI REST API - HTTP interface
"""

from fastapi import FastAPI, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session
import logging
from app.layer2.extractor import extractor
from app.layer4.services import CMDBService
from app.layer4 import models
from app.layer4.database import get_session_factory, get_engine
from app.layer5.query_translate import query_translate

logger = logging.getLogger("api.main")
engine = get_engine()
SessionLocal = get_session_factory()

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="AI-Powered CMDB - Layer 1 API")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ============================================================================
# 1. INGESTION (POST /ingest)
# ============================================================================

@app.post("/ingest/{ci_type}", status_code=201)
async def ingest_data(ci_type: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    """
    LAYER 1 -> LAYER 2 -> LAYER 4
    Receives file, normalizes content, and persists to DB.
    """
    valid_types = ["device", "user", "app"]
    if ci_type.lower() not in valid_types:
        raise HTTPException(status_code=400, detail=f"Invalid type. Use: {valid_types}")

    content = await file.read()
    file_ext = file.filename.split('.')[-1]
    
    # Validate file extension before processing
    supported_formats = ['json', 'csv', 'yaml', 'yml', 'txt', 'log']
    if file_ext.lower() not in supported_formats:
        raise HTTPException(
            status_code=400, 
            detail=f"Unsupported file format: {file_ext}. Supported: {supported_formats}"
        )
    
    # Trigger Layer 2
    normalization_results = extractor.ingest_raw_data(
        content.decode("utf-8"), 
        file_ext, 
        ci_type
    )
    
    # Check if extraction failed completely
    if not normalization_results:
        raise HTTPException(
            status_code=422,
            detail="Failed to extract any valid data from file. Please check file format."
        )
    
    # Trigger Layer 4
    service = CMDBService(db)
    saved_ids = []
    errors = []

    for result in normalization_results:
        if result["success"]:
            try:
                record = service.create_ci(ci_type, result["data"])
                saved_ids.append(record.id)
            except Exception as e:
                errors.append(f"Persistence error: {str(e)}")
        else:
            errors.append(result.get("error"))

    return {
        "message": f"Ingestion processed for {ci_type}",
        "total_found": len(normalization_results),
        "successfully_saved": len(saved_ids),
        "ids": saved_ids,
        "errors": errors if errors else None
    }

# ============================================================================
# 2. RETRIEVAL (GET Endpoints)
# ============================================================================

@app.get("/devices")
def list_devices(db: Session = Depends(get_db)):
    return CMDBService(db).devices.get_all()

@app.get("/users")
def list_users(db: Session = Depends(get_db)):
    return CMDBService(db).users.get_all()

@app.get("/apps")
def list_apps(db: Session = Depends(get_db)):
    return CMDBService(db).apps.get_all()

@app.get("/ci/{ci_type}/{ci_id}")
def get_ci_detail(ci_type: str, ci_id: int, db: Session = Depends(get_db)):
    """Fetches details via the Layer 4 Master Service."""
    record = CMDBService(db).get_ci_by_type_and_id(ci_id, ci_type)
    if not record:
        raise HTTPException(status_code=404, detail="CI not found.")
    return record

# ============================================================================
# 3. INTELLIGENCE (POST /ask)
# ============================================================================

@app.post("/ask")
async def ask_cmdb(question: str, db: Session = Depends(get_db)):
    """
    LAYER 1 -> LAYER 5 (AI Logic) -> LAYER 4 (DB)
    Translates domain errors into HTTP responses.
    """
    try:
        # Call the Layer 5 logic
        return query_translate.ask_cmdb(question, db)

    except ValueError as ve:
        # 400 Bad Request: The user asked something invalid or out of scope
        logger.info(f"Client error on /ask: {ve}")
        raise HTTPException(status_code=400, detail=str(ve))

    except RuntimeError as re:
        # 422 Unprocessable Entity: The AI generated bad SQL or DB failed
        logger.error(f"Processing error in Intelligence layer: {re}")
        raise HTTPException(
            status_code=422, 
            detail="The system understood your question but could not retrieve the data. Please rephrase."
        )

    except Exception as e:
        # 500 Internal Server Error: Catch-all for unexpected crashes
        logger.exception(f"Unexpected crash in /ask: {e}")
        raise HTTPException(status_code=500, detail="An internal server error occurred.")