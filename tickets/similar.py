"""Find past faults that resemble what someone is typing.

Plain word matching, weighted so that rare words ("DHCP") count for more than common ones
("slow"). It needs no search server and gives the same answer on MySQL and TiDB.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass

from tickets.models import Status, Ticket, TicketType

MAX_CANDIDATES = 2000
MIN_SCORE = 0.12

# Different words people use for the same thing, reduced to one word before matching.
_PHRASES = [
    (re.compile(pattern), replacement)
    for pattern, replacement in (
        (r"wi[\s-]?fi|wireless", " wifi "),
        (r"access[\s-]points?|\baps?\b", " accesspoint "),
        (r"\bip\s*address(?:es)?|\bips?\b|169\.254[\d.]*", " ipaddress "),
        (r"log(?:ging)?[\s-]?(?:in|on)|sign(?:ing)?[\s-]?in", " login "),
        (r"\b(?:internet|online|offline|network|net|lan)\b", " network "),
        (r"\b(?:pc|desktop|computer|machine|laptop)s?\b", " computer "),
        (r"\b(?:beamer|projector)s?\b", " projector "),
        (r"\bprint(?:er|ers|ing|s|out)?\b", " printer "),
        (r"\bscan(?:ner|ners|ning|s)?\b", " scanner "),
        (r"\boperating system\b|\bwindows\b", " os "),
    )
]
_STOPWORDS = frozenset(
    """a an and are as at be but by can cannot cant could do does doesnt dont for from get gets
    getting had has have he her his i in into is isnt it its me my no not of on or our she so
    that the their them they this to was were when with wont you your""".split()  # noqa: SIM905
)


def words(text: str) -> list[str]:
    text = re.sub("['\N{RIGHT SINGLE QUOTATION MARK}]", "", text.lower())
    for pattern, replacement in _PHRASES:
        text = pattern.sub(replacement, text)
    return [_stem(word) for word in re.findall(r"[a-z0-9]+", text) if word not in _STOPWORDS]


def _stem(word: str) -> str:
    for ending in ("ing", "ed", "es", "s"):
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            return word[: -len(ending)]
    return word


@dataclass(frozen=True)
class Match:
    ticket: Ticket
    score: float
    repeats: int


def find_similar(text: str, *, asset_id=None, room_id=None, category_id=None, limit=5):
    """Return the best-matching resolved incidents, best first."""
    query = set(words(text))
    if not query:
        return []

    candidates = list(
        Ticket.objects.filter(
            type=TicketType.INCIDENT, status=Status.RESOLVED, main_incident__isnull=True
        )
        .select_related("asset", "room", "category")
        .order_by("-resolved_at")[:MAX_CANDIDATES]
    )
    documents = [_weighted_words(ticket) for ticket in candidates]
    frequency = Counter(word for document in documents for word in document)
    total = len(documents)
    rarity = {word: math.log(1 + total / (1 + frequency[word])) + 0.1 for word in query}
    best_possible = sum(rarity.values())

    matches = []
    for ticket, document in zip(candidates, documents, strict=True):
        shared = sum(rarity[word] * document[word] for word in query if word in document)
        score = shared / best_possible
        if score < MIN_SCORE:
            continue
        score += 0.25 * bool(asset_id and ticket.asset_id == asset_id)
        score += 0.10 * bool(room_id and ticket.room_id == room_id)
        score += 0.10 * bool(category_id and ticket.category_id == category_id)
        matches.append((score, ticket))

    matches.sort(key=lambda match: (match[0], match[1].resolved_at), reverse=True)
    best = matches[:limit]
    repeats = Counter(
        Ticket.objects.filter(recurrence_of__in=[ticket.pk for _, ticket in best]).values_list(
            "recurrence_of", flat=True
        )
    )
    return [Match(ticket, round(score, 3), repeats[ticket.pk]) for score, ticket in best]


def _weighted_words(ticket: Ticket) -> dict[str, float]:
    """Each word in a past fault, weighted by where it appears."""
    weights: dict[str, float] = {}
    for text, weight in (
        (ticket.cause, 0.5),
        (ticket.evidence, 0.7),
        (ticket.details, 0.7),
        (ticket.summary, 1.0),
    ):
        for word in words(text):
            weights[word] = max(weight, weights.get(word, 0))
    return weights
