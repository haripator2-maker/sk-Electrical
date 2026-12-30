"""Django admin for customers (with simple password reset) and staff accounts."""
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.html import format_html

from accounts.forms import AdminCustomerPasswordResetForm
from accounts.models import CustomerProfile, User
from shop.admin_site import shop_admin_site


@admin.register(CustomerProfile, site=shop_admin_site)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = (
        "full_name",
        "formatted_mobile",
        "customer_email",
        "created_at",
        "reset_password_link",
    )
    search_fields = ("full_name", "mobile_normalized", "user__email")
    readonly_fields = ("user", "created_at", "updated_at")
    fields = ("full_name", "mobile_normalized", "user", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False

    @admin.display(description="Email")
    def customer_email(self, obj):
        return obj.user.email or "-"

    @admin.display(description="Password")
    def reset_password_link(self, obj):
        url = reverse(
            "admin:accounts_customer_reset_password",
            args=[obj.pk],
            current_app=self.admin_site.name,
        )
        return format_html('<a class="button" href="{}">Reset password</a>', url)

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "<int:pk>/reset-password/",
                self.admin_site.admin_view(self.reset_password_view),
                name="accounts_customer_reset_password",
            ),
        ]
        return custom + urls

    def reset_password_view(self, request, pk: int):
        profile = get_object_or_404(
            CustomerProfile.objects.select_related("user"),
            pk=pk,
            user__is_customer=True,
            user__is_staff=False,
            user__is_superuser=False,
        )
        if request.method == "POST":
            form = AdminCustomerPasswordResetForm(profile.user, request.POST)
            if form.is_valid():
                form.save()
                messages.success(
                    request,
                    f"Password updated for {profile.full_name} ({profile.formatted_mobile}).",
                )
                return redirect(
                    reverse(
                        "admin:accounts_customerprofile_changelist",
                        current_app=self.admin_site.name,
                    )
                )
        else:
            form = AdminCustomerPasswordResetForm(profile.user)

        context = {
            **self.admin_site.each_context(request),
            "title": f"Reset password — {profile.full_name}",
            "profile": profile,
            "form": form,
            "opts": self.model._meta,
        }
        return render(request, "admin/accounts/reset_customer_password.html", context)


@admin.register(User, site=shop_admin_site)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "is_staff", "is_customer", "is_active")
    list_filter = ("is_staff", "is_customer", "is_active")
    readonly_fields = ("is_customer",)

    def get_queryset(self, request):
        return super().get_queryset(request)

    def save_model(self, request, obj, form, change):
        if obj.is_customer:
            obj.is_staff = False
            obj.is_superuser = False
        super().save_model(request, obj, form, change)
