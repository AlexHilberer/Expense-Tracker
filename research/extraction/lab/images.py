"""Open any image a phone or the web may deliver. Pillow 10 cannot read AVIF/HEIC (phones send HEIC; web
images are often AVIF with a wrong '.png' extension) -> fall back to ImageMagick. In the app use a current
Pillow (AVIF) plus pillow-heif (HEIC) instead."""
import io
import shutil
import subprocess
from pathlib import Path

from PIL import Image, UnidentifiedImageError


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
