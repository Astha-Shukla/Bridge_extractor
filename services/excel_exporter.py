import io
import re
from typing import Dict, Any, List, Optional
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


def generate_styled_excel(
    gad_name: str = "Bridge GAD",
    existing_data: Optional[Dict[str, Any]] = None,
    proposed_data: Optional[Dict[str, Any]] = None,
    active_mode: str = "existing"
) -> bytes:
    """
    Generates a professional 3-column styled Excel (.xlsx) file matching the user specification:
      - Column A: Parameter / Section Header
      - Column B: EXISTING BRIDGE DETAILS (Black font)
      - Column C: PROPOSE BRIDGE DETAIL (Red font)
      - Section Banners: Dark Navy Blue (#1F3864) with White bold text
      - Sub-headers: Light Yellow (#FFF2CC) for Existing, Light Peach (#FCE4D6) for Proposed
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"

    # Ensure grid lines are visible
    ws.views.sheetView[0].showGridLines = True

    # -------------------------------------------------------------
    # STYLES & PALETTE DEFINITIONS
    # -------------------------------------------------------------
    font_family = "Calibri"

    font_gad_label = Font(name=font_family, size=11, bold=True, color="000000")
    font_gad_value = Font(name=font_family, size=11, bold=False, color="000000")

    font_header_existing = Font(name=font_family, size=11, bold=True, color="000000")
    font_header_proposed = Font(name=font_family, size=11, bold=True, color="C00000")

    font_col_label = Font(name=font_family, size=11, bold=True, color="000000")
    font_val_black_bold = Font(name=font_family, size=11, bold=True, color="000000")
    font_val_red_bold = Font(name=font_family, size=11, bold=True, color="FF0000")

    font_param_label = Font(name=font_family, size=11, bold=True, color="000000")
    font_val_existing = Font(name=font_family, size=11, bold=False, color="000000")
    font_val_proposed = Font(name=font_family, size=11, bold=False, color="FF0000")

    font_section_banner = Font(name=font_family, size=11, bold=True, color="FFFFFF")

    fill_existing_header = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
    fill_proposed_header = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
    fill_section_banner = PatternFill(start_color="1F3864", end_color="1F3864", fill_type="solid")

    align_left = Alignment(horizontal="left", vertical="center")
    align_center = Alignment(horizontal="center", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")

    thin_border_side = Side(border_style="thin", color="D9D9D9")
    data_border = Border(
        left=thin_border_side,
        right=thin_border_side,
        top=thin_border_side,
        bottom=thin_border_side
    )

    header_border = Border(
        left=Side(border_style="thin", color="BFBFBF"),
        right=Side(border_style="thin", color="BFBFBF"),
        top=Side(border_style="thin", color="BFBFBF"),
        bottom=Side(border_style="thin", color="BFBFBF")
    )

    # -------------------------------------------------------------
    # EXTRACT DATA FROM INPUTS
    # -------------------------------------------------------------
    ex_data = existing_data or {}
    pr_data = proposed_data or {}

    ex_meta = ex_data.get("metadata", {}) or {}
    pr_meta = pr_data.get("metadata", {}) or {}

    # Helper to lookup metadata with fallbacks
    def get_meta_val(meta_dict, keys):
        for k in keys:
            if k in meta_dict and meta_dict[k] is not None and str(meta_dict[k]).strip() != "":
                return str(meta_dict[k]).strip()
        return ""

    bridge_no_ex = get_meta_val(ex_meta, ["bridge_no", "bridge_number", "Bridge Number", "Bridge No"])
    bridge_no_pr = get_meta_val(pr_meta, ["bridge_no", "bridge_number", "Bridge Number", "Bridge No"]) or bridge_no_ex

    rdso_no_ex = get_meta_val(ex_meta, ["rdso_no", "RDSO No", "rdso_number", "RDSO NO."])
    rdso_no_pr = get_meta_val(pr_meta, ["rdso_no", "RDSO No", "rdso_number", "RDSO NO."]) or rdso_no_ex

    bridge_type_ex = get_meta_val(ex_meta, ["bridge_type", "Bridge Type", "type"])
    bridge_type_pr = get_meta_val(pr_meta, ["bridge_type", "Bridge Type", "type"]) or bridge_type_ex

    cells_span_ex = get_meta_val(ex_meta, ["No of cells/span", "no_of_cells_span", "cells_span", "No of cells"])
    cells_span_pr = get_meta_val(pr_meta, ["No of cells/span", "no_of_cells_span", "cells_span", "No of cells"]) or cells_span_ex

    span_size_ex = get_meta_val(ex_meta, ["Span size", "span_size", "Span Size", "span"])
    span_size_pr = get_meta_val(pr_meta, ["Span size", "span_size", "Span Size", "span"]) or span_size_ex

    box_height_ex = get_meta_val(ex_meta, ["box height", "box_height", "Box Height", "height"])
    box_height_pr = get_meta_val(pr_meta, ["box height", "box_height", "Box Height", "height"]) or box_height_ex

    # -------------------------------------------------------------
    # MAP DRAWING SECTIONS
    # -------------------------------------------------------------
    # Group parameters by section name
    # Structure: sections_dict = { "SECTION_NAME": [ {"label": ..., "ex_val": ..., "pr_val": ...} ] }
    sections_order = []
    sections_map = {}

    def normalize_sec_title(name: str) -> str:
        s = (name or "GENERAL DETAILS").strip().upper()
        s = re.sub(r'^[=\-_#\s]+|[=\-_#\s]+$', '', s).strip()
        return s or "GENERAL DETAILS"

    def add_section_items(source_data, is_proposed=False):
        if not source_data:
            return
        
        # Handle list of section items or sections array
        raw_sections = source_data.get("sections", [])
        if not isinstance(raw_sections, list):
            raw_sections = []

        for sec in raw_sections:
            sec_name = normalize_sec_title(sec.get("section_name") or sec.get("title") or "GENERAL DETAILS")
            if sec_name not in sections_map:
                sections_map[sec_name] = {}
                sections_order.append(sec_name)

            vals = sec.get("values", [])
            if isinstance(vals, list):
                for item in vals:
                    if isinstance(item, dict):
                        lbl = (item.get("label") or "").strip()
                        v = item.get("value")
                        val_str = "" if v is None else str(v).strip()
                        if not lbl:
                            continue
                        
                        lbl_norm = lbl.strip().upper()
                        if lbl_norm not in sections_map[sec_name]:
                            sections_map[sec_name][lbl_norm] = {
                                "label": lbl,
                                "ex_val": "",
                                "pr_val": ""
                            }
                        
                        if is_proposed:
                            sections_map[sec_name][lbl_norm]["pr_val"] = val_str
                        else:
                            sections_map[sec_name][lbl_norm]["ex_val"] = val_str

    add_section_items(ex_data, is_proposed=False)
    add_section_items(pr_data, is_proposed=True)

    # -------------------------------------------------------------
    # POPULATE EXCEL ROWS
    # -------------------------------------------------------------
    current_row = 1

    # ROW 1: GAD NAME
    ws.cell(row=current_row, column=1, value="GAD NAME *").font = font_gad_label
    ws.cell(row=current_row, column=1).alignment = align_left
    ws.cell(row=current_row, column=2, value=gad_name).font = font_gad_value
    ws.cell(row=current_row, column=2).alignment = align_left
    current_row += 1

    # ROW 2: HEADERS (EXISTING BRIDGE DETAILS | PROPOSE BRIDGE DETAIL)
    cell_b2 = ws.cell(row=current_row, column=2, value="EXISTING BRIDGE DETAILS")
    cell_b2.font = font_header_existing
    cell_b2.fill = fill_existing_header
    cell_b2.alignment = align_center
    cell_b2.border = header_border

    cell_c2 = ws.cell(row=current_row, column=3, value="PROPOSE BRIDGE DETAIL")
    cell_c2.font = font_header_proposed
    cell_c2.fill = fill_proposed_header
    cell_c2.alignment = align_center
    cell_c2.border = header_border
    current_row += 1

    # ROW 3: COLOR (BLACK | RED)
    ws.cell(row=current_row, column=1, value="COLOR").font = font_col_label
    ws.cell(row=current_row, column=1).alignment = align_left

    c_b3 = ws.cell(row=current_row, column=2, value="BLACK")
    c_b3.font = font_val_black_bold
    c_b3.alignment = align_center
    c_b3.border = data_border

    c_c3 = ws.cell(row=current_row, column=3, value="RED")
    c_c3.font = font_val_red_bold
    c_c3.alignment = align_center
    c_c3.border = data_border
    current_row += 1

    # ROW 4: BRIDGE NUMBER *
    ws.cell(row=current_row, column=1, value="BRIDGE NUMBER *").font = font_param_label
    ws.cell(row=current_row, column=1).alignment = align_left

    c_b4 = ws.cell(row=current_row, column=2, value=bridge_no_ex)
    c_b4.font = font_val_existing
    c_b4.alignment = align_center
    c_b4.border = data_border

    c_c4 = ws.cell(row=current_row, column=3, value=bridge_no_pr)
    c_c4.font = font_val_proposed
    c_c4.alignment = align_center
    c_c4.border = data_border
    current_row += 1

    # ROW 5: RDSO NO. *
    ws.cell(row=current_row, column=1, value="RDSO NO. *").font = font_param_label
    ws.cell(row=current_row, column=1).alignment = align_left

    c_b5 = ws.cell(row=current_row, column=2, value=rdso_no_ex)
    c_b5.font = font_val_existing
    c_b5.alignment = align_center
    c_b5.border = data_border

    c_c5 = ws.cell(row=current_row, column=3, value=rdso_no_pr)
    c_c5.font = font_val_proposed
    c_c5.alignment = align_center
    c_c5.border = data_border
    current_row += 1

    # ROW 6: BRIDGE Type *
    ws.cell(row=current_row, column=1, value="BRIDGE Type *").font = font_param_label
    ws.cell(row=current_row, column=1).alignment = align_left

    c_b6 = ws.cell(row=current_row, column=2, value=bridge_type_ex)
    c_b6.font = font_val_existing
    c_b6.alignment = align_center
    c_b6.border = data_border

    c_c6 = ws.cell(row=current_row, column=3, value=bridge_type_pr)
    c_c6.font = font_val_proposed
    c_c6.alignment = align_center
    c_c6.border = data_border
    current_row += 1

    # Helper function to write a section banner
    def write_section_banner(row_num, section_title):
        banner_text = f"--- {section_title.upper()} ---"
        for col_num in (1, 2, 3):
            c = ws.cell(row=row_num, column=col_num)
            c.fill = fill_section_banner
            c.font = font_section_banner
            if col_num == 1:
                c.value = banner_text
                c.alignment = align_left
            else:
                c.value = ""

    # -------------------------------------------------------------
    # 1. METADATA (BOX) SECTION
    # -------------------------------------------------------------
    current_row += 1  # Blank separator
    write_section_banner(current_row, "METADATA (BOX)")
    current_row += 1

    box_meta_fields = [
        ("NO OF CELLS / SPAN *", cells_span_ex, cells_span_pr),
        ("SPAN SIZE *", span_size_ex, span_size_pr),
        ("BOX HEIGHT ( only for rcc box * )", box_height_ex, box_height_pr),
    ]

    for label, ex_v, pr_v in box_meta_fields:
        ws.cell(row=current_row, column=1, value=label).font = font_param_label
        ws.cell(row=current_row, column=1).alignment = align_left

        c_b = ws.cell(row=current_row, column=2, value=ex_v)
        c_b.font = font_val_existing
        c_b.alignment = align_center
        c_b.border = data_border

        c_c = ws.cell(row=current_row, column=3, value=pr_v)
        c_c.font = font_val_proposed
        c_c.alignment = align_center
        c_c.border = data_border
        current_row += 1

    # -------------------------------------------------------------
    # 2. DYNAMIC & EXTRACTED DRAWING SECTIONS
    # -------------------------------------------------------------
    for sec_name in sections_order:
        items_dict = sections_map.get(sec_name, {})
        if not items_dict:
            continue

        current_row += 1  # Blank row separator
        write_section_banner(current_row, sec_name)
        current_row += 1

        for _, item_data in items_dict.items():
            label = item_data["label"]
            ex_val = item_data["ex_val"]
            pr_val = item_data["pr_val"]

            ws.cell(row=current_row, column=1, value=label).font = font_param_label
            ws.cell(row=current_row, column=1).alignment = align_left

            # If existing value is missing but mode is existing, leave blank
            c_b = ws.cell(row=current_row, column=2, value=ex_val)
            c_b.font = font_val_existing
            c_b.alignment = align_center if len(str(ex_val)) < 15 else align_left
            c_b.border = data_border

            c_c = ws.cell(row=current_row, column=3, value=pr_val)
            c_c.font = font_val_proposed
            c_c.alignment = align_center if len(str(pr_val)) < 15 else align_left
            c_c.border = data_border

            current_row += 1

    # -------------------------------------------------------------
    # COLUMN WIDTHS & FORMATTING
    # -------------------------------------------------------------
    ws.column_dimensions['A'].width = 58
    ws.column_dimensions['B'].width = 30
    ws.column_dimensions['C'].width = 30

    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()
