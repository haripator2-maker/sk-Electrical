"""Sitemaps containing only public, indexable pages (never auth or admin URLs)."""
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Category, Product


class StaticPublicSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return [
            "shop:home",
            "shop:products",
            "enquiries:send_list",
            "shop:about",
            "shop:contact",
            "shop:photo_credits",
        ]

    def location(self, item):
        return reverse(item)


class CategorySitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.7

    def items(self):
        return Category.objects.filter(is_active=True).order_by("sort_order", "name")


class ProductSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.6

    def items(self):
        return Product.objects.filter(is_active=True).order_by("-updated_at")

    def lastmod(self, obj):
        return obj.updated_at


sitemaps = {
    "pages": StaticPublicSitemap,
    "categories": CategorySitemap,
    "products": ProductSitemap,
}
