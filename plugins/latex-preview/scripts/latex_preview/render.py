"""Render PDF pages to PNG: contact sheets, full pages, and zoomed regions.

Needs pypdfium2 and Pillow (installed into the plugin's venv by `setup`).
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont

SHEET_COLS = 4
SHEET_ROWS = 4  # 16 pages per sheet keeps the image under ~1600px tall
THUMB_WIDTH = 280
GAP = 14
LABEL_H = 22


def parse_pages(spec: str, count: int) -> List[int]:
    """'1,3-5,last' / 'all' -> sorted 1-based page numbers within range."""
    spec = spec.strip().lower()
    if spec in ("all", "*"):
        return list(range(1, count + 1))
    out = set()
    for part in spec.split(","):
        part = part.strip().replace("last", str(count))
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            lo, hi = int(a or 1), int(b or count)
            out.update(range(lo, hi + 1))
        else:
            out.add(int(part))
    bad = [p for p in out if p < 1 or p > count]
    if bad:
        raise ValueError("Page(s) %s out of range (document has %d pages)" % (sorted(bad), count))
    return sorted(out)


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def _render(page, dpi: float) -> Image.Image:
    return page.render(scale=dpi / 72.0).to_pil().convert("RGB")


def page_count(pdf_path: Path) -> int:
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        return len(doc)
    finally:
        doc.close()


def contact_sheets(pdf_path: Path, out_dir: Path) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        n = len(doc)
        per = SHEET_COLS * SHEET_ROWS
        thumbs: List[Image.Image] = []
        for i in range(n):
            page = doc[i]
            w_pt = page.get_width()
            img = _render(page, THUMB_WIDTH / w_pt * 72.0)
            thumbs.append(img)
        cell_h = max(t.height for t in thumbs) if thumbs else 0
        font = _font(15)
        paths = []
        for s in range(0, n, per):
            chunk = thumbs[s : s + per]
            rows = (len(chunk) + SHEET_COLS - 1) // SHEET_COLS
            cols = min(SHEET_COLS, len(chunk))
            W = cols * THUMB_WIDTH + (cols + 1) * GAP
            H = rows * (cell_h + LABEL_H) + (rows + 1) * GAP
            sheet = Image.new("RGB", (W, H), (200, 200, 205))
            draw = ImageDraw.Draw(sheet)
            for k, t in enumerate(chunk):
                r, c = divmod(k, SHEET_COLS)
                x = GAP + c * (THUMB_WIDTH + GAP)
                y = GAP + r * (cell_h + LABEL_H + GAP)
                sheet.paste(t, (x, y))
                draw.rectangle([x - 1, y - 1, x + t.width, y + t.height], outline=(90, 90, 90))
                draw.text((x + 2, y + t.height + 3), "p. %d" % (s + k + 1), fill=(20, 20, 20), font=font)
            p = out_dir / ("sheet-%02d.png" % (s // per + 1))
            sheet.save(p)
            paths.append(p)
        return paths
    finally:
        doc.close()


def full_pages(pdf_path: Path, out_dir: Path, pages: Sequence[int], dpi: float) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        paths = []
        for p in pages:
            img = _render(doc[p - 1], dpi)
            path = out_dir / ("page-%03d.png" % p)
            img.save(path)
            paths.append(path)
        return paths
    finally:
        doc.close()


def zoom(
    pdf_path: Path, out_dir: Path, page: int, region: Tuple[float, float, float, float], dpi: float
) -> Path:
    """region = (x0, y0, x1, y1) as fractions of the page, origin top-left."""
    x0, y0, x1, y1 = region
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError("Region must be x0,y0,x1,y1 fractions with 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1")
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        img = _render(doc[page - 1], dpi)
        W, H = img.size
        crop = img.crop((int(x0 * W), int(y0 * H), int(x1 * W), int(y1 * H)))
        name = "page-%03d-zoom-%d-%d-%d-%d.png" % (page, x0 * 100, y0 * 100, x1 * 100, y1 * 100)
        path = out_dir / name
        crop.save(path)
        return path
    finally:
        doc.close()


def parse_region(s: Optional[str]) -> Optional[Tuple[float, float, float, float]]:
    if not s:
        return None
    parts = [float(x) for x in s.split(",")]
    if len(parts) != 4:
        raise ValueError("--region needs four numbers: x0,y0,x1,y1")
    return parts[0], parts[1], parts[2], parts[3]
