"""Turn a mysql:// URL into Django database settings."""

from urllib.parse import parse_qs, unquote, urlsplit

import certifi


def parse_database_url(url: str) -> dict:
    """Parse mysql://user:password@host:port/name. Add ?ssl=true for hosted databases."""
    parts = urlsplit(url)
    if parts.scheme != "mysql" or not parts.path.strip("/"):
        raise ValueError("Database URL must look like mysql://user:password@host:port/name")

    options = {"charset": "utf8mb4"}
    if parse_qs(parts.query).get("ssl") == ["true"]:
        options["ssl"] = {"ca": certifi.where()}

    return {
        "ENGINE": "config.mysql_tidb",
        "NAME": parts.path.strip("/"),
        "USER": unquote(parts.username or ""),
        "PASSWORD": unquote(parts.password or ""),
        "HOST": parts.hostname or "",
        "PORT": parts.port or 3306,
        "OPTIONS": options,
        # Hosted databases drop idle connections, so check one before reusing it.
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }
