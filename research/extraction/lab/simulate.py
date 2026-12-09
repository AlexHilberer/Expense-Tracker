"""Turn clean receipt images (app screenshots) into synthetic 'phone photos' for stress tests.

Not a replacement for real photos (no crumples, shadows, flash glare, faded thermal paper), but it reproduces
the hard geometric case: with tilt the price column drifts by a row relative to the article names.
"""
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps


def degrade(src, dst, seed=7, contrast=0.55, tilt=(3, 5), shear=0.03, blur=1.3, noise=9, scale=0.85, quality=70):
    rnd = random.Random(f'{seed}:{Path(src).name}')
    rng = np.random.default_rng(rnd.randrange(2 ** 32))
    im = Image.open(src).convert('L')
    im = ImageEnhance.Contrast(im).enhance(contrast)          # faded thermal print
    a = np.asarray(im).astype(np.float32)
    h, w = a.shape
    a *= np.linspace(0.85, 1.0, w)[None, :] * np.linspace(1.0, 0.88, h)[:, None]   # uneven lighting
    a += rng.normal(0, noise, a.shape)                                              # sensor noise
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    im = ImageOps.expand(im, border=80, fill=90)                                    # table background
    im = im.transform(im.size, Image.AFFINE, (1, rnd.uniform(-shear, shear), 0, rnd.uniform(-shear / 3, shear / 3), 1, 0),
                      resample=Image.BICUBIC, fillcolor=90)
    angle = rnd.choice([-1, 1]) * rnd.uniform(*tilt)
    im = im.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=90)
    im = im.filter(ImageFilter.GaussianBlur(blur))
    im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, 'JPEG', quality=quality)
    return {'file': str(dst), 'size': im.size, 'angle': round(angle, 1)}
