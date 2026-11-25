from django import forms

from accounts.models import User
from audit.services import AUDITED, recent_entries


class AuditFilterForm(forms.Form):
    record = forms.ChoiceField(
        required=False, choices=[("", "All records"), *((name, name) for name in AUDITED)]
    )
    number = forms.IntegerField(required=False, min_value=1, label="Record number")
    person = forms.ModelChoiceField(
        User.objects.order_by("username"), required=False, empty_label="Anyone"
    )

    def entries(self):
        chosen = self.cleaned_data
        return recent_entries(
            record=chosen["record"], number=chosen["number"], person=chosen["person"]
        )
