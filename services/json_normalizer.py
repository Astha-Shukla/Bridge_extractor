import re
from typing import Any, Dict, List


def _get_mode_color(mode: str) -> str:
    if mode == "existing":
        return "grey"
    elif mode == "proposed":
        return "red"
    elif mode == "depreciating":
        return "green"
    return "grey"


def normalize_section_values(raw_values: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw_values, list):
        if isinstance(raw_values, dict):
            res = []
            for k, v in raw_values.items():
                if v is not None:
                    v_str = str(v).strip()
                    if v_str and v_str.lower() not in ["null", "none", "n/a", "na"]:
                        res.append({
                            "label": str(k).replace("_", " ").title(),
                            "value": v_str,
                            "unit": None
                        })
            return res
        return []

    values = []
    for item in raw_values:
        if not isinstance(item, dict):
            continue
        label = item.get("label") or item.get("parameter") or item.get("name") or item.get("property") or item.get("key") or item.get("item") or item.get("description") or ""
        label = str(label).strip()

        value = item.get("value")
        if value is None:
            value = item.get("val") or item.get("dimension") or item.get("measurement") or item.get("data") or ""
        value = str(value).strip()

        unit = item.get("unit")
        if unit:
            unit = str(unit).strip()
        else:
            unit = None

        if label and value and value.lower() not in ["null", "none", "n/a", "na"]:
            values.append({
                "label": label,
                "value": value,
                "unit": unit
            })
    return values


def normalize_bridge_json(
    data: Any,
    mode: str
) -> Dict[str, Any]:
    """
    Normalizes any extraction response format into standard Bridge JSON schema.
    Handles single section dicts, list of sections, and full metadata+sections payloads.
    """
    color = _get_mode_color(mode)
    metadata = {
        "color": color,
        "bridge_no": None,
        "rdso_no": None,
        "bridge_type": None,
        "No of cells/span": None,
        "Span size": None,
        "box height": None
    }

    if not data:
        return {"metadata": metadata, "sections": []}

    # Case 1: List of sections or values
    if isinstance(data, list):
        sections = []
        for item in data:
            if not isinstance(item, dict):
                continue
            # If item contains metadata
            if "metadata" in item and isinstance(item["metadata"], dict):
                metadata = _merge_metadata(metadata, item["metadata"], color)
                if "sections" in item and isinstance(item["sections"], list):
                    for sub_sec in item["sections"]:
                        sec_name = sub_sec.get("section_name") or "Drawing Section"
                        raw_vals = sub_sec.get("values") or []
                        norm_vals = normalize_section_values(raw_vals)
                        sections.append({
                            "section_name": str(sec_name),
                            "values": norm_vals
                        })
                continue

            # If item is a section
            if "section_name" in item or "values" in item or "elements" in item:
                sec_name = item.get("section_name") or item.get("title") or "Drawing Section"
                raw_vals = item.get("values") or item.get("elements") or []
                norm_vals = normalize_section_values(raw_vals)
                sections.append({
                    "section_name": str(sec_name),
                    "values": norm_vals
                })
            # If item is a direct label/value dict
            elif "label" in item and "value" in item:
                norm_vals = normalize_section_values([item])
                sections.append({
                    "section_name": "Drawing Section",
                    "values": norm_vals
                })

        return {"metadata": metadata, "sections": sections}

    # Case 2: Dict payload
    if isinstance(data, dict):
        if "metadata" in data and isinstance(data["metadata"], dict):
            metadata = _merge_metadata(metadata, data["metadata"], color)
        
        # Also merge root-level metadata fields if present
        metadata = _merge_metadata(metadata, data, color)

        raw_sections = data.get("sections")
        if isinstance(raw_sections, list):
            sections = []
            for s in raw_sections:
                if isinstance(s, dict):
                    sec_name = s.get("section_name") or s.get("title") or "Drawing Section"
                    raw_vals = s.get("values") or s.get("elements") or []
                    norm_vals = normalize_section_values(raw_vals)
                    sections.append({
                        "section_name": str(sec_name),
                        "values": norm_vals
                    })
            return {"metadata": metadata, "sections": sections}

        if "section_name" in data or "values" in data:
            sec_name = data.get("section_name") or data.get("title") or "Drawing Section"
            raw_vals = data.get("values") or data.get("elements") or []
            norm_vals = normalize_section_values(raw_vals)
            return {
                "metadata": metadata,
                "sections": [{
                    "section_name": str(sec_name),
                    "values": norm_vals
                }]
            }

        # Check if root dict has direct civil properties (excluding standard metadata keys)
        direct_values = []
        meta_keys = [
            "bridge_no", "rdso_no", "bridge_type", "no of cells/span", "span size", "box height",
            "metadata", "sections", "color", "status", "error", "detail", "message", "debug", "raw_output"
        ]
        for k, v in data.items():
            if str(k).lower().strip() not in meta_keys and v is not None:
                val_str = str(v).strip()
                if val_str and val_str.lower() not in ["null", "none", "n/a", "na"]:
                    direct_values.append({
                        "label": str(k).replace("_", " ").title(),
                        "value": val_str,
                        "unit": None
                    })
        if direct_values:
            return {
                "metadata": metadata,
                "sections": [{
                    "section_name": "Drawing Details",
                    "values": direct_values
                }]
            }

    return {"metadata": metadata, "sections": []}


def _merge_metadata(target: Dict[str, Any], source: Dict[str, Any], color: str) -> Dict[str, Any]:
    key_map = {
        "bridge_no": "bridge_no",
        "bridge no": "bridge_no",
        "bridge_number": "bridge_no",
        "br_no": "bridge_no",
        "br no": "bridge_no",
        "bridge no.": "bridge_no",
        "rdso_no": "rdso_no",
        "rdso no": "rdso_no",
        "rdso": "rdso_no",
        "rdso drg no": "rdso_no",
        "rdso drg. no.": "rdso_no",
        "drg_no": "rdso_no",
        "drg no": "rdso_no",
        "drg. no.": "rdso_no",
        "drawing_no": "rdso_no",
        "drawing no": "rdso_no",
        "drawing no.": "rdso_no",
        "plan_no": "rdso_no",
        "plan no": "rdso_no",
        "bridge_type": "bridge_type",
        "bridge type": "bridge_type",
        "type": "bridge_type",
        "type of bridge": "bridge_type",
        "type of structure": "bridge_type",
        "structure": "bridge_type",
        "structure type": "bridge_type",
        "no of cells/span": "No of cells/span",
        "no of cells / span": "No of cells/span",
        "no_of_cells_span": "No of cells/span",
        "no. of cells/span": "No of cells/span",
        "no of spans": "No of cells/span",
        "cells/span": "No of cells/span",
        "cells": "No of cells/span",
        "spans": "No of cells/span",
        "span": "Span size",
        "span_size": "Span size",
        "span size": "Span size",
        "clear span": "Span size",
        "span length": "Span size",
        "box_height": "box height",
        "box height": "box height",
        "box height(only for rcc box)": "box height",
        "height": "box height",
        "box_size": "Span size",
    }

    target["color"] = color
    for k, v in source.items():
        if v is None:
            continue
        val_str = str(v).strip()
        if not val_str or val_str.lower() in ["null", "none", "n/a", "na", "-", "undefined"]:
            continue
        cleaned_k = str(k).lower().strip().replace(":", "")
        matched_field = key_map.get(cleaned_k)
        if matched_field:
            target[matched_field] = val_str
    return target