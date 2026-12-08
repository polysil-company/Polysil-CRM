"""The list thumbnail (FS-100 rule 2)."""

from __future__ import annotations

import io

import pytest
from PIL import Image, ImageStat

from api.domain.pictures import thumbnail


def _png(size: tuple[int, int], mode: str = "RGB", colour: object = (200, 30, 30)) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, colour).save(out, format="PNG")  # type: ignore[arg-type]
    return out.getvalue()


def _open(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))
    im.load()
    return im


@pytest.mark.parametrize(("size", "want"), [((1600, 800), (400, 200)), ((300, 1200), (100, 400)),
                                            ((400, 400), (400, 400))])
def test_fits_within_400_and_keeps_the_aspect(size: tuple[int, int], want: tuple[int, int]) -> None:
    im = _open(thumbnail(_png(size)))
    assert (im.format, im.size) == ("WEBP", want)


def test_a_small_picture_is_not_enlarged() -> None:
    assert _open(thumbnail(_png((120, 80)))).size == (120, 80)


def test_transparency_is_kept() -> None:
    im = _open(thumbnail(_png((800, 800), "RGBA", (0, 0, 0, 0))))
    assert im.mode == "RGBA" and im.getpixel((10, 10))[3] == 0  # type: ignore[index]


def test_a_cmyk_jpeg_becomes_rgb() -> None:
    out = io.BytesIO()
    Image.new("CMYK", (900, 600), (0, 255, 255, 0)).save(out, format="JPEG")
    assert _open(thumbnail(out.getvalue())).mode == "RGB"


def test_an_exif_rotated_jpeg_is_turned_upright() -> None:
    out = io.BytesIO()
    exif = Image.Exif()
    exif[0x0112] = 6                      # rotated 90 degrees: shown portrait
    Image.new("RGB", (800, 400)).save(out, format="JPEG", exif=exif)
    assert _open(thumbnail(out.getvalue())).size == (200, 400)


def test_an_animated_picture_gives_its_first_frame() -> None:
    frames = [Image.new("RGB", (500, 500), c) for c in ((255, 0, 0), (0, 0, 255))]
    out = io.BytesIO()
    frames[0].save(out, format="WEBP", save_all=True, append_images=frames[1:])
    im = _open(thumbnail(out.getvalue()))
    assert im.size == (400, 400) and getattr(im, "n_frames", 1) == 1
    r, _g, b = im.getpixel((200, 200))[:3]  # type: ignore[index]
    assert r > 200 and b < 60


def test_bytes_that_are_not_a_picture_raise() -> None:
    with pytest.raises(ValueError):
        thumbnail(b"not a picture at all")


def test_a_png_transparent_colour_stays_transparent() -> None:
    """EC-5: a tRNS chunk on an RGB PNG (oxipng and TinyPNG write these)."""
    out = io.BytesIO()
    Image.new("RGB", (600, 600), (255, 0, 0)).save(out, format="PNG", transparency=(255, 0, 0))
    im = _open(thumbnail(out.getvalue()))
    assert im.mode == "RGBA" and im.getpixel((10, 10))[3] == 0  # type: ignore[index]


def test_a_sixteen_bit_grey_png_is_scaled_not_clipped() -> None:
    """EC-5: 20000 of 65535 is about 78 of 255, not white."""
    out = io.BytesIO()
    Image.new("I;16", (500, 500), 20000).save(out, format="PNG")
    im = _open(thumbnail(out.getvalue())).convert("L")
    mean = ImageStat.Stat(im).mean[0]
    assert 60 < mean < 100, mean


def test_a_cut_off_jpeg_raises() -> None:
    """EC-4: the header reads; the body does not."""
    out = io.BytesIO()
    Image.new("RGB", (2000, 1500), (10, 200, 10)).save(out, format="JPEG")
    with pytest.raises(ValueError):
        thumbnail(out.getvalue()[:3000])


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_a_cut_off_picture_raises_even_when_pillow_loads_truncated_files(
        fmt: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """WeasyPrint sets ImageFile.LOAD_TRUNCATED_IMAGES on import, in the API process
    too; the check must not depend on it (FS-100 EC-4, found by CI)."""
    from PIL import ImageFile
    monkeypatch.setattr(ImageFile, "LOAD_TRUNCATED_IMAGES", True)
    out = io.BytesIO()
    Image.effect_noise((800, 600), 64).convert("RGB").save(out, format=fmt)
    whole = out.getvalue()
    assert thumbnail(whole), "the whole file still works"
    with pytest.raises(ValueError):
        thumbnail(whole[: len(whole) // 2])

