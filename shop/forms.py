"""Forms for product CSV import and WebP-converting admin image uploads."""
from django import forms

from shop.models import Brand, Category, Product, ShopSettings
from shop.services.images import validate_and_convert_to_webp


class _WebPImageCleanMixin:
    image_field_name = "photo"
    max_dimension = 1400
    preserve_alpha = False

    def _convert_image_field(self):
        field = self.image_field_name
        uploaded = self.cleaned_data.get(field)
        # Skip when empty, cleared (False), or unchanged existing FieldFile.
        if not uploaded or not hasattr(uploaded, "content_type"):
            return uploaded
        return validate_and_convert_to_webp(
            uploaded,
            max_dimension=self.max_dimension,
            quality=82,
            preserve_alpha=self.preserve_alpha,
        )


class ShopSettingsAdminForm(_WebPImageCleanMixin, forms.ModelForm):
    image_field_name = "shopfront_photo"
    max_dimension = 1600

    class Meta:
        model = ShopSettings
        fields = "__all__"

    def clean_shopfront_photo(self):
        return self._convert_image_field()


class CategoryAdminForm(_WebPImageCleanMixin, forms.ModelForm):
    image_field_name = "photo"
    max_dimension = 1000

    class Meta:
        model = Category
        fields = "__all__"

    def clean_photo(self):
        return self._convert_image_field()


class BrandAdminForm(_WebPImageCleanMixin, forms.ModelForm):
    image_field_name = "logo"
    max_dimension = 600
    preserve_alpha = True

    class Meta:
        model = Brand
        fields = "__all__"

    def clean_logo(self):
        return self._convert_image_field()


class ProductAdminForm(_WebPImageCleanMixin, forms.ModelForm):
    image_field_name = "photo"
    max_dimension = 1400

    class Meta:
        model = Product
        fields = "__all__"

    def clean_photo(self):
        return self._convert_image_field()


class ProductCSVImportForm(forms.Form):
    csv_file = forms.FileField(
        label="Product CSV file",
        help_text="Upload a UTF-8 CSV file (max 5 MB). Download the sample file below for the column format.",
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
    )

    def clean_csv_file(self):
        uploaded = self.cleaned_data["csv_file"]
        if not uploaded.name.lower().endswith(".csv"):
            raise forms.ValidationError("Please upload a .csv file.")
        if uploaded.size > 5 * 1024 * 1024:
            raise forms.ValidationError("CSV file must be 5 MB or smaller.")
        return uploaded
