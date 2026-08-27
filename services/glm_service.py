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

# Suppress verbose loggers
logging.getLogger("zhipuai").setLevel(logging.ERROR)
logging.getLogger("httpx").setLevel(logging.WARNING)


GLM_OCR_BOUNDARY_PROMPT = """
You are an expert CIVIL & STRUCTURAL ENGINEERING DRAWING LAYOUT & OCR PARSER (ocr.z.ai / Z.AI).
Analyze this engineering drawing and detect all distinct component boundaries, view boundaries, drawing details, tables, and notes.

Every drawing page contains multiple distinct boundary regions such as:
1. LONGITUDINAL ELEVATION / SECTIONAL ELEVATION
2. KEY PLAN / GENERAL LAYOUT PLAN
3. HALF TOP PLAN / HALF BOTTOM PLAN
4. PIER DETAILS / ABUTMENT DETAILS
5. CROSS SECTIONS (e.g. SECTION A-A, SECTION B-B, SECTION C-C)
6. PILE FOUNDATION PLAN / DETAILS
7. HYDRAULIC DATA / BORE LOG DATA
8. GENERAL NOTES / REINFORCEMENT SCHEDULE / TITLE BLOCK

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


class GlmService:
    """
    Z.AI / GLM-OCR Layout & Boundary Extraction Service (https://ocr.z.ai & https://api.z.ai).
    Directly uploads PDFs / images to Z.AI GLM-OCR to extract boundary coordinates and JSON layout details.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None
    ):
        load_dotenv(override=True)
        self.api_key = (
            api_key
            or os.getenv("ZAI_API_KEY")
            or os.getenv("ZHIPUAI_API_KEY")
            or os.getenv("Z_API_KEY")
            or os.getenv("GLM_API_KEY")
        )
        self.base_url = (
            base_url
            or os.getenv("ZAI_BASE_URL")
            or os.getenv("ZHIPUAI_BASE_URL")
            or "https://api.z.ai/api/paas/v4"
        ).rstrip("/")

        self.model = model or os.getenv("GLM_MODEL", "glm-ocr")
        self.candidate_models = ["glm-ocr", "glm-4.5v"]
        self.client = None


        if self.api_key:
            self._init_client()

    def _init_client(self):
        if not self.api_key:
            self.api_key = (
                os.getenv("ZAI_API_KEY")
                or os.getenv("ZHIPUAI_API_KEY")
                or os.getenv("Z_API_KEY")
                or os.getenv("GLM_API_KEY")
            )
        if not self.api_key:
            return

        try:
            from zhipuai import ZhipuAI
            self.client = ZhipuAI(api_key=self.api_key, base_url=self.base_url)
        except Exception as e:
            print(f"[Z.AI / GLM-OCR] SDK initialization note: {e}. Will use direct HTTP.")
            self.client = None

    def _file_to_base64_url(self, file_path: str, mime_type: str = "application/pdf") -> str:
        with open(file_path, "rb") as f:
            data = f.read()
        b64_str = base64.b64encode(data).decode("utf-8")
        return f"data:{mime_type};base64,{b64_str}"

    def _image_to_base64_url(self, image: Image.Image, max_dim: int = 2048) -> str:
        w, h = image.size
        if max(w, h) > max_dim:
            scale = max_dim / max(w, h)
            resized = image.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
        else:
            resized = image

        buffer = io.BytesIO()
        resized.save(buffer, format="PNG")
        b64_str = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return f"data:image/png;base64,{b64_str}"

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

    def parse_pdf_layout_api(self, pdf_path: str) -> Dict[int, List[Dict[str, Any]]]:
        """
        Uploads the full PDF directly to Z.AI layout_parsing endpoint (https://api.z.ai/api/paas/v4/layout_parsing).
        Returns a mapping of {page_number: [{"title": "...", "box_2d": [ymin, xmin, ymax, xmax]}]}
        """
        if not self.api_key:
            return {}

        pdf_data_url = self._file_to_base64_url(pdf_path, "application/pdf")
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "glm-ocr",
            "file": pdf_data_url
        }

        urls_to_try = [
            f"{self.base_url}/layout_parsing",
            "https://api.z.ai/api/paas/v4/layout_parsing",
            "https://open.bigmodel.cn/api/paas/v4/layout_parsing"
        ]
        unique_urls = list(dict.fromkeys(urls_to_try))

        for endpoint in unique_urls:
            try:
                print(f"[Z.AI / GLM-OCR] Uploading PDF to Layout Parsing API -> {endpoint}...")
                with httpx.Client(timeout=90.0) as client:
                    resp = client.post(endpoint, headers=headers, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        layout_details = data.get("layout_details", [])
                        if isinstance(layout_details, list) and layout_details:
                            page_results: Dict[int, List[Dict[str, Any]]] = {}
                            for p_idx, p_elements in enumerate(layout_details):
                                page_results[p_idx] = []
                                if not isinstance(p_elements, list):
                                    continue
                                for elem in p_elements:
                                    if not isinstance(elem, dict):
                                        continue
                                    title = elem.get("label") or elem.get("type") or elem.get("text") or "Section"
                                    bbox = elem.get("bbox") or elem.get("box_2d") or elem.get("box")
                                    if isinstance(bbox, list) and len(bbox) == 4:
                                        # BBox standard from layout parser: [x0, y0, x1, y1] or [ymin, xmin, ymax, xmax]
                                        v0, v1, v2, v3 = [int(float(v)) for v in bbox]
                                        # Normalize to [ymin, xmin, ymax, xmax]
                                        box_2d = [min(v1, v3), min(v0, v2), max(v1, v3), max(v0, v2)]
                                        page_results[p_idx].append({
                                            "title": str(title),
                                            "box_2d": box_2d
                                        })
                            if page_results:
                                print(f"[Z.AI / GLM-OCR] Layout Parsing API successfully parsed {len(page_results)} page(s)!")
                                return page_results
            except Exception as e:
                print(f"[Z.AI / GLM-OCR] Layout Parsing error with {endpoint}: {e}")
                continue

        return {}

    def parse_image_layout_api(self, image: Image.Image) -> List[Dict[str, Any]]:
        """
        Directly calls Z.AI GLM-OCR Layout Parsing endpoint (https://api.z.ai/api/paas/v4/layout_parsing)
        for an image (the exact backend powering ocr.z.ai).
        Extracts native bounding boxes (`bbox_2d` / `bbox`) and classified labels (`title`, `table`, `figure`, `text`).
        """
        if not self.api_key:
            return []

        image_data_url = self._image_to_base64_url(image)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "glm-ocr",
            "file": image_data_url
        }

        urls_to_try = [
            f"{self.base_url}/layout_parsing",
            "https://api.z.ai/api/paas/v4/layout_parsing",
            "https://open.bigmodel.cn/api/paas/v4/layout_parsing"
        ]

        for endpoint in list(dict.fromkeys(urls_to_try)):
            try:
                print(f"[ocr.z.ai / GLM-OCR] Calling Layout Parsing API -> {endpoint}...")
                with httpx.Client(timeout=8.0) as client:
                    resp = client.post(endpoint, headers=headers, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        layout_details = data.get("layout_details", [])
                        if isinstance(layout_details, list) and layout_details:
                            results = []
                            # layout_details can be a flat list of elements or list of pages
                            elements = layout_details[0] if layout_details and isinstance(layout_details[0], list) else layout_details
                            for elem in elements:
                                if not isinstance(elem, dict):
                                    continue
                                label = elem.get("label") or elem.get("type") or elem.get("text") or "Drawing Component"
                                bbox = elem.get("bbox_2d") or elem.get("bbox") or elem.get("box_2d") or elem.get("box")
                                if isinstance(bbox, list) and len(bbox) == 4:
                                    v0, v1, v2, v3 = [int(float(v)) for v in bbox]
                                    box_2d = [min(v1, v3), min(v0, v2), max(v1, v3), max(v0, v2)]
                                    results.append({
                                        "title": str(label).upper(),
                                        "box_2d": box_2d
                                    })
                            if results:
                                print(f"[ocr.z.ai / GLM-OCR] Layout Parsing returned {len(results)} native boundary boxes!")
                                return results
                    elif resp.status_code == 429 or resp.status_code == 401:
                        print(f"[ocr.z.ai / GLM-OCR Notice] API unavailable or balance required (Status {resp.status_code}).")
                        break
            except Exception as e:
                print(f"[ocr.z.ai / GLM-OCR] Layout Parsing note for {endpoint}: {e}")
                continue

        return []

    def extract_markdown(self, image: Image.Image) -> str:
        """
        Extracts full OCR text and tables from image in structured Markdown format via ocr.z.ai.
        """
        if not self.api_key:
            return ""
        image_data_url = self._image_to_base64_url(image)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "glm-ocr",
            "file": image_data_url
        }
        for ep in [f"{self.base_url}/layout_parsing", "https://api.z.ai/api/paas/v4/layout_parsing"]:
            try:
                with httpx.Client(timeout=60.0) as client:
                    resp = client.post(ep, headers=headers, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        return data.get("text", "") or data.get("content", "")
            except Exception:
                continue
        return ""

    def discover_sections(self, image: Image.Image) -> List[Dict[str, Any]]:
        """
        Sends the page image to Z.AI / GLM-OCR (ocr.z.ai) to detect section boundary boxes.
        First tries the native Layout Parsing API endpoint, then falls back to Visual Grounding Chat.
        Returns a list of section dicts: [{"title": "...", "box_2d": [ymin, xmin, ymax, xmax]}]
        """
        if not self.api_key:
            self.api_key = (
                os.getenv("ZAI_API_KEY")
                or os.getenv("ZHIPUAI_API_KEY")
                or os.getenv("Z_API_KEY")
                or os.getenv("GLM_API_KEY")
            )
            if self.api_key:
                self._init_client()

        if not self.api_key:
            print("[Z.AI / GLM-OCR] API Key not configured. Please set ZAI_API_KEY or ZHIPUAI_API_KEY in .env")
            return []

        # 1. First try native ocr.z.ai layout_parsing endpoint for direct boundary bboxes
        layout_sections = self.parse_image_layout_api(image)
        if layout_sections:
            return layout_sections

        # 2. Fallback to GLM-OCR Chat Visual Grounding
        image_data_url = self._image_to_base64_url(image)
        models_to_try = list(dict.fromkeys(self.candidate_models))

        for current_model in models_to_try:
            try:
                print(f"[Z.AI / GLM-OCR] Detecting drawing boundaries using model: {current_model}...")

                raw_content = None

                # Method 1: SDK Call
                if self.client:
                    try:
                        response = self.client.chat.completions.create(
                            model=current_model,
                            messages=[
                                {
                                    "role": "user",
                                    "content": [
                                        {
                                            "type": "image_url",
                                            "image_url": {"url": image_data_url}
                                        },
                                        {
                                            "type": "text",
                                            "text": GLM_OCR_BOUNDARY_PROMPT
                                        }
                                    ]
                                }
                            ],
                            temperature=0.1
                        )
                    except Exception as sdk_err:
                        err_msg = str(sdk_err)
                        if "1113" in err_msg or "recharge" in err_msg or "Insufficient balance" in err_msg:
                            print(f"[Z.AI / GLM-OCR Notice] Your Z.AI / Zhipu AI account has 0 remaining balance/credits. Please top up or recharge on https://z.ai / https://open.bigmodel.cn.")
                            return []
                        print(f"[Z.AI / GLM-OCR] Call note for {current_model}: {sdk_err}. Trying direct HTTP endpoint...")
                        raw_content = None


                # Method 2: Direct HTTP Call
                if not raw_content:
                    headers = {
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    }
                    payload = {
                        "model": current_model,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "image_url",
                                        "image_url": {"url": image_data_url}
                                    },
                                    {
                                        "type": "text",
                                        "text": GLM_OCR_BOUNDARY_PROMPT
                                    }
                                ]
                            }
                        ],
                        "temperature": 0.1
                    }
                    endpoints = [
                        f"{self.base_url}/chat/completions",
                        "https://api.z.ai/api/paas/v4/chat/completions",
                        "https://open.bigmodel.cn/api/paas/v4/chat/completions"
                    ]
                    for ep in list(dict.fromkeys(endpoints)):
                        try:
                            with httpx.Client(timeout=8.0) as http_client:
                                resp = http_client.post(ep, headers=headers, json=payload)
                                if resp.status_code == 200:
                                    res_json = resp.json()
                                    choices = res_json.get("choices", [])
                                    if choices:
                                        raw_content = choices[0].get("message", {}).get("content", "")
                                        if raw_content:
                                            break
                        except Exception:
                            continue

                if not raw_content:
                    continue

                parsed = self._extract_json_from_text(raw_content)

                sections_raw = []
                if isinstance(parsed, list):
                    sections_raw = parsed
                elif isinstance(parsed, dict):
                    for k in ["sections", "data", "results", "drawing_sections", "regions", "blocks", "layout"]:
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
                    print(f"[Z.AI / GLM-OCR] Successfully detected {len(valid_sections)} boundary sections:")
                    for idx, s in enumerate(valid_sections):
                        print(f"   [{idx + 1}] {s['title']} -> Bounds: {s['box_2d']}")
                    self.model = current_model
                    return valid_sections

            except Exception as e:
                print(f"[Z.AI / GLM-OCR] Error during boundary detection with {current_model}: {e}")
                continue

        return []
