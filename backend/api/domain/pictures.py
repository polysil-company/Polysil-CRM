"""A small copy of a picture for lists (FS-100 rule 2).

Pure: bytes in, bytes out, no storage and no database. The caller has already
checked the picture with `website.picture` (type, size, pixel count), so the
decode here is bounded. Call it in a thread: a large picture takes a while.
"""

from __future__ import annotations

import io
import warnings
from typing import Final

from PIL import Image, ImageOps

THUMB_SIDE: Final = 400
THUMB_QUALITY: Final = 80
THUMB_TYPE: Final = "image/webp"
THUMB_EXTENSION: Final = "webp"


def _eight_bit(frame: Image.Image) -> Image.Image:
    """16-bit and 32-bit integer pictures scaled to 8 bits. `convert` clips them,
    so a 16-bit grey PNG would come out white (FS-100 EC-5)."""
    if frame.mode in ("I;16", "I;16L", "I;16B", "I;16N", "I"):
        return frame.point(lambda v: v / 256).convert("L")
    return frame


def thumbnail(data: bytes, side: int = THUMB_SIDE) -> bytes:
    """The picture turned upright (EXIF), its first frame only, fitted within
    `side` x `side` without enlarging, as WebP. Transparency is kept, a PNG's
    tRNS colour included; CMYK, palette and 16-bit pictures become 8-bit RGB or
    RGBA. Raises ValueError for bytes Pillow cannot decode, a cut-off file
    included."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as im:
                im.seek(0)                      # an animated WebP or PNG: the first frame
                if im.format in ("JPEG", "MPO"):
                    # decode at up to 1/8 size: a 40 MP photo then fits in a few MB (EC-6)
                    im.draft("RGB", (side * 2, side * 2))
                alpha = im.has_transparency_data
                frame = ImageOps.exif_transpose(im)
                frame = _eight_bit(frame)
                frame = frame.convert("RGBA" if alpha else "RGB")
                frame.thumbnail((side, side), Image.Resampling.LANCZOS)
                out = io.BytesIO()
                frame.save(out, format="WEBP", quality=THUMB_QUALITY, method=4)
                return out.getvalue()
    except Exception as exc:  # Pillow raises many types for a broken file
        raise ValueError("not a picture Pillow can decode") from exc
