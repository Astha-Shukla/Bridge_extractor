import io
import asyncio
import httpx
from PIL import Image, ImageDraw, ImageFont

async def main():
    print("Testing Section Title Detection & Multi-Crop APIs...")
    
    # 1. Create a test drawing with clear text headings
    img = Image.new("RGB", (1200, 900), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    
    # Draw mock drawing borders & text
    draw.rectangle([50, 50, 550, 400], outline=(0, 0, 0), width=3)
    draw.text((70, 70), "SECTION A-A", fill=(0, 0, 0))
    
    draw.rectangle([600, 50, 1150, 400], outline=(0, 0, 0), width=3)
    draw.text((620, 70), "DETAILS OF PIER CAP", fill=(0, 0, 0))
    
    draw.rectangle([50, 450, 550, 850], outline=(0, 0, 0), width=3)
    draw.text((70, 470), "HALF ELEVATION AT SECTION D-D", fill=(0, 0, 0))

    img_bytes = io.BytesIO()
    img.save(img_bytes, format='PNG')
    img_data = img_bytes.getvalue()

    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=180.0) as client:
        print("1. Uploading drawing to /api/document/prepare...")
        files = {"file": ("test_drawing_with_sections.png", img_data, "image/png")}
        data = {"mode": "existing"}
        res = await client.post("/api/document/prepare", files=files, data=data)
        assert res.status_code == 200, f"Prepare failed: {res.text}"
        session_info = res.json()
        session_id = session_info["session_id"]
        print(f"   Session ID: {session_id}")
        print(f"   Detected sections: {len(session_info['pages'][0]['detected_sections'])}")

        # 2. Test detect-title endpoint for custom crop 1
        print("2. Testing /api/section/detect-title for Section A-A region...")
        title_req1 = {
            "session_id": session_id,
            "page_number": 1,
            "box_2d": [50, 50, 400, 500]
        }
        res_t1 = await client.post("/api/section/detect-title", json=title_req1)
        assert res_t1.status_code == 200
        title1 = res_t1.json().get("title")
        print(f"   Recognized Title 1: '{title1}'")

        # 3. Test detect-title endpoint for custom crop 2
        print("3. Testing /api/section/detect-title for Details of Pier Cap region...")
        title_req2 = {
            "session_id": session_id,
            "page_number": 1,
            "box_2d": [50, 550, 400, 950]
        }
        res_t2 = await client.post("/api/section/detect-title", json=title_req2)
        assert res_t2.status_code == 200
        title2 = res_t2.json().get("title")
        print(f"   Recognized Title 2: '{title2}'")

        # 4. Test batch extraction of 3 cropped sections
        print("4. Testing /api/extract/selected-sections with 3 custom crops...")
        batch_req = {
            "session_id": session_id,
            "mode": "existing",
            "sections": [
                {"id": "crop_1", "page_number": 1, "box_2d": [50, 50, 400, 500], "section_title": title1},
                {"id": "crop_2", "page_number": 1, "box_2d": [50, 550, 400, 950], "section_title": title2},
                {"id": "crop_3", "page_number": 1, "box_2d": [450, 50, 850, 500], "section_title": "HALF ELEVATION AT SECTION D-D"}
            ]
        }
        res_batch = await client.post("/api/extract/selected-sections", json=batch_req)
        assert res_batch.status_code == 200, f"Batch extract failed: {res_batch.text}"
        batch_results = res_batch.json()
        print(f"   Extracted {len(batch_results)} sections successfully!")
        for item in batch_results:
            print(f"    -> Extracted: '{item.get('section_title')}' (id: {item.get('id')})")

    print("\nAll Multi-Crop & Title Recognition tests passed with flying colors!")

if __name__ == "__main__":
    asyncio.run(main())
