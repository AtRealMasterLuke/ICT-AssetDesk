from django import forms
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError

from core.models import SiteSettings


def add_service_errors(form: forms.BaseForm, error: ValidationError) -> None:
    """Show errors raised by a service on the form, even for fields the form lacks."""
    if not hasattr(error, "error_dict"):
        form.add_error(None, error)
        return
    for field, errors in error.error_dict.items():
        known = field if field in form.fields else None
        form.add_error(None if field == NON_FIELD_ERRORS else known, errors)


class RetentionForm(forms.ModelForm):
    class Meta:
        model = SiteSettings
        fields = ["reporter_retention_days"]
