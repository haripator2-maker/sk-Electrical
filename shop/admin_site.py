"""Custom Django AdminSite for shop staff with rate-limited login & simple dashboard."""
from django.contrib import admin, messages
from django.contrib.auth import login as auth_login
from django.db.models import Case, IntegerField, Value, When
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from accounts.forms import ShopStaffLoginForm
from accounts.security import (
    clear_rate_limit,
    get_client_ip,
    is_rate_limited,
    record_rate_limit_hit,
)
from enquiries.models import Enquiry
from shop.models import Category, HolidayNotice, Product, ShopSettings


class ShopAdminSite(admin.AdminSite):
    site_header = "SK Electricals & Hardwares — Staff Admin"
    site_title = "Shop staff login"
    index_title = "Shop Dashboard"
    login_template = "admin/login.html"
    index_template = "admin/index.html"
    login_form = ShopStaffLoginForm
    enable_nav_sidebar = True

    def has_permission(self, request):
        user = request.user
        return (
            user.is_active
            and user.is_staff
            and not getattr(user, "is_customer", False)
        )

    @method_decorator(never_cache)
    def login(self, request, extra_context=None):
        if request.method == "GET" and self.has_permission(request):
            return redirect(reverse("admin:index", current_app=self.name))

        ip = get_client_ip(request)
        rate_limited = False
        error_msg = None

        if request.method == "POST":
            username = (request.POST.get("username") or "").strip().lower()
            id_key = f"{ip}:{username}"

            if is_rate_limited("staff_login_ip", ip):
                rate_limited = True
                error_msg = (
                    "Too many failed staff login attempts. "
                    "Please wait 15 minutes and try again."
                )
            elif username and is_rate_limited("staff_login_id", id_key):
                rate_limited = True
                error_msg = (
                    "Too many failed attempts for this username. "
                    "Please wait 15 minutes and try again."
                )
            else:
                form = ShopStaffLoginForm(request, data=request.POST)
                if form.is_valid():
                    user = form.get_user()
                    if not getattr(user, "is_customer", False) and user.is_staff:
                        clear_rate_limit("staff_login_id", id_key)
                        auth_login(request, user)
                        return redirect(reverse("admin:index", current_app=self.name))
                record_rate_limit_hit("staff_login_ip", ip)
                if username:
                    record_rate_limit_hit("staff_login_id", id_key)
                extra = {
                    **(extra_context or {}),
                    "form": form,
                    "title": "Shop staff login",
                    "site_title": "Shop staff login",
                    "site_header": self.site_header,
                }
                from django.template.response import TemplateResponse

                return TemplateResponse(request, self.login_template, extra, status=200)

            form = ShopStaffLoginForm(request)
            extra = {
                **(extra_context or {}),
                "form": form,
                "rate_limit_error": error_msg,
                "title": "Shop staff login",
                "site_title": "Shop staff login",
                "site_header": self.site_header,
            }
            from django.template.response import TemplateResponse

            return TemplateResponse(
                request,
                self.login_template,
                extra,
                status=429 if rate_limited else 200,
            )

        extra = {
            **(extra_context or {}),
            "title": "Shop staff login",
            "site_title": "Shop staff login",
        }
        return super().login(request, extra_context=extra)

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "enquiry/<int:pk>/status/",
                self.admin_view(self.update_enquiry_status),
                name="enquiry_quick_status",
            ),
        ]
        return custom + urls

    @method_decorator(require_POST)
    def update_enquiry_status(self, request, pk: int):
        enquiry = get_object_or_404(Enquiry, pk=pk)
        new_status = request.POST.get("status")
        valid = {choice[0] for choice in Enquiry.STATUS_CHOICES}
        if new_status in valid:
            enquiry.status = new_status
            enquiry.save(update_fields=["status", "updated_at"])
            messages.success(
                request,
                f"Enquiry #{enquiry.pk} ({enquiry.name}) marked as {enquiry.get_status_display()}.",
            )
        return redirect(reverse("admin:index", current_app=self.name))

    def index(self, request, extra_context=None):
        shop = ShopSettings.load()
        status_rank = Case(
            When(status=Enquiry.STATUS_NEW, then=Value(0)),
            When(status=Enquiry.STATUS_REPLIED, then=Value(1)),
            default=Value(2),
            output_field=IntegerField(),
        )
        enquiries = (
            Enquiry.objects.annotate(status_rank=status_rank)
            .order_by("status_rank", "-created_at")[:15]
        )
        context = {
            **(extra_context or {}),
            "dashboard_enquiries": enquiries,
            "new_count": Enquiry.objects.filter(status=Enquiry.STATUS_NEW).count(),
            "replied_count": Enquiry.objects.filter(status=Enquiry.STATUS_REPLIED).count(),
            "closed_count": Enquiry.objects.filter(status=Enquiry.STATUS_CLOSED).count(),
            "products_count": Product.objects.count(),
            "categories_count": Category.objects.count(),
            "active_notices": shop.get_active_holiday_notices(),
            "shop_status": shop.get_open_status(),
            "quick_links": {
                "add_product": reverse("admin:shop_product_add", current_app=self.name),
                "change_hours": reverse("admin:shop_businesshour_changelist", current_app=self.name),
                "add_holiday": reverse("admin:shop_holidaynotice_add", current_app=self.name),
                "import_csv": reverse("admin:shop_product_import_csv", current_app=self.name),
                "shop_details": reverse("admin:shop_shopsettings_changelist", current_app=self.name),
                "enquiries_list": reverse("admin:enquiries_enquiry_changelist", current_app=self.name),
                "customers_list": reverse("admin:accounts_customerprofile_changelist", current_app=self.name),
                "brands_list": reverse("admin:shop_brand_changelist", current_app=self.name),
                "categories_list": reverse("admin:shop_category_changelist", current_app=self.name),
            },
        }
        return super().index(request, extra_context=context)


shop_admin_site = ShopAdminSite(name="admin")
