SECTION_DISCOVERY_PROMPT = """
You are an expert CIVIL ENGINEERING DRAWING ANALYSIS SYSTEM.
Your task is to identify all distinct engineering sections in this drawing and provide their bounding boxes.

A section is a distinct drawing component, usually indicated by a title at its bottom, such as:
- ELEVATION OF EXIST. BRIDGE
- SECTIONAL ELEVATION A-A
- HALF BOTTOM HALF TOP PLAN
- TYPICAL PLAN OF ABUTMENT CAP
- SECTION B-B
- SECTION C-C
- BORELOG DETAIL
- TRACK DETAILS
- HYDRAULIC DATA
- TYPICAL DETAIL OF TOE WALL

For each identified section, provide its title and its bounding box encompassing the entire drawing for that section (including its dimensions and notes).
Return the result as a JSON array of objects, where each object has:
- "title": The title of the section.
- "box_2d": The bounding box in the format [ymin, xmin, ymax, xmax] scaled to 0-1000.

Example output:
[
  {
    "title": "SECTIONAL ELEVATION A-A",
    "box_2d": [200, 100, 500, 450]
  },
  {
    "title": "SECTION B-B",
    "box_2d": [550, 600, 800, 950]
  }
]

ONLY return valid JSON. No markdown, no explanations.
"""
