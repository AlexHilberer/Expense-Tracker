"""Extraction pipeline:

  PDF with text layer -> pdftotext (+MediaBox repair) ─┐
  photo -> DocInt prebuilt-read (F0) -> rows (deskew,  ├─> LLM (generic rules + store profile + learned examples)
           split side-by-side receipts)               ─┘      -> receipt JSON with source_rows -> checks
  checks fail -> second opinion: LLM reads the image directly (stored for the debug view / review)
"""
import base64
import io
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import docint, knowledge, llm, pdf, prompt, rows as rowlib, validate
from .images import open_image, upright

SLICE_HEIGHT, SLICE_OVERLAP = 1600, 200   # px of the long receipt image sent per part to the vision model


@dataclass
class SegmentResult:
    segment: int
    method: str
    rows: list | None
    pages: list
    receipt: dict
    usage: dict
    trace: dict
    instructions: str
    validation: dict
    seconds: float
    second_opinion: dict | None = None


def is_pdf(path: Path) -> bool:
    with open(path, 'rb') as f:
        return f.read(5) == b'%PDF-'


def _image_parts(path):
    slice_h, overlap = SLICE_HEIGHT, SLICE_OVERLAP
    im = upright(open_image(path)).convert('L')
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


def vision(settings, paths: list[Path]) -> dict:
    content = [{'type': 'input_text', 'text': 'Receipt image slices/photos, top to bottom. Overlapping slices: do '
                                              'not duplicate rows. No row IDs are available: use [] for source_rows.'}]
    for p in paths:
        if not is_pdf(p):
            content += _image_parts(p)
    t0 = time.monotonic()
    receipt, usage = llm.structured(settings, instructions=prompt.BASE, content=content, schema=prompt.SCHEMA,
                                    name='receipt', model=settings.llm_fallback_model or settings.llm_model)
    return {'method': 'vision', 'receipt': receipt, 'usage': usage, 'validation': validate.run(receipt, None),
            'seconds': round(time.monotonic() - t0, 1)}


def run(settings, paths: list[Path], *, profiles: list[dict], ocr_cache=None,
        examples_for: Callable[[str, str], list[dict]] | None = None, second_opinion: bool = True,
        on_stage: Callable[[str], None] = lambda stage: None) -> list[SegmentResult]:
    """paths: 1..n files of ONE upload, in order. Returns one result per detected receipt."""
    t0 = time.monotonic()
    pdf_lines = None
    if all(is_pdf(p) for p in paths):
        pdf_lines = []
        for p in paths:
            lines = pdf.text_lines(p)
            if lines is None:
                pdf_lines = None
                break
            pdf_lines += lines
    if pdf_lines is not None:
        method, pages, segments = 'text', [], [rowlib.from_text_lines(pdf_lines)]
    else:
        method = 'hybrid'
        on_stage('ocr')
        ocr = [docint.analyze(p, settings, cache=ocr_cache) for p in paths]
        pages = [{'document_index': i, 'page': pg.get('pageNumber'), 'width': pg['width'], 'height': pg['height'],
                  'unit': pg.get('unit'), 'angle': pg.get('angle')} for i, res in enumerate(ocr) for pg in res['pages']]
        segments = rowlib.segments(rowlib.from_docint(ocr))

    results = []
    for idx, seg_rows in enumerate(segments):
        text = rowlib.render(seg_rows)
        profile, how = knowledge.detect_store(text, profiles)
        examples = examples_for(profile['chain'], text) if (profile and examples_for) else []
        instructions, trace = knowledge.build(text, profile, how, examples)
        on_stage('reading')
        receipt, usage = llm.structured(settings, instructions=instructions, name='receipt', schema=prompt.SCHEMA,
                                        content=[{'type': 'input_text', 'text': 'Receipt rows:\n' + text}])
        res = SegmentResult(segment=idx, method=method, rows=seg_rows, pages=pages, receipt=receipt, usage=usage,
                            trace=trace, instructions=instructions, validation=validate.run(receipt, seg_rows),
                            seconds=round(time.monotonic() - t0, 1))
        # The vision re-read cannot address one receipt of several in a photo -> only for single receipts.
        if (not res.validation['ok'] and second_opinion and len(segments) == 1 and method == 'hybrid'):
            on_stage('checking')
            try:
                res.second_opinion = vision(settings, paths)
            except Exception as e:  # never lose the primary result
                res.second_opinion = {'method': 'vision', 'error': str(e)}
        results.append(res)
    return results
