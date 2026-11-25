"""Changes to assets. Views call these; nothing else writes to the asset tables."""

from django.core.exceptions import ValidationError
from django.db import transaction

from assets.models import Asset, AssetMove, AssetStatus, Room


def _lock(asset: Asset) -> Asset:
    locked = Asset.objects.select_for_update().get(pk=asset.pk)
    if locked.is_retired:
        raise ValidationError("This asset is retired, so it can no longer be changed.")
    return locked


@transaction.atomic
def add_asset(asset: Asset, *, actor) -> Asset:
    asset.entered_by = actor
    asset.full_clean()
    asset.save()
    return asset


@transaction.atomic
def update_asset(asset: Asset) -> Asset:
    # Keep the room from the database: someone may have moved the asset meanwhile.
    asset.room_id = _lock(asset).room_id
    asset.full_clean()
    asset.save()
    return asset


@transaction.atomic
def move_asset(asset: Asset, *, to_room: Room, reason: str, actor) -> AssetMove:
    asset = _lock(asset)
    if asset.room_id == to_room.pk:
        raise ValidationError({"to_room": "The asset is already in this room."})
    move = AssetMove(
        asset=asset, from_room=asset.room, to_room=to_room, reason=reason, moved_by=actor
    )
    move.full_clean()
    move.save()
    asset.room = to_room
    asset.save()
    return move


@transaction.atomic
def retire_asset(asset: Asset, *, reason: str) -> Asset:
    asset = _lock(asset)
    asset.status = AssetStatus.RETIRED
    asset.retired_reason = reason.strip()
    asset.full_clean()
    asset.save()
    return asset
