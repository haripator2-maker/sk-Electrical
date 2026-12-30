"""Generates a clean solid-colour typographic OG image locally if no shopfront photo is set."""
from pathlib import Path

from django.conf import settings
from PIL import Image, ImageDraw, ImageFont


def ensure_default_og_image(shop) -> Path:
    """Create a plain 1200x630 typographic card in the shop's colours using Pillow."""
    out_path = Path(settings.MEDIA_ROOT) / "og" / "sk-electricals-card.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    primary = shop.primary_color or "#16324F"
    accent = shop.accent_color or "#B45309"

    img = Image.new("RGB", (1200, 630), primary)
    draw = ImageDraw.Draw(img)

    # Simple solid accent bar along top — no gradients, no blobs, no stock graphics.
    draw.rectangle([0, 0, 1200, 18], fill=accent)
    draw.rectangle([72, 460, 1128, 463], fill="#E6E2D8")

    try:
        font_large = ImageFont.truetype("arialbd.ttf", 72)
        font_med = ImageFont.truetype("arial.ttf", 34)
        font_small = ImageFont.truetype("arial.ttf", 28)
    except OSError:
        font_large = ImageFont.load_default()
        font_med = ImageFont.load_default()
        font_small = ImageFont.load_default()

    draw.text((72, 130), shop.name, fill="#F7F6F2", font=font_large)
    draw.text((72, 250), shop.area_city_pin, fill="#E6E2D8", font=font_med)
    draw.text(
        (72, 315),
        f"Open since {shop.open_since}  |  {shop.hours_summary}",
        fill="#E6E2D8",
        font=font_small,
    )
    draw.text(
        (72, 495),
        f"Call / WhatsApp: {shop.phone_display}",
        fill="#F7F6F2",
        font=font_med,
    )

    img.save(out_path, format="PNG", optimize=True)
    return out_path
