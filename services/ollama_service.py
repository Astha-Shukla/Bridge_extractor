import os
import io
import re
import json
import base64
import logging
from typing import List, Dict, Any, Optional
import httpx
from PIL import Image
from dotenv import load_dotenv

logging.getLogger("httpx").setLevel(logging.WARNING)


OLLAMA_BOUNDARY_PROMPT = """
You are an expert CIVIL & STRUCTURAL ENGINEERING DRAWING LAYOUT ANALYSIS SYSTEM.
Analyze this entire engineering drawing image and detect all distinct component boundaries, view boundaries, drawing details, tables, and notes.

Every drawing page contains multiple distinct boundary regions such as:
1. LONGITUDINAL ELEVATION / SECTIONAL ELEVATION
2. KEY PLAN / GENERAL LAYOUT PLAN
3. HALF TOP PLAN / HALF BOTTOM PLAN
4. PIER DETAILS / ABUTMENT DETAILS
5. CROSS SECTIONS (e.g. SECTION A-A, SECTION B-B, SECTION C-C)
6. PILE FOUNDATION PLAN / DETAILS
7. HYDRAULIC DATA / BORE LOG DATA
8. GENERAL NOTES / REINFORCEMENT SCHEDULE / TITLE BLOCK

CRITICAL EXCLUSION RULE:
Do NOT extract small standalone monochrome existing-bridge sketches or reference insets (e.g. 'ELEVATION OF EXIST. BRIDGE', 'EXISTING BRIDGE DETAILS'). Focus exclusively on the main primary full-color composite drawing sections.

For EVERY distinct boundary/region:
1. "title": The title/header of that specific section (e.g. "LONGITUDINAL ELEVATION", "KEY PLAN", "SECTION A-A").
2. "box_2d": The exact boundary coordinates encompassing the entire section graphics, notes, and dimensions as [ymin, xmin, ymax, xmax] normalized to a 0-1000 scale.
   - ymin: Top boundary line (0 to 1000)
   - xmin: Left boundary line (0 to 1000)
   - ymax: Bottom boundary line (0 to 1000)
   - xmax: Right boundary line (0 to 1000)

Return ONLY a valid JSON array of objects with keys "title" and "box_2d". Do not output markdown code blocks or explanations.

Example output:
[
  {"title": "LONGITUDINAL ELEVATION", "box_2d": [75, 40, 485, 860]},
  {"title": "KEY PLAN", "box_2d": [500, 610, 785, 965]}
]
"""


class OllamaService:
    """
    Local Ollama Vision Service for 100% free offline boundary detection and section division.
    Supports MiniCPM-V (minicpm-v), Qwen2.5-VL (qwen2.5-vl), Llama 3.2 Vision (llama3.2-vision), or LLaVA.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None
    ):
        load_dotenv(override=True)
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/")
        self.model = model or os.getenv("OLLAMA_MODEL", "qwen2.5-vl")
        self.candidate_models = [self.model, "qwen2.5-vl", "minicpm-v", "llama3.2-vision", "llava"]

    def is_available(self) -> bool:
        """
        Checks if the local Ollama server is running and accessible.
        """
        try:
            with httpx.Client(timeout=2.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False

    def _image_to_base64(self, image: Image.Image, max_dim: int = 2048) -> str:
        w, h = image.size
        if max(w, h) > max_dim:
            scale = max_dim / max(w, h)
            resized = image.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
        else:
            resized = image

        buffer = io.BytesIO()
        resized.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

    def _extract_json_from_text(self, text: str) -> Any:
        if not text:
            return None
        cleaned = text.strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass

        if "```" in cleaned:
            match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned, re.IGNORECASE)
            if match:
                try:
                    return json.loads(match.group(1).strip())
                except json.JSONDecodeError:
                    pass

        arr_match = re.search(r"(\[[\s\S]*\])", cleaned)
        if arr_match:
            try:
                return json.loads(arr_match.group(1))
            except json.JSONDecodeError:
                pass

        obj_match = re.search(r"(\{[\s\S]*\})", cleaned)
        if obj_match:
            try:
                return json.loads(obj_match.group(1))
            except json.JSONDecodeError:
                pass

        items = []
        for m in re.finditer(r'([A-Za-z0-9\s\-_/]{3,60})[^\d\[]{1,20}\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]', cleaned):
            title = m.group(1).strip()
            coords = [int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))]
            items.append({"title": title, "box_2d": coords})
        if items:
            return items

        return None

    def discover_sections(self, image: Image.Image) -> List[Dict[str, Any]]:
        """
        Sends the page image to local Ollama (MiniCPM-V / Qwen2.5-VL) to detect drawing sections.
        Returns a list of section dicts: [{"title": "...", "box_2d": [ymin, xmin, ymax, xmax]}]
        """
        if not self.is_available():
            print("[Ollama Service] Local Ollama server is not running on http://localhost:11434.")
            return []

        b64_image = self._image_to_base64(image)
        models_to_try = list(dict.fromkeys(self.candidate_models))

        for current_model in models_to_try:
            try:
                print(f"[Ollama Service] Running local boundary detection with model: {current_model} (100% Free)...")
                payload = {
                    "model": current_model,
                    "messages": [
                        {
                            "role": "user",
                            "content": OLLAMA_BOUNDARY_PROMPT,
                            "images": [b64_image]
                        }
                    ],
                    "stream": False,
                    "options": {
                        "temperature": 0.1
                    }
                }

                with httpx.Client(timeout=120.0) as client:
                    resp = client.post(f"{self.base_url}/api/chat", json=payload)
                    if resp.status_code != 200:
                        continue

                    data = resp.json()
                    raw_content = data.get("message", {}).get("content", "")
                    if not raw_content:
                        continue

                    parsed = self._extract_json_from_text(raw_content)

                    sections_raw = []
                    if isinstance(parsed, list):
                        sections_raw = parsed
                    elif isinstance(parsed, dict):
                        for k in ["sections", "data", "results", "drawing_sections", "regions", "blocks"]:
                            if isinstance(parsed.get(k), list):
                                sections_raw = parsed[k]
                                break

                    valid_sections: List[Dict[str, Any]] = []
                    for item in sections_raw:
                        if not isinstance(item, dict):
                            continue
                        title = str(
                            item.get("title")
                            or item.get("name")
                            or item.get("label")
                            or item.get("text")
                            or ""
                        ).strip()
                        if not title:
                            title = "Drawing Component"

                        box = (
                            item.get("box_2d")
                            or item.get("bbox")
                            or item.get("box")
                            or item.get("coordinates")
                        )
                        if isinstance(box, list) and len(box) == 4:
                            try:
                                v0, v1, v2, v3 = [int(float(v)) for v in box]
                                ymin = max(0, min(1000, v0))
                                xmin = max(0, min(1000, v1))
                                ymax = max(0, min(1000, v2))
                                xmax = max(0, min(1000, v3))

                                if ymin > ymax:
                                    ymin, ymax = ymax, ymin
                                if xmin > xmax:
                                    xmin, xmax = xmax, xmin

                                if (ymax - ymin) > 20 and (xmax - xmin) > 20:
                                    valid_sections.append({
                                        "title": title,
                                        "box_2d": [ymin, xmin, ymax, xmax]
                                    })
                            except (ValueError, TypeError):
                                continue

                    if valid_sections:
                        print(f"[Ollama Service] Successfully detected {len(valid_sections)} boundary sections locally via {current_model}:")
                        for idx, s in enumerate(valid_sections):
                            print(f"   [{idx + 1}] {s['title']} -> Bounds: {s['box_2d']}")
                        return valid_sections

            except Exception as e:
                print(f"[Ollama Service] Error running model {current_model}: {e}")
                continue

        return []
