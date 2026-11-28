"""Small wording helpers shared by the app's pages and the plain-text summaries. No Qt here."""

from __future__ import annotations


def plural(n, one, many=None):
    """The word for n of something: plural(1, "request") -> "request", plural(3, "request") ->
    "requests", plural(2, "memory", "memories") -> "memories". The number itself is the caller's
    (formatted as it likes)."""
    return one if n == 1 else (many or one + "s")
