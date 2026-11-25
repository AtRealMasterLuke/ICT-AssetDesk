from django import forms
from django.contrib.auth.forms import SetPasswordMixin
from django.core.exceptions import ValidationError

from accounts.models import Role, User


class UserForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "role", "access_ends_on", "is_active"]
        widgets = {"access_ends_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}
        help_texts = {
            "username": "What they type to sign in. One account per person.",
            "is_active": "Clear this to switch the account off.",
        }

    def __init__(self, *args, editor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.editor = editor
        for name in ("first_name", "last_name"):
            self.fields[name].required = True

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("role") == Role.INTERN and not cleaned.get("access_ends_on"):
            self.add_error("access_ends_on", "Give every intern the date their access ends.")
        if self.editor is not None and self.editor.pk == self.instance.pk:
            locked_out = cleaned.get("role") != Role.OFFICER or not cleaned.get("is_active")
            if locked_out or cleaned.get("access_ends_on"):
                raise ValidationError("You cannot remove your own ICT officer access.")
        return cleaned


class NewUserForm(SetPasswordMixin, UserForm):
    password1, password2 = SetPasswordMixin.create_password_fields(
        label1="Starting password", label2="Starting password again"
    )

    def clean(self):
        self.validate_passwords()
        return super().clean()

    def _post_clean(self):
        super()._post_clean()
        self.validate_password_for_user(self.instance)

    def save(self, commit=True):
        return self.set_password_and_save(super().save(commit=False), commit=commit)
