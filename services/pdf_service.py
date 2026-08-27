import io
import os
import re
from typing import List, Dict, Any, Optional

from PIL import Image
import pymupdf


# ============================================================
# DOCUMENT (PDF / IMAGE) -> PIL IMAGES
# ============================================================

def load_document_pages(
    file_path: str,
    dpi: int = 150
) -> List[Dict[str, Any]]:
    """
    Loads document pages from either a PDF or an Image file (PNG, JPG, JPEG, WEBP, BMP, TIFF).
    Returns:
        [
            {
                "page_number": 0,
                "image": PIL.Image (RGB)
            }
        ]
    """
    ext = os.path.splitext(file_path)[1].lower()
    if ext in ['.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tiff', '.tif']:
        img = Image.open(file_path).convert("RGB")
        return [{"page_number": 0, "image": img}]
    else:
        return render_pdf(file_path, dpi=dpi)


def render_pdf(
    pdf_path: str,
    dpi: int = 150
) -> List[Dict[str, Any]]:
    """
    Render PDF pages as PIL RGB images.

    150 DPI is intentionally used here to reduce RAM usage
    compared with the previous 180 DPI rendering.

    Returns:
        [
            {
                "page_number": 0,
                "image": PIL.Image
            }
        ]
    """

    pages: List[Dict[str, Any]] = []

    zoom = dpi / 72.0
    matrix = pymupdf.Matrix(
        zoom,
        zoom
    )

    with pymupdf.open(pdf_path) as document:

        for page_number in range(
            len(document)
        ):

            page = document[
                page_number
            ]

            pixmap = page.get_pixmap(
                matrix=matrix,
                alpha=False
            )

            try:

                image = Image.frombytes(
                    "RGB",
                    [
                        pixmap.width,
                        pixmap.height
                    ],
                    pixmap.samples
                )

            except Exception:

                image_bytes = pixmap.tobytes(
                    "png"
                )

                image = (
                    Image.open(
                        io.BytesIO(
                            image_bytes
                        )
                    )
                    .convert("RGB")
                )

            pages.append({
                "page_number":
                    page_number,
                "image":
                    image
            })

    return pages


def extract_heading_from_box(
    pdf_path: str,
    page_number: int,
    box_2d: List[int]
) -> Optional[str]:
    """
    Extracts structural section heading text located within a normalized [ymin, xmin, ymax, xmax] box.
    """
    if not pdf_path or not pdf_path.lower().endswith(".pdf") or not os.path.exists(pdf_path):
        return None

    try:
        ymin, xmin, ymax, xmax = box_2d
        with pymupdf.open(pdf_path) as doc:
            if page_number < 0 or page_number >= len(doc):
                return None
            page = doc[page_number]
            rect = page.rect
            pw, ph = rect.width, rect.height
            if pw <= 0 or ph <= 0:
                return None

            # Convert 0-1000 box to PDF coordinates
            x0 = (min(xmin, xmax) / 1000.0) * pw
            y0 = (min(ymin, ymax) / 1000.0) * ph
            x1 = (max(xmin, xmax) / 1000.0) * pw
            y1 = (max(ymin, ymax) / 1000.0) * ph

            crop_rect = pymupdf.Rect(x0, y0, x1, y1)
            blocks = page.get_text("blocks", clip=crop_rect)

            heading_patterns = [
                r'\b(HALF\s+SECTION\s+HALF\s+ELEVATION[^\n]*)',
                r'\b(SECTIONAL\s+ELEVATION[^\n]*)',
                r'\b(SECTION\s+[A-Z0-9\-_/\s]+)',
                r'\b(CROSS\s+SECTION[^\n]*)',
                r'\b(LONGITUDINAL\s+SECTION[^\n]*)',
                r'\b(TYPICAL\s+DETAILS?[^\n]*)',
                r'\b(DETAILS?\s+OF[^\n]*)',
                r'\b(HALF\s+TOP\s+PLAN[^\n]*)',
                r'\b(HALF\s+BOTTOM\s+PLAN[^\n]*)',
                r'\b(GENERAL\s+ELEVATION[^\n]*)',
                r'\b(ELEVATION[^\n]*)',
                r'\b(SITE\s+PLAN[^\n]*)',
                r'\b(KEY\s+PLAN[^\n]*)',
                r'\b(PLAN[^\n]*)',
                r'\b(BORE\s*LOG[^\n]*)',
                r'\b(GEOTECHNICAL\s+DATA[^\n]*)',
                r'\b(HYDRAULIC\s+DATA[^\n]*)',
                r'\b(GENERAL\s+NOTES[^\n]*)',
                r'\b(NOTES[^\n]*)',
            ]

            found_titles = []
            for b in blocks:
                if len(b) < 5:
                    continue
                text = b[4]
                if not text:
                    continue
                for line in text.split("\n"):
                    cleaned = _clean_text(line)
                    if len(cleaned) < 3 or len(cleaned) > 80:
                        continue
                    upper = cleaned.upper()
                    for pattern in heading_patterns:
                        match = re.search(pattern, upper, re.IGNORECASE)
                        if match:
                            found_titles.append(match.group(0).strip())
                            break

            if found_titles:
                found_titles.sort(key=len, reverse=True)
                return found_titles[0]

    except Exception as e:
        print(f"[Heading Box Extraction Note]: {e}")

    return None


# ============================================================
# TEXT HELPERS
# ============================================================

def _clean_text(
    text: str
) -> str:
    """
    Normalize extracted PDF text.
    """

    if not text:
        return ""

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


def _canonical_title(
    title: str
) -> str:
    """
    Canonical form used only for removing exact duplicate
    heading detections.

    IMPORTANT:
    We do NOT merge two sections just because their title
    happens to be the same unless they are literally detected
    as duplicate text in the same location.
    """

    return re.sub(
        r"[^A-Z0-9]",
        "",
        title.upper()
    )


def _clamp(
    value: float,
    minimum: float,
    maximum: float
) -> float:
    return max(
        minimum,
        min(maximum, value)
    )


def _to_normalized_box(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    page_width: float,
    page_height: float
) -> List[int]:
    """
    Convert PDF coordinates to:

        [ymin, xmin, ymax, xmax]

    normalized to 0-1000.
    """

    x0 = _clamp(
        x0,
        0,
        page_width
    )

    y0 = _clamp(
        y0,
        0,
        page_height
    )

    x1 = _clamp(
        x1,
        0,
        page_width
    )

    y1 = _clamp(
        y1,
        0,
        page_height
    )

    xmin = int(
        (x0 / page_width) * 1000
    )

    ymin = int(
        (y0 / page_height) * 1000
    )

    xmax = int(
        (x1 / page_width) * 1000
    )

    ymax = int(
        (y1 / page_height) * 1000
    )

    return [
        ymin,
        xmin,
        ymax,
        xmax
    ]


# ============================================================
# SECTION HEADING DETECTION
# ============================================================

SECTION_PATTERNS = [

    # Plans
    r"\bKEY\s+PLAN\b",
    r"\bHALF\s+TOP\s+PLAN\b",
    r"\bHALF\s+BOTTOM\s+PLAN\b",
    r"\bTOP\s+PLAN\b",
    r"\bBOTTOM\s+PLAN\b",
    r"\bPILE\s+FOUNDATION\s+PLAN\b",
    r"\bPLAN\s+OF\s+PIER\s+CAP\b",
    r"\bPLAN\s+OF\s+ABUTMENT\s+CAP\b",
    r"\bPLAN\s+OF\s+PIER\b",
    r"\bPLAN\s+OF\s+ABUTMENT\b",

    # Elevations
    r"\bLONGITUDINAL\s+ELEVATION\b",
    r"\bLONGITUDINAL\s+ELEVATION\s+OF\b",
    r"\bSECTIONAL\s+ELEVATION\b",
    r"\bELEVATION\s+OF\b",
    r"\bELEVATION\s+OF\s+EXISTING\b",
    r"\bELEVATION\s+OF\s+PROPOSED\b",
    r"\bEXISTING\s+BRIDGE\s+ELEVATION\b",
    r"\bPROPOSED\s+BRIDGE\s+ELEVATION\b",

    # Sections
    r"\bSECTION\s+[A-Z0-9][A-Z0-9\-]*\b",
    r"\bSECTION\s+[A-Z0-9]\s*[-–]\s*[A-Z0-9]\b",
    r"\bCROSS\s+SECTION\b",

    # Details
    r"\bABUTMENT\s+DETAILS?\b",
    r"\bPIER\s+DETAILS?\b",
    r"\bPIER\s+CAP\s+DETAILS?\b",
    r"\bPILE\s+DETAILS?\b",
    r"\bTRACK\s+DETAILS?\b",
    r"\bTRACK\s+AND\s+BRIDGE\s+DETAILS?\b",
    r"\bTYPICAL\s+DETAIL\b",
    r"\bTYPICAL\s+DETAILS\b",
    r"\bTYPICAL\s+PLAN\b",
    r"\bDETAIL\s+AT\b",

    # Engineering data
    r"\bHYDRAULIC\s+DATA\b",
    r"\bBORE\s*LOG\b",
    r"\bBORE\s*LOG\s+DETAILS?\b",
    r"\bDEPTH\s+OF\s+SCOUR\b",
    r"\bSCOUR\s+LEVEL\b",

    # Foundation
    r"\bFOUNDATION\s+PLAN\b",
    r"\bFOUNDATION\s+DETAILS?\b",

    # Wall details
    r"\bTOE\s+WALL\b",
    r"\bRETAINING\s+WALL\b",
]


# ============================================================
# FALSE POSITIVE FILTERS
# ============================================================

BLACKLIST_PREFIXES = [

    "NOTE",
    "NOTES",
    "GENERAL NOTES",

    "REF",
    "REFERENCE",

    "SCALE",

    "CRS",
    "C/C",
    "CL OF",
    "C OF",

    "WIDTH OF",
    "HEIGHT OF",
    "DEPTH OF",

    "AT CH:",
    "AT CH",

    "SIGNATURE",
    "APPROVED",

    "DETAILED ENGINEERING",

    "1)",
    "2)",
    "3)",
    "4)",
    "5)",
    "6)",
    "7)",
    "8)",
    "9)",

    "1.",
    "2.",
    "3.",
    "4.",
    "5.",
]


def _looks_like_section_heading(
    text: str
) -> bool:
    """
    Determine whether a PDF text line looks like a
    section/drawing heading.

    This is ONLY a fallback detector.

    Primary logical section detection should come from GLM.
    """

    text = _clean_text(
        text
    )

    if not text:
        return False

    if len(text) < 4:
        return False

    if len(text) > 80:
        return False

    upper = text.upper()

    # Avoid long paragraphs.
    if len(
        upper.split()
    ) > 12:
        return False

    # Avoid numbered notes.
    for prefix in BLACKLIST_PREFIXES:

        if upper.startswith(
            prefix
        ):
            return False

    # Strong engineering heading pattern.
    for pattern in SECTION_PATTERNS:

        if re.search(
            pattern,
            upper
        ):
            return True

    return False


# ============================================================
# SPECIAL FALSE POSITIVE HANDLING
# ============================================================

def _is_false_section(
    title: str
) -> bool:

    upper = title.upper()

    # These are common text occurrences that can accidentally
    # contain the word SECTION.
    false_patterns = [

        "NAGPUR",
        "DIVISION",
        "RAILWAY",
        "SOLAPUR-OSMANABAD",

        "SECTION OF WORK",
        "SECTION ENGINEER",
        "SECTION OFFICE",

        "GENERAL ARRANGEMENT",
        "GAD OF",

        "DRAWING SECTION",
        "SHEET SECTION",

    ]

    for pattern in false_patterns:

        if pattern in upper:
            return True

    # A generic "SECTION" alone is not a useful region.
    if upper in {
        "SECTION",
        "SECTIONAL",
        "SECTION DETAILS",
    }:
        return True

    return False


# ============================================================
# DUPLICATE HEADING HANDLING
# ============================================================

def _deduplicate_anchors(
    anchors: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """
    Remove duplicate OCR/PDF-text detections.

    IMPORTANT:
    Same title in two DIFFERENT physical locations is allowed.

    Example:

        SECTION B-B
        SECTION B-B

    at two different locations should remain two sections.

    We only merge headings that are physically very close.
    """

    result: List[
        Dict[str, Any]
    ] = []

    for anchor in anchors:

        duplicate = False

        key = _canonical_title(
            anchor["title"]
        )

        for existing in result:

            existing_key = (
                _canonical_title(
                    existing["title"]
                )
            )

            if key != existing_key:
                continue

            dx = abs(
                anchor["cx"] -
                existing["cx"]
            )

            dy = abs(
                anchor["cy"] -
                existing["cy"]
            )

            # Same heading detected twice in almost
            # the same physical location.
            if (
                dx < 40
                and dy < 40
            ):

                # Keep the larger text block.
                old_area = (
                    (
                        existing["x1"]
                        - existing["x0"]
                    )
                    *
                    (
                        existing["y1"]
                        - existing["y0"]
                    )
                )

                new_area = (
                    (
                        anchor["x1"]
                        - anchor["x0"]
                    )
                    *
                    (
                        anchor["y1"]
                        - anchor["y0"]
                    )
                )

                if new_area > old_area:

                    existing.update(
                        anchor
                    )

                duplicate = True

                break

        if not duplicate:
            result.append(
                anchor
            )

    return result


# ============================================================
# FIND NEARBY DRAWING CONTENT
# ============================================================

def _find_nearby_blocks(
    blocks: List[Any],
    anchor: Dict[str, Any],
    page_width: float,
    page_height: float
) -> List[Any]:
    """
    Find text blocks spatially related to a heading.

    This is used only to make the CAD/PDF fallback box
    slightly more intelligent.
    """

    cx = anchor["cx"]
    cy = anchor["cy"]

    nearby = []

    max_x_distance = (
        page_width * 0.30
    )

    max_y_distance = (
        page_height * 0.22
    )

    for block in blocks:

        if len(block) < 5:
            continue

        x0, y0, x1, y1, text = (
            block[:5]
        )

        if not text:
            continue

        block_cx = (
            x0 + x1
        ) / 2

        block_cy = (
            y0 + y1
        ) / 2

        if (
            abs(block_cx - cx)
            <= max_x_distance
            and
            abs(block_cy - cy)
            <= max_y_distance
        ):
            nearby.append(
                block
            )

    return nearby


# ============================================================
# BUILD FALLBACK BOX
# ============================================================

def _build_fallback_box(
    anchor: Dict[str, Any],
    all_blocks: List[Any],
    page_width: float,
    page_height: float
):
    """
    Build a logical-ish box around a heading.

    This does NOT create a page grid.

    The box is based on the type of engineering heading and
    nearby PDF text.

    GLM should normally provide the final boundaries.
    """

    title = anchor[
        "title"
    ].upper()

    cx = anchor[
        "cx"
    ]

    cy = anchor[
        "cy"
    ]

    # --------------------------------------------------------
    # KEY PLAN
    # --------------------------------------------------------

    if "KEY PLAN" in title:

        nearby = [
            b
            for b in all_blocks
            if (
                abs(
                    (
                        b[0] + b[2]
                    ) / 2
                    - cx
                )
                < page_width * 0.40
                and
                abs(
                    (
                        b[1] + b[3]
                    ) / 2
                    - cy
                )
                < page_height * 0.22
            )
        ]

        if nearby:

            x0 = min(
                b[0]
                for b in nearby
            )

            y0 = min(
                b[1]
                for b in nearby
            )

            x1 = max(
                b[2]
                for b in nearby
            )

            y1 = max(
                b[3]
                for b in nearby
            )

            return (
                max(
                    0,
                    x0 - 80
                ),
                max(
                    0,
                    y0 - 80
                ),
                min(
                    page_width,
                    x1 + 80
                ),
                min(
                    page_height,
                    y1 + 80
                )
            )

        return (
            max(
                0,
                cx - page_width * 0.30
            ),
            max(
                0,
                cy - page_height * 0.14
            ),
            min(
                page_width,
                cx + page_width * 0.30
            ),
            min(
                page_height,
                cy + page_height * 0.14
            )
        )

    # --------------------------------------------------------
    # ELEVATIONS
    # --------------------------------------------------------

    if (
        "ELEVATION"
        in title
    ):

        return (
            max(
                0,
                anchor["x0"]
                - page_width * 0.42
            ),
            max(
                0,
                anchor["y0"]
                - page_height * 0.24
            ),
            min(
                page_width,
                anchor["x1"]
                + page_width * 0.35
            ),
            min(
                page_height,
                anchor["y1"]
                + page_height * 0.18
            )
        )

    # --------------------------------------------------------
    # HALF TOP / HALF BOTTOM
    # --------------------------------------------------------

    if (
        "HALF TOP"
        in title
        or
        "HALF BOTTOM"
        in title
    ):

        return (
            max(
                0,
                anchor["x0"]
                - page_width * 0.40
            ),
            max(
                0,
                anchor["y0"]
                - page_height * 0.18
            ),
            min(
                page_width,
                anchor["x1"]
                + page_width * 0.35
            ),
            min(
                page_height,
                anchor["y1"]
                + page_height * 0.18
            )
        )

    # --------------------------------------------------------
    # LARGE PLANS
    # --------------------------------------------------------

    plan_keywords = [
        "PLAN",
        "FOUNDATION",
        "PILE",
        "ABUTMENT",
        "PIER CAP",
        "TOE WALL",
        "RETAINING WALL",
    ]

    if any(
        keyword in title
        for keyword in plan_keywords
    ):

        return (
            max(
                0,
                anchor["x0"]
                - page_width * 0.35
            ),
            max(
                0,
                anchor["y0"]
                - page_height * 0.18
            ),
            min(
                page_width,
                anchor["x1"]
                + page_width * 0.35
            ),
            min(
                page_height,
                anchor["y1"]
                + page_height * 0.22
            )
        )

    # --------------------------------------------------------
    # SECTION / CROSS SECTION
    # --------------------------------------------------------

    if (
        "SECTION"
        in title
        or
        "CROSS SECTION"
        in title
    ):

        return (
            max(
                0,
                anchor["x0"]
                - page_width * 0.28
            ),
            max(
                0,
                anchor["y0"]
                - page_height * 0.20
            ),
            min(
                page_width,
                anchor["x1"]
                + page_width * 0.28
            ),
            min(
                page_height,
                anchor["y1"]
                + page_height * 0.25
            )
        )

    # --------------------------------------------------------
    # TABLE / DATA / DETAILS
    # --------------------------------------------------------

    nearby = _find_nearby_blocks(
        all_blocks,
        anchor,
        page_width,
        page_height
    )

    if nearby:

        x0 = min(
            b[0]
            for b in nearby
        )

        y0 = min(
            b[1]
            for b in nearby
        )

        x1 = max(
            b[2]
            for b in nearby
        )

        y1 = max(
            b[3]
            for b in nearby
        )

        return (
            max(
                0,
                x0 - 60
            ),
            max(
                0,
                y0 - 60
            ),
            min(
                page_width,
                x1 + 60
            ),
            min(
                page_height,
                y1 + 60
            )
        )

    # --------------------------------------------------------
    # GENERAL FALLBACK
    # --------------------------------------------------------

    return (
        max(
            0,
            anchor["x0"]
            - page_width * 0.20
        ),
        max(
            0,
            anchor["y0"]
            - page_height * 0.18
        ),
        min(
            page_width,
            anchor["x1"]
            + page_width * 0.20
        ),
        min(
            page_height,
            anchor["y1"]
            + page_height * 0.20
        )
    )


# ============================================================
# REMOVE HEAVILY OVERLAPPING FALLBACK BOXES
# ============================================================

def _intersection_area(
    box_a,
    box_b
) -> float:

    ax0, ay0, ax1, ay1 = box_a
    bx0, by0, bx1, by1 = box_b

    x0 = max(
        ax0,
        bx0
    )

    y0 = max(
        ay0,
        by0
    )

    x1 = min(
        ax1,
        bx1
    )

    y1 = min(
        ay1,
        by1
    )

    if (
        x1 <= x0
        or
        y1 <= y0
    ):
        return 0.0

    return (
        (x1 - x0)
        *
        (y1 - y0)
    )


def _box_area(
    box
) -> float:

    x0, y0, x1, y1 = box

    if (
        x1 <= x0
        or
        y1 <= y0
    ):
        return 0.0

    return (
        (x1 - x0)
        *
        (y1 - y0)
    )


def _remove_heavy_overlaps(
    sections: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """
    Remove duplicate fallback boxes.

    This is NOT a grid.

    If two sections overlap heavily, keep the one with the
    stronger/more specific heading.

    We do NOT merge sections just because their titles match.
    """

    if len(sections) <= 1:
        return sections

    result: List[
        Dict[str, Any]
    ] = []

    # Smaller / more focused regions first.
    ordered = sorted(
        sections,
        key=lambda s: (
            _box_area(
                s["_pdf_box"]
            )
        )
    )

    for candidate in ordered:

        candidate_box = (
            candidate["_pdf_box"]
        )

        candidate_area = (
            _box_area(
                candidate_box
            )
        )

        if candidate_area <= 0:
            continue

        should_skip = False

        for existing in result:

            existing_box = (
                existing["_pdf_box"]
            )

            existing_area = (
                _box_area(
                    existing_box
                )
            )

            intersection = (
                _intersection_area(
                    candidate_box,
                    existing_box
                )
            )

            if intersection <= 0:
                continue

            overlap_candidate = (
                intersection /
                candidate_area
            )

            overlap_existing = (
                intersection /
                existing_area
                if existing_area > 0
                else 0
            )

            # If candidate is almost entirely inside an
            # existing box, skip it.
            if overlap_candidate > 0.88:

                should_skip = True
                break

            # If existing is almost entirely inside candidate,
            # replace existing with candidate only if candidate
            # has a more specific/stronger heading.
            if overlap_existing > 0.88:

                existing_title = (
                    existing["title"]
                    .upper()
                )

                candidate_title = (
                    candidate["title"]
                    .upper()
                )

                existing_specific = (
                    len(
                        existing_title.split()
                    )
                )

                candidate_specific = (
                    len(
                        candidate_title.split()
                    )
                )

                if (
                    candidate_specific
                    >
                    existing_specific
                ):

                    result.remove(
                        existing
                    )

                else:

                    should_skip = True

                break

        if not should_skip:

            result.append(
                candidate
            )

    return result


# ============================================================
# MAIN CAD/PDF FALLBACK
# ============================================================

def extract_cad_sections_instant(
    pdf_path: str,
    page_number: int = 0
) -> List[Dict[str, Any]]:
    """
    PDF/CAD text based fallback section detector.

    IMPORTANT:

    This is NOT the primary section detector.

    Primary detector:
        GLM visual logical-boundary detection

    This function is only used when GLM returns no valid
    logical sections.

    It detects actual engineering headings from PDF text
    and creates a region around each heading.

    It DOES NOT:
        - divide the page into 2x2
        - divide the page into 3x3
        - create equal grid cells
        - tile the entire page
        - force every part of the page into a section
    """

    anchors: List[
        Dict[str, Any]
    ] = []

    if not pdf_path.lower().endswith(".pdf"):
        return []

    # --------------------------------------------------------
    # Open PDF
    # --------------------------------------------------------

    with pymupdf.open(
        pdf_path
    ) as document:

        if (
            page_number < 0
            or
            page_number >= len(
                document
            )
        ):
            return []

        page = document[
            page_number
        ]

        page_rect = page.rect

        page_width = (
            page_rect.width
        )

        page_height = (
            page_rect.height
        )

        if (
            page_width <= 0
            or
            page_height <= 0
        ):
            return []

        blocks = page.get_text(
            "blocks"
        )

        # ----------------------------------------------------
        # Detect section headings
        # ----------------------------------------------------

        for block in blocks:

            if len(block) < 5:
                continue

            x0, y0, x1, y1, text = (
                block[:5]
            )

            if not text:
                continue

            if (
                x1 <= x0
                or
                y1 <= y0
            ):
                continue

            lines = text.split(
                "\n"
            )

            for raw_line in lines:

                title = _clean_text(
                    raw_line
                )

                if not title:
                    continue

                if not _looks_like_section_heading(
                    title
                ):
                    continue

                if _is_false_section(
                    title
                ):
                    continue

                anchors.append({
                    "title":
                        title,

                    "x0":
                        float(x0),

                    "y0":
                        float(y0),

                    "x1":
                        float(x1),

                    "y1":
                        float(y1),

                    "cx":
                        (
                            float(x0)
                            +
                            float(x1)
                        ) / 2.0,

                    "cy":
                        (
                            float(y0)
                            +
                            float(y1)
                        ) / 2.0,
                })

    # --------------------------------------------------------
    # No headings
    # --------------------------------------------------------

    if not anchors:
        print(
            "[CAD] "
            "No section headings found."
        )

        return []

    # --------------------------------------------------------
    # Remove duplicate PDF detections
    # --------------------------------------------------------

    anchors = _deduplicate_anchors(
        anchors
    )

    # --------------------------------------------------------
    # Build section boxes
    # --------------------------------------------------------

    sections: List[
        Dict[str, Any]
    ] = []

    with pymupdf.open(
        pdf_path
    ) as document:

        page = document[
            page_number
        ]

        blocks = page.get_text(
            "blocks"
        )

        page_width = (
            page.rect.width
        )

        page_height = (
            page.rect.height
        )

    for anchor in anchors:

        pdf_box = (
            _build_fallback_box(
                anchor,
                blocks,
                page_width,
                page_height
            )
        )

        x0, y0, x1, y1 = (
            pdf_box
        )

        # Sanity checks
        if (
            x1 <= x0
            or
            y1 <= y0
        ):
            continue

        width = (
            x1 - x0
        )

        height = (
            y1 - y0
        )

        # Reject extremely tiny regions.
        if (
            width < page_width * 0.03
            or
            height < page_height * 0.025
        ):
            continue

        normalized_box = (
            _to_normalized_box(
                x0,
                y0,
                x1,
                y1,
                page_width,
                page_height
            )
        )

        sections.append({
            "title":
                anchor["title"],

            "box_2d":
                normalized_box,

            "confidence":
                0.45,

            # Internal value used only for overlap
            # cleanup. Removed before return.
            "_pdf_box":
                (
                    x0,
                    y0,
                    x1,
                    y1
                )
        })

    if not sections:

        print(
            "[CAD] "
            "No usable fallback sections."
        )

        return []

    # --------------------------------------------------------
    # Remove heavily overlapping fallback regions
    # --------------------------------------------------------

    sections = _remove_heavy_overlaps(
        sections
    )

    # --------------------------------------------------------
    # Remove internal fields
    # --------------------------------------------------------

    for section in sections:

        section.pop(
            "_pdf_box",
            None
        )

    # --------------------------------------------------------
    # Sort top -> bottom -> left -> right
    # --------------------------------------------------------

    sections.sort(
        key=lambda section: (
            section[
                "box_2d"
            ][0],
            section[
                "box_2d"
            ][1]
        )
    )

    # --------------------------------------------------------
    # Print result
    # --------------------------------------------------------

    print(
        f"[CAD] "
        f"Fallback sections detected: "
        f"{len(sections)}"
    )

    for index, section in enumerate(
        sections,
        start=1
    ):

        print(
            f"  [{index}] "
            f"{section['title']} "
            f"-> "
            f"{section['box_2d']}"
        )

    return sections