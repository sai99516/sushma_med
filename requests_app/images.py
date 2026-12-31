"""
v3 feature 10: prescription photos.

The upload is checked (jpg/png only, at most 8 MB, a real image, not too many pixels), shrunk to
at most 1600 px, turned upright and saved again as a JPEG. Saving again drops all EXIF data
(camera, date, GPS location). The result (usually 100-600 KB) is stored in the database because
Render's free plan has no lasting disk.

Memory: the free server has 512 MB. The pixel size is read from the file header before the
picture is loaded, and large JPEGs are loaded in reduced size.
"""
import io
from typing import Tuple

from django.core.exceptions import ValidationError
from PIL import Image, ImageOps, UnidentifiedImageError
from PIL.JpegImagePlugin import JpegImageFile

MAX_UPLOAD_MB = 8
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MAX_SIDE_PX = 1600
MAX_JPEG_MEGAPIXELS = 52  # phones make up to 50 (8160 x 6144)
# PNG, and JPEG types that phones do not make, can only be loaded in full size: lower limit.
MAX_FULL_LOAD_MEGAPIXELS = 16
JPEG_QUALITY = 75
ALLOWED_EXTENSIONS = ('.jpg', '.jpeg', '.png')
ALLOWED_FORMATS = ('JPEG', 'MPO', 'PNG')  # MPO = phone JPEG with a second small picture inside


def _loads_in_reduced_size(uploaded) -> bool:
    """
    True for the JPEG type that cameras write: all colours in one scan. For progressive, CMYK and
    one-scan-per-colour files the decoder keeps the whole picture in memory. Reads only the header.
    """
    uploaded.seek(0)
    jpeg = JpegImageFile(uploaded)  # stops reading just behind the first scan header
    if jpeg.info.get('progressive') or jpeg.mode == 'CMYK':
        return False
    header_length = 6 + 2 * jpeg.layers  # length of a scan header that lists all colours
    uploaded.seek(-header_length, io.SEEK_CUR)
    return uploaded.read(3) == bytes([0, header_length, jpeg.layers])


def compress_prescription(uploaded) -> Tuple[bytes, int, int]:
    """Returns (jpeg_bytes, width, height) or raises ValidationError with a user-safe message."""
    name = (getattr(uploaded, 'name', '') or '').lower()
    if not name.endswith(ALLOWED_EXTENSIONS):
        raise ValidationError("The prescription photo must be a JPG or PNG file.")
    if uploaded.size > MAX_UPLOAD_BYTES:
        raise ValidationError(
            f"The prescription photo is larger than {MAX_UPLOAD_MB} MB. Take a smaller photo and try again.")
    try:
        uploaded.seek(0)
        with Image.open(uploaded) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise ValidationError("The prescription photo must be a JPG or PNG file.")
            is_jpeg = probe.format != 'PNG'
            limit = MAX_JPEG_MEGAPIXELS if is_jpeg and _loads_in_reduced_size(uploaded) else MAX_FULL_LOAD_MEGAPIXELS
            if probe.width * probe.height > limit * 1_000_000:
                raise ValidationError(
                    f"The prescription photo has too many pixels (this file type: at most {limit} megapixels). "
                    f"Take a normal photo with your phone camera and try again.")
            probe.verify()  # detects truncated or broken files
        uploaded.seek(0)
        with Image.open(uploaded) as img:
            if img.format == 'PNG':  # only full-colour pictures can be shrunk smoothly
                mode = 'RGBA' if img.has_transparency_data else 'RGB'
                if img.mode != mode:  # convert() always makes a copy
                    img = img.convert(mode)
            # Large JPEG: let the decoder load it in 1/2, 1/4 or 1/8 size (no effect on PNG).
            shrink = 2 * MAX_SIDE_PX / max(img.size)
            img.draft(None, (round(img.width * shrink), round(img.height * shrink)))
            # Shrink before turning it, so that no second full-size copy is made.
            img.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
            img = ImageOps.exif_transpose(img)  # upright, as the phone showed it
            if img.mode == 'RGBA':
                background = Image.new('RGB', img.size, (255, 255, 255))
                background.paste(img, mask=img.getchannel('A'))
                img = background
            else:
                img = img.convert('RGB')
            img.info.clear()  # save() would copy a JPEG comment
            out = io.BytesIO()
            img.save(out, format='JPEG', quality=JPEG_QUALITY, optimize=True)  # no exif= : metadata dropped
            return out.getvalue(), img.width, img.height
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ValidationError("The file could not be read as a photo. Please upload a JPG or PNG picture.")
