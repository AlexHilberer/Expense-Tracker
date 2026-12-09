"""Azure Document Intelligence (v4.0, 2024-11-30) client tuned for the F0 free tier.

F0 limits we design around (see SYSTEM_SKETCH.md 12): 4 MB per file, only the first 2 PDF pages,
50..10,000 px per image side, PDF pages <= 17x17 inch, ~20 calls/min including status polls, 500 pages/month.
"""
import hashlib
import io
import time
from pathlib import Path

from PIL import Image

from . import cache
from .images import open_image
from .http import RateLimiter, request

API_VERSION = '2024-11-30'
MAX_BYTES = 4 * 1024 * 1024
MAX_SIDE = 10_000
_limiter = RateLimiter(min_interval_s=3.2)  # ~18 calls/min, below the F0 limit


def prepare_image(path: Path) -> tuple[bytes, str]:
    """Return bytes + content type within F0 limits. Grayscale JPEG is plenty for thermal receipts."""
    data = path.read_bytes()
    suffix = path.suffix.lower()
    if suffix == '.pdf':
        return data, 'application/pdf'
    im = open_image(path)
    too_big = max(im.size) > MAX_SIDE
    native = im.format in ('JPEG', 'PNG', 'BMP', 'TIFF') and 'converted_from' not in im.info  # DocInt accepts as-is
    if native and len(data) <= MAX_BYTES and not too_big:
        return data, Image.MIME[im.format]
    im = im.convert('L')   # non-native, too large or too big: re-encode as grayscale JPEG
    if too_big:
        # Images taller than 10k px would need tiling + row merging; not needed for anything seen so far.
        scale = MAX_SIDE / max(im.size)
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
    for quality in (85, 75, 65, 50):
        buf = io.BytesIO()
        im.save(buf, 'JPEG', quality=quality, optimize=True)
        if buf.tell() <= MAX_BYTES:
            return buf.getvalue(), 'image/jpeg'
    raise ValueError(f'{path}: cannot compress below 4 MB')


def analyze(path, settings, model: str = 'prebuilt-read', locale: str = 'de-DE') -> dict:
    """Run a DocInt model on a file. Returns the `analyzeResult` dict. Cached by content hash."""
    path = Path(path)
    data, ctype = prepare_image(path)
    key = cache.make_key('docint', model, API_VERSION, locale, hashlib.sha256(data).hexdigest())
    if (hit := cache.get('docint', key)) is not None:
        return hit
    headers = {'Ocp-Apim-Subscription-Key': settings.docint_key, 'Content-Type': ctype}
    url = (f'{settings.docint_endpoint}/documentintelligence/documentModels/{model}:analyze'
           f'?api-version={API_VERSION}&locale={locale}')
    _, resp_headers, _ = request('POST', url, headers=headers, raw=data, limiter=_limiter)
    op_url = resp_headers['Operation-Location']
    poll_headers = {'Ocp-Apim-Subscription-Key': settings.docint_key}
    time.sleep(2)
    while True:
        _, _, res = request('GET', op_url, headers=poll_headers, limiter=_limiter)
        if res['status'] == 'succeeded':
            break
        if res['status'] == 'failed':
            raise RuntimeError(f'DocInt failed for {path.name}: {res.get("error")}')
    result = res['analyzeResult']
    cache.put('docint', key, result)
    return result
