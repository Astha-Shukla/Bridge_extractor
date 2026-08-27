import os
import io
import asyncio
import httpx
from PIL import Image

async def main():
    print("Testing backend endpoints directly via HTTP...")
    
    # 1. Create a dummy test image if needed or use existing
    test_img = Image.new("RGB", (800, 600), color=(240, 240, 240))
    img_byte_arr = io.BytesIO()
    test_img.save(img_byte_arr, format='PNG')
    img_bytes = img_byte_arr.getvalue()

    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=30.0) as client:
        # Test prepare with image upload
        print("Uploading test image to /api/document/prepare...")
        files = {"file": ("test_drawing.png", img_bytes, "image/png")}
        data = {"mode": "existing"}
        response = await client.post("/api/document/prepare", files=files, data=data)
        print(f"Prepare status: {response.status_code}")
        assert response.status_code == 200, f"Failed: {response.text}"
        session_info = response.json()
        print(f"Session ID: {session_info['session_id']}")
        print(f"Total Pages: {session_info['total_pages']}")
        print(f"Detected sections: {len(session_info['pages'][0]['detected_sections'])}")
        
        session_id = session_info['session_id']
        
        # Test extract selected sections endpoint with 2 custom sections
        print("Testing /api/extract/selected-sections with 2 custom sections...")
        selected_payload = {
            "session_id": session_id,
            "mode": "existing",
            "sections": [
                {
                    "id": "custom_1",
                    "page_number": 1,
                    "box_2d": [50, 50, 400, 400],
                    "section_title": "Custom Section 1"
                },
                {
                    "id": "custom_2",
                    "page_number": 1,
                    "box_2d": [450, 50, 800, 400],
                    "section_title": "Custom Section 2"
                }
            ]
        }
        res = await client.post("/api/extract/selected-sections", json=selected_payload)
        print(f"Selected extraction status: {res.status_code}")
        assert res.status_code == 200, f"Failed: {res.text}"
        extracted_results = res.json()
        print(f"Extracted count: {len(extracted_results)}")
        for item in extracted_results:
            print(f" - Result: {item.get('section_title')} (id: {item.get('id')})")
            
        print("\nAll backend endpoints verified successfully!")

if __name__ == "__main__":
    asyncio.run(main())
