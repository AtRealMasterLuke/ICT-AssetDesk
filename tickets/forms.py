from itertools import groupby

from django import forms
from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from assets.models import Asset, Faculty, Floor
from tickets.models import (
    DIAGNOSIS_FIELDS,
    Category,
    Channel,
    Escalation,
    PasswordReset,
    ReporterType,
    Status,
    Ticket,
    TicketType,
)


class DateTimeInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self, attrs=None):
        super().__init__(attrs, format="%Y-%m-%dT%H:%M")


def this_minute():
    return timezone.localtime().replace(second=0, microsecond=0)


class AssetTagField(forms.ModelChoiceField):
    """Type or scan an asset tag instead of scrolling a long list."""

    def __init__(self, **kwargs):
        super().__init__(
            Asset.objects.all(),
            to_field_name="tag",
            required=False,
            widget=forms.TextInput(attrs={"list": "asset-tags", "autocomplete": "off"}),
            error_messages={"invalid_choice": "No asset has this tag."},
            **kwargs,
        )

    def to_python(self, value):
        return super().to_python(value.strip().upper() if isinstance(value, str) else value)


class ReporterFieldsMixin(forms.Form):
    """Reporter details live in their own table, so they are plain form fields."""

    reporter_name = forms.CharField(max_length=100, required=False, label="Name")
    reporter_reference = forms.CharField(
        max_length=40, required=False, label="Registration or staff number"
    )
    reporter_contact = forms.CharField(max_length=100, required=False, label="Phone or email")

    @property
    def reporter_data(self) -> dict:
        return {
            name: self.cleaned_data[f"reporter_{name}"] for name in ("name", "reference", "contact")
        }


class CategoryField(forms.ModelChoiceField):
    """Categories grouped by the kind of ticket they create."""

    def __init__(self, *args, **kwargs):
        super().__init__(Category.objects.filter(is_active=True, is_reset=False), *args, **kwargs)

    def grouped_choices(self):
        groups = [("", "Choose one")]
        for kind, categories in groupby(self.queryset, key=lambda item: item.ticket_type):
            groups.append((TicketType(kind).label, [(item.pk, item.name) for item in categories]))
        return groups


class TicketForm(ReporterFieldsMixin, forms.ModelForm):
    category = CategoryField()
    asset = AssetTagField(
        label="Asset tag", help_text="Leave empty if no campus asset is involved."
    )

    class Meta:
        model = Ticket
        fields = [
            "category",
            "summary",
            "details",
            "reporter_type",
            "reported_at",
            "asset",
            "room",
            "personal_device",
            "handled_by",
            "main_incident",
            "recurrence_of",
        ]
        widgets = {
            "reported_at": DateTimeInput(),
            "details": forms.Textarea(attrs={"rows": 3}),
            "recurrence_of": forms.HiddenInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        category = self.fields["category"]
        category.choices = category.grouped_choices()
        self.fields["handled_by"].queryset = User.objects.support_staff()
        self.fields["handled_by"].empty_label = "Nobody yet"
        self.fields["room"].empty_label = "Not known"
        self.fields["reporter_type"].choices = [("", "Choose one"), *ReporterType.choices]
        self.fields["reporter_name"].help_text = "Not needed for changes or maintenance."
        self.fields["main_incident"].queryset = Ticket.objects.filter(
            type=TicketType.INCIDENT, main_incident__isnull=True
        ).exclude(status=Status.RESOLVED)
        self.fields["main_incident"].label = "Another report of"
        self.fields["main_incident"].empty_label = "Not linked"
        self.fields["recurrence_of"].queryset = Ticket.objects.filter(
            type=TicketType.INCIDENT, status=Status.RESOLVED
        )
        if not self.instance.pk:
            self.initial.setdefault("reported_at", this_minute())


class TicketEditForm(TicketForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        ticket = self.instance
        category = self.fields["category"]
        category.queryset = Category.objects.filter(
            ticket_type=ticket.type, is_reset=ticket.category.is_reset
        )
        category.choices = [(item.pk, item.name) for item in category.queryset]
        if ticket.handled_by_id:
            self.fields["handled_by"].queryset |= User.objects.filter(pk=ticket.handled_by_id)
        if ticket.is_incident:
            mains = self.fields["main_incident"].queryset.exclude(pk=ticket.pk)
            if ticket.main_incident_id:
                mains |= Ticket.objects.filter(pk=ticket.main_incident_id)
            self.fields["main_incident"].queryset = mains
        else:
            del self.fields["main_incident"]
        if ticket.asset_id:
            self.initial["asset"] = ticket.asset.tag
        if ticket.reporter.removed_at:
            for name in ("name", "reference", "contact"):
                del self.fields[f"reporter_{name}"]
        else:
            for name in ("name", "reference", "contact"):
                self.initial[f"reporter_{name}"] = getattr(ticket.reporter, name)

    @property
    def reporter_data(self) -> dict | None:
        return super().reporter_data if "reporter_name" in self.fields else None


class DiagnosisForm(forms.ModelForm):
    resolved_at = forms.DateTimeField(
        required=False,
        widget=DateTimeInput(),
        label="Fixed at",
        help_text="Leave empty if it was just now.",
    )

    class Meta:
        model = Ticket
        fields = list(DIAGNOSIS_FIELDS)
        widgets = {
            name: forms.Textarea(attrs={"rows": 2})
            for name in ("evidence", "cause", "fix", "tested_how")
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("scope", "fix_kind"):
            field = self.fields[name]
            field.choices = [("", "Choose one"), *(c for c in field.choices if c[0])]


class ResolveRequestForm(forms.ModelForm):
    resolved_at = DiagnosisForm.base_fields["resolved_at"]

    class Meta:
        model = Ticket
        fields = ["resolution"]
        widgets = {"resolution": forms.Textarea(attrs={"rows": 2})}


class ResetForm(ReporterFieldsMixin, forms.ModelForm):
    reporter_type = forms.ChoiceField(
        choices=ReporterType.choices, widget=forms.RadioSelect, label="Account holder"
    )

    class Meta:
        model = PasswordReset
        fields = ["account", "identity_check", "fallback_note"]
        widgets = {
            "account": forms.RadioSelect,
            "identity_check": forms.RadioSelect,
            "fallback_note": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("account", "identity_check"):
            self.fields[name].choices = [
                choice for choice in self.fields[name].choices if choice[0]
            ]
        for name in ("reporter_name", "reporter_reference"):
            self.fields[name].required = True
        del self.fields["reporter_contact"]

    @property
    def reporter_data(self) -> dict:
        return {
            "name": self.cleaned_data["reporter_name"],
            "reference": self.cleaned_data["reporter_reference"],
        }


class EscalationForm(forms.ModelForm):
    class Meta:
        model = Escalation
        fields = ["contact", "channel", "on_site", "escalated_at"]
        widgets = {"on_site": forms.CheckboxSelectMultiple, "escalated_at": DateTimeInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["on_site"].queryset = User.objects.support_staff()
        self.fields["channel"].choices = [("", "Choose one"), *Channel.choices]
        self.initial.setdefault("escalated_at", this_minute())


class ReturnForm(forms.ModelForm):
    class Meta:
        model = Escalation
        fields = ["what_was_done", "result", "on_site", "returned_at"]
        widgets = {
            "what_was_done": forms.Textarea(attrs={"rows": 2}),
            "result": forms.Textarea(attrs={"rows": 2}),
            "on_site": forms.CheckboxSelectMultiple,
            "returned_at": DateTimeInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        present = User.objects.support_staff()
        if self.instance.pk:
            present |= User.objects.filter(pk__in=self.instance.on_site.values("pk"))
        self.fields["on_site"].queryset = present
        for name in ("what_was_done", "result", "returned_at"):
            self.fields[name].required = True
        self.initial["returned_at"] = this_minute()


class TicketFilterForm(forms.Form):
    q = forms.CharField(required=False, label="Search")
    status = forms.ChoiceField(
        required=False,
        choices=[("", "Any status"), ("unresolved", "Not resolved"), *Status.choices],
    )
    type = forms.ChoiceField(required=False, choices=[("", "All types"), *TicketType.choices])
    category = forms.ModelChoiceField(
        Category.objects.all(), required=False, empty_label="All categories"
    )
    faculty = forms.ChoiceField(required=False, choices=[("", "All faculties"), *Faculty.choices])
    floor = forms.ChoiceField(required=False, choices=[("", "All floors"), *Floor.choices])

    def apply(self, tickets):
        if not self.is_valid():
            return tickets.none()
        chosen = self.cleaned_data
        if chosen["status"] == "unresolved":
            tickets = tickets.exclude(status=Status.RESOLVED)
        elif chosen["status"]:
            tickets = tickets.filter(status=chosen["status"])
        for name, lookup in (
            ("type", "type"),
            ("category", "category"),
            ("faculty", "room__faculty"),
            ("floor", "room__floor"),
        ):
            if chosen[name]:
                tickets = tickets.filter(**{lookup: chosen[name]})
        for word in chosen["q"].split():
            number = word.upper().removeprefix("T-")
            matches = (
                Q(summary__icontains=word)
                | Q(cause__icontains=word)
                | Q(fix__icontains=word)
                | Q(asset__tag__iexact=word)
            )
            if number.isdigit():
                matches |= Q(pk=int(number[:9]))
            tickets = tickets.filter(matches)
        return tickets


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "ticket_type", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Changing the type of a category in use would contradict its existing tickets.
        if self.instance.pk and self.instance.tickets.exists():
            self.fields["ticket_type"].disabled = True
