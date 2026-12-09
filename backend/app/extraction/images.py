"""Open any image a phone or the web may deliver: JPEG/PNG/WebP, AVIF (Pillow >= 11.3), HEIC (pillow-heif),
with ImageMagick as a last resort. Files often carry a wrong extension (AVIF named .png)."""
import io
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:  # pragma: no cover
    pass


def open_image(path) -> Image.Image:
    path = Path(path)
    try:
        im = Image.open(path)
        im.load()
        return im
    except UnidentifiedImageError:
        tool = shutil.which('magick') or shutil.which('convert')
        if not tool:
            raise
        png = subprocess.run([tool, str(path) + '[0]', 'png:-'], check=True, capture_output=True).stdout
        im = Image.open(io.BytesIO(png))
        im.info['converted_from'] = path.suffix   # original bytes are NOT usable as-is
        return im


def exif_rotated(im: Image.Image) -> bool:
    try:
        return im.getexif().get(0x0112, 1) not in (1, None)
    except Exception:
        return False


def upright(im: Image.Image) -> Image.Image:
    """Apply EXIF orientation, so OCR coordinates match what the browser displays."""
    return ImageOps.exif_transpose(im) if exif_rotated(im) else im
