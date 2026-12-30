"""Idempotent seed of confirmed SK Electricals & Hardwares facts only.

Never creates products, prices, reviews, services, or default passwords.
"""
from datetime import time

from django.core.management.base import BaseCommand
from django.utils.text import slugify

from shop.models import Brand, BusinessHour, Category, ShopSettings

CATEGORIES = [
    ("Fans", "Ceiling, wall and table fans."),
    ("Switches", "Switches, sockets and modular plates."),
    ("MCBs", "Circuit breakers and distribution protection."),
    ("LED Lights", "LED bulbs, tubelights and panel lighting."),
    ("Pipes", "Electrical conduit and plumbing pipes."),
    ("Pumps", "Water pumps for homes and buildings."),
    ("Paints", "Interior and exterior paints and primers."),
    (
        "General Electrical & Hardware",
        "Everyday electrical fittings, wiring accessories and hardware items.",
    ),
]

BRANDS_BY_CATEGORY = {
    "Fans": [("Orbit", ""), ("Orient", ""), ("Havells", ""), ("Polar", "")],
    "Switches": [("Anchor", "including Roma")],
    "MCBs": [("Legrand", "")],
    "LED Lights": [("Philips", "")],
    "Pipes": [("Polycab", "")],
    "Pumps": [("CRI", ""), ("Best", ""), ("Kirloskar", "")],
    "Paints": [("Nippon", ""), ("Opus", "")],
}

UNASSIGNED_BRANDS = ["Gold Medal", "Crompton", "Usha", "Gem"]


class Command(BaseCommand):
    help = "Seed confirmed shop details, daily hours, categories and brands (no products or passwords)."

    def handle(self, *args, **options):
        shop = ShopSettings.load()
        shop.name = "SK Electricals & Hardwares"
        shop.summary_line = (
            "Fans, switches, MCBs, LED lights, pipes, pumps, paints "
            "and general electrical & hardware items."
        )
        shop.address_line1 = "2/123, Kolathur Main Road"
        shop.area_city_pin = "Mambakkam, Chennai - 600127"
        shop.phone_display = "+91 99402 68923"
        shop.phone_tel = "+919940268923"
        shop.whatsapp_digits = "919940268923"
        shop.open_since = 2006
        shop.latitude = 12.826570
        shop.longitude = 80.1643555
        shop.google_maps_url = "https://maps.app.goo.gl/UTeo54t1a23hCZFb8"
        shop.hours_summary = "8 AM to 9 PM, every day"
        shop.save()

        for weekday in range(7):
            BusinessHour.objects.get_or_create(
                weekday=weekday,
                defaults={
                    "open_time": time(8, 0),
                    "close_time": time(21, 0),
                    "is_closed": False,
                },
            )

        category_objs = {}
        for idx, (cat_name, note) in enumerate(CATEGORIES):
            cat, _ = Category.objects.update_or_create(
                slug=slugify(cat_name),
                defaults={
                    "name": cat_name,
                    "short_note": note,
                    "sort_order": idx,
                    "is_active": True,
                },
            )
            category_objs[cat_name] = cat

        brand_order = 0
        for cat_name, brand_tuples in BRANDS_BY_CATEGORY.items():
            cat = category_objs[cat_name]
            for b_name, note in brand_tuples:
                brand, _ = Brand.objects.update_or_create(
                    slug=slugify(b_name),
                    defaults={
                        "name": b_name,
                        "note": note,
                        "sort_order": brand_order,
                        "is_active": True,
                    },
                )
                brand.categories.add(cat)
                brand_order += 1

        for b_name in UNASSIGNED_BRANDS:
            brand, _ = Brand.objects.update_or_create(
                slug=slugify(b_name),
                defaults={
                    "name": b_name,
                    "note": "",
                    "sort_order": brand_order,
                    "is_active": True,
                },
            )
            brand.categories.clear()
            brand_order += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Category.objects.count()} categories, {Brand.objects.count()} brands, "
                f"{BusinessHour.objects.count()} daily hours, and shop details."
            )
        )
