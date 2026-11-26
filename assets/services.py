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
    asset.check_set()
    asset.save()
    return asset


@transaction.atomic
def update_asset(asset: Asset) -> Asset:
    # Keep the room from the database: someone may have moved the asset meanwhile.
    asset.room_id = _lock(asset).room_id
    asset.full_clean()
    asset.check_set()
    asset.save()
    return asset


@transaction.atomic
def move_asset(asset: Asset, *, to_room: Room, reason: str, actor) -> AssetMove:
    """Move an asset, and the parts of its set that are in the same room."""
    asset = _lock(asset)
    if asset.room_id == to_room.pk:
        raise ValidationError({"to_room": "The asset is already in this room."})
    together = asset.parts.select_for_update().filter(room=asset.room)
    moves = []
    for item in [asset, *together.exclude(status=AssetStatus.RETIRED)]:
        move = AssetMove(
            asset=item, from_room=item.room, to_room=to_room, reason=reason, moved_by=actor
        )
        move.full_clean()
        move.save()
        moves.append(move)
        item.room = to_room
        item.save()
    return moves[0]


@transaction.atomic
def retire_asset(asset: Asset, *, reason: str) -> Asset:
    asset = _lock(asset)
    asset.status = AssetStatus.RETIRED
    asset.retired_reason = reason.strip()
    asset.full_clean()
    asset.save()
    return asset
