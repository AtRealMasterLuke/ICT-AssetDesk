import segno
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET

from accounts.policy import Action, requires
from assets import services
from assets.forms import AssetFilterForm, AssetForm, MoveForm, NewAssetForm, RetireForm
from assets.models import Asset
from core.forms import add_service_errors


@require_GET
@requires(Action.VIEW_ASSETS)
def asset_list(request):
    filters = AssetFilterForm(request.GET)
    assets = filters.apply(Asset.objects.select_related("room", "asset_type"))
    page = Paginator(assets, 25).get_page(request.GET.get("page"))
    return render(request, "assets/asset_list.html", {"filters": filters, "page": page})


@require_GET
@requires(Action.VIEW_ASSETS)
def asset_detail(request, pk):
    assets = Asset.objects.select_related("room", "asset_type", "entered_by")
    asset = get_object_or_404(assets, pk=pk)
    context = {
        "asset": asset,
        "moves": asset.moves.select_related("from_room", "to_room", "moved_by"),
        "tickets": asset.tickets.select_related("category", "main_incident")[:50],
    }
    return render(request, "assets/asset_detail.html", context)


@requires(Action.ADD_ASSET)
def asset_create(request):
    form = NewAssetForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        asset = services.add_asset(form.save(commit=False), actor=request.user)
        messages.success(request, f"Added {asset.tag}.")
        return redirect(asset)
    return render(request, "form_page.html", {"form": form, "title": "Add an asset"})


@requires(Action.EDIT_ASSET)
def asset_edit(request, pk):
    asset = get_object_or_404(Asset, pk=pk)
    form = AssetForm(request.POST or None, instance=asset)
    if request.method == "POST" and form.is_valid():
        try:
            services.update_asset(form.save(commit=False))
        except ValidationError as error:
            add_service_errors(form, error)
        else:
            messages.success(request, f"Saved {asset.tag}.")
            return redirect(asset)
    context = {"form": form, "title": f"Edit {asset.tag}", "back": asset}
    return render(request, "form_page.html", context)


@requires(Action.MOVE_ASSET)
def asset_move(request, pk):
    asset = get_object_or_404(Asset, pk=pk)
    form = MoveForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.move_asset(asset, actor=request.user, **form.cleaned_data)
        except ValidationError as error:
            add_service_errors(form, error)
        else:
            messages.success(request, f"Moved {asset.tag}.")
            return redirect(asset)
    context = {"form": form, "title": f"Move {asset.tag}", "back": asset}
    return render(request, "form_page.html", context)


@requires(Action.RETIRE_ASSET)
def asset_retire(request, pk):
    asset = get_object_or_404(Asset, pk=pk)
    form = RetireForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.retire_asset(asset, reason=form.cleaned_data["reason"])
        except ValidationError as error:
            add_service_errors(form, error)
        else:
            messages.success(request, f"Retired {asset.tag}.")
            return redirect(asset)
    context = {
        "form": form,
        "title": f"Retire {asset.tag}",
        "submit": "Retire asset",
        "back": asset,
    }
    return render(request, "form_page.html", context)


@require_GET
@requires(Action.PRINT_ASSET_LABEL)
def asset_label(request, pk):
    """A printable label. Scanning its code opens the asset and its fault history."""
    asset = get_object_or_404(Asset, pk=pk)
    address = request.build_absolute_uri(asset.get_absolute_url())
    code = segno.make(address, error="m").svg_inline(scale=5, border=2)
    return render(request, "assets/asset_label.html", {"asset": asset, "code": code})
