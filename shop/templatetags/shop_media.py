"""Template helpers for illustrative category fallback WebP images."""
from pathlib import Path

from django import template
from django.conf import settings
from django.templatetags.static import static

register = template.Library()

FALLBACK_CATEGORY_IMAGES = {
    "fans": "images/categories/fans.webp",
    "switches": "images/categories/switches.webp",
    "mcbs": "images/categories/mcbs.webp",
    "led-lights": "images/categories/led-lights.webp",
    "pipes": "images/categories/pipes.webp",
    "pumps": "images/categories/pumps.webp",
    "paints": "images/categories/paints.webp",
    "general-electrical-hardware": "images/categories/general-electrical-hardware.webp",
}


@register.simple_tag
def category_fallback_image(slug: str) -> str:
    rel = FALLBACK_CATEGORY_IMAGES.get(slug)
    if not rel:
        return ""
    candidate = Path(settings.BASE_DIR) / "static" / rel
    if candidate.is_file():
        return static(rel)
    return ""
