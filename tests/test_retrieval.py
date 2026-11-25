"""Does the right past fix come up when someone describes a fault in their own words?

This is a regression check on wording chosen by the developers. It does not replace the
cold test with a person who was not involved (docs/evidence.md).
"""

import pytest
from django.core.management import call_command
from django.urls import reverse

from tests.conftest import DIAGNOSIS
from tickets import services
from tickets.models import Ticket
from tickets.similar import find_similar, words

# What someone might type, and words from the fix that should come up first.
QUERIES = [
    ("wifi connects but machines are not getting ip", "saved profile"),
    ("dhcp seems full, nobody in the lab gets an address", "lease time"),
    ("paper jam on the library printer", "sensor"),
    ("beamer not showing anything from my laptop", "duplicate its display"),
    ("my phone joins wireless but there's no internet", "date and time"),
    ("pc freezes and takes forever to boot", "SSD"),
    ("keeps asking me for wifi password", "Forgot the network"),
    ("whole campus has no internet", "outside interface"),
    ("169.254 address on laptops", "saved profile"),
    ("projector no signal", "duplicate its display"),
]


@pytest.fixture
def demo(db, monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "only-for-tests-1")
    call_command("seed_demo", verbosity=0)


def test_at_least_eight_of_ten_descriptions_find_the_fix_first(demo):
    missed = [
        (text, [match.ticket.fix for match in find_similar(text)])
        for text, expected in QUERIES
        if not any(expected in match.ticket.fix for match in find_similar(text)[:1])
    ]
    assert len(missed) <= 2, missed


def test_every_description_finds_the_fix_in_the_list(demo):
    for text, expected in QUERIES:
        assert any(expected in match.ticket.fix for match in find_similar(text)), text


def test_unrelated_text_finds_nothing(demo):
    for text in ("", "   ", "zebra umbrella", "the and of"):
        assert find_similar(text) == []


def test_the_same_asset_comes_first(log, intern, asset):
    here = log(asset=asset)
    elsewhere = log()
    for ticket in (here, elsewhere):
        services.resolve_incident(ticket, diagnosis=DIAGNOSIS, actor=intern)
    assert find_similar("no ip address", asset_id=asset.pk)[0].ticket == here


def test_only_resolved_main_incidents_are_suggested(log, intern):
    main = log()
    log(main_incident=main)
    assert find_similar("no ip address") == []
    services.resolve_incident(main, diagnosis=DIAGNOSIS, actor=intern)
    assert [match.ticket for match in find_similar("no ip address")] == [main]


def test_repeats_are_counted(resolved, log):
    log(recurrence_of=Ticket.objects.get(pk=resolved.pk))
    assert find_similar("no ip address")[0].repeats == 1


def test_different_words_for_one_thing_match():
    assert words("Wi-Fi") == words("wifi") == words("wireless")
    assert words("access points") == words("AP")
    assert words("IP addresses") == words("ip")


def test_the_panel_shows_the_fix(sign_in, intern, resolved):
    page = sign_in(intern).get(reverse("ticket_similar"), {"summary": "no ip address"})
    assert "Reapplied the saved profile" in page.content.decode()


def test_every_page_of_the_demo_opens_for_its_role(demo, sign_in):
    from accounts.models import Role, User
    from assets.models import Asset

    for user in User.objects.all():
        client = sign_in(user)
        urls = [reverse("home"), reverse("ticket_list"), reverse("asset_list")]
        urls += [ticket.get_absolute_url() for ticket in Ticket.objects.all()]
        urls += [asset.get_absolute_url() for asset in Asset.objects.all()]
        if user.role != Role.VIEWER:
            urls += [reverse("ticket_create"), reverse("reset_create")]
            urls += [reverse("ticket_edit", args=[ticket.pk]) for ticket in Ticket.objects.all()]
        if user.role == Role.OFFICER:
            urls += [reverse("settings"), reverse("user_list"), reverse("audit_log")]
            urls += [reverse("reference_list", args=[kind]) for kind in ("categories", "rooms")]
        for url in urls:
            assert client.get(url).status_code == 200, (user.username, url)


def test_an_open_ticket_shows_past_fixes(sign_in, intern, resolved, log):
    page = sign_in(intern).get(log().get_absolute_url()).content.decode()
    assert "This may have happened before" in page
    assert "Reapplied the saved profile" in page


def test_the_header_shows_the_sample_names_and_roles(demo, sign_in):
    from accounts.models import User

    for username, name, role in (
        ("officer", "Nick", "ICT Officer"),
        ("intern1", "Luke", "ICT Intern"),
        ("intern2", "Serah", "ICT Intern"),
    ):
        page = sign_in(User.objects.get(username=username)).get(reverse("home")).content.decode()
        assert f'{name} <span class="role">{role}</span>' in page
