"""User, customer profile, and DB-backed rate-limit models."""
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


class User(AbstractUser):
    """Custom user keeping standard username/password for staff createsuperuser.

    Customer accounts set is_customer=True and are strictly forbidden from
    holding is_staff or is_superuser privileges.
    """

    is_customer = models.BooleanField(
        default=False,
        editable=False,
        help_text="True for public customer accounts. Customers can never be staff.",
    )

    def clean(self):
        super().clean()
        if self.is_customer and (self.is_staff or self.is_superuser):
            raise ValidationError(
                "Customer accounts cannot have staff or admin access."
            )

    def save(self, *args, **kwargs):
        if self.is_customer and (self.is_staff or self.is_superuser):
            raise ValidationError(
                "Customer accounts cannot have staff or admin access."
            )
        super().save(*args, **kwargs)


class CustomerProfile(models.Model):
    """Stores a customer's display name and unique normalized 10-digit mobile."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="customer_profile",
    )
    full_name = models.CharField("Full name", max_length=120)
    mobile_normalized = models.CharField(
        "Mobile number",
        max_length=10,
        unique=True,
        db_index=True,
        help_text="10-digit Indian mobile number without +91 or spaces.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Customer"
        verbose_name_plural = "Customers"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.full_name} ({self.formatted_mobile})"

    @property
    def formatted_mobile(self) -> str:
        digits = self.mobile_normalized
        if len(digits) == 10:
            return f"+91 {digits[:5]} {digits[5:]}"
        return digits

    def clean(self):
        super().clean()
        if self.user_id and (self.user.is_staff or self.user.is_superuser):
            raise ValidationError(
                "A staff or admin account cannot have a customer profile."
            )

    def save(self, *args, **kwargs):
        if self.user_id and (self.user.is_staff or self.user.is_superuser):
            raise ValidationError(
                "A staff or admin account cannot have a customer profile."
            )
        super().save(*args, **kwargs)


class RateLimitEvent(models.Model):
    """Lightweight SQLite-backed rate-limit event log (safe across workers)."""

    scope = models.CharField(max_length=40, db_index=True)
    key_hash = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "Rate limit event"
        verbose_name_plural = "Rate limit events"
        indexes = [
            models.Index(fields=["scope", "key_hash", "created_at"]),
        ]

    def __str__(self):
        return f"{self.scope} @ {self.created_at:%Y-%m-%d %H:%M}"
