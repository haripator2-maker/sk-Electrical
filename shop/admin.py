"""Plain-label Django admin registration for shop catalogue, hours, and CSV import."""
from django.contrib import admin, messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import path, reverse

from shop.admin_site import shop_admin_site
from shop.forms import (
    BrandAdminForm,
    CategoryAdminForm,
    ProductAdminForm,
    ProductCSVImportForm,
    ShopSettingsAdminForm,
)
from shop.models import (
    Brand,
    BusinessHour,
    Category,
    HolidayNotice,
    Product,
    ProductSpec,
    ShopSettings,
)
from shop.services.csv_import import SAMPLE_CSV, import_products_csv


@admin.register(ShopSettings, site=shop_admin_site)
class ShopSettingsAdmin(admin.ModelAdmin):
    form = ShopSettingsAdminForm
    fieldsets = (
        ("Basic shop details", {"fields": ("name", "summary_line", "open_since")}),
        ("Address & map pin", {"fields": ("address_line1", "area_city_pin", "latitude", "longitude", "google_maps_url")}),
        ("Phone, WhatsApp & hours line", {"fields": ("phone_display", "phone_tel", "whatsapp_digits", "hours_summary")}),
        ("Shopfront photo", {"fields": ("shopfront_photo", "shopfront_alt")}),
        ("Colours (hex codes)", {"fields": ("primary_color", "accent_color")}),
    )

    def has_add_permission(self, request):
        return not ShopSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        obj = ShopSettings.load()
        return redirect(reverse("admin:shop_shopsettings_change", args=[obj.pk], current_app=self.admin_site.name))


@admin.register(BusinessHour, site=shop_admin_site)
class BusinessHourAdmin(admin.ModelAdmin):
    list_display = ("get_weekday_display", "open_time", "close_time", "is_closed")
    list_editable = ("open_time", "close_time", "is_closed")
    ordering = ("weekday",)

    def has_add_permission(self, request):
        return BusinessHour.objects.count() < 7

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(HolidayNotice, site=shop_admin_site)
class HolidayNoticeAdmin(admin.ModelAdmin):
    list_display = ("title", "start_date", "end_date", "close_shop", "is_active")
    list_filter = ("is_active", "close_shop")
    list_editable = ("is_active", "close_shop")
    search_fields = ("title", "message")
    date_hierarchy = "start_date"


@admin.register(Category, site=shop_admin_site)
class CategoryAdmin(admin.ModelAdmin):
    form = CategoryAdminForm
    list_display = ("name", "sort_order", "is_active")
    list_editable = ("sort_order", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


@admin.register(Brand, site=shop_admin_site)
class BrandAdmin(admin.ModelAdmin):
    form = BrandAdminForm
    list_display = ("name", "note", "categories_list", "sort_order", "is_active")
    list_editable = ("sort_order", "is_active")
    list_filter = ("is_active", "categories")
    filter_horizontal = ("categories",)
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name", "note")

    @admin.display(description="Categories")
    def categories_list(self, obj):
        names = [c.name for c in obj.categories.all()]
        return ", ".join(names) if names else "General brands list only"


class ProductSpecInline(admin.TabularInline):
    model = ProductSpec
    extra = 2
    fields = ("label", "value", "sort_order")


@admin.register(Product, site=shop_admin_site)
class ProductAdmin(admin.ModelAdmin):
    form = ProductAdminForm
    list_display = ("name", "category", "brand", "price_display_col", "is_active", "updated_at")
    list_filter = ("is_active", "category", "brand")
    list_editable = ("is_active",)
    search_fields = ("name", "sku", "brand__name", "category__name")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [ProductSpecInline]
    change_list_template = "admin/shop/product_changelist.html"

    fieldsets = (
        ("Product details", {"fields": ("name", "slug", "category", "brand", "sku", "is_active")}),
        ("Price (leave blank to show Ask for price)", {"fields": ("price", "unit")}),
        ("Description", {"fields": ("short_description",)}),
        ("Photo", {"fields": ("photo", "photo_alt")}),
    )

    @admin.display(description="Price")
    def price_display_col(self, obj):
        return obj.price_display

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "import-csv/",
                self.admin_site.admin_view(self.import_csv_view),
                name="shop_product_import_csv",
            ),
            path(
                "sample-csv/",
                self.admin_site.admin_view(self.sample_csv_view),
                name="shop_product_sample_csv",
            ),
        ]
        return custom + urls

    def import_csv_view(self, request):
        report = None
        if request.method == "POST":
            form = ProductCSVImportForm(request.POST, request.FILES)
            if form.is_valid():
                report = import_products_csv(form.cleaned_data["csv_file"])
                if not report["errors"]:
                    messages.success(
                        request,
                        f"CSV import done: {report['created']} added, {report['updated']} updated.",
                    )
                    return redirect(
                        reverse("admin:shop_product_changelist", current_app=self.admin_site.name)
                    )
        else:
            form = ProductCSVImportForm()

        context = {
            **self.admin_site.each_context(request),
            "title": "Import products from CSV",
            "form": form,
            "report": report,
            "opts": self.model._meta,
        }
        return render(request, "admin/shop/import_csv.html", context)

    def sample_csv_view(self, request):
        response = HttpResponse(SAMPLE_CSV, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="sk-products-sample.csv"'
        return response
