"""Extraction paths. All of them end in the same receipt JSON (prompt.SCHEMA) + validation.

- text:   PDF text layer (pdftotext, with MediaBox repair) -> rows -> LLM (text)
- hybrid: DocInt prebuilt-read (F0) -> row reconstruction -> LLM (text)      <- main path for photos
- vision: LLM reads the image(s) directly (sliced when tall)                  <- second opinion only
- auto:   text if the PDF has a text layer, else hybrid

Store knowledge (profile / learned examples) is added by knowledge.build according to `knowledge_mode`.
Every record carries everything the debug view needs: rows with polygons, page sizes, prompt, trace, checks.
"""
import base64
import io
import time
from pathlib import Path

from . import docint, knowledge, llm, pdf, prompt, rows as rowlib, validate
from .images import open_image

IMAGE_SUFFIXES = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff', '.heic', '.heif', '.avif'}


class Context:
    """Per-run options shared by all paths."""

    def __init__(self, settings, knowledge_mode='both', current_key=None, golden=None, profiles=None, k=1):
        self.settings = settings
        self.knowledge_mode = knowledge_mode
        self.current_key = current_key
        self.golden = knowledge.load_golden() if golden is None else golden
        self.profiles = knowledge.load_profiles() if profiles is None else profiles
        self.k = k


def _structure(ctx, rows, model=None):
    text = rowlib.render(rows)
    instructions, trace = knowledge.build(text, ctx.knowledge_mode, ctx.current_key, ctx.golden, ctx.profiles, ctx.k)
    content = [{'type': 'input_text', 'text': 'Receipt rows:\n' + text}]
    receipt, usage = llm.structured(ctx.settings, instructions=instructions, content=content,
                                    schema=prompt.SCHEMA, model=model)
    return {'rows': rows, 'receipt': receipt, 'usage': usage, 'trace': trace, 'instructions': instructions}


def run_text(ctx, paths, model=None):
    lines = []
    for p in paths:
        page_lines = pdf.text_lines(p)
        if page_lines is None:
            raise ValueError(f'{Path(p).name}: no text layer')
        lines += page_lines
    out = _structure(ctx, rowlib.from_text_lines(lines), model)
    out['pages'] = []
    return [out]


def run_hybrid(ctx, paths, model=None):
    """One result per detected receipt (a single photo may show several receipts side by side)."""
    t0 = time.monotonic()
    ocr = [docint.analyze(p, ctx.settings, 'prebuilt-read') for p in paths]
    t_ocr = round(time.monotonic() - t0, 1)
    pages = [{'file': Path(p).name, 'width': pg['width'], 'height': pg['height'], 'unit': pg.get('unit'),
              'angle': pg.get('angle')} for p, res in zip(paths, ocr) for pg in res['pages']]
    results = []
    for seg_rows in rowlib.segments(rowlib.from_docint(ocr)):
        out = _structure(ctx, seg_rows, model)
        out.update(pages=pages, ocr_seconds=t_ocr)
        results.append(out)
    return results


def _image_parts(path, slice_h=1600, overlap=200):
    im = open_image(path).convert('L')
    w, h = im.size
    parts, y = [], 0
    while True:
        buf = io.BytesIO()
        im.crop((0, y, w, min(h, y + slice_h))).save(buf, 'JPEG', quality=85)
        parts.append({'type': 'input_image', 'detail': 'high',
                      'image_url': 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()})
        if y + slice_h >= h:
            return parts
        y += slice_h - overlap


def run_vision(ctx, paths, model=None):
    """Generic rules only: without rows the store is unknown before reading."""
    content = [{'type': 'input_text', 'text': 'Receipt image slices/photos, top to bottom. Overlapping slices: do '
                                              'not duplicate rows. No row IDs are available: use [] for source_rows.'}]
    for p in paths:
        content += _image_parts(p)
    receipt, usage = llm.structured(ctx.settings, instructions=prompt.BASE, content=content,
                                    schema=prompt.SCHEMA, model=model)
    return [{'rows': None, 'receipt': receipt, 'usage': usage, 'pages': [],
             'trace': {'mode': 'none', 'chain': None, 'detected_by': None, 'profile_version': None, 'examples': []},
             'instructions': prompt.BASE}]


METHODS = {'text': run_text, 'hybrid': run_hybrid, 'vision': run_vision}


def choose_method(paths) -> str:
    p = Path(paths[0])
    if p.suffix.lower() == '.pdf':
        return 'text' if pdf.text_lines(p) is not None else 'hybrid'
    return 'hybrid'


def extract(ctx, paths, method='auto', second_opinion=False) -> list[dict]:
    """Extract receipts from 1..n files (multiple photos/pages of the SAME receipt, in order).
    Returns one record per detected receipt."""
    paths = [Path(p) for p in paths]
    method = choose_method(paths) if method == 'auto' else method
    t0 = time.monotonic()
    outs = METHODS[method](ctx, paths)
    seconds = round(time.monotonic() - t0, 1)
    records = []
    for idx, out in enumerate(outs):
        out.update(method=method, seconds=seconds, validation=validate.run(out['receipt'], out['rows']))
        record = {'files': [p.name for p in paths], 'paths': [str(p.resolve()) for p in paths],
                  'segment': idx, 'segments': len(outs), 'primary': out, 'second_opinion': None,
                  'decision': 'accept' if out['validation']['ok'] else 'review'}
        # Second opinion only for a single receipt per image (vision cannot address segments).
        if (not out['validation']['ok'] and second_opinion and len(outs) == 1
                and any(p.suffix.lower() in IMAGE_SUFFIXES for p in paths)):
            model = ctx.settings.llm_fallback_model or ctx.settings.llm_model
            t1 = time.monotonic()
            alt = run_vision(ctx, paths, model=model)[0]
            alt.update(method='vision', seconds=round(time.monotonic() - t1, 1),
                       validation=validate.run(alt['receipt'], None))
            record['second_opinion'] = alt
        records.append(record)
    return records
