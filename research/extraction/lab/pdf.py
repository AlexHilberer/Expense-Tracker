"""PDF helpers (poppler-utils: pdftotext). Text-layer PDFs (eBons) skip OCR entirely.

Netto eBons ship with a malformed MediaBox like `[155 7327 595 841]` (y0 > y1, offset x): viewers and DocInt
see only the lower part of the receipt with the left edge cut. `repair_mediabox` replaces the box with one
fitted to the actual text extents.
"""
import re
import subprocess
import tempfile
from pathlib import Path

_BOX_RE = re.compile(rb'/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]')
_HUGE = (0, 0, 2000, 60000)


def _run(*args) -> str:
    return subprocess.run(args, check=True, capture_output=True).stdout.decode('utf-8', 'replace')


def _with_box(data: bytes, box) -> bytes:
    new = b'/MediaBox[%d %d %d %d]' % tuple(int(round(v)) for v in box)
    # Byte offsets in the xref table become stale; poppler (and most readers) rebuild the xref transparently.
    return _BOX_RE.sub(new, data)


def needs_repair(data: bytes) -> bool:
    m = _BOX_RE.search(data)
    if not m:
        return False
    x0, y0, x1, y1 = (float(v) for v in m.groups())
    return x0 > x1 or y0 > y1


def repair_mediabox(data: bytes) -> bytes:
    """Fit the MediaBox to the content: open with a huge box, measure word bboxes, set a tight box."""
    huge = _with_box(data, _HUGE)
    with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
        f.write(huge)
        f.flush()
        html = _run('pdftotext', '-bbox', f.name, '-')
    coords = [tuple(float(v) for v in m) for m in re.findall(
        r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)"', html)]
    if not coords:
        return data
    H = _HUGE[3]
    x0 = min(c[0] for c in coords) - 10
    x1 = max(c[2] for c in coords) + 10
    y0 = H - max(c[3] for c in coords) - 10   # bbox y is measured from the top
    y1 = H - min(c[1] for c in coords) + 10
    return _with_box(data, (max(0, x0), y0, x1, y1))


def text_lines(path) -> list[str] | None:
    """Text layer of a PDF as layout-preserving lines, or None if it has no (meaningful) text layer."""
    data = Path(path).read_bytes()
    if needs_repair(data):
        data = repair_mediabox(data)
    with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
        f.write(data)
        f.flush()
        text = _run('pdftotext', '-layout', '-nopgbrk', f.name, '-')
    if len(re.sub(r'\s', '', text)) < 30:
        return None
    return text.splitlines()
