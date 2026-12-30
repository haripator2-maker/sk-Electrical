"""Material list enquiries with private photo storage outside MEDIA_ROOT."""
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateEnquiryStorage(FileSystemStorage):
    """Stores handwritten list photos outside MEDIA_ROOT with no public URL."""

    def __init__(self):
        super().__init__(base_url=None)

    @property
    def location(self):
        path = Path(settings.PRIVATE_UPLOADS_ROOT).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return str(path)

    @location.setter
    def location(self, value):
        pass

    @property
    def base_location(self):
        return self.location

    def url(self, name):
        raise ValueError("Private enquiry uploads do not have public URLs.")


def enquiry_photo_upload_to(instance, filename):
    return f"lists/{uuid4().hex}.webp"


class Enquiry(models.Model):
    STATUS_NEW = "new"
    STATUS_REPLIED = "replied"
    STATUS_CLOSED = "closed"

    STATUS_CHOICES = [
        (STATUS_NEW, "New"),
        (STATUS_REPLIED, "Replied"),
        (STATUS_CLOSED, "Closed"),
    ]

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="enquiries",
        help_text="Set only when submitted while logged into a customer account.",
    )
    name = models.CharField("Customer name", max_length=120)
    phone = models.CharField("Phone / WhatsApp", max_length=20)
    items_text = models.TextField(
        "Material list",
        blank=True,
        help_text="Items typed by the customer.",
    )
    photo = models.FileField(
        "Handwritten list photo",
        storage=PrivateEnquiryStorage(),
        upload_to=enquiry_photo_upload_to,
        blank=True,
        null=True,
    )
    status = models.CharField(
        "Status",
        max_length=12,
        choices=STATUS_CHOICES,
        default=STATUS_NEW,
        db_index=True,
    )
    staff_note = models.TextField(
        "Internal note (staff only)",
        blank=True,
        help_text="Notes for shop staff. Not shown to the customer.",
    )
    created_at = models.DateTimeField("Received at", auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Enquiry"
        verbose_name_plural = "Enquiries"
        ordering = ["-created_at"]

    def __str__(self):
        return f"#{self.pk} {self.name} ({self.get_status_display()})"

    @property
    def whatsapp_digits(self) -> str:
        digits = "".join(ch for ch in self.phone if ch.isdigit())
        if len(digits) == 10:
            return f"91{digits}"
        return digits
