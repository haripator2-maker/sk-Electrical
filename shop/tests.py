"""Tests for public shop pages, SEO, IST open/closed status, catalogue filters, and CSV import."""
import json
from datetime import date, datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from shop.models import Brand, BusinessHour, Category, HolidayNotice, Product, ProductSpec, ShopSettings
from shop.services.csv_import import import_products_csv

IST = ZoneInfo("Asia/Kolkata")


class ShopPagesAndFactsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shop")

    def test_seeded_facts_categories_and_brands_no_products(self):
        self.assertEqual(Category.objects.count(), 8)
        self.assertEqual(Brand.objects.count(), 17)
        self.assertEqual(Product.objects.count(), 0)
        unassigned = set(
            Brand.objects.filter(categories__isnull=True).values_list("name", flat=True)
        )
        self.assertEqual(unassigned, {"Gold Medal", "Crompton", "Usha", "Gem"})
        self.assertEqual(BusinessHour.objects.count(), 7)

    def test_public_pages_unique_titles_no_forbidden_copy_no_admin_link(self):
        urls = [
            reverse("shop:home"),
            reverse("shop:products"),
            reverse("enquiries:send_list"),
            reverse("shop:about"),
            reverse("shop:contact"),
            reverse("accounts:login"),
            reverse("accounts:register"),
            reverse("accounts:forgot_password"),
        ]
        titles = set()
        forbidden = [
            "authorised dealer",
            "authorized dealer",
            "welcome to our website",
            "one-stop solution",
            "elevate",
            "seamless",
            "/shop-admin",
        ]
        for url in urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"{url} returned {resp.status_code}")
            html = resp.content.decode("utf-8")
            lower = html.lower()
            for phrase in forbidden:
                self.assertNotIn(phrase, lower, f"Found '{phrase}' on {url}")
            start = html.find("<title>") + 7
            end = html.find("</title>")
            title = html[start:end].strip()
            self.assertTrue(title, f"Missing title on {url}")
            self.assertNotIn(title, titles, f"Duplicate title on {url}: {title}")
            titles.add(title)
            self.assertIn('name="description"', lower, f"Missing meta description on {url}")

    def test_home_json_ld_seo_files_and_og_image(self):
        resp = self.client.get(reverse("shop:home"))
        html = resp.content.decode("utf-8")
        marker = '<script type="application/ld+json">'
        start = html.index(marker) + len(marker)
        end = html.index("</script>", start)
        data = json.loads(html[start:end])
        self.assertEqual(data["@type"], "HardwareStore")
        self.assertEqual(data["telephone"], "+919940268923")
        self.assertEqual(data["foundingDate"], "2006")
        self.assertAlmostEqual(data["geo"]["latitude"], 12.82657, places=5)
        self.assertAlmostEqual(data["geo"]["longitude"], 80.1643555, places=6)
        self.assertEqual(len(data["openingHoursSpecification"]), 7)

        sitemap = self.client.get("/sitemap.xml")
        self.assertEqual(sitemap.status_code, 200)
        s_text = sitemap.content.decode("utf-8")
        self.assertNotIn("/shop-admin/", s_text)
        self.assertNotIn("/login/", s_text)
        self.assertNotIn("/account/", s_text)

        robots = self.client.get("/robots.txt")
        self.assertEqual(robots.status_code, 200)
        r_text = robots.content.decode("utf-8")
        self.assertIn("Disallow: /shop-admin/", r_text)
        self.assertIn("Sitemap:", r_text)

        og = self.client.get("/og-image.png")
        self.assertEqual(og.status_code, 200)
        self.assertEqual(og["Content-Type"], "image/png")

    def test_custom_404(self):
        resp = self.client.get("/does-not-exist-xyz/")
        self.assertEqual(resp.status_code, 404)
        self.assertContains(resp, "Page not found", status_code=404)
        self.assertNotContains(resp, "/shop-admin", status_code=404)

    def test_photo_credits_favicon_and_upgrade_elements(self):
        credits = self.client.get(reverse("shop:photo_credits"))
        self.assertEqual(credits.status_code, 200)
        self.assertContains(credits, "Wikimedia Commons")
        self.assertContains(credits, "CC BY-SA 4.0")

        fav = self.client.get("/favicon.ico")
        self.assertEqual(fav.status_code, 200)
        self.assertIn("svg", fav["Content-Type"])

        home = self.client.get(reverse("shop:home"))
        html = home.content.decode("utf-8")
        for marker in [
            "data-hero-carousel",
            "data-slide-pause",
            "hero-line-1",
            "fan-rotor",
            "data-light-fixture",
            "data-switch-fixture",
            "pipe-water-flow",
            "pump-impeller",
            "data-brand-marquee",
            "data-sticky-header",
        ]:
            self.assertIn(marker, html, f"Missing '{marker}' on Home")

        done = self.client.get(reverse("enquiries:done"))
        self.assertEqual(done.status_code, 200)
        self.assertContains(done, "success-tick-svg")

        from pathlib import Path
        from django.conf import settings

        self.assertTrue((Path(settings.BASE_DIR) / "IMAGE_CREDITS.md").is_file())
        for rel in [
            "images/banner-1.webp",
            "images/banner-2.webp",
            "images/banner-3.webp",
            "images/categories/fans.webp",
            "images/categories/switches.webp",
            "images/categories/mcbs.webp",
            "images/categories/led-lights.webp",
            "images/categories/pipes.webp",
            "images/categories/pumps.webp",
            "images/categories/paints.webp",
            "images/categories/general-electrical-hardware.webp",
        ]:
            self.assertTrue(
                (Path(settings.BASE_DIR) / "static" / rel).is_file(),
                f"Missing WebP file: static/{rel}",
            )

    def test_every_category_page_empty_and_with_products_and_no_dead_links(self):
        import re

        categories = list(Category.objects.filter(is_active=True))
        self.assertEqual(len(categories), 8)

        # Home links point directly to dedicated category pages, with zero '#' or empty hrefs.
        home_html = self.client.get(reverse("shop:home")).content.decode("utf-8")
        for href in re.findall(r'href="([^"]*)"', home_html):
            self.assertTrue(href.strip(), "Found empty href on Home")
            self.assertNotEqual(href.strip(), "#", "Found '#' href on Home")
            self.assertFalse(href.strip().startswith("javascript:"), f"Found js href: {href}")
        for cat in categories:
            expected_url = reverse("shop:category_detail", kwargs={"slug": cat.slug})
            self.assertIn(f'href="{expected_url}"', home_html, f"Home missing link to {expected_url}")

            # Empty category page shows stocked brands, WhatsApp prefill & Send Your List (no invented products).
            from django.utils.html import escape

            resp = self.client.get(expected_url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, escape(cat.name))
            self.assertContains(resp, "Ask about this on WhatsApp")
            self.assertContains(resp, "Send Your List")
            self.assertContains(resp, "wa.me/919940268923?text=")
            for b in cat.brands.all():
                self.assertContains(resp, b.name)
                filtered = self.client.get(f"{expected_url}?brand={b.slug}")
                self.assertEqual(filtered.status_code, 200)
                self.assertContains(filtered, b.name)

        # Adding a product with specs (as in Django admin) shows it automatically on its category page & detail page.
        pumps = Category.objects.get(slug="pumps")
        cri = Brand.objects.get(slug="cri")
        p = Product.objects.create(
            name="Admin Added Test Pump",
            slug="admin-added-test-pump",
            category=pumps,
            brand=cri,
            price=None,
            is_active=True,
        )
        ProductSpec.objects.create(product=p, label="Power", value="1 HP")

        cat_resp = self.client.get(reverse("shop:category_detail", kwargs={"slug": "pumps"}))
        self.assertContains(cat_resp, "Admin Added Test Pump")
        self.assertContains(cat_resp, reverse("shop:product_detail", kwargs={"slug": p.slug}))
        self.assertContains(cat_resp, "Ask for price")

        # Detail page shows product info, specs, Ask for price, and WhatsApp prefilled with product name.
        detail = self.client.get(reverse("shop:product_detail", kwargs={"slug": p.slug}))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Admin Added Test Pump")
        self.assertContains(detail, "CRI")
        self.assertContains(detail, "1 HP")
        self.assertContains(detail, "Ask for price")
        self.assertContains(detail, "Admin%20Added%20Test%20Pump")

        # Sitemap includes all 8 dedicated category pages.
        sitemap = self.client.get("/sitemap.xml").content.decode("utf-8")
        for cat in categories:
            self.assertIn(f"/products/category/{cat.slug}/", sitemap)

    def test_open_closed_status_in_ist_and_holiday_override(self):
        shop = ShopSettings.load()
        # 7:59 AM IST -> Closed
        before = datetime(2026, 12, 30, 7, 59, tzinfo=IST)
        self.assertFalse(shop.get_open_status(before)["is_open"])
        # 8:00 AM IST -> Open now
        opening = datetime(2026, 12, 30, 8, 0, tzinfo=IST)
        self.assertTrue(shop.get_open_status(opening)["is_open"])
        # 8:59 PM IST -> Open now
        late = datetime(2026, 12, 30, 20, 59, tzinfo=IST)
        self.assertTrue(shop.get_open_status(late)["is_open"])
        # 9:00 PM IST -> Closed
        closing = datetime(2026, 12, 30, 21, 0, tzinfo=IST)
        self.assertFalse(shop.get_open_status(closing)["is_open"])

        HolidayNotice.objects.create(
            title="Closed for Pongal",
            start_date=date(2026, 12, 30),
            end_date=date(2026, 12, 30),
            close_shop=True,
            is_active=True,
        )
        midday = datetime(2026, 12, 30, 12, 0, tzinfo=IST)
        status = shop.get_open_status(midday)
        self.assertFalse(status["is_open"])
        self.assertEqual(status["detail"], "Closed for Pongal")

    def test_product_filter_detail_and_ask_for_price(self):
        fans = Category.objects.get(slug="fans")
        orient = Brand.objects.get(slug="orient")
        p1 = Product.objects.create(
            name="Test Ceiling Fan",
            slug="test-ceiling-fan",
            category=fans,
            brand=orient,
            price=None,
        )
        ProductSpec.objects.create(product=p1, label="Sweep", value="1200 mm")

        list_resp = self.client.get(reverse("shop:products") + "?category=fans&brand=orient&q=1200")
        self.assertContains(list_resp, "Test Ceiling Fan")
        self.assertContains(list_resp, "Ask for price")

        detail_resp = self.client.get(p1.get_absolute_url())
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, "Ask for price")
        self.assertContains(detail_resp, "1200 mm")
        self.assertContains(detail_resp, "wa.me/919940268923?text=")
        self.assertContains(detail_resp, "Test%20Ceiling%20Fan")

    def test_csv_import_create_update_and_atomic_rollback(self):
        valid_csv = (
            "sku,name,category,brand,price,unit,description,specs,is_active\n"
            "FAN-1,Sample Fan A,Fans,Havells,2450,per piece,Test item,Sweep: 1200 mm | Colour: White,yes\n"
            "MCB-1,Sample MCB,MCBs,Legrand,,per piece,,Rating: 16A,yes\n"
        ).encode("utf-8")
        res = import_products_csv(SimpleUploadedFile("items.csv", valid_csv, content_type="text/csv"))
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["created"], 2)
        self.assertEqual(Product.objects.count(), 2)
        self.assertEqual(Product.objects.get(sku="MCB-1").price_display, "Ask for price")
        self.assertEqual(Product.objects.get(sku="FAN-1").specs.count(), 2)

        update_csv = (
            "sku,name,category,brand,price,unit,description,specs,is_active\n"
            "FAN-1,Sample Fan A Updated,Fans,Havells,2500,per piece,,Sweep: 1200 mm,yes\n"
        ).encode("utf-8")
        res2 = import_products_csv(SimpleUploadedFile("upd.csv", update_csv, content_type="text/csv"))
        self.assertEqual(res2["errors"], [])
        self.assertEqual(res2["updated"], 1)
        self.assertEqual(Product.objects.get(sku="FAN-1").name, "Sample Fan A Updated")

        bad_csv = (
            "sku,name,category,brand,price,unit,description,specs,is_active\n"
            "NEW-1,Should Roll Back,Fans,Havells,100,per piece,,,yes\n"
            "BAD-1,Bad Row,NoSuchCategory,Havells,100,per piece,,,yes\n"
        ).encode("utf-8")
        res3 = import_products_csv(SimpleUploadedFile("bad.csv", bad_csv, content_type="text/csv"))
        self.assertTrue(res3["errors"])
        self.assertFalse(Product.objects.filter(sku="NEW-1").exists())
