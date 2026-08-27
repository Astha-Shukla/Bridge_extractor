import os
import json
import time
import re
import logging
from typing import Any, Dict, Optional

from google import genai
from google.genai import types
from dotenv import load_dotenv

# Suppress internal SDK logging
logging.getLogger("google_genai").setLevel(logging.ERROR)
logging.getLogger("google_genai.models").setLevel(logging.ERROR)
logging.getLogger("google.genai").setLevel(logging.ERROR)


class GeminiService:

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        load_dotenv(override=True)
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        self.model = model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
        self.client: Optional[genai.Client] = None
        self.max_retries = 3
        self.fallback_models = ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.7-flash", "gemini-3-flash-preview"]


        if self.api_key:
            self._init_client()

    def _init_client(self):
        if not self.api_key:
            self.api_key = os.getenv("GEMINI_API_KEY")

        if not self.api_key:
            raise RuntimeError(
                "GEMINI_API_KEY environment variable is not set. "
                "Please set it in a .env file or your environment."
            )
        self.client = genai.Client(api_key=self.api_key)

    def _extract_json_from_text(self, text: str) -> Any:
        if not text:
            return None

        cleaned = text.strip()

        # 1. Direct JSON parse
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass

        # 2. Strip Markdown code fences ```json ... ```
        if "```" in cleaned:
            fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned, re.IGNORECASE)
            if fence_match:
                inner_text = fence_match.group(1).strip()
                try:
                    return json.loads(inner_text)
                except json.JSONDecodeError:
                    pass

        # 3. Search for outermost JSON object {...}
        obj_match = re.search(r"(\{[\s\S]*\})", cleaned)
        if obj_match:
            try:
                return json.loads(obj_match.group(1))
            except json.JSONDecodeError:
                pass

        # 4. Search for outermost JSON array [...]
        arr_match = re.search(r"(\[[\s\S]*\])", cleaned)
        if arr_match:
            try:
                return json.loads(arr_match.group(1))
            except json.JSONDecodeError:
                pass

        return None

    def extract_from_image(
        self,
        image_bytes: bytes,
        prompt: str
    ) -> Dict[str, Any]:

        if self.client is None:
            self._init_client()

        models_to_try = [self.model]
        for fb in self.fallback_models:
            if fb not in models_to_try:
                models_to_try.append(fb)

        last_error = ""

        # Detect MIME type
        mime_type = "image/jpeg" if (image_bytes.startswith(b'\xff\xd8\xff') or image_bytes.startswith(b'/9j/')) else "image/png"

        for current_model in models_to_try:
            for attempt in range(self.max_retries):
                try:
                    response = self.client.models.generate_content(
                        model=current_model,
                        contents=[
                            types.Part.from_bytes(
                                data=image_bytes,
                                mime_type=mime_type
                            ),
                            prompt
                        ],
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            temperature=0.1
                        )
                    )

                    result_text = ""
                    try:
                        if response.text:
                            result_text = response.text
                    except (AttributeError, ValueError):
                        if hasattr(response, "candidates") and response.candidates:
                            cand = response.candidates[0]
                            if cand.content and cand.content.parts:
                                result_text = "".join(
                                    [p.text for p in cand.content.parts if hasattr(p, "text") and p.text]
                                )

                    if not result_text.strip():
                        return {
                            "error": "Empty response from Gemini",
                            "raw_output": ""
                        }

                    parsed_json = self._extract_json_from_text(result_text)
                    if parsed_json is not None:
                        self.model = current_model
                        return parsed_json

                    return {
                        "error": "Gemini returned invalid JSON",
                        "raw_output": result_text
                    }

                except Exception as e:
                    error_text = str(e)
                    last_error = error_text

                    if "404" in error_text or "NOT_FOUND" in error_text:
                        break

                    if any(code in error_text for code in ["503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED"]):
                        if attempt < self.max_retries - 1:
                            wait_time = (2 ** (attempt + 1))
                            time.sleep(wait_time)
        return {
            "error": f"Gemini extraction failed: {last_error}",
            "raw_output": ""
        }

    def generate_json_from_text(
        self,
        prompt: str,
        input_text: str
    ) -> Any:
        """
        Calls Gemini with text prompt and input text, expecting a structured JSON response.
        """
        if self.client is None:
            self._init_client()

        models_to_try = [self.model]
        for fb in self.fallback_models:
            if fb not in models_to_try:
                models_to_try.append(fb)

        full_prompt = f"{prompt}\n\n============================================================\nINPUT DATA TO DEDUPLICATE & REFINE:\n============================================================\n{input_text}"

        for current_model in models_to_try:
            for attempt in range(self.max_retries):
                try:
                    response = self.client.models.generate_content(
                        model=current_model,
                        contents=full_prompt,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            temperature=0.1
                        )
                    )

                    result_text = ""
                    try:
                        if response.text:
                            result_text = response.text
                    except (AttributeError, ValueError):
                        if hasattr(response, "candidates") and response.candidates:
                            cand = response.candidates[0]
                            if cand.content and cand.content.parts:
                                result_text = "".join(
                                    [p.text for p in cand.content.parts if hasattr(p, "text") and p.text]
                                )

                    if result_text.strip():
                        parsed = self._extract_json_from_text(result_text)
                        if parsed is not None:
                            return parsed

                except Exception as e:
                    error_text = str(e)
                    if "404" in error_text or "NOT_FOUND" in error_text:
                        break
                    if any(code in error_text for code in ["503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED"]):
                        if attempt < self.max_retries - 1:
                            time.sleep(2 ** (attempt + 1))
                            continue
                    break

        return None