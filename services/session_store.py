import os
import time
import threading
from typing import Dict, Any, Optional, List
from PIL import Image

class SessionStore:
    """
    Thread-safe in-memory session manager with automated expiration
    for interactive document inspection and on-demand section extraction.
    """
    def __init__(self, ttl_seconds: int = 7200):
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._ttl = ttl_seconds

    def create_session(
        self,
        session_id: str,
        filename: str,
        pages_data: List[Dict[str, Any]],
        page_metadata_map: Dict[int, Dict[str, Any]],
        detected_sections_map: Dict[int, List[Dict[str, Any]]]
    ) -> Dict[str, Any]:
        with self._lock:
            self._cleanup_expired()
            session = {
                "session_id": session_id,
                "filename": filename,
                "created_at": time.time(),
                "pages": pages_data,
                "page_metadata": page_metadata_map,
                "detected_sections": detected_sections_map,
                "extracted_sections": []
            }
            self._sessions[session_id] = session
            return session

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            return self._sessions.get(session_id)

    def get_page_image(self, session_id: str, page_number: int) -> Optional[Image.Image]:
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return None
            for p in session.get("pages", []):
                if p["page_number"] == page_number:
                    return p["image"]
            return None

    def add_extracted_section(self, session_id: str, section_data: Dict[str, Any]):
        with self._lock:
            session = self._sessions.get(session_id)
            if session:
                session["extracted_sections"].append(section_data)

    def get_extracted_sections(self, session_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            session = self._sessions.get(session_id)
            if session:
                return session.get("extracted_sections", [])
            return []

    def _cleanup_expired(self):
        now = time.time()
        expired = [sid for sid, data in self._sessions.items() if now - data["created_at"] > self._ttl]
        for sid in expired:
            del self._sessions[sid]


# Global session store instance
session_store = SessionStore()
