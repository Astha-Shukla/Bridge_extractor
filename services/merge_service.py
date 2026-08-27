import re
from typing import List, Dict, Any


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    value = str(value).lower()
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def merge_extracted_results(tile_results: List[Dict[str, Any]]) -> Dict[str, Any]:
    merged_metadata = {}
    sections_map = {}
    all_section_images = []

    for tile in tile_results:
        result = tile.get("result", {})
        tile_img_path = tile.get("image_path")
        sec_title = tile.get("section_title") or "Drawing Section"
        page_no = tile.get("page", 1)

        if tile_img_path:
            all_section_images.append({
                "page": page_no,
                "section_title": sec_title,
                "image_path": tile_img_path
            })

        # 1. Merge Metadata (keep non-null values)
        metadata = result.get("metadata", {})
        for k, v in metadata.items():
            if v and not merged_metadata.get(k):
                merged_metadata[k] = v

        # 2. Merge Sections
        sections = result.get("sections", [])
        for sec in sections:
            sec_name = sec.get("section_name", "").strip()
            norm_name = normalize_text(sec_name)

            if not norm_name:
                continue

            if norm_name not in sections_map:
                sections_map[norm_name] = {
                    "section_name": sec_name or "Drawing Section",
                    "image_path": tile_img_path,
                    "values": []
                }
            elif not sections_map[norm_name].get("image_path") and tile_img_path:
                sections_map[norm_name]["image_path"] = tile_img_path

            # Deduplicate values inside the section
            existing_values = {
                (normalize_text(v.get("label")), normalize_text(v.get("value")))
                for v in sections_map[norm_name]["values"]
            }

            for val in sec.get("values", []):
                val_label = val.get("label", "").strip()
                val_value = str(val.get("value", "")).strip()
                if not val_label or not val_value or val_value.lower() in ["null", "none"]:
                    continue

                val_key = (normalize_text(val_label), normalize_text(val_value))
                if val_key not in existing_values:
                    sections_map[norm_name]["values"].append({
                        "label": val_label,
                        "value": val_value,
                        "unit": val.get("unit")
                    })
                    existing_values.add(val_key)

    # Filter to sections that have values
    valid_sections = [s for s in sections_map.values() if s.get("values")]

    return {
        "metadata": merged_metadata,
        "section_images": all_section_images,
        "sections": valid_sections
    }