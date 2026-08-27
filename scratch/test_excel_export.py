import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import openpyxl
from services.excel_exporter import generate_styled_excel

ex_data = {
    "metadata": {
        "bridge_no": "273",
        "rdso_no": "RDSO/B-10152",
        "bridge_type": "RCC BOX",
        "No of cells/span": "1",
        "Span size": "1.2",
        "box height": "2.056"
    },
    "sections": [
        {
            "section_name": "L-SECTION",
            "values": [
                {"label": "CHAINAGE *", "value": "236343.022"},
                {"label": "SKEW ANGLE", "value": "0"},
                {"label": "DEGREE OF CURVE", "value": ""},
                {"label": "BED LEVEL *", "value": "15.852"},
                {"label": "FORMATION LEVEL *", "value": "19.258"},
                {"label": "RAIL LEVEL", "value": ""},
                {"label": "TC_DISTANCE", "value": "7.8"},
                {"label": "HFL", "value": "17.913"},
                {"label": "END DIST", "value": "3.425"}
            ]
        },
        {
            "section_name": "HYDROLOGY",
            "values": [
                {"label": "SCOUR DEPTH BELOW BED LEVEL", "value": "0"},
                {"label": "MAX SCOUR LEVEL", "value": "0"},
                {"label": "DISCHARGE", "value": "4.692"},
                {"label": "LINEAR WATERWAY", "value": "1.2"},
                {"label": "FLOW DIRECTION", "value": "L to R"}
            ]
        },
        {
            "section_name": "SOIL DATA",
            "values": [
                {"label": "SBC AT FOUNDATION OF RCC BOX", "value": "12.7"},
                {"label": "SBS AT FOUNDATION OF RETURN WALL / WING WALL / RETAINING WALL", "value": "15"}
            ]
        }
    ]
}

pr_data = {
    "metadata": {
        "bridge_no": "273",
        "rdso_no": "RDSO/B-10152",
        "bridge_type": "RCC BOX",
        "No of cells/span": "1",
        "Span size": "1.2",
        "box height": "2.071"
    },
    "sections": [
        {
            "section_name": "L-SECTION",
            "values": [
                {"label": "CHAINAGE *", "value": "236343.022"},
                {"label": "SKEW ANGLE", "value": "0"},
                {"label": "BED LEVEL *", "value": "15.852"},
                {"label": "FORMATION LEVEL *", "value": "19.273"},
                {"label": "TC_DISTANCE", "value": "7.8"},
                {"label": "HFL", "value": "17.913"},
                {"label": "END DIST", "value": "3.925"}
            ]
        },
        {
            "section_name": "HYDROLOGY",
            "values": [
                {"label": "SCOUR DEPTH BELOW BED LEVEL", "value": "0"},
                {"label": "MAX SCOUR LEVEL", "value": "0"},
                {"label": "DISCHARGE", "value": "4.692"}
            ]
        },
        {
            "section_name": "SOIL DATA",
            "values": [
                {"label": "SBC AT FOUNDATION OF RCC BOX", "value": "21.57"},
                {"label": "SBS AT FOUNDATION OF RETURN WALL / WING WALL / RETAINING WALL", "value": "21.57"}
            ]
        }
    ]
}

excel_bytes = generate_styled_excel(
    gad_name="Wardha River Crossing",
    existing_data=ex_data,
    proposed_data=pr_data
)

os.makedirs("scratch", exist_ok=True)
out_path = "scratch/test_styled_bridge_details.xlsx"
with open(out_path, "wb") as f:
    f.write(excel_bytes)

print(f"Generated {out_path} ({len(excel_bytes)} bytes)")

# Read back and inspect
wb = openpyxl.load_workbook(out_path)
ws = wb.active
for r in range(1, 35):
    col_a = ws.cell(row=r, column=1).value or ""
    col_b = ws.cell(row=r, column=2).value or ""
    col_c = ws.cell(row=r, column=3).value or ""
    if col_a or col_b or col_c:
        print(f"Row {r:02d}: | {str(col_a):<60} | {str(col_b):<20} | {str(col_c):<20} |")
