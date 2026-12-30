"""Send Your List form with honeypot, image-only validation, and WebP conversion."""
from django import forms
from django.core.exceptions import ValidationError

from accounts.security import format_indian_mobile, normalize_indian_mobile
from shop.services.images import validate_and_convert_to_webp

from .models import Enquiry


class SendListForm(forms.ModelForm):
    photo = forms.FileField(
        label="Photo of your handwritten list (optional)",
        required=False,
        help_text="Image only (JPG, PNG, WebP). Maximum 5 MB.",
        widget=forms.ClearableFileInput(attrs={"accept": "image/*"}),
    )
    # Invisible spam honeypot
    company_website = forms.CharField(
        required=False,
        label="Leave empty",
        widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}),
    )

    class Meta:
        model = Enquiry
        fields = ["name", "phone", "items_text", "photo"]
        labels = {
            "name": "Your name",
            "phone": "Mobile / WhatsApp number",
            "items_text": "Type your list",
        }
        widgets = {
            "name": forms.TextInput(
                attrs={"autocomplete": "name", "placeholder": "e.g. Suresh Kumar"}
            ),
            "phone": forms.TextInput(
                attrs={
                    "type": "tel",
                    "inputmode": "tel",
                    "autocomplete": "tel",
                    "placeholder": "10-digit mobile number",
                }
            ),
            "items_text": forms.Textarea(
                attrs={
                    "rows": 6,
                    "placeholder": "Example:\n4 ceiling fans - white\n10 switches and 3 sockets\n2 rolls pipe",
                }
            ),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if len(name) < 2:
            raise ValidationError("Please enter your name.")
        return name

    def clean_phone(self):
        digits = normalize_indian_mobile(self.cleaned_data["phone"])
        return format_indian_mobile(digits)

    def clean_photo(self):
        uploaded = self.cleaned_data.get("photo")
        if not uploaded:
            return None
        return validate_and_convert_to_webp(
            uploaded,
            max_dimension=1800,
            quality=80,
            preserve_alpha=False,
        )

    def clean(self):
        cleaned = super().clean()
        items_text = (cleaned.get("items_text") or "").strip()
        photo = cleaned.get("photo")
        # Ignore missing content check if honeypot is triggered so bots get silently dropped.
        if cleaned.get("company_website"):
            return cleaned
        if not items_text and not photo:
            raise ValidationError(
                "Please type your material list or upload a photo of your handwritten list."
            )
        cleaned["items_text"] = items_text
        return cleaned
