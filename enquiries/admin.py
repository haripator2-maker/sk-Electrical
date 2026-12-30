"""Admin for customer material-list enquiries with New-first ordering."""
from django.contrib import admin
from django.db.models import Case, IntegerField, Value, When
from django.urls import reverse
from django.utils.html import format_html

from enquiries.models import Enquiry
from shop.admin_site import shop_admin_site


@admin.action(description="Mark selected enquiries as New")
def mark_new(modeladmin, request, queryset):
    queryset.update(status=Enquiry.STATUS_NEW)


@admin.action(description="Mark selected enquiries as Replied")
def mark_replied(modeladmin, request, queryset):
    queryset.update(status=Enquiry.STATUS_REPLIED)


@admin.action(description="Mark selected enquiries as Closed")
def mark_closed(modeladmin, request, queryset):
    queryset.update(status=Enquiry.STATUS_CLOSED)


@admin.register(Enquiry, site=shop_admin_site)
class EnquiryAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "phone",
        "status",
        "photo_link",
        "short_items",
        "account_type",
        "created_at",
    )
    list_filter = ("status", "created_at")
    list_editable = ("status",)
    search_fields = ("name", "phone", "items_text")
    readonly_fields = ("customer", "photo_preview", "created_at", "updated_at")
    actions = (mark_new, mark_replied, mark_closed)
    fields = (
        "status",
        "name",
        "phone",
        "items_text",
        "photo_preview",
        "staff_note",
        "customer",
        "created_at",
        "updated_at",
    )

    def get_queryset(self, request):
        status_rank = Case(
            When(status=Enquiry.STATUS_NEW, then=Value(0)),
            When(status=Enquiry.STATUS_REPLIED, then=Value(1)),
            default=Value(2),
            output_field=IntegerField(),
        )
        return (
            super()
            .get_queryset(request)
            .select_related("customer")
            .annotate(status_rank=status_rank)
            .order_by("status_rank", "-created_at")
        )

    def has_add_permission(self, request):
        return False

    @admin.display(description="List summary")
    def short_items(self, obj):
        if not obj.items_text:
            return "(photo only)" if obj.photo else "-"
        text = obj.items_text.strip().replace("\n", " / ")
        return text[:70] + ("…" if len(text) > 70 else "")

    @admin.display(description="Account")
    def account_type(self, obj):
        return "Logged in" if obj.customer_id else "Guest"

    @admin.display(description="List photo")
    def photo_link(self, obj):
        if not obj.photo:
            return "-"
        url = reverse("enquiries:photo", args=[obj.pk])
        return format_html('<a href="{}" target="_blank" rel="noopener">Open photo</a>', url)

    @admin.display(description="Uploaded handwritten list photo")
    def photo_preview(self, obj):
        if not obj.photo:
            return "No photo attached."
        url = reverse("enquiries:photo", args=[obj.pk])
        return format_html(
            '<p><a href="{0}" target="_blank" rel="noopener">Open full photo in new tab</a></p>'
            '<img src="{0}" alt="Handwritten list photo" style="max-width:480px;height:auto;border:1px solid #ccc;">',
            url,
        )
