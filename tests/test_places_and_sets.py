"""Floors in building order, assets that belong to a set, and the real demo equipment."""

from importlib import import_module

import pytest
from django.apps import apps
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse

from assets import services
from assets.models import Asset, AssetStatus, Floor, Room

renumber = import_module("assets.migrations.0002_floors_and_sets")


def test_floors_run_in_building_order():
    labels = [label for _, label in sorted(Floor.choices)]
    assert labels[:3] == ["Ground floor", "Mezzanine", "Floor 1"]
    assert labels[-1] == "Floor 8"


def test_a_room_names_its_floor(rooms):
    assert str(rooms[0]) == "Lab, Mezzanine"
    assert str(Room(name="Clinic", floor=Floor.EIGHTH)) == "Clinic, Floor 8"


def test_old_floor_numbers_move_up_one_place(rooms):
    """Rooms saved as floors 1 to 6 keep their floor after the ground and mezzanine arrive."""
    Room.objects.filter(pk=rooms[0].pk).update(floor=3)  # the old number for floor 3
    renumber.renumber_floors(apps, None)
    assert Room.objects.get(pk=rooms[0].pk).get_floor_display() == "Floor 3"
    renumber.restore_floors(apps, None)
    assert Room.objects.get(pk=rooms[0].pk).floor == 3


def make(tag, asset, **fields):
    return services.add_asset(
        Asset(
            tag=tag, serial=f"S-{tag}", asset_type=asset.asset_type, make="Omax",
            model="CW-8088", room=asset.room, **fields,
        ),
        actor=asset.entered_by,
    )  # fmt: skip


def test_a_set_cannot_hold_a_set(asset):
    mic = make("MIC-1", asset, part_of=asset)
    with pytest.raises(ValidationError):
        make("MIC-2", asset, part_of=mic)
    asset.part_of = mic
    with pytest.raises(ValidationError):
        services.update_asset(asset)
    asset.part_of = asset
    with pytest.raises(ValidationError):
        asset.check_set()


def test_a_retired_asset_cannot_be_the_main_item(asset):
    services.retire_asset(asset, reason="Broken")
    with pytest.raises(ValidationError):
        make("MIC-1", Asset.objects.get(pk=asset.pk), part_of=Asset.objects.get(pk=asset.pk))


def test_moving_the_main_item_moves_its_parts(asset, rooms, officer):
    together = make("MIC-1", asset, part_of=asset)
    lent_out = make("MIC-2", asset, part_of=asset)
    services.move_asset(lent_out, to_room=rooms[1], reason="Lent to the library", actor=officer)
    services.move_asset(asset, to_room=rooms[1], reason="Event", actor=officer)
    assert Asset.objects.get(pk=together.pk).room == rooms[1]
    assert together.moves.get().reason == "Event"
    assert lent_out.moves.count() == 1  # it was already elsewhere, so it did not move again


def test_the_asset_page_shows_the_set(sign_in, officer, asset):
    make("MIC-1", asset, part_of=asset)
    page = sign_in(officer).get(reverse("asset_detail", args=[asset.pk])).content.decode()
    assert "MIC-1" in page
    assert "also moves the parts" in page


@pytest.fixture
def demo(db, monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "only-for-tests-1")
    call_command("seed_demo", verbosity=0)


def test_the_demo_holds_the_real_equipment(demo):
    receiver = Asset.objects.get(make="Omax", part_of__isnull=True)
    assert receiver.parts.count() == 6
    cabinet = Asset.objects.get(asset_type__name="Network cabinet")
    assert sorted(cabinet.parts.values_list("model", flat=True)) == [
        "Catalyst 2960-S", "ISR 4300 series",
    ]  # fmt: skip
    assert str(cabinet.room) == "Seminar Room, Floor 1"
    speaker = Asset.objects.get(model="EVP-X15 MKII")
    assert str(speaker.room) == "ICT Office, Mezzanine"
    retired = Asset.objects.filter(make="Cisco", status=AssetStatus.RETIRED)
    assert sorted(retired.values_list("model", flat=True)) == ["2800 series", "2900 series"]
    assert Asset.objects.filter(model="UniFi AP LR").count() == 10
    assert Room.objects.filter(name="Library").count() == 2


def test_a_sets_page_shows_its_parts_faults(demo, sign_in):
    from accounts.models import User

    receiver = Asset.objects.get(tag="MSA-MIC-000")
    page = sign_in(User.objects.get(username="viewer")).get(receiver.get_absolute_url())
    text = page.content.decode()
    assert "One wireless microphone keeps cutting out" in text
    assert "on MSA-MIC-004" in text
