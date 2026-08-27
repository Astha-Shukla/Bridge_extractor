import os
import sys
sys.path.insert(0, os.path.abspath("."))

from PIL import Image, ImageDraw
from services.extraction_service import ExtractionService
from services.session_store import session_store

def test_title_detection():
    print("Testing ExtractionService.detect_section_title directly...")
    
    # Create test image with text
    img = Image.new("RGB", (1200, 900), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([50, 50, 550, 400], outline=(0, 0, 0), width=3)
    draw.text((70, 70), "SECTION A-A", fill=(0, 0, 0))

    session_id = "test_unit_session_123"
    session_store.create_session(
        session_id=session_id,
        filename="test.png",
        pages_data=[{"page_number": 1, "image": img}],
        page_metadata_map={1: {}},
        detected_sections_map={1: []}
    )

    extractor = ExtractionService()
    
    # Test title detection for Section A-A region
    box = [50, 50, 400, 500]
    title = extractor.detect_section_title(session_id, 1, box)
    print(f"Detected title: '{title}'")
    assert title is not None
    print("Direct title detection test completed successfully!")

if __name__ == "__main__":
    test_title_detection()
