"""Root URL configuration for SK Electricals & Hardwares."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path

from shop.admin_site import shop_admin_site
from shop.sitemaps import sitemaps

# Ensure ModelAdmin modules are imported and registered onto shop_admin_site.
from accounts import admin as _accounts_admin  # noqa: F401
from enquiries import admin as _enquiries_admin  # noqa: F401
from shop import admin as _shop_admin  # noqa: F401

urlpatterns = [
    path("shop-admin/", shop_admin_site.urls),
    path(
        "sitemap.xml",
        sitemap,
        {"sitemaps": sitemaps},
        name="sitemap",
    ),
    path("", include("accounts.urls")),
    path("", include("enquiries.urls")),
    path("", include("shop.urls")),
]

# Public catalog media ONLY. Private enquiry uploads live in PRIVATE_UPLOADS_ROOT
# and are served exclusively through the authorized view at /enquiries/<id>/photo/.
if settings.DEBUG or settings.SERVE_PUBLIC_MEDIA:
    from django.views.static import serve
    from django.urls import re_path

    urlpatterns += [
        re_path(
            r"^media/(?P<path>.*)$",
            serve,
            {"document_root": settings.MEDIA_ROOT},
        ),
    ]

handler404 = "shop.views.custom_404_view"
handler403 = "shop.views.custom_403_view"
handler500 = "shop.views.custom_500_view"
