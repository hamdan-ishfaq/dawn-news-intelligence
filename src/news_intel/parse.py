"""Cleaning of one headline record. Plain Python so it is easy to test."""

import hashlib
import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

HOSTS = {
    "dawn.com": "www.dawn.com",
    "www.dawn.com": "www.dawn.com",
    "m.dawn.com": "www.dawn.com",
    "images.dawn.com": "images.dawn.com",
}
ARTICLE_PATH = re.compile(r"^/(?:amp/)?news/(\d+)(?:/|$)")
# Section names that Dawn appends to page titles, as GDELT reports them.
SECTIONS = {
    name.lower(): name
    for name in (
        "Newspaper",
        "Pakistan",
        "Business",
        "World",
        "Sport",
        "Tech",
        "Opinion",
        "Magazine",
        "Images",
        "Prism",
        "Culture",
    )
}
SITE_SUFFIX = re.compile(r"\s+[-|]\s+(?:dawn(?:\.com)?)\s*$", re.IGNORECASE)
TAIL = re.compile(r"(?:^|\s+)[-|]\s+([^-|]+?)\s*$")
GDELT_TIME = "%Y%m%dT%H%M%SZ"


@dataclass(frozen=True)
class Cleaned:
    article_id: str | None = None
    url: str | None = None
    title: str | None = None
    published_at: datetime | None = None
    section: str | None = None
    reason: str | None = None


def canonical_url(url: str) -> tuple[str | None, str | None]:
    """(canonical URL, None), or (None, reason). The slug is dropped: Dawn edits slugs."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if host != "dawn.com" and not host.endswith(".dawn.com"):
        return None, "not_dawn"
    match = ARTICLE_PATH.match(parts.path)
    if host not in HOSTS or not match:
        return None, "not_article"
    return f"https://{HOSTS[host]}/news/{match.group(1)}", None


def article_id(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:20]


def split_section(title: str) -> tuple[str, str | None]:
    """Take a trailing " - Section" off a title. Unknown tails are part of the headline."""
    title = SITE_SUFFIX.sub("", title)
    match = TAIL.search(title)
    if match and match.group(1).lower() in SECTIONS:
        return title[: match.start()], SECTIONS[match.group(1).lower()]
    return title, None


def clean_text(text: str) -> str:
    # Twice, because feeds sometimes escape an entity that is already escaped.
    return " ".join(html.unescape(html.unescape(text)).split())


def parse_time(text: str) -> datetime | None:
    """RSS (RFC 822) or GDELT time to UTC. A time without a zone is rejected."""
    try:
        return datetime.strptime(text, GDELT_TIME).replace(tzinfo=UTC)
    except ValueError:
        pass
    try:
        parsed = parsedate_to_datetime(text)
    except ValueError:
        return None
    return parsed.astimezone(UTC) if parsed.tzinfo else None


def clean(
    title: str | None,
    url: str | None,
    published: str | None,
    section: str | None,
    fetched_at: str | None,
) -> Cleaned:
    if not url or not url.strip():
        return Cleaned(reason="missing_url")
    canonical, reason = canonical_url(url)
    if canonical is None:
        return Cleaned(reason=reason)
    headline, tail_section = split_section(clean_text(title or ""))
    if not headline:
        return Cleaned(reason="missing_title")
    when = parse_time(published or "")
    if when is None:
        return Cleaned(reason="bad_time")
    if fetched_at and when > datetime.fromisoformat(fetched_at) + timedelta(days=1):
        return Cleaned(reason="future_time")
    return Cleaned(
        article_id=article_id(canonical),
        url=canonical,
        title=headline,
        published_at=when,
        section=clean_text(section) if section else tail_section,
    )
