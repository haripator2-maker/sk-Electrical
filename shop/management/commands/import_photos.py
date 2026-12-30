"""Import owner-supplied images from /photos into resized WebP assets.

Naming conventions inside /photos:
- shopfront.(jpg|jpeg|png|webp)            -> ShopSettings.shopfront_photo
- category-<category-slug>.(jpg|png|webp)  -> Category.photo
- brand-<brand-slug>.(jpg|png|webp)        -> Brand.logo
- product-<product-slug>.(jpg|png|webp)    -> Product.photo
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from shop.models import Brand, Category, Product, ShopSettings
from shop.services.images import ALLOWED_IMAGE_EXTENSIONS, convert_local_image_to_webp


class Command(BaseCommand):
    help = "Resize and convert real photos placed in /photos to WebP and attach them."

    def handle(self, *args, **options):
        photos_dir = Path(settings.PHOTOS_SOURCE_DIR)
        if not photos_dir.exists():
            self.stdout.write("No /photos folder found yet. Nothing to import.")
            return

        imported = 0
        for file_path in sorted(photos_dir.iterdir()):
            if not file_path.is_file():
                continue
            if file_path.suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS:
                continue

            stem = file_path.stem.lower()
            if stem == "shopfront":
                shop = ShopSettings.load()
                webp = convert_local_image_to_webp(file_path, max_dimension=1600)
                shop.shopfront_photo.save(webp.name, webp, save=True)
                self.stdout.write(f"Imported shopfront photo from {file_path.name}")
                imported += 1
            elif stem.startswith("category-"):
                slug = stem.removeprefix("category-")
                cat = Category.objects.filter(slug=slug).first()
                if cat:
                    webp = convert_local_image_to_webp(file_path, max_dimension=1000)
                    cat.photo.save(webp.name, webp, save=True)
                    if not cat.photo_alt:
                        cat.photo_alt = f"{cat.name} at SK Electricals & Hardwares"
                        cat.save(update_fields=["photo_alt"])
                    self.stdout.write(f"Imported category photo for {cat.name}")
                    imported += 1
                else:
                    self.stdout.write(
                        self.style.WARNING(f"Skipped {file_path.name}: category '{slug}' not found.")
                    )
            elif stem.startswith("brand-"):
                slug = stem.removeprefix("brand-")
                brand = Brand.objects.filter(slug=slug).first()
                if brand:
                    webp = convert_local_image_to_webp(
                        file_path, max_dimension=600, preserve_alpha=True
                    )
                    brand.logo.save(webp.name, webp, save=True)
                    if not brand.logo_alt:
                        brand.logo_alt = f"{brand.name} logo"
                        brand.save(update_fields=["logo_alt"])
                    self.stdout.write(f"Imported brand logo for {brand.name}")
                    imported += 1
                else:
                    self.stdout.write(
                        self.style.WARNING(f"Skipped {file_path.name}: brand '{slug}' not found.")
                    )
            elif stem.startswith("product-"):
                slug = stem.removeprefix("product-")
                product = Product.objects.filter(slug=slug).first()
                if product:
                    webp = convert_local_image_to_webp(file_path, max_dimension=1400)
                    product.photo.save(webp.name, webp, save=True)
                    if not product.photo_alt:
                        product.photo_alt = product.name
                        product.save(update_fields=["photo_alt"])
                    self.stdout.write(f"Imported product photo for {product.name}")
                    imported += 1
                else:
                    self.stdout.write(
                        self.style.WARNING(f"Skipped {file_path.name}: product '{slug}' not found.")
                    )
            else:
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipped {file_path.name}: rename it to shopfront.*, category-<slug>.*, "
                        "brand-<slug>.*, or product-<slug>.*."
                    )
                )

        self.stdout.write(self.style.SUCCESS(f"Done. Imported {imported} photo(s)."))
