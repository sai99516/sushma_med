"""
v3 feature 10: prescription photos.

The upload is checked (jpg/png only, at most 8 MB, a real image, not a huge "image bomb"),
turned upright, shrunk to at most 1600 px and saved again as a JPEG. Saving again drops all
EXIF data (camera, date, GPS location). The result (usually 100-300 KB) is stored in the
database because Render's free plan has no lasting disk.
"""
import io
from typing import Tuple

from django.core.exceptions import ValidationError
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_MB = 8
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MAX_SIDE_PX = 1600
MAX_PIXELS = 40_000_000  # about 8000 x 5000; anything bigger is refused before decoding
JPEG_QUALITY = 75
ALLOWED_EXTENSIONS = ('.jpg', '.jpeg', '.png')
ALLOWED_FORMATS = ('JPEG', 'PNG')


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
            if probe.width * probe.height > MAX_PIXELS:
                raise ValidationError("The prescription photo is too large (too many pixels).")
            probe.verify()  # detects truncated or broken files
        uploaded.seek(0)
        with Image.open(uploaded) as img:
            img = ImageOps.exif_transpose(img)  # upright, as the phone showed it
            if img.mode in ('RGBA', 'LA', 'P'):
                img = img.convert('RGBA')
                background = Image.new('RGB', img.size, (255, 255, 255))
                background.paste(img, mask=img.getchannel('A'))
                img = background
            else:
                img = img.convert('RGB')
            img.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
            out = io.BytesIO()
            img.save(out, format='JPEG', quality=JPEG_QUALITY, optimize=True)  # no exif= : metadata dropped
            return out.getvalue(), img.width, img.height
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ValidationError("The file could not be read as a photo. Please upload a JPG or PNG picture.")
