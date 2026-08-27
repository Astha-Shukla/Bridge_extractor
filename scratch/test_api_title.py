import asyncio
import httpx
from PIL import Image, ImageDraw
import io

async def main():
    print("Testing /api/section/detect-title endpoint...")
    
    # 1. Create a dummy test image with text
    test_img = Image.new("RGB", (1000, 800), color=(255, 255, 255))
    draw = ImageDraw.Draw(test_img)
    draw.rectangle([50, 50, 450, 350], outline=(0, 0, 0), width=2)
    draw.text((80, 80), "SECTIONAL ELEVATION AT A-A", fill=(0, 0, 0))

    buf = io.BytesIO()
    test_img.save(buf, format="PNG")
    img_bytes = buf.getvalue()

    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=60.0) as client:
        # Prepare
        print("Uploading drawing...")
        files = {"file": ("test_cad_drawing.png", img_bytes, "image/png")}
        data = {"mode": "existing"}
        res = await client.post("/api/document/prepare", files=files, data=data)
        assert res.status_code == 200, f"Prepare failed: {res.text}"
        session_info = res.json()
        session_id = session_info["session_id"]
        print(f"Session created: {session_id}")

        # Test Title Detection
        print("Calling /api/section/detect-title...")
        title_res = await client.post("/api/section/detect-title", json={
            "session_id": session_id,
            "page_number": 1,
            "box_2d": [50, 50, 350, 450]
        })
        assert title_res.status_code == 200
        detected = title_res.json()
        print(f"Server response title: '{detected.get('title')}'")
        assert "ELEVATION" in detected.get("title", "") or "SECTION" in detected.get("title", "")
        print("API test passed successfully!")

if __name__ == "__main__":
    asyncio.run(main())
