"""Public shop views: Home, Products, Product Detail, About, Contact, SEO endpoints."""
import json
from urllib.parse import urljoin

from django.conf import settings
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from .models import Brand, BusinessHour, Category, Product, ShopSettings
from .services.og_card import ensure_default_og_image


def _build_local_business_json_ld(request, shop: ShopSettings, hours) -> str:
    opening_specs = []
    day_names = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]
    for h in hours:
        if h.is_closed:
            continue
        opening_specs.append(
            {
                "@type": "OpeningHoursSpecification",
                "dayOfWeek": day_names[h.weekday],
                "opens": h.open_time.strftime("%H:%M"),
                "closes": h.close_time.strftime("%H:%M"),
            }
        )

    site_url = settings.SITE_URL or request.build_absolute_uri("/").rstrip("/")
    data = {
        "@context": "https://schema.org",
        "@type": "HardwareStore",
        "name": shop.name,
        "url": site_url + "/",
        "telephone": shop.phone_tel,
        "foundingDate": str(shop.open_since),
        "description": shop.summary_line,
        "address": {
            "@type": "PostalAddress",
            "streetAddress": shop.address_line1,
            "addressLocality": "Mambakkam, Chennai",
            "addressRegion": "Tamil Nadu",
            "postalCode": "600127",
            "addressCountry": "IN",
        },
        "geo": {
            "@type": "GeoCoordinates",
            "latitude": float(shop.latitude),
            "longitude": float(shop.longitude),
        },
        "hasMap": shop.google_maps_url or shop.directions_url,
        "openingHoursSpecification": opening_specs,
    }
    if shop.shopfront_photo:
        data["image"] = urljoin(site_url + "/", shop.shopfront_photo.url.lstrip("/"))
    return json.dumps(data, ensure_ascii=False)


def home_view(request):
    shop = ShopSettings.load()
    hours = list(BusinessHour.objects.all())
    categories = list(
        Category.objects.filter(is_active=True)
        .prefetch_related("brands")
        .order_by("sort_order", "name")
    )
    unassigned_brands = list(
        Brand.objects.filter(is_active=True, categories__isnull=True).order_by(
            "sort_order", "name"
        )
    )
    all_brands = list(Brand.objects.filter(is_active=True).order_by("sort_order", "name"))
    featured_products = list(
        Product.objects.filter(is_active=True)
        .select_related("category", "brand")
        .order_by("name")[:8]
    )
    json_ld = _build_local_business_json_ld(request, shop, hours)
    return render(
        request,
        "shop/home.html",
        {
            "categories": categories,
            "unassigned_brands": unassigned_brands,
            "all_brands": all_brands,
            "featured_products": featured_products,
            "hours": hours,
            "json_ld": json_ld,
        },
    )


def products_view(request):
    categories = list(
        Category.objects.filter(is_active=True).order_by("sort_order", "name")
    )
    brands = list(Brand.objects.filter(is_active=True).order_by("sort_order", "name"))

    category_slug = (request.GET.get("category") or "").strip()
    brand_slug = (request.GET.get("brand") or "").strip()
    query = (request.GET.get("q") or "").strip()

    products = (
        Product.objects.filter(is_active=True)
        .select_related("category", "brand")
        .order_by("name")
    )

    active_category = None
    if category_slug:
        active_category = Category.objects.filter(
            slug=category_slug, is_active=True
        ).first()
        if active_category:
            products = products.filter(category=active_category)

    active_brand = None
    if brand_slug:
        active_brand = Brand.objects.filter(slug=brand_slug, is_active=True).first()
        if active_brand:
            products = products.filter(brand=active_brand)

    if query:
        products = products.filter(
            Q(name__icontains=query)
            | Q(short_description__icontains=query)
            | Q(brand__name__icontains=query)
            | Q(category__name__icontains=query)
            | Q(specs__value__icontains=query)
        ).distinct()

    products_list = list(products)
    total_products_count = Product.objects.filter(is_active=True).count()

    # Show relevant stocked brands cleanly even when catalogue starts with 0 models.
    if active_category:
        display_brands = list(
            active_category.brands.filter(is_active=True).order_by("sort_order", "name")
        )
    elif active_brand:
        display_brands = [active_brand]
    else:
        display_brands = brands

    return render(
        request,
        "shop/products.html",
        {
            "categories": categories,
            "brands": brands,
            "display_brands": display_brands,
            "products": products_list,
            "total_products_count": total_products_count,
            "active_category": active_category,
            "active_brand": active_brand,
            "query": query,
        },
    )


def category_detail_view(request, slug: str):
    shop = ShopSettings.load()
    category = get_object_or_404(Category, slug=slug, is_active=True)
    category_brands = list(
        category.brands.filter(is_active=True).order_by("sort_order", "name")
    )
    brand_slug = (request.GET.get("brand") or "").strip()
    active_brand = None
    products = (
        Product.objects.filter(category=category, is_active=True)
        .select_related("category", "brand")
        .order_by("name")
    )
    if brand_slug:
        active_brand = Brand.objects.filter(slug=brand_slug, is_active=True).first()
        if active_brand:
            products = products.filter(brand=active_brand)

    # Show filter buttons for brands associated with this category, plus any brand actually used on products inside it.
    product_brand_ids = set(
        Product.objects.filter(category=category, is_active=True, brand__isnull=False)
        .values_list("brand_id", flat=True)
    )
    existing_ids = {b.pk for b in category_brands}
    extra_ids = product_brand_ids - existing_ids
    if extra_ids:
        category_brands.extend(
            Brand.objects.filter(pk__in=extra_ids, is_active=True).order_by("sort_order", "name")
        )

    other_categories = list(
        Category.objects.filter(is_active=True)
        .exclude(pk=category.pk)
        .order_by("sort_order", "name")
    )
    whatsapp_url = category.whatsapp_inquiry_url(
        shop.whatsapp_digits, brand_name=active_brand.name if active_brand else ""
    )
    return render(
        request,
        "shop/category_detail.html",
        {
            "category": category,
            "category_brands": category_brands,
            "active_brand": active_brand,
            "products": list(products),
            "other_categories": other_categories,
            "whatsapp_url": whatsapp_url,
        },
    )


def product_detail_view(request, slug: str):
    shop = ShopSettings.load()
    product = get_object_or_404(
        Product.objects.select_related("category", "brand").prefetch_related("specs"),
        slug=slug,
        is_active=True,
    )
    whatsapp_url = product.whatsapp_inquiry_url(shop.whatsapp_digits)
    return render(
        request,
        "shop/product_detail.html",
        {
            "product": product,
            "specs": list(product.specs.all()),
            "whatsapp_url": whatsapp_url,
        },
    )


def about_view(request):
    hours = list(BusinessHour.objects.all())
    categories = list(
        Category.objects.filter(is_active=True)
        .prefetch_related("brands")
        .order_by("sort_order", "name")
    )
    unassigned_brands = list(
        Brand.objects.filter(is_active=True, categories__isnull=True).order_by(
            "sort_order", "name"
        )
    )
    return render(
        request,
        "shop/about.html",
        {
            "hours": hours,
            "categories": categories,
            "unassigned_brands": unassigned_brands,
        },
    )


def contact_view(request):
    shop = ShopSettings.load()
    hours = list(BusinessHour.objects.all())
    json_ld = _build_local_business_json_ld(request, shop, hours)
    return render(
        request,
        "shop/contact.html",
        {
            "hours": hours,
            "json_ld": json_ld,
        },
    )


def og_image_view(request):
    shop = ShopSettings.load()
    if shop.shopfront_photo:
        try:
            return FileResponse(shop.shopfront_photo.open("rb"), content_type="image/webp")
        except OSError:
            pass
    card_path = ensure_default_og_image(shop)
    return FileResponse(card_path.open("rb"), content_type="image/png")


def favicon_view(request):
    from pathlib import Path

    svg_path = Path(settings.BASE_DIR) / "static" / "images" / "favicon.svg"
    if svg_path.is_file():
        return HttpResponse(svg_path.read_text(encoding="utf-8"), content_type="image/svg+xml")
    return HttpResponse(status=204)


def photo_credits_view(request):
    from pathlib import Path

    credits_path = Path(settings.BASE_DIR) / "static" / "images" / "credits.json"
    credits = []
    if credits_path.is_file():
        credits = json.loads(credits_path.read_text(encoding="utf-8"))
    return render(request, "shop/photo_credits.html", {"credits": credits})


def robots_txt_view(request):
    site_url = settings.SITE_URL or request.build_absolute_uri("/").rstrip("/")
    lines = [
        "User-agent: *",
        "Disallow: /shop-admin/",
        "Disallow: /login/",
        "Disallow: /register/",
        "Disallow: /logout/",
        "Disallow: /account/",
        "Disallow: /forgot-password/",
        "Disallow: /enquiries/",
        f"Sitemap: {site_url}{reverse('sitemap')}",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")


def custom_404_view(request, exception=None):
    return render(request, "404.html", status=404)


def custom_403_view(request, exception=None):
    return render(request, "403.html", status=403)


def custom_500_view(request):
    return render(request, "500.html", status=500)
