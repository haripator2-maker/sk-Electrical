"""Validated CSV import for products (upsert by SKU or slug)."""
import csv
import io
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils.text import slugify

from shop.models import Brand, Category, Product, ProductSpec

EXPECTED_COLUMNS = [
    "sku",
    "name",
    "category",
    "brand",
    "price",
    "unit",
    "description",
    "specs",
    "is_active",
]

SAMPLE_CSV = """sku,name,category,brand,price,unit,description,specs,is_active
,,Ceiling Fan 1200mm,Orient,,per piece,Example row - delete before importing,Sweep: 1200 mm | Colour: White,yes
"""


def _parse_bool(raw: str, default: bool = True) -> bool:
    val = (raw or "").strip().lower()
    if not val:
        return default
    return val in {"1", "true", "yes", "y", "active", "on"}


def _unique_slug(base_text: str, existing_pk=None) -> str:
    base = slugify(base_text)[:160] or "product"
    candidate = base
    idx = 2
    while (
        Product.objects.filter(slug=candidate)
        .exclude(pk=existing_pk)
        .exists()
    ):
        suffix = f"-{idx}"
        candidate = f"{base[:180 - len(suffix)]}{suffix}"
        idx += 1
    return candidate


def import_products_csv(uploaded_file) -> dict:
    """Validate and import all rows inside a transaction.

    Returns dict with created, updated, errors (list of plain strings).
    If any row has an error, NO rows are saved so the catalogue stays clean.
    """
    raw_bytes = uploaded_file.read()
    if len(raw_bytes) > 5 * 1024 * 1024:
        return {"created": 0, "updated": 0, "errors": ["CSV file must be 5 MB or smaller."]}

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {
            "created": 0,
            "updated": 0,
            "errors": ["Could not read CSV file. Save it as UTF-8 CSV and try again."],
        }

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return {"created": 0, "updated": 0, "errors": ["The CSV file is empty."]}

    normalized_headers = {h.strip().lower() for h in reader.fieldnames if h}
    required = {"name", "category"}
    missing = required - normalized_headers
    if missing:
        return {
            "created": 0,
            "updated": 0,
            "errors": [
                f"Missing required column(s): {', '.join(sorted(missing))}. "
                "Download the sample CSV to see the expected format."
            ],
        }

    rows = list(reader)
    if not rows:
        return {"created": 0, "updated": 0, "errors": ["No product rows found in the CSV file."]}
    if len(rows) > 1000:
        return {
            "created": 0,
            "updated": 0,
            "errors": ["Maximum 1,000 rows per import. Split large files into smaller batches."],
        }

    categories = {c.name.strip().lower(): c for c in Category.objects.all()}
    categories.update({c.slug.strip().lower(): c for c in Category.objects.all()})
    brands = {b.name.strip().lower(): b for b in Brand.objects.all()}
    brands.update({b.slug.strip().lower(): b for b in Brand.objects.all()})

    errors = []
    parsed_rows = []

    for row_num, raw_row in enumerate(rows, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
        name = row.get("name", "")
        cat_key = row.get("category", "").lower()
        brand_key = row.get("brand", "").lower()
        sku = row.get("sku", "") or None
        price_raw = row.get("price", "")
        unit = row.get("unit", "")
        description = row.get("description", "")
        specs_raw = row.get("specs", "")
        is_active = _parse_bool(row.get("is_active", ""), default=True)

        if not name:
            errors.append(f"Row {row_num}: Product name is empty.")
            continue

        category = categories.get(cat_key)
        if category is None:
            errors.append(
                f"Row {row_num} ({name}): Category '{row.get('category', '')}' does not exist."
            )
            continue

        brand = None
        if brand_key:
            brand = brands.get(brand_key)
            if brand is None:
                errors.append(
                    f"Row {row_num} ({name}): Brand '{row.get('brand', '')}' does not exist."
                )
                continue

        price = None
        if price_raw:
            try:
                price = Decimal(price_raw.replace(",", "").replace("₹", "").strip())
                if price < 0:
                    raise InvalidOperation("negative")
            except InvalidOperation:
                errors.append(
                    f"Row {row_num} ({name}): Price '{price_raw}' is not a valid number."
                )
                continue

        specs = []
        if specs_raw:
            for chunk in specs_raw.split("|"):
                part = chunk.strip()
                if not part:
                    continue
                if ":" not in part:
                    errors.append(
                        f"Row {row_num} ({name}): Spec '{part}' must be written as 'Label: Value'."
                    )
                    continue
                label, value = part.split(":", 1)
                if label.strip() and value.strip():
                    specs.append((label.strip()[:80], value.strip()[:160]))

        parsed_rows.append(
            {
                "sku": sku,
                "name": name[:160],
                "category": category,
                "brand": brand,
                "price": price,
                "unit": unit[:40],
                "description": description,
                "specs": specs,
                "is_active": is_active,
            }
        )

    if errors:
        return {"created": 0, "updated": 0, "errors": errors}

    created = 0
    updated = 0
    with transaction.atomic():
        for data in parsed_rows:
            existing = None
            if data["sku"]:
                existing = Product.objects.filter(sku=data["sku"]).first()

            if existing:
                existing.name = data["name"]
                existing.category = data["category"]
                existing.brand = data["brand"]
                existing.price = data["price"]
                existing.unit = data["unit"]
                existing.short_description = data["description"]
                existing.is_active = data["is_active"]
                existing.save()
                product = existing
                updated += 1
            else:
                slug = _unique_slug(
                    f"{data['brand'].name} {data['name']}" if data["brand"] else data["name"]
                )
                product = Product.objects.create(
                    sku=data["sku"],
                    name=data["name"],
                    slug=slug,
                    category=data["category"],
                    brand=data["brand"],
                    price=data["price"],
                    unit=data["unit"],
                    short_description=data["description"],
                    is_active=data["is_active"],
                )
                created += 1

            if data["specs"]:
                product.specs.all().delete()
                for idx, (label, value) in enumerate(data["specs"]):
                    ProductSpec.objects.create(
                        product=product,
                        label=label,
                        value=value,
                        sort_order=idx,
                    )

    return {"created": created, "updated": updated, "errors": []}
