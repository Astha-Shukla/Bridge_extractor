import asyncio
import io
import os
import re
import shutil
import uuid
from typing import List, Optional, Dict, Any
from PIL import Image

from fastapi import (
    FastAPI,
    UploadFile,
    File,
    Form,
    HTTPException
)
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from services.extraction_service import (
    ExtractionService
)
from services.merge_service import (
    merge_extracted_results
)
from services.excel_exporter import (
    generate_styled_excel
)
from services.session_store import session_store


app = FastAPI(
    title="Bridge Drawing JSON Extractor"
)

UPLOAD_DIR = "uploads"
OUTPUT_DIR = "outputs"
STATIC_DIR = "static"
TEMPLATES_DIR = "templates"

for directory in [UPLOAD_DIR, OUTPUT_DIR, os.path.join(OUTPUT_DIR, "sections"), STATIC_DIR, TEMPLATES_DIR]:
    os.makedirs(directory, exist_ok=True)

# Mount outputs directory so frontend can display overview & crop images
app.mount("/outputs", StaticFiles(directory="outputs"), name="outputs")

# Mount static directory for frontend assets
if os.path.exists(STATIC_DIR):
    app.mount("/static", StaticFiles(directory="static"), name="static")

extractor = ExtractionService()


SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}

def is_supported_file(file: UploadFile) -> bool:
    if file.content_type and (
        file.content_type == "application/pdf" or file.content_type.startswith("image/")
    ):
        return True
    if file.filename:
        _, ext = os.path.splitext(file.filename.lower())
        if ext in SUPPORTED_EXTENSIONS:
            return True
    return False


# ==============================================================================
# EXISTING BATCH API ENDPOINTS (100% UNCHANGED)
# ==============================================================================

@app.post("/extract/existing")
async def extract_existing(file: UploadFile = File(...)):
    return await run_extraction(file, "existing")


@app.post("/extract/proposed")
async def extract_proposed(file: UploadFile = File(...)):
    return await run_extraction(file, "proposed")


@app.post("/extract/depreciating")
async def extract_depreciating(file: UploadFile = File(...)):
    return await run_extraction(file, "depreciating")


async def run_extraction(file: UploadFile, mode: str):
    if not is_supported_file(file):
        raise HTTPException(status_code=400, detail="Only PDF and Image files (PNG, JPG, WEBP, etc.) are supported.")

    ext = os.path.splitext(file.filename or "")[1] or ".pdf"
    filename = f"{uuid.uuid4()}_{file.filename}"
    doc_path = os.path.join(UPLOAD_DIR, filename)

    try:
        with open(doc_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        tile_results = await asyncio.to_thread(extractor.extract, doc_path, mode)
        merged_result = merge_extracted_results(tile_results)
        return [merged_result]

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if os.path.exists(doc_path):
            os.remove(doc_path)


# ==============================================================================
# NEW INTERACTIVE ON-DEMAND SECTION EXTRACTION ENDPOINTS
# ==============================================================================

class SectionExtractRequest(BaseModel):
    session_id: str
    page_number: int = 1
    box_2d: List[int]
    mode: str = "existing"
    section_title: Optional[str] = None


class SelectedSectionItem(BaseModel):
    id: Optional[str] = None
    page_number: int = 1
    box_2d: List[int]
    section_title: Optional[str] = None


class SelectedSectionsBatchRequest(BaseModel):
    session_id: str
    mode: str = "existing"
    sections: List[SelectedSectionItem]


@app.post("/api/document/prepare")
async def prepare_document(
    file: UploadFile = File(...),
    mode: str = Form("existing")
):
    """
    Prepares an uploaded PDF or Image for interactive section selection:
    Renders pages, extracts title-block metadata, and discovers candidate sections.
    """
    if not is_supported_file(file):
        raise HTTPException(status_code=400, detail="Only PDF and Image files (PNG, JPG, WEBP, etc.) are supported.")

    session_id = str(uuid.uuid4())
    filename = f"{session_id}_{file.filename}"
    doc_path = os.path.join(UPLOAD_DIR, filename)

    try:
        with open(doc_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        session_info = await asyncio.to_thread(
            extractor.prepare_document,
            pdf_path=doc_path,
            mode=mode,
            session_id=session_id,
            original_filename=file.filename or "drawing.pdf"
        )
        return session_info

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Document preparation failed: {str(e)}")

    finally:
        if os.path.exists(doc_path):
            os.remove(doc_path)


class BatchExtractRequest(BaseModel):
    session_id: str
    mode: str = "existing"
    page_number: Optional[int] = None


@app.post("/api/extract/section")
async def extract_section(request: SectionExtractRequest):
    """
    Extracts structured JSON for a single user-selected section or custom drawn bounding box.
    """
    try:
        result = await asyncio.to_thread(
            extractor.extract_single_section,
            session_id=request.session_id,
            page_number=request.page_number,
            box_2d=request.box_2d,
            mode=request.mode,
            section_title=request.section_title
        )
        return result
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Section extraction failed: {str(e)}")


@app.post("/api/extract/selected-sections")
async def extract_selected_sections(request: SelectedSectionsBatchRequest):
    """
    Extracts structured JSON for a user-selected list of sections (detected and/or custom) concurrently.
    """
    try:
        sections_dict_list = [s.model_dump() for s in request.sections]
        results = await asyncio.to_thread(
            extractor.extract_selected_sections,
            session_id=request.session_id,
            mode=request.mode,
            sections_to_extract=sections_dict_list
        )
        return results
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Selected sections extraction failed: {str(e)}")


class TitleDetectRequest(BaseModel):
    session_id: str
    page_number: int = 1
    box_2d: List[int]


@app.post("/api/section/detect-title")
async def detect_section_title(request: TitleDetectRequest):
    """
    Recognizes the drawing section heading text inside a user-cropped bounding box.
    """
    try:
        title = await asyncio.to_thread(
            extractor.detect_section_title,
            session_id=request.session_id,
            page_number=request.page_number,
            box_2d=request.box_2d
        )
        return {"title": title}
    except Exception as e:
        print(f"[Detect Title Endpoint Error]: {e}")
        return {"title": "Custom Section"}


@app.post("/api/extract/all-sections")
async def extract_all_sections(request: BatchExtractRequest):
    """
    Extracts structured JSON for all detected candidate sections in the drawing concurrently.
    """
    try:
        results = await asyncio.to_thread(
            extractor.extract_batch_sections,
            session_id=request.session_id,
            mode=request.mode,
            page_number=request.page_number
        )
        return results
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Complete sections extraction failed: {str(e)}")


@app.post("/api/extract/custom-crop")
async def extract_custom_crop(
    file: UploadFile = File(...),
    mode: str = Form("existing"),
    section_title: Optional[str] = Form(None)
):
    """
    Extracts structured JSON from a direct cropped image upload.
    """
    try:
        content = await file.read()
        image = Image.open(io.BytesIO(content)).convert("RGB")
        temp_session = str(uuid.uuid4())
        
        result = await asyncio.to_thread(
            extractor.extract_single_section,
            session_id=temp_session,
            page_number=1,
            box_2d=[0, 0, 1000, 1000],
            mode=mode,
            section_title=section_title or "Custom Crop",
            custom_image=image
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Image crop extraction failed: {str(e)}")


@app.get("/api/session/{session_id}")
async def get_session_info(session_id: str):
    """
    Returns session metadata and all extracted sections so far.
    """
    session = session_store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found or expired.")
    return {
        "session_id": session_id,
        "filename": session.get("filename"),
        "total_pages": len(session.get("pages", [])),
        "extracted_sections": session_store.get_extracted_sections(session_id)
    }


@app.get("/api/session/{session_id}/export")
async def export_merged_session_json(session_id: str):
    """
    Consolidates and exports all sections extracted by the user in this session.
    """
    session = session_store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found or expired.")
    
    extracted = session_store.get_extracted_sections(session_id)
    if not extracted:
        return {"metadata": {}, "section_images": [], "sections": []}
    
    # Format for merge_extracted_results
    tile_results = []
    for item in extracted:
        tile_results.append({
            "page": item.get("page", 1),
            "section_title": item.get("section_title", "Section"),
            "image_path": item.get("image_url", "").replace("/outputs/sections/", "outputs/sections/"),
            "result": item.get("result", {})
        })
    
    merged = merge_extracted_results(tile_results)
    return merged


class ExcelExportRequest(BaseModel):
    gad_name: Optional[str] = "Bridge GAD"
    session_id: Optional[str] = None
    existing_data: Optional[Dict[str, Any]] = None
    proposed_data: Optional[Dict[str, Any]] = None
    active_mode: Optional[str] = "existing"


@app.post("/api/export/excel")
async def export_excel(request: ExcelExportRequest):
    """
    Generates and downloads the styled 3-column Excel (.xlsx) workbook matching the user specification.
    """
    try:
        gad_name = request.gad_name or "Bridge GAD"
        ex_data = request.existing_data or {}
        pr_data = request.proposed_data or {}

        # If frontend sent session_id and existing/proposed are not pre-packed
        if request.session_id and not ex_data and not pr_data:
            session = session_store.get_session(request.session_id)
            if session:
                gad_name = session.get("filename", "Bridge GAD")
                extracted = session_store.get_extracted_sections(request.session_id)
                ex_data = {"metadata": session.get("page_metadata", {}).get(1, {}), "sections": []}
                for item in extracted:
                    res = item.get("result", {})
                    if "sections" in res:
                        ex_data["sections"].extend(res["sections"])

        excel_bytes = await asyncio.to_thread(
            generate_styled_excel,
            gad_name=gad_name,
            existing_data=ex_data,
            proposed_data=pr_data,
            active_mode=request.active_mode or "existing"
        )

        safe_name = re.sub(r'[^a-zA-Z0-9_\-]', '_', gad_name)
        filename = f"{safe_name}_bridge_details.xlsx"

        return Response(
            content=excel_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except Exception as e:
        print(f"[Excel Export Error]: {e}")
        raise HTTPException(status_code=500, detail=f"Excel generation failed: {str(e)}")


@app.get("/")
@app.get("/interactive")
async def serve_ui():
    index_path = os.path.join("templates", "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return JSONResponse({
        "status": "online",
        "message": "Bridge Drawing JSON Extractor API is ready."
    })


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)