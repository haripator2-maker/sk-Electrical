"""Forms for customer auth, profile edits, staff login, and password resets."""
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import CustomerProfile
from .security import normalize_indian_mobile

User = get_user_model()


class CustomerRegistrationForm(forms.Form):
    full_name = forms.CharField(
        label="Your name",
        max_length=120,
        widget=forms.TextInput(attrs={"autocomplete": "name", "placeholder": "e.g. Karthik S"}),
    )
    mobile = forms.CharField(
        label="Mobile number",
        max_length=20,
        widget=forms.TextInput(
            attrs={
                "type": "tel",
                "inputmode": "tel",
                "autocomplete": "tel",
                "placeholder": "10-digit mobile number",
            }
        ),
    )
    email = forms.EmailField(
        label="Email (optional)",
        required=False,
        widget=forms.EmailInput(
            attrs={"autocomplete": "email", "placeholder": "Optional"}
        ),
    )
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Use at least 8 characters. Avoid common words or only numbers.",
    )
    password2 = forms.CharField(
        label="Confirm password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    # Invisible spam honeypot
    company_website = forms.CharField(
        required=False,
        label="Leave empty",
        widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}),
    )

    def clean_mobile(self):
        normalized = normalize_indian_mobile(self.cleaned_data["mobile"])
        if CustomerProfile.objects.filter(mobile_normalized=normalized).exists():
            raise ValidationError(
                "An account with this mobile number already exists. Please log in instead."
            )
        return normalized

    def clean_full_name(self):
        name = self.cleaned_data["full_name"].strip()
        if len(name) < 2:
            raise ValidationError("Please enter your name.")
        return name

    def clean_password1(self):
        password = self.cleaned_data["password1"]
        validate_password(password)
        return password

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("password1")
        p2 = cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Passwords do not match.")
        return cleaned

    def save(self):
        mobile = self.cleaned_data["mobile"]
        full_name = self.cleaned_data["full_name"]
        email = self.cleaned_data.get("email", "").strip()
        password = self.cleaned_data["password1"]

        username = f"cust_{mobile}"
        counter = 1
        while User.objects.filter(username=username).exists():
            counter += 1
            username = f"cust_{mobile}_{counter}"

        with transaction.atomic():
            user = User(
                username=username,
                email=email,
                first_name=full_name[:150],
                is_active=True,
                is_customer=True,
                is_staff=False,
                is_superuser=False,
            )
            user.set_password(password)
            user.full_clean()
            user.save()

            CustomerProfile.objects.create(
                user=user,
                full_name=full_name,
                mobile_normalized=mobile,
            )
        return user


class CustomerLoginForm(forms.Form):
    mobile = forms.CharField(
        label="Mobile number",
        max_length=20,
        widget=forms.TextInput(
            attrs={
                "type": "tel",
                "inputmode": "tel",
                "autocomplete": "tel",
                "placeholder": "10-digit mobile number",
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user_cache = None
        self.normalized_mobile = ""

    def clean_mobile(self):
        raw = self.cleaned_data.get("mobile", "")
        normalized = normalize_indian_mobile(raw)
        self.normalized_mobile = normalized
        return normalized

    def authenticate_customer(self):
        """Authenticate strictly non-staff customer accounts with timing safety."""
        mobile = self.cleaned_data.get("mobile", "")
        password = self.cleaned_data.get("password", "")
        profile = (
            CustomerProfile.objects.select_related("user")
            .filter(mobile_normalized=mobile)
            .first()
        )
        if not profile:
            # Dummy hash work to keep response timing similar.
            User().set_password(password)
            return None

        user = profile.user
        # Customers can never log in with staff/superuser accounts here.
        if (
            not user.is_active
            or not user.is_customer
            or user.is_staff
            or user.is_superuser
        ):
            user.check_password(password)
            return None

        if not user.check_password(password):
            return None

        self.user_cache = user
        return user


class CustomerProfileForm(forms.Form):
    full_name = forms.CharField(label="Your name", max_length=120)
    mobile = forms.CharField(
        label="Mobile number",
        max_length=20,
        widget=forms.TextInput(attrs={"type": "tel", "inputmode": "tel"}),
    )
    email = forms.EmailField(label="Email (optional)", required=False)

    def __init__(self, *args, profile: CustomerProfile, **kwargs):
        self.profile = profile
        kwargs.setdefault(
            "initial",
            {
                "full_name": profile.full_name,
                "mobile": profile.mobile_normalized,
                "email": profile.user.email,
            },
        )
        super().__init__(*args, **kwargs)

    def clean_mobile(self):
        normalized = normalize_indian_mobile(self.cleaned_data["mobile"])
        conflict = (
            CustomerProfile.objects.filter(mobile_normalized=normalized)
            .exclude(pk=self.profile.pk)
            .exists()
        )
        if conflict:
            raise ValidationError("Another account already uses this mobile number.")
        return normalized

    def clean_full_name(self):
        name = self.cleaned_data["full_name"].strip()
        if len(name) < 2:
            raise ValidationError("Please enter your name.")
        return name

    def save(self):
        with transaction.atomic():
            self.profile.full_name = self.cleaned_data["full_name"]
            self.profile.mobile_normalized = self.cleaned_data["mobile"]
            self.profile.full_clean()
            self.profile.save()

            user = self.profile.user
            user.first_name = self.profile.full_name[:150]
            user.email = self.cleaned_data.get("email", "").strip()
            user.save(update_fields=["first_name", "email"])
        return self.profile


class CustomerPasswordChangeForm(PasswordChangeForm):
    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        self.fields["old_password"].label = "Current password"
        self.fields["new_password1"].label = "New password"
        self.fields["new_password2"].label = "Confirm new password"


class ShopStaffLoginForm(AuthenticationForm):
    """Django Admin login form accepting ONLY active staff accounts."""

    error_messages = {
        "invalid_login": "Enter a valid staff username and password.",
        "inactive": "This staff account is inactive.",
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.is_customer or not user.is_staff:
            raise ValidationError(
                self.error_messages["invalid_login"],
                code="invalid_login",
            )


class AdminCustomerPasswordResetForm(forms.Form):
    new_password1 = forms.CharField(
        label="New password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Give this new password to the customer directly over phone or in person.",
    )
    new_password2 = forms.CharField(
        label="Confirm new password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_new_password1(self):
        password = self.cleaned_data["new_password1"]
        validate_password(password, user=self.user)
        return password

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("new_password1")
        p2 = cleaned.get("new_password2")
        if p1 and p2 and p1 != p2:
            self.add_error("new_password2", "Passwords do not match.")
        return cleaned

    def save(self):
        # Double-check customer stays non-staff during password reset.
        self.user.set_password(self.cleaned_data["new_password1"])
        self.user.is_customer = True
        self.user.is_staff = False
        self.user.is_superuser = False
        self.user.save(
            update_fields=["password", "is_customer", "is_staff", "is_superuser"]
        )
        return self.user
