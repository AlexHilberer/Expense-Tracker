"""Row model shared by all extraction paths.

A *row* is one visual line of the receipt with a stable ID (R001, R002, ...). The LLM references rows
(`source_rows`), which gives us (a) positions for highlighting on the photo and (b) the OCR cross-check
(every amount the LLM returns must literally appear in its source rows).

Photos may contain several receipts side by side (seen with Kaufland). Each detected receipt becomes a
*segment*; rows carry their segment index and the extractor handles each segment as its own receipt.
"""
import math
import re
import statistics

_PRICE = re.compile(r'-?\d+[.,]\d{2}\b')


def _row(n, text, page=None, polygons=None, segment=0, doc=0):
    # doc = index of the photo/file within the upload, page = page number inside that file (PDF)
    return {'id': f'R{n:03d}', 'text': text, 'doc': doc, 'page': page, 'polygons': polygons or [], 'segment': segment}


def from_text_lines(lines: list[str]) -> list[dict]:
    """Rows from a PDF text layer (pdftotext -layout). Empty lines are dropped; no positions."""
    out = []
    for line in lines:
        if line.strip():
            out.append(_row(len(out) + 1, line.rstrip()))
    return out


def _line_item(ln):
    p = ln['polygon']
    xs, ys = p[0::2], p[1::2]
    # top edge (point 0 -> point 1) gives the text direction of this line
    angle = math.atan2(p[3] - p[1], p[2] - p[0])
    return {'text': ln['content'], 'poly': p, 'x0': min(xs), 'x1': max(xs),
            'w': math.dist(p[0:2], p[2:4]), 'h': math.dist(p[0:2], p[6:8]), 'angle': angle}


def _looks_like_receipt(items) -> bool:
    words = sum(1 for i in items if len(re.findall(r'[A-Za-zÄÖÜäöüß]', i['text'])) >= 3)
    prices = sum(1 for i in items if _PRICE.search(i['text']))
    return words >= 5 and prices >= 3


def split_side_by_side(items, hmed, depth=0):
    """Split lines into separate receipts where a vertical gutter with no text runs through the whole photo.
    A split is only accepted if both sides look like a receipt (words AND prices) - this keeps the name and
    price columns of ONE receipt together."""
    if depth > 3 or len(items) < 10:
        return [items]
    spans = sorted((i['x0'], i['x1']) for i in items)
    gaps, end = [], spans[0][1]
    for x0, x1 in spans[1:]:
        if x0 > end + 2 * hmed:
            gaps.append((end, x0))
        end = max(end, x1)
    for g0, g1 in sorted(gaps, key=lambda g: g[0] - g[1]):          # widest gap first
        left = [i for i in items if i['x1'] <= g0 + 1]
        right = [i for i in items if i['x0'] >= g1 - 1]
        if _looks_like_receipt(left) and _looks_like_receipt(right):
            return split_side_by_side(left, hmed, depth + 1) + split_side_by_side(right, hmed, depth + 1)
    return [items]


def _segment_rows(items, row_tolerance):
    """Deskew one receipt by the median angle of its long lines, then cluster lines into rows."""
    long_lines = [i['angle'] for i in items if i['w'] > 3 * i['h']] or [i['angle'] for i in items]
    ang = statistics.median(long_lines)
    ca, sa = math.cos(-ang), math.sin(-ang)
    for it in items:
        p = it['poly']
        pts = [(x * ca - y * sa, x * sa + y * ca) for x, y in zip(p[0::2], p[1::2])]
        ys = [q[1] for q in pts]
        it['rx0'] = min(q[0] for q in pts)
        it['yc'] = (min(ys) + max(ys)) / 2
    hmed = statistics.median(i['h'] for i in items) or 1
    clusters = []
    for it in sorted(items, key=lambda i: i['yc']):
        if clusters and abs(it['yc'] - clusters[-1]['yc']) < hmed * row_tolerance:
            c = clusters[-1]
            c['items'].append(it)
            c['yc'] = sum(i['yc'] for i in c['items']) / len(c['items'])
        else:
            clusters.append({'yc': it['yc'], 'items': [it]})
    xmin = min(i['rx0'] for i in items)
    char_w = hmed * 0.55
    rows = []
    for c in clusters:
        text = ''
        for it in sorted(c['items'], key=lambda i: i['rx0']):
            col = int((it['rx0'] - xmin) / char_w)
            text = (text + ' ' * max(1, col - len(text)) if text else ' ' * col) + it['text']
        rows.append((text.rstrip(), [i['poly'] for i in c['items']]))
    return rows


def from_docint(results: list[dict], row_tolerance: float = 0.55, split: bool = True) -> list[dict]:
    """Rebuild visual rows from one or more DocInt read/layout results (one per photo, in order).

    Multiple photos are treated as consecutive parts of ONE receipt (rows numbered continuously).
    Within a single photo, side-by-side receipts are split into segments (if `split`).
    """
    out = []
    for doc, result in enumerate(results):
        for pg in result['pages']:
            items = [_line_item(ln) for ln in pg.get('lines') or []]
            if not items:
                continue
            hmed = statistics.median(i['h'] for i in items) or 1
            segments = split_side_by_side(items, hmed) if split and len(results) == 1 else [items]
            for seg_no, seg in enumerate(segments):
                for text, polys in _segment_rows(seg, row_tolerance):
                    out.append(_row(len(out) + 1, text, pg.get('pageNumber'), polys, seg_no, doc))
    return out


def segments(rows: list[dict]) -> list[list[dict]]:
    groups = {}
    for r in rows:
        groups.setdefault(r.get('segment', 0), []).append(r)
    return [groups[k] for k in sorted(groups)]


def render(rows: list[dict]) -> str:
    return '\n'.join(f"{r['id']}: {r['text']}" for r in rows)
