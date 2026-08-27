DEDUPLICATION_PROMPT = """
You are an expert CIVIL & STRUCTURAL ENGINEERING DATA DEDUPLICATION & REFINEMENT SYSTEM.

Your task is to take the raw extracted JSON data of a bridge engineering drawing (extracted from multiple cropped sections) and produce a PERFECT, DEDUPLICATED, STANDARDIZED, and CLEAN final JSON output.

============================================================
DEDUPLICATION & REFINEMENT RULES
============================================================
1. SECTION-LEVEL MERGING & DEDUPLICATION:
   - If two sections have nearly identical names (e.g. "SECTIONAL ELEVATION A-A" and "SECTION A-A", or "TYPICAL PLAN OF PILE CAP AT A1" and "TYPICAL PLAN OF PIE CAP AT A1"), MERGE their values into a SINGLE section with the cleanest, most formal engineering section title.
   - Remove any section that has an empty values array.

2. VALUE-LEVEL DEDUPLICATION:
   - Inside each section, identify and eliminate duplicate or redundant parameters.
   - If two entries describe the same physical dimension with identical or near-identical values (e.g. "Clear Span: 18.3m" and "Clear Opening: 18.3m"), keep ONLY the single most descriptive and accurate entry.
   - If multiple distinct structural members exist (e.g. Pier P1 Width vs Pier P2 Width, Borehole 1 vs Borehole 2), preserve both with distinct, specific labels.

3. VALUE & UNIT STANDARDIZATION:
   - "label": Formal civil engineering name (e.g. "Rail Level", "Formation Level", "Clear Span", "Slab Thickness", "Safe Bearing Capacity").
   - "value": The EXACT numeric value or text string WITHOUT unit attached (e.g. "384.643", "18300", "1200", "M-40").
   - "unit": Standardized unit ("m", "mm", "cumec", "m/s", "T/m2", "kN/m2", or null if unitless).

4. METADATA PRESERVATION & NORMALIZATION:
   - Preserve and clean the top-level metadata:
     • "color": "grey" for existing, "red" for proposed, "green" for depreciating.
     • "bridge_no": Bridge number (e.g. "769/2" or "29/1").
     • "rdso_no": RDSO number or null.
     • "bridge_type": Formal bridge structure type (e.g. "PSC GIRDER", "RCC BOX", "OPEN WEB GIRDER").
     • "no of cells/span": Number of spans/cells (e.g. "1x18.3m", "3/6.1m").
     • "span_size": Span size (e.g. "18.3m", "76.2m").
     • "box_height(only for rcc box)": Height for RCC box or null.

============================================================
REQUIRED OUTPUT FORMAT
============================================================
Return ONLY a valid JSON array containing exactly one object:

[
  {
    "metadata": {
      "color": "grey",
      "bridge_no": "769/2",
      "rdso_no": null,
      "bridge_type": "PSC GIRDER",
      "no of cells/span": "1x18.3m",
      "span_size": "18.3m",
      "box_height(only for rcc box)": null
    },
    "sections": [
      {
        "section_name": "EXACT SECTION TITLE",
        "values": [
          {
            "label": "Rail Level",
            "value": "384.643",
            "unit": "m"
          }
        ]
      }
    ]
  }
]

ONLY return valid JSON. No markdown fences, no explanatory text.
"""
