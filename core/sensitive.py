"""Refuse text that looks like a password, a router configuration or an AnyDesk ID.

These are patterns, not proof: they catch the common ways people paste secrets into notes.
"""

import re

from django.core.exceptions import ValidationError

# A word that looks made up: four or more characters including a digit or symbol.
_SECRET_WORD = r"(?=\S*[\d!@#$%^&*])\S{4,}"  # noqa: S105 - a pattern, not a secret
_PASSWORD = re.compile(
    rf"\b(?:password|passwd|passcode|pwd|pass)\b\s*(?:is|was|to|now|[:=])+\s*{_SECRET_WORD}",
    re.IGNORECASE,
)
_ROUTER_CONFIG = re.compile(
    r"\benable\s+(?:secret|password)\s+\S"
    r"|\bsnmp-server\s+community\b"
    r"|\b(?:key|secret|password)\s+[05-9]\s+\S{4,}"
    r"|\b(?:building|current)\s+configuration\b"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----",
    re.IGNORECASE,
)
_ANYDESK_ID = re.compile(r"any\s?desk\D{0,30}\d(?:[ .-]?\d){8,9}\b", re.IGNORECASE)

_RULES = (
    (_PASSWORD, "This looks like a password. Record that it was reset, never the password."),
    (_ROUTER_CONFIG, "This looks like router configuration. Describe the change instead."),
    (_ANYDESK_ID, "This looks like an AnyDesk ID. Leave it out."),
)


def refuse_sensitive_text(value: str) -> None:
    """Model field validator for every free-text note."""
    for pattern, message in _RULES:
        if pattern.search(value or ""):
            raise ValidationError(message, code="sensitive")
