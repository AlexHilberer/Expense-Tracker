"""Azure Document Intelligence prebuilt-read (v4.0, 2024-11-30), tuned for the F0 free tier.

F0 limits: 4 MB per file, first 2 PDF pages, 50..10,000 px per side, ~20 calls/min incl. polls, 500 pages/month.
Results are cached in Postgres (ocr_cache) by content hash, so reprocessing never costs quota twice.
"""
import hashlib
import io
import time
from pathlib import Path

from PIL import Image

from . import pdf
from .http import RateLimiter, request
from .images import exif_rotated, open_image, upright

API_VERSION = '2024-11-30'
MODEL, LOCALE = 'prebuilt-read', 'de-DE'
MAX_BYTES = 4 * 1024 * 1024
MAX_SIDE = 10_000
_limiter = RateLimiter(min_interval_s=3.2)


def prepare_image(path: Path) -> tuple[bytes, str]:
    data = path.read_bytes()
    if path.suffix.lower() == '.pdf' or pdf.is_pdf(data):
        return data, 'application/pdf'
    im = open_image(path)
    too_big = max(im.size) > MAX_SIDE
    native = im.format in ('JPEG', 'PNG', 'BMP', 'TIFF') and 'converted_from' not in im.info
    if native and len(data) <= MAX_BYTES and not too_big and not exif_rotated(im):
        return data, Image.MIME[im.format]
    im = upright(im).convert('L')
    if too_big:
        scale = MAX_SIDE / max(im.size)
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
    for quality in (85, 75, 65, 50):
        buf = io.BytesIO()
        im.save(buf, 'JPEG', quality=quality, optimize=True)
        if buf.tell() <= MAX_BYTES:
            return buf.getvalue(), 'image/jpeg'
    raise ValueError(f'{path.name}: cannot compress below 4 MB')


def cache_key(data: bytes, model: str, locale: str) -> str:
    return hashlib.sha256(f'{model}|{API_VERSION}|{locale}|'.encode() + data).hexdigest()


def analyze(path: Path, settings, cache=None) -> dict:
    """Returns DocInt's analyzeResult. `cache`: object with get(key)/put(key, model, result) (DB-backed)."""
    data, ctype = prepare_image(Path(path))
    model, locale = MODEL, LOCALE
    key = cache_key(data, model, locale)
    if cache and (hit := cache.get(key)) is not None:
        return hit
    if not settings.azure_docint_endpoint or not settings.azure_docint_key:
        raise RuntimeError('AZURE_DOCINT_ENDPOINT / AZURE_DOCINT_KEY not configured')
    base = settings.azure_docint_endpoint.rstrip('/')
    headers = {'Ocp-Apim-Subscription-Key': settings.azure_docint_key, 'Content-Type': ctype}
    url = f'{base}/documentintelligence/documentModels/{model}:analyze?api-version={API_VERSION}&locale={locale}'
    _, resp_headers, _ = request('POST', url, headers=headers, raw=data, limiter=_limiter)
    op_url = resp_headers['Operation-Location']
    poll_headers = {'Ocp-Apim-Subscription-Key': settings.azure_docint_key}
    time.sleep(2)
    while True:
        _, _, res = request('GET', op_url, headers=poll_headers, limiter=_limiter)
        if res['status'] == 'succeeded':
            break
        if res['status'] == 'failed':
            raise RuntimeError(f'DocInt failed: {res.get("error")}')
    result = res['analyzeResult']
    if cache:
        cache.put(key, model, result)
    return result
