"""Shop settings, hours, holiday notices, categories, brands, and products."""
from datetime import time
from urllib.parse import quote
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

IST = ZoneInfo("Asia/Kolkata")

_HEX_COLOR_VALIDATOR = RegexValidator(
    regex=r"^#[0-9A-Fa-f]{6}$",
    message="Use a 6-digit hex colour such as #16324F.",
)


class ShopSettings(models.Model):
    """Single-row shop settings editable from Django admin."""

    name = models.CharField("Shop name", max_length=120, default="SK Electricals & Hardwares")
    summary_line = models.CharField(
        "One-line summary (shown on Home)",
        max_length=220,
        default="Fans, switches, MCBs, LED lights, pipes, pumps, paints and general electrical & hardware items.",
    )
    address_line1 = models.CharField(
        "Street address", max_length=160, default="2/123, Kolathur Main Road"
    )
    area_city_pin = models.CharField(
        "Area, city & pincode",
        max_length=160,
        default="Mambakkam, Chennai - 600127",
    )
    phone_display = models.CharField(
        "Phone & WhatsApp (display)", max_length=30, default="+91 99402 68923"
    )
    phone_tel = models.CharField(
        "Phone number for Call link",
        max_length=20,
        default="+919940268923",
        help_text="No spaces, e.g. +919940268923",
    )
    whatsapp_digits = models.CharField(
        "WhatsApp number (digits only)",
        max_length=20,
        default="919940268923",
        help_text="Country code + number without + or spaces, e.g. 919940268923",
    )
    open_since = models.PositiveIntegerField("Open since (year)", default=2006)
    latitude = models.DecimalField(
        "Map latitude", max_digits=9, decimal_places=6, default=12.826570
    )
    longitude = models.DecimalField(
        "Map longitude", max_digits=10, decimal_places=7, default=80.1643555
    )
    google_maps_url = models.URLField(
        "Google Maps listing URL",
        blank=True,
        default="https://maps.app.goo.gl/UTeo54t1a23hCZFb8",
    )
    hours_summary = models.CharField(
        "Short hours line",
        max_length=80,
        default="8 AM to 9 PM, every day",
    )
    shopfront_photo = models.ImageField(
        "Shopfront photo",
        upload_to="shop/",
        blank=True,
        null=True,
        help_text="Uploaded images are resized and converted to WebP (max 5 MB).",
    )
    shopfront_alt = models.CharField(
        "Shopfront photo description (alt text)",
        max_length=180,
        blank=True,
        default="Front view of SK Electricals & Hardwares shop in Mambakkam, Chennai",
    )
    primary_color = models.CharField(
        "Main brand colour",
        max_length=7,
        default="#16324F",
        validators=[_HEX_COLOR_VALIDATOR],
        help_text="Used for headings, header strip and primary buttons.",
    )
    accent_color = models.CharField(
        "Accent colour",
        max_length=7,
        default="#B45309",
        validators=[_HEX_COLOR_VALIDATOR],
        help_text="Used sparingly for highlights and status accents.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Shop details"
        verbose_name_plural = "Shop details"

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        if self.pk and self.pk != 1:
            raise ValidationError("Only one Shop details record is allowed.")

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def full_address(self) -> str:
        return f"{self.address_line1}, {self.area_city_pin}"

    @property
    def directions_url(self) -> str:
        return f"https://www.google.com/maps/dir/?api=1&destination={self.latitude},{self.longitude}"

    @property
    def whatsapp_url(self) -> str:
        return f"https://wa.me/{self.whatsapp_digits}"

    @property
    def osm_embed_url(self) -> str:
        lat = float(self.latitude)
        lon = float(self.longitude)
        delta = 0.004
        return (
            "https://www.openstreetmap.org/export/embed.html"
            f"?bbox={lon - delta:.6f}%2C{lat - delta:.6f}%2C{lon + delta:.6f}%2C{lat + delta:.6f}"
            f"&layer=mapnik&marker={lat:.6f}%2C{lon:.6f}"
        )

    def get_active_holiday_notices(self, today=None):
        if today is None:
            today = timezone.now().astimezone(IST).date()
        return list(
            HolidayNotice.objects.filter(
                is_active=True,
                start_date__lte=today,
                end_date__gte=today,
            ).order_by("start_date", "id")
        )

    def get_open_status(self, now=None) -> dict:
        if now is None:
            now = timezone.now()
        local_now = now.astimezone(IST)
        today = local_now.date()

        notices = self.get_active_holiday_notices(today=today)
        closing_notice = next((n for n in notices if n.close_shop), None)
        if closing_notice:
            return {
                "is_open": False,
                "label": "Closed",
                "detail": closing_notice.title,
                "notices": notices,
            }

        hours_map = {h.weekday: h for h in BusinessHour.objects.all()}
        today_hours = hours_map.get(local_now.weekday())
        if today_hours is None:
            return {
                "is_open": False,
                "label": "Closed",
                "detail": "Hours not set",
                "notices": notices,
            }

        if today_hours.is_closed:
            return {
                "is_open": False,
                "label": "Closed today",
                "detail": self._next_opening_detail(local_now, hours_map),
                "notices": notices,
            }

        now_time = local_now.time()
        if today_hours.open_time <= now_time < today_hours.close_time:
            close_str = today_hours.close_time.strftime("%I:%M %p").lstrip("0")
            return {
                "is_open": True,
                "label": "Open now",
                "detail": f"Closes at {close_str}",
                "notices": notices,
            }

        if now_time < today_hours.open_time:
            open_str = today_hours.open_time.strftime("%I:%M %p").lstrip("0")
            return {
                "is_open": False,
                "label": "Closed",
                "detail": f"Opens at {open_str} today",
                "notices": notices,
            }

        return {
            "is_open": False,
            "label": "Closed",
            "detail": self._next_opening_detail(local_now, hours_map),
            "notices": notices,
        }

    def _next_opening_detail(self, local_now, hours_map) -> str:
        for offset in range(1, 8):
            next_weekday = (local_now.weekday() + offset) % 7
            h = hours_map.get(next_weekday)
            if h and not h.is_closed:
                open_str = h.open_time.strftime("%I:%M %p").lstrip("0")
                if offset == 1:
                    return f"Opens tomorrow at {open_str}"
                day_name = dict(BusinessHour.WEEKDAY_CHOICES).get(next_weekday, "")
                return f"Opens {day_name} at {open_str}"
        return ""


class BusinessHour(models.Model):
    WEEKDAY_CHOICES = [
        (0, "Monday"),
        (1, "Tuesday"),
        (2, "Wednesday"),
        (3, "Thursday"),
        (4, "Friday"),
        (5, "Saturday"),
        (6, "Sunday"),
    ]

    weekday = models.PositiveSmallIntegerField(
        "Day", choices=WEEKDAY_CHOICES, unique=True
    )
    open_time = models.TimeField("Opening time", default=time(8, 0))
    close_time = models.TimeField("Closing time", default=time(21, 0))
    is_closed = models.BooleanField("Closed all day", default=False)

    class Meta:
        verbose_name = "Opening hour"
        verbose_name_plural = "Opening hours"
        ordering = ["weekday"]

    def __str__(self):
        day = self.get_weekday_display()
        if self.is_closed:
            return f"{day}: Closed"
        return f"{day}: {self.open_display} - {self.close_display}"

    @property
    def open_display(self) -> str:
        return self.open_time.strftime("%I:%M %p").lstrip("0")

    @property
    def close_display(self) -> str:
        return self.close_time.strftime("%I:%M %p").lstrip("0")

    def clean(self):
        super().clean()
        if not self.is_closed and self.close_time <= self.open_time:
            raise ValidationError("Closing time must be later than opening time.")


class HolidayNotice(models.Model):
    title = models.CharField("Notice heading", max_length=120)
    message = models.CharField("Extra details (optional)", max_length=260, blank=True)
    start_date = models.DateField("Start date")
    end_date = models.DateField("End date")
    close_shop = models.BooleanField(
        "Show shop as Closed during these dates",
        default=True,
    )
    is_active = models.BooleanField("Active", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Holiday notice"
        verbose_name_plural = "Holiday notices"
        ordering = ["-start_date", "-id"]

    def __str__(self):
        return f"{self.title} ({self.start_date} to {self.end_date})"

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError("End date cannot be before start date.")


class Category(models.Model):
    name = models.CharField("Category name", max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)
    short_note = models.CharField("Short note (optional)", max_length=180, blank=True)
    photo = models.ImageField(
        "Category photo (optional)", upload_to="categories/", blank=True, null=True
    )
    photo_alt = models.CharField("Photo alt text", max_length=160, blank=True)
    sort_order = models.PositiveSmallIntegerField("Display order", default=0)
    is_active = models.BooleanField("Visible on site", default=True)

    class Meta:
        verbose_name = "Category"
        verbose_name_plural = "Categories"
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("shop:category_detail", kwargs={"slug": self.slug})

    def whatsapp_inquiry_url(self, whatsapp_digits: str, brand_name: str = "") -> str:
        subject = f"{brand_name} {self.name}" if brand_name else self.name
        msg = f"Hello, I would like to ask about: {subject}"
        return f"https://wa.me/{whatsapp_digits}?text={quote(msg)}"


class Brand(models.Model):
    name = models.CharField("Brand name", max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)
    note = models.CharField(
        "Short note (optional)",
        max_length=80,
        blank=True,
        help_text="Example: including Roma",
    )
    categories = models.ManyToManyField(
        Category,
        related_name="brands",
        blank=True,
        help_text="Leave empty to show on the general brands list only.",
    )
    logo = models.ImageField(
        "Brand logo (optional)",
        upload_to="brands/",
        blank=True,
        null=True,
        help_text="Only add if you placed an approved logo in /photos or uploaded it here.",
    )
    logo_alt = models.CharField("Logo alt text", max_length=120, blank=True)
    sort_order = models.PositiveSmallIntegerField("Display order", default=0)
    is_active = models.BooleanField("Visible on site", default=True)

    class Meta:
        verbose_name = "Brand"
        verbose_name_plural = "Brands"
        ordering = ["sort_order", "name"]

    def __str__(self):
        if self.note:
            return f"{self.name} ({self.note})"
        return self.name

    @property
    def display_label(self) -> str:
        return str(self)


class Product(models.Model):
    sku = models.CharField(
        "Item code / SKU (optional)",
        max_length=60,
        blank=True,
        null=True,
        unique=True,
        help_text="Optional unique code used to update existing items during CSV import.",
    )
    name = models.CharField("Product name", max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )
    brand = models.ForeignKey(
        Brand,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products",
    )
    price = models.DecimalField(
        "Price (INR, optional)",
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text='Leave blank to display "Ask for price".',
    )
    unit = models.CharField(
        "Unit (optional)",
        max_length=40,
        blank=True,
        help_text="Example: per piece, per box, per coil, per litre",
    )
    short_description = models.TextField(
        "Details (optional)",
        blank=True,
    )
    photo = models.ImageField(
        "Product photo (optional)",
        upload_to="products/",
        blank=True,
        null=True,
    )
    photo_alt = models.CharField("Photo alt text", max_length=180, blank=True)
    is_active = models.BooleanField("Show on website", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Product"
        verbose_name_plural = "Products"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if self.sku == "":
            self.sku = None
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("shop:product_detail", kwargs={"slug": self.slug})

    @property
    def price_display(self) -> str:
        if self.price is None:
            return "Ask for price"
        value = f"{self.price:,.2f}".rstrip("0").rstrip(".")
        if self.unit:
            return f"₹{value} {self.unit}"
        return f"₹{value}"

    def whatsapp_inquiry_url(self, whatsapp_digits: str) -> str:
        label = f"{self.brand.name} {self.name}" if self.brand_id else self.name
        msg = f"Hello, I would like to ask about: {label}"
        return f"https://wa.me/{whatsapp_digits}?text={quote(msg)}"


class ProductSpec(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="specs"
    )
    label = models.CharField("Size / spec name", max_length=80)
    value = models.CharField("Value", max_length=160)
    sort_order = models.PositiveSmallIntegerField("Order", default=0)

    class Meta:
        verbose_name = "Size / spec"
        verbose_name_plural = "Sizes & specs"
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.label}: {self.value}"
