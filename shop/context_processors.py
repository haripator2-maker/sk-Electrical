"""Template context processor exposing shop details and live IST open status."""
from .models import ShopSettings


def shop_context(request):
    shop = ShopSettings.load()
    status = shop.get_open_status()
    return {
        "shop": shop,
        "shop_status": status,
        "shop_notices": status["notices"],
    }
