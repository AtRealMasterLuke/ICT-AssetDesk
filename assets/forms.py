from django import forms
from django.db.models import Q

from assets.models import Asset, AssetMove, AssetStatus, AssetType, Faculty, Floor, Room


class AssetForm(forms.ModelForm):
    """Room and retirement have their own forms, so each change leaves its own record."""

    class Meta:
        model = Asset
        fields = ["tag", "serial", "asset_type", "make", "model", "part_of", "status"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        mains = Asset.objects.filter(part_of__isnull=True).exclude(status=AssetStatus.RETIRED)
        self.fields["part_of"].queryset = mains.exclude(pk=self.instance.pk)
        self.fields["part_of"].empty_label = "Not part of a set"
        self.fields["status"].choices = [
            choice for choice in AssetStatus.choices if choice[0] != AssetStatus.RETIRED
        ]
        for name in ("asset_type", "room"):
            if name in self.fields:
                self.fields[name].empty_label = "Choose one"


class NewAssetForm(AssetForm):
    class Meta(AssetForm.Meta):
        fields = ["tag", "serial", "asset_type", "make", "model", "room", "part_of", "status"]


class MoveForm(forms.ModelForm):
    class Meta:
        model = AssetMove
        fields = ["to_room", "reason"]
        labels = {"to_room": "Move to"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["to_room"].empty_label = "Choose one"


class RetireForm(forms.Form):
    reason = forms.CharField(
        max_length=200, label="Reason", help_text="This cannot be undone. The history stays."
    )


class AssetFilterForm(forms.Form):
    q = forms.CharField(required=False, label="Search")
    faculty = forms.ChoiceField(required=False, choices=[("", "All faculties"), *Faculty.choices])
    floor = forms.ChoiceField(required=False, choices=[("", "All floors"), *Floor.choices])
    room = forms.ModelChoiceField(Room.objects.all(), required=False, empty_label="All rooms")
    asset_type = forms.ModelChoiceField(
        AssetType.objects.all(), required=False, label="Type", empty_label="All types"
    )
    status = forms.ChoiceField(required=False, choices=[("", "Any status"), *AssetStatus.choices])

    def apply(self, assets):
        if not self.is_valid():
            return assets.none()
        chosen = self.cleaned_data
        for name, lookup in (
            ("faculty", "room__faculty"),
            ("floor", "room__floor"),
            ("room", "room"),
            ("asset_type", "asset_type"),
            ("status", "status"),
        ):
            if chosen[name]:
                assets = assets.filter(**{lookup: chosen[name]})
        for word in chosen["q"].split():
            assets = assets.filter(
                Q(tag__icontains=word)
                | Q(serial__icontains=word)
                | Q(make__icontains=word)
                | Q(model__icontains=word)
            )
        return assets


class RoomForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = ["name", "floor", "faculty"]


class AssetTypeForm(forms.ModelForm):
    class Meta:
        model = AssetType
        fields = ["name"]
