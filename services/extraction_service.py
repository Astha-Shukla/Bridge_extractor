import os
import io
import re
import concurrent.futures
from typing import List, Dict, Any, Optional
from PIL import Image

from services.pdf_service import load_document_pages, render_pdf, extract_cad_sections_instant, extract_heading_from_box
from services.gemini_service import GeminiService
from services.glm_service import GlmService
from services.ollama_service import OllamaService
from services.json_normalizer import normalize_bridge_json, _get_mode_color


from prompts.existing_prompt import EXISTING_PROMPT
from prompts.proposed_prompt import PROPOSED_PROMPT
from prompts.depreciating_prompt import DEPRECIATING_PROMPT
from prompts.section_discovery_prompt import SECTION_DISCOVERY_PROMPT


PAGE_METADATA_PROMPT = """
You are an expert CIVIL & STRUCTURAL ENGINEERING DRAWING METADATA EXTRACTION SYSTEM.
Inspect this high-resolution Title Block, Hydraulic Data table, Drawing Number block, and General Notes from the engineering drawing.
Extract the primary structural and bridge identification metadata.

============================================================
METADATA FIELDS TO EXTRACT
============================================================
1. "bridge_no": The bridge number/identifier (e.g. "198", "29/1", "BR NO. 198", "18.3m X 1", etc.).
2. "rdso_no": The RDSO standard drawing number, Railway drawing number, or Plan number (e.g. "RDSO/B-17183/R", "CE/C/...", "SK-198", "DRG. NO. ...").
3. "bridge_type": The type/class of bridge structure (e.g. "RCC BOX", "OPEN WEB GIRDER", "PSC GIRDER", "COMPOSITE GIRDER", "STEEL GIRDER", "SLAB", "ARCH").
4. "No of cells/span": Total span arrangement / configuration (e.g. "3x3.94m", "2x3.66m", "1x18.3m", "2x12.20m", "1x76.2m", "1x3.0m x 3.0m").
5. "Span size": The single clear span opening / cell width (e.g. "3.94m", "3.66m", "18.3m", "12.20m", "76.2m", "3.0m").
6. "box height": The clear vertical box height/clearance (e.g. "2.12m", "3.0m", "3.5m"). If this is not an RCC box bridge or height is not given, set to null.

============================================================
OUTPUT FORMAT
============================================================
Return ONLY a valid JSON object matching this structure:
{
    "bridge_no": "198",
    "rdso_no": "RDSO/B-17183/R",
    "bridge_type": "RCC BOX",
    "No of cells/span": "3x3.94m",
    "Span size": "3.94m",
    "box height": "2.12m"
}

If any specific field is strictly not visible anywhere in this drawing crop, set that specific field to null.
ONLY return valid JSON. No markdown fences, no explanatory text.
"""




def draw_bounding_boxes_overview(
    pil_image: Image.Image,
    sections: List[Dict[str, Any]],
    output_path: str
) -> str:
    """
    Renders an annotated overview of the full engineering drawing with all detected
    section boundary boxes and title labels overlaid (matching the visual layout of ocr.z.ai).
    """
    from PIL import ImageDraw

    overview_img = pil_image.copy()
    draw = ImageDraw.Draw(overview_img)
    w, h = overview_img.size

    black_color = (0, 0, 0)  # Black overlay border and badge

    for idx, sec in enumerate(sections):
        title = sec.get("title", f"Section {idx + 1}")
        ymin, xmin, ymax, xmax = sec.get("box_2d", [0, 0, 1000, 1000])

        x1 = int(xmin * w / 1000)
        y1 = int(ymin * h / 1000)
        x2 = int(xmax * w / 1000)
        y2 = int(ymax * h / 1000)

        color = black_color

        # Draw thick rectangle border (6px)
        for offset in range(6):
            draw.rectangle(
                [max(0, x1 - offset), max(0, y1 - offset), min(w, x2 + offset), min(h, y2 + offset)],
                outline=color
            )

        # Draw label background badge
        label_text = f"[{idx + 1}] {title}"
        badge_w = min(len(label_text) * 16 + 24, 700)
        badge_h = 36
        draw.rectangle([x1, y1, x1 + badge_w, y1 + badge_h], fill=color)
        draw.text((x1 + 10, y1 + 8), label_text, fill=(255, 255, 255))

    overview_img.save(output_path, format="PNG")
    print(f"[Boundary Overview] Saved full drawing with all visual bounding boxes -> {output_path}")
    return output_path


def deduplicate_sections(sections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Deduplicates a list of section candidates strictly by canonical title name.
    Guarantees that for every true drawing section, exactly ONE section object and bounding box is returned.
    """
    if not sections:
        return []

    dedup_map: Dict[str, Dict[str, Any]] = {}
    for sec in sections:
        raw_title = str(sec.get("title") or "").strip()
        if not raw_title:
            continue

        box = sec.get("box_2d", [0, 0, 1000, 1000])
        canon_key = re.sub(r"[^A-Z0-9]", "", raw_title.upper())

        if canon_key not in dedup_map:
            dedup_map[canon_key] = {
                "title": raw_title,
                "box_2d": list(box)
            }
        else:
            # Merge bounding box to cover the entire drawing region
            prev_box = dedup_map[canon_key]["box_2d"]
            dedup_map[canon_key]["box_2d"] = [
                min(prev_box[0], box[0]),
                min(prev_box[1], box[1]),
                max(prev_box[2], box[2]),
                max(prev_box[3], box[3]),
            ]

    return list(dedup_map.values())



class ExtractionService:

    def __init__(self):
        self.gemini = GeminiService()
        self.glm = GlmService()
        self.ollama = OllamaService()

    def discover_sections_with_gemini(self, image: Image.Image) -> List[Dict[str, Any]]:

        w, h = image.size
        max_dim = 2048
        if max(w, h) > max_dim:
            scale = max_dim / max(w, h)
            disc_img = image.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
        else:
            disc_img = image

        buffer = io.BytesIO()
        disc_img.save(buffer, format="PNG")

        raw_response = self.gemini.extract_from_image(
            buffer.getvalue(),
            SECTION_DISCOVERY_PROMPT
        )

        sections = []
        if isinstance(raw_response, list):
            sections = raw_response
        elif isinstance(raw_response, dict):
            for key in ["sections", "data", "results", "drawing_sections"]:
                if isinstance(raw_response.get(key), list):
                    sections = raw_response[key]
                    break

        valid_sections = []
        for sec in sections:
            if not isinstance(sec, dict):
                continue
            title = str(sec.get("title") or sec.get("name") or "").strip()
            if not title:
                continue

            box = sec.get("box_2d") or sec.get("box") or sec.get("bbox")
            if isinstance(box, list) and len(box) == 4:
                try:
                    ymin, xmin, ymax, xmax = [int(float(v)) for v in box]
                    ymin = max(0, min(1000, ymin))
                    xmin = max(0, min(1000, xmin))
                    ymax = max(0, min(1000, ymax))
                    xmax = max(0, min(1000, xmax))
                    if ymin > ymax:
                        ymin, ymax = ymax, ymin
                    if xmin > xmax:
                        xmin, xmax = xmax, xmin
                    valid_sections.append({
                        "title": title,
                        "box_2d": [ymin, xmin, ymax, xmax]
                    })
                except (ValueError, TypeError):
                    continue

        return deduplicate_sections(valid_sections)

    def extract_page_metadata(self, image: Image.Image, mode: str) -> Dict[str, Any]:
        """
        Extracts bridge identification metadata from the high-resolution Title Block
        (located in the bottom-right corner and bottom border of the CAD sheet).
        """
        try:
            w, h = image.size

            # In CAD civil drawings, the Title Block and Hydraulic Data Table are located
            # in the bottom-right corner (bottom ~55% height, right ~60% width).
            tb_x1 = int(w * 0.40)
            tb_y1 = int(h * 0.45)
            tb_crop = image.crop((tb_x1, tb_y1, w, h))

            tb_w, tb_h = tb_crop.size
            max_dim = 2560
            if max(tb_w, tb_h) > max_dim:
                scale = max_dim / max(tb_w, tb_h)
                proc_img = tb_crop.resize((int(tb_w * scale), int(tb_h * scale)), Image.Resampling.LANCZOS)
            else:
                proc_img = tb_crop

            buffer = io.BytesIO()
            proc_img.save(buffer, format="JPEG", quality=95)

            mode_prompt = f"{PAGE_METADATA_PROMPT}\n\n============================================================\nTARGET MODE: {mode.upper()}"
            raw_meta = self.gemini.extract_from_image(buffer.getvalue(), mode_prompt)
            normalized = normalize_bridge_json(raw_meta, mode)
            meta = normalized.get("metadata", {"color": _get_mode_color(mode)})

            # Fallback: If primary identification keys are still missing, scan the full bottom strip (bottom 40%)
            has_primary_data = any([meta.get("bridge_no"), meta.get("rdso_no"), meta.get("bridge_type"), meta.get("Span size")])
            if not has_primary_data:
                bottom_strip = image.crop((0, int(h * 0.60), w, h))
                bw, bh = bottom_strip.size
                if max(bw, bh) > max_dim:
                    scale = max_dim / max(bw, bh)
                    bottom_strip = bottom_strip.resize((int(bw * scale), int(bh * scale)), Image.Resampling.LANCZOS)
                buf_strip = io.BytesIO()
                bottom_strip.save(buf_strip, format="JPEG", quality=95)
                raw_strip = self.gemini.extract_from_image(buf_strip.getvalue(), mode_prompt)
                norm_strip = normalize_bridge_json(raw_strip, mode)
                meta_strip = norm_strip.get("metadata", {})
                for k, v in meta_strip.items():
                    if v is not None and not meta.get(k):
                        meta[k] = v

            meta["color"] = _get_mode_color(mode)
            return meta

        except Exception as e:
            print(f"[Metadata Extraction Note]: {e}")
            return {"color": _get_mode_color(mode)}


    def extract(
        self,
        pdf_path: str,
        mode: str
    ) -> List[Dict[str, Any]]:

        pages = load_document_pages(pdf_path, dpi=180)

        if mode == "existing":
            prompt = EXISTING_PROMPT
        elif mode == "proposed":
            prompt = PROPOSED_PROMPT
        elif mode == "depreciating":
            prompt = DEPRECIATING_PROMPT
        else:
            raise ValueError("mode must be existing, proposed, or depreciating")

        all_results = []
        os.makedirs("outputs/sections", exist_ok=True)

        for page in pages:
            page_num = page["page_number"]
            image = page["image"]
            width, height = image.size

            print(f"\n--- Processing Page {page_num + 1} ({width}x{height} px) ---")
            print("Extracting drawing metadata once from page title block...")
            page_metadata = self.extract_page_metadata(image, mode)
            print(f"--> Page Metadata: {page_metadata}")

            # 1. Check if local Ollama (MiniCPM-V / Qwen2.5-VL) is running for 100% free offline boundary division
            discovered_sections = []
            if self.ollama.is_available():
                print("[Ollama] Local Ollama server detected. Running free boundary detection...")
                discovered_sections = self.ollama.discover_sections(image)

            # 2. If Ollama not available or returned empty, try Z.AI GLM-OCR
            if not discovered_sections:
                print("[Z.AI / GLM-OCR] Running in-code boundary detection and section division on image...")
                discovered_sections = self.glm.discover_sections(image)

            # 3. Fallback to Gemini Vision Grounding if Z.AI GLM-OCR is empty or key has no balance
            if not discovered_sections:
                print("Running Gemini Vision boundary discovery...")
                discovered_sections = self.discover_sections_with_gemini(image)

            # 4. Fallback to vector CAD layout detection
            if not discovered_sections:
                print("Falling back to CAD vector layout detection...")
                discovered_sections = extract_cad_sections_instant(pdf_path, page_num)

            # Final fallback: whole page
            if not discovered_sections:
                discovered_sections = [{"title": "Full_Drawing_Page", "box_2d": [0, 0, 1000, 1000]}]


            # Deduplicate strictly so only unique sections exist
            unique_sections = deduplicate_sections(discovered_sections)

            # Sort sections sequentially: Top-to-Bottom row by row, Left-to-Right within each row
            unique_sections.sort(key=lambda s: (round(s["box_2d"][0] / 150), s["box_2d"][1]))

            # Generate and save the annotated full drawing visualizer image (like ocr.z.ai)
            overview_filename = f"page_{page_num + 1}_ALL_BOUNDARIES_OVERVIEW.png"
            overview_path = os.path.join("outputs", "sections", overview_filename)
            draw_bounding_boxes_overview(image, unique_sections, overview_path)

            # Convert to Pixel Coordinates with Enhanced Safety Padding
            pixel_sections = []
            for sec in unique_sections:
                title = sec["title"]
                ymin, xmin, ymax, xmax = sec["box_2d"]

                x1 = int(xmin * width / 1000)
                y1 = int(ymin * height / 1000)
                x2 = int(xmax * width / 1000)
                y2 = int(ymax * height / 1000)

                # Exact crop without extra padding
                crop_x1 = max(0, x1)
                crop_y1 = max(0, y1)
                crop_x2 = min(width, x2)
                crop_y2 = min(height, y2)

                if (crop_x2 - crop_x1) > 50 and (crop_y2 - crop_y1) > 50:
                    pixel_sections.append({
                        "title": title,
                        "box": (crop_x1, crop_y1, crop_x2, crop_y2)
                    })



            # Parallel Detail Extraction per Unique Section
            def process_section(sec_index: int, item: Dict[str, Any]) -> Dict[str, Any]:
                title = item["title"]
                box_coords = item["box"]

                cropped_image = image.crop(box_coords)

                # Save cropped section image in full colors
                clean_name = re.sub(r'[^A-Za-z0-9]+', '_', title).strip('_') or f"Section_{sec_index + 1}"
                section_filename = f"page_{page_num + 1}_sec_{sec_index + 1}_{clean_name}.png"
                section_path = os.path.join("outputs", "sections", section_filename)
                cropped_image.save(section_path, format="PNG")
                print(f"[Section Pipeline] Saved cropped region image -> {section_path}")

                crop_buffer = io.BytesIO()
                cropped_image.save(crop_buffer, format="PNG")

                # Extract JSON details via Gemini directly from the full-color cropped drawing section
                extracted = self.gemini.extract_from_image(crop_buffer.getvalue(), prompt)
                normalized = normalize_bridge_json(extracted, mode)

                if len(normalized.get("sections", [])) == 1:
                    if not normalized["sections"][0].get("section_name"):
                        normalized["sections"][0]["section_name"] = title

                normalized["metadata"] = page_metadata

                return {
                    "page": page_num + 1,
                    "section_index": sec_index + 1,
                    "section_title": title,
                    "image_path": section_path,
                    "result": normalized
                }

            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
                futures = [
                    executor.submit(process_section, i, sec_item)
                    for i, sec_item in enumerate(pixel_sections)
                ]
                for future in concurrent.futures.as_completed(futures):
                    try:
                        res = future.result()
                        all_results.append(res)
                    except Exception as exc:
                        print(f"[Extraction Error] Error processing section: {exc}")

        all_results.sort(key=lambda x: (x.get("page", 0), x.get("section_index", 0)))
        return all_results

    def prepare_document(
        self,
        pdf_path: str,
        mode: str,
        session_id: str,
        original_filename: str
    ) -> Dict[str, Any]:
        """
        Renders PDF pages, extracts title-block metadata, discovers candidate boundary sections,
        saves overview preview images, and registers the session for interactive user-paced extraction.
        """
        from services.session_store import session_store

        pages = load_document_pages(pdf_path, dpi=150)
        os.makedirs("outputs/sections", exist_ok=True)

        pages_data = []
        page_metadata_map = {}
        detected_sections_map = {}
        response_pages = []

        for page in pages:
            page_num = page["page_number"]
            image = page["image"]
            width, height = image.size

            # 1. Save clean page image for frontend viewing & cropping
            clean_filename = f"session_{session_id[:8]}_p{page_num + 1}_CLEAN.jpg"
            clean_path = os.path.join("outputs", "sections", clean_filename)
            image.save(clean_path, format="JPEG", quality=92)
            clean_url = f"/outputs/sections/{clean_filename}"

            # 2. Extract page metadata from title block once
            page_metadata = self.extract_page_metadata(image, mode)
            page_metadata_map[page_num + 1] = page_metadata

            # 3. Discover Candidate Drawing Sections (4-tier hierarchy)
            discovered_sections = []
            if self.ollama.is_available():
                print(f"[Prepare] Checking Ollama for page {page_num + 1}...")
                discovered_sections = self.ollama.discover_sections(image)

            if not discovered_sections:
                print(f"[Prepare] Checking GLM-OCR for page {page_num + 1}...")
                discovered_sections = self.glm.discover_sections(image)

            if not discovered_sections:
                print(f"[Prepare] Checking Gemini Vision for page {page_num + 1}...")
                discovered_sections = self.discover_sections_with_gemini(image)

            if not discovered_sections:
                print(f"[Prepare] Falling back to CAD heuristic for page {page_num + 1}...")
                discovered_sections = extract_cad_sections_instant(pdf_path, page_num)

            if not discovered_sections:
                discovered_sections = [{"title": "Full_Drawing_Page", "box_2d": [0, 0, 1000, 1000]}]

            # Deduplicate & sort
            unique_sections = deduplicate_sections(discovered_sections)
            unique_sections.sort(key=lambda s: (round(s["box_2d"][0] / 150), s["box_2d"][1]))

            # Format sections with unique IDs
            formatted_sections = []
            for idx, sec in enumerate(unique_sections):
                formatted_sections.append({
                    "id": f"sec_p{page_num + 1}_{idx + 1}",
                    "index": idx + 1,
                    "title": sec.get("title") or f"Section {idx + 1}",
                    "box_2d": sec.get("box_2d", [0, 0, 1000, 1000])
                })
            detected_sections_map[page_num + 1] = formatted_sections

            # 4. Generate overview preview with annotated boundary boxes
            overview_filename = f"session_{session_id[:8]}_p{page_num + 1}_OVERVIEW.jpg"
            overview_path = os.path.join("outputs", "sections", overview_filename)
            draw_bounding_boxes_overview(image, unique_sections, overview_path)
            overview_url = f"/outputs/sections/{overview_filename}"

            pages_data.append({
                "page_number": page_num + 1,
                "image": image,
                "width": width,
                "height": height,
                "clean_image_url": clean_url,
                "overview_image_url": overview_url
            })

            response_pages.append({
                "page_number": page_num + 1,
                "width": width,
                "height": height,
                "clean_image_url": clean_url,
                "overview_image_url": overview_url,
                "metadata": page_metadata,
                "detected_sections": formatted_sections
            })

        # Register in session store
        session_store.create_session(
            session_id=session_id,
            filename=original_filename,
            pages_data=pages_data,
            page_metadata_map=page_metadata_map,
            detected_sections_map=detected_sections_map
        )

        return {
            "session_id": session_id,
            "filename": original_filename,
            "total_pages": len(pages),
            "mode": mode,
            "pages": response_pages
        }

    def extract_single_section(
        self,
        session_id: str,
        page_number: int,
        box_2d: List[int],
        mode: str,
        section_title: Optional[str] = None,
        custom_image: Optional[Image.Image] = None
    ) -> Dict[str, Any]:
        """
        Crops a specific user-selected region, runs Gemini JSON extraction with mode prompts,
        normalizes the output, and returns structured section data in real time.
        """
        from services.session_store import session_store

        os.makedirs("outputs/sections", exist_ok=True)

        if custom_image is not None:
            image = custom_image
            page_metadata = {"color": _get_mode_color(mode)}
        else:
            session = session_store.get_session(session_id)
            if not session:
                raise ValueError(f"Session {session_id} not found or expired.")
            image = session_store.get_page_image(session_id, page_number)
            if not image:
                raise ValueError(f"Page {page_number} not found in session {session_id}.")
            page_metadata = session.get("page_metadata", {}).get(page_number, {"color": _get_mode_color(mode)})

        width, height = image.size

        # Resolve Prompt based on Mode
        if mode == "existing":
            prompt = EXISTING_PROMPT
        elif mode == "proposed":
            prompt = PROPOSED_PROMPT
        elif mode == "depreciating":
            prompt = DEPRECIATING_PROMPT
        else:
            prompt = EXISTING_PROMPT

        # Convert normalized box_2d [ymin, xmin, ymax, xmax] to pixel coordinates
        ymin, xmin, ymax, xmax = [int(float(v)) for v in box_2d]
        x1 = int(min(xmin, xmax) * width / 1000)
        y1 = int(min(ymin, ymax) * height / 1000)
        x2 = int(max(xmin, xmax) * width / 1000)
        y2 = int(max(ymin, ymax) * height / 1000)

        # Exact crop with boundary guards
        crop_x1 = max(0, min(width - 20, x1))
        crop_y1 = max(0, min(height - 20, y1))
        crop_x2 = min(width, max(crop_x1 + 20, x2))
        crop_y2 = min(height, max(crop_y1 + 20, y2))

        cropped_image = image.crop((crop_x1, crop_y1, crop_x2, crop_y2)).convert("RGB")

        title = section_title or "Selected_Section"
        clean_name = re.sub(r'[^A-Za-z0-9]+', '_', title).strip('_') or "Section"
        crop_filename = f"crop_{session_id[:8]}_p{page_number}_{clean_name}.png"
        crop_path = os.path.join("outputs", "sections", crop_filename)
        cropped_image.save(crop_path, format="PNG")
        crop_url = f"/outputs/sections/{crop_filename}"

        # Extract JSON via Gemini with lossless PNG colors
        crop_buffer = io.BytesIO()
        cropped_image.save(crop_buffer, format="PNG")
        extracted_raw = self.gemini.extract_from_image(crop_buffer.getvalue(), prompt)
        normalized = normalize_bridge_json(extracted_raw, mode)

        if len(normalized.get("sections", [])) == 1:
            if not normalized["sections"][0].get("section_name") or normalized["sections"][0]["section_name"] == "Drawing Section":
                normalized["sections"][0]["section_name"] = title
        elif len(normalized.get("sections", [])) == 0:
            normalized["sections"] = [{
                "section_name": title,
                "values": []
            }]

        normalized["metadata"] = page_metadata

        section_result = {
            "page": page_number,
            "section_title": title,
            "box_2d": [ymin, xmin, ymax, xmax],
            "image_url": crop_url,
            "result": normalized
        }

        # Track in session
        session_store.add_extracted_section(session_id, section_result)

        return section_result

    def extract_batch_sections(
        self,
        session_id: str,
        mode: str,
        page_number: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Extracts all detected candidate sections for the given session and page in parallel.
        """
        from services.session_store import session_store
        session = session_store.get_session(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found or expired.")

        detected_map = session.get("detected_sections", {})
        sections_to_extract = []

        if page_number is not None:
            for sec in detected_map.get(page_number, []):
                sections_to_extract.append((page_number, sec))
        else:
            for p_num, sec_list in detected_map.items():
                for sec in sec_list:
                    sections_to_extract.append((p_num, sec))

        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            future_to_sec = {
                executor.submit(
                    self.extract_single_section,
                    session_id=session_id,
                    page_number=p_num,
                    box_2d=sec["box_2d"],
                    mode=mode,
                    section_title=sec.get("title", "Section")
                ): (p_num, sec)
                for p_num, sec in sections_to_extract
            }

            for future in concurrent.futures.as_completed(future_to_sec):
                try:
                    res = future.result()
                    results.append(res)
                except Exception as e:
                    p_num, sec = future_to_sec[future]
                    print(f"[Batch Extract Error] Failed to extract section {sec.get('title')}: {e}")

        return results

    def extract_selected_sections(
        self,
        session_id: str,
        mode: str,
        sections_to_extract: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Extracts structured JSON for a user-specified list of sections (detected or custom) in parallel.
        """
        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            future_to_sec = {
                executor.submit(
                    self.extract_single_section,
                    session_id=session_id,
                    page_number=sec.get("page_number", 1),
                    box_2d=sec["box_2d"],
                    mode=mode,
                    section_title=sec.get("section_title") or sec.get("title", "Section")
                ): sec
                for sec in sections_to_extract
            }

            for future in concurrent.futures.as_completed(future_to_sec):
                sec = future_to_sec[future]
                try:
                    res = future.result()
                    if "id" in sec:
                        res["id"] = sec["id"]
                    results.append(res)
                except Exception as e:
                    sec_title = sec.get("section_title") or sec.get("title", "Section")
                    print(f"[Selected Sections Extract Error] Failed to extract section {sec_title}: {e}")

        return results

    def detect_section_title(
        self,
        session_id: str,
        page_number: int,
        box_2d: List[int]
    ) -> str:
        """
        Fast section title detector for a user-drawn bounding box.
        Inspects the cropped image using vision models or vector text to discover the authentic drawing section title.
        """
        from services.session_store import session_store

        image = session_store.get_page_image(session_id, page_number)
        if not image:
            return "Custom Section"

        width, height = image.size
        ymin, xmin, ymax, xmax = [int(float(v)) for v in box_2d]

        x1 = max(0, int(min(xmin, xmax) * width / 1000))
        y1 = max(0, int(min(ymin, ymax) * height / 1000))
        x2 = min(width, int(max(xmin, xmax) * width / 1000))
        y2 = min(height, int(max(ymin, ymax) * height / 1000))

        if x2 <= x1 or y2 <= y1:
            return "Custom Section"

        cropped = image.crop((x1, y1, x2, y2)).convert("RGB")

        try:
            buf = io.BytesIO()
            cw, ch = cropped.size
            max_dim = 1200
            if max(cw, ch) > max_dim:
                scale = max_dim / max(cw, ch)
                proc_crop = cropped.resize((int(cw * scale), int(ch * scale)), Image.Resampling.LANCZOS)
            else:
                proc_crop = cropped

            proc_crop.save(buf, format="JPEG", quality=90)

            prompt = """
You are an expert civil & structural engineering drawing title reader.
Inspect this cropped region from a bridge drawing.
Look for the primary engineering heading / section title text (e.g. "SECTION A-A", "SECTIONAL ELEVATION AT A-A", "HALF SECTION & HALF ELEVATION AT D-D", "DETAILS OF PIER", "SITE PLAN", "HYDRAULIC DATA", "GENERAL NOTES", "BORE LOG", "RETAINING WALL", etc.).

Return ONLY a JSON object:
{"title": "EXTRACTED_TITLE"}

If no specific engineering title is visible in this crop, return:
{"title": "Custom Section"}
"""
            raw_res = self.gemini.extract_from_image(buf.getvalue(), prompt)
            if isinstance(raw_res, dict) and raw_res.get("title"):
                title = str(raw_res["title"]).strip()
                title = re.sub(r'^[\[\("]+|[\]\)"\.]+$', '', title).strip()
                if title and title.lower() != "drawing section" and len(title) >= 3:
                    return title
        except Exception as e:
            print(f"[Detect Section Title Note]: {e}")

        return "Custom Section"