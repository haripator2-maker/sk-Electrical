"""Image validation, resizing, and WebP conversion helpers."""
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic"}
MAX_IMAGE_PIXELS = 40_000_000  # guard against decompression bombs

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


def validate_and_convert_to_webp(
    uploaded_file,
    *,
    max_bytes: int | None = None,
    max_dimension: int = 1600,
    quality: int = 82,
    preserve_alpha: bool = False,
) -> ContentFile:
    """Validate an uploaded image strictly and return a stripped, resized WebP ContentFile."""
    if max_bytes is None:
        max_bytes = getattr(settings, "MAX_UPLOAD_SIZE_BYTES", 5 * 1024 * 1024)

    if uploaded_file.size > max_bytes:
        mb = max_bytes / (1024 * 1024)
        raise ValidationError(f"Image must be {mb:.0f} MB or smaller.")

    ext = Path(uploaded_file.name or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError(
            "Only image files are allowed (JPG, PNG, WebP, GIF, or BMP)."
        )

    try:
        uploaded_file.seek(0)
        raw_bytes = uploaded_file.read()
        with Image.open(BytesIO(raw_bytes)) as probe:
            probe.verify()

        with Image.open(BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if preserve_alpha and img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGBA")
            else:
                if img.mode in ("RGBA", "LA", "P"):
                    bg = Image.new("RGB", img.size, (247, 246, 242))
                    rgba = img.convert("RGBA")
                    bg.paste(rgba, mask=rgba.split()[-1])
                    img = bg
                elif img.mode != "RGB":
                    img = img.convert("RGB")

            if max(img.size) > max_dimension:
                img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

            output = BytesIO()
            img.save(output, format="WEBP", quality=quality, method=6)
    except Image.DecompressionBombError as exc:
        raise ValidationError("Image dimensions are too large to process safely.") from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ValidationError("This file is not a valid image.") from exc

    output.seek(0)
    filename = f"{uuid4().hex}.webp"
    return ContentFile(output.read(), name=filename)


def convert_local_image_to_webp(
    source_path: Path,
    *,
    max_dimension: int = 1600,
    quality: int = 84,
    preserve_alpha: bool = False,
) -> ContentFile:
    """Convert a local image file from /photos to a clean resized WebP ContentFile."""
    with open(source_path, "rb") as fh:
        raw_bytes = fh.read()
    mem = ContentFile(raw_bytes, name=source_path.name)
    mem.size = len(raw_bytes)
    return validate_and_convert_to_webp(
        mem,
        max_bytes=20 * 1024 * 1024,
        max_dimension=max_dimension,
        quality=quality,
        preserve_alpha=preserve_alpha,
    )
