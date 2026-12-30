"""Customer login, registration, My Account, and forgot-password views."""
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from enquiries.models import Enquiry

from .forms import (
    CustomerLoginForm,
    CustomerPasswordChangeForm,
    CustomerProfileForm,
    CustomerRegistrationForm,
)
from .security import (
    clear_rate_limit,
    get_client_ip,
    is_rate_limited,
    record_rate_limit_hit,
    safe_next_url,
)


def register_view(request):
    if request.user.is_authenticated:
        if request.user.is_staff:
            return redirect("/shop-admin/")
        return redirect("accounts:account")

    ip = get_client_ip(request)
    if request.method == "POST":
        if is_rate_limited("register_ip", ip):
            messages.error(
                request,
                "Too many registration attempts. Please try again after some time.",
            )
            form = CustomerRegistrationForm()
            return render(request, "accounts/register.html", {"form": form}, status=429)

        form = CustomerRegistrationForm(request.POST)
        if form.is_valid():
            # Silent honeypot drop for bots
            if form.cleaned_data.get("company_website"):
                messages.success(request, "Account created.")
                return redirect("accounts:login")
            user = form.save()
            record_rate_limit_hit("register_ip", ip)
            login(
                request,
                user,
                backend="django.contrib.auth.backends.ModelBackend",
            )
            messages.success(request, "Your account is ready.")
            return redirect("accounts:account")
    else:
        form = CustomerRegistrationForm()

    return render(request, "accounts/register.html", {"form": form})


def customer_login_view(request):
    if request.user.is_authenticated:
        if request.user.is_staff:
            return redirect("/shop-admin/")
        return redirect("accounts:account")

    ip = get_client_ip(request)
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    rate_limited = False

    if request.method == "POST":
        form = CustomerLoginForm(request.POST)
        raw_mobile = request.POST.get("mobile", "").strip()
        if is_rate_limited("customer_login_ip", ip):
            rate_limited = True
            form.add_error(
                None,
                "Too many wrong attempts from this connection. Please wait 15 minutes and try again.",
            )
        elif form.is_valid():
            mobile = form.cleaned_data["mobile"]
            id_key = f"{ip}:{mobile}"
            if is_rate_limited("customer_login_id", id_key):
                rate_limited = True
                form.add_error(
                    None,
                    "Too many wrong attempts for this mobile number. Please wait 15 minutes and try again.",
                )
            else:
                user = form.authenticate_customer()
                if user is not None:
                    clear_rate_limit("customer_login_id", id_key)
                    login(
                        request,
                        user,
                        backend="django.contrib.auth.backends.ModelBackend",
                    )
                    target = safe_next_url(
                        request, next_url, fallback="/account/"
                    )
                    return redirect(target)
                record_rate_limit_hit("customer_login_ip", ip)
                record_rate_limit_hit("customer_login_id", id_key)
                form.add_error(None, "Mobile number or password is incorrect.")
        else:
            record_rate_limit_hit("customer_login_ip", ip)
            if raw_mobile:
                record_rate_limit_hit("customer_login_id", f"{ip}:{raw_mobile}")
    else:
        form = CustomerLoginForm()

    status_code = 429 if rate_limited else 200
    return render(
        request,
        "accounts/login.html",
        {"form": form, "next": next_url},
        status=status_code,
    )


@require_POST
def customer_logout_view(request):
    logout(request)
    messages.info(request, "You have logged out.")
    return redirect("shop:home")


@login_required
def account_view(request):
    if request.user.is_staff or not request.user.is_customer:
        return redirect("/shop-admin/")

    profile = request.user.customer_profile
    enquiries = Enquiry.objects.filter(customer=request.user).order_by("-created_at")

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "update_profile":
            profile_form = CustomerProfileForm(request.POST, profile=profile)
            password_form = CustomerPasswordChangeForm(request.user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, "Your details have been updated.")
                return redirect("accounts:account")
        elif action == "change_password":
            profile_form = CustomerProfileForm(profile=profile)
            password_form = CustomerPasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, "Your password has been changed.")
                return redirect("accounts:account")
        else:
            profile_form = CustomerProfileForm(profile=profile)
            password_form = CustomerPasswordChangeForm(request.user)
    else:
        profile_form = CustomerProfileForm(profile=profile)
        password_form = CustomerPasswordChangeForm(request.user)

    return render(
        request,
        "accounts/account.html",
        {
            "profile": profile,
            "enquiries": enquiries,
            "profile_form": profile_form,
            "password_form": password_form,
        },
    )


def forgot_password_view(request):
    return render(request, "accounts/forgot_password.html")
