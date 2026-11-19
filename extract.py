"""Pure text-processing helpers (no browser, no network) - easy to unit test."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, unquote, urlparse

from keywords import (
    BOOKING_PLATFORM_DOMAINS,
    COURT_TERMS,
    MANUAL_BOOKING_TERMS,
    NEUTRAL_DOMAINS,
    NEW_TERMS,
    PH_PLACES,
    REAL_ESTATE_TERMS,
    RENTAL_TERMS,
    SEEKING_TERMS,
    SERVICE_TERMS,
    TEXT_BOOKING_PLATFORMS,
    SELLING_TERMS,
    SPORT_ALIASES,
)


def _term_regex(terms: list[str]) -> re.Pattern:
    parts = sorted(terms, key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(t) for t in parts) + r")(?!\w)", re.I)


_RENTAL_RE = _term_regex(RENTAL_TERMS)
_NEW_RE = _term_regex(NEW_TERMS)
_SELLING_RE = _term_regex(SELLING_TERMS)
_COURT_RE = _term_regex(COURT_TERMS)
_SEEKING_RE = _term_regex(SEEKING_TERMS)
_SERVICE_RE = _term_regex(SERVICE_TERMS)
_REAL_ESTATE_RE = _term_regex(REAL_ESTATE_TERMS)
_GENERIC_VENUE_RE = re.compile(r"sports?\s*(?:hub|center|centre|complex|arena|park|club|facility)|multi-?sports?|sportsplex", re.I)
_PLATFORM_TEXT_RE = _term_regex(TEXT_BOOKING_PLATFORMS)
_CR = r"(?:for rent|rentals?|rent|arkila\w*|paarkila|pa-arkila|paupahan|upahan|reserve|reservations?|bookings?|book|per hour|hourly|/\s?hr|available|slots?|promo|rates?|lock in|game time|court time)"
_CT = r"(?:courts?|kort|venue|facility|arena)"
# a court/venue and a rent/reserve/book word close together = an actual court-rental offer
_COURT_RENTAL_RE = re.compile(
    rf"(?<!\w){_CT}(?!\w).{{0,80}}(?<!\w){_CR}(?!\w)|(?<!\w){_CR}(?!\w).{{0,80}}(?<!\w){_CT}(?!\w)",
    re.I | re.S,
)
_MANUAL_RE = _term_regex(MANUAL_BOOKING_TERMS)
_RATE_RE = re.compile(r"(?:₱|php\.?\s?)\s?\d{2,5}|\d{2,5}\s?(?:pesos|php)\b|/\s?(?:hr|hour)\b|per\s+hour", re.I)

# ------------------------------------------------------------------ cleanup
_ZW = re.compile(r"[\u034f\u200b-\u200f\u2060\ufeff]")


def clean_text(text: str) -> str:
    """Strip Facebook's junk: zero-width chars, 'Facebook' watermark lines, 1-2 char noise lines."""
    text = _ZW.sub("", text or "")
    lines = [l.strip() for l in text.splitlines()]
    return "\n".join(l for l in lines if len(l) > 2 and l.lower() != "facebook")


# ---------------------------------------------------------------- contacts
_MOBILE_RE = re.compile(r"(?<!\d)(?:\+?63[\s\-\.]?|0)9\d{2}[\s\-\.]?\d{3}[\s\-\.]?\d{4}(?!\d)")
_LANDLINE_RE = re.compile(
    r"(?<!\d)\(?02\)?[\s\-\.]?8\d{3}[\s\-\.]?\d{4}(?!\d)"
    r"|(?<!\d)\(?0\d{2}\)?[\s\-\.]?\d{3}[\s\-\.]?\d{4}(?!\d)"
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")


def _norm_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("63") and len(digits) == 12:
        digits = "0" + digits[2:]
    return digits


def extract_phones(text: str) -> list[str]:
    """Philippine mobile + landline numbers, normalised to digits (09171234567)."""
    if not text:
        return []
    found: list[str] = []
    for m in _MOBILE_RE.finditer(text):
        found.append(_norm_phone(m.group()))
    rest = _MOBILE_RE.sub(" ", text)
    for m in _LANDLINE_RE.finditer(rest):
        found.append(_norm_phone(m.group()))
    seen, out = set(), []
    for p in found:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def extract_emails(text: str) -> list[str]:
    if not text:
        return []
    out: list[str] = []
    for e in _EMAIL_RE.findall(text):
        el = e.lower()
        if any(b in el for b in ("facebook", "sentry", "example.", "@2x", "@3x")):
            continue
        if el.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")):
            continue
        if el not in out:
            out.append(el)
    return out


# ------------------------------------------------------------------- urls
def host_of(url: str) -> str:
    if not url:
        return ""
    u = url if "://" in url else "http://" + url
    return urlparse(u).netloc.lower().removeprefix("www.")


def unwrap_fb_redirect(url: str) -> str:
    """https://l.facebook.com/l.php?u=<real>&h=... -> <real>"""
    p = urlparse(url)
    if p.netloc.lower().endswith("facebook.com") and p.path.startswith("/l.php"):
        target = parse_qs(p.query).get("u")
        if target:
            return unquote(target[0])
    return url


def is_booking_platform(url: str) -> bool:
    h = host_of(unwrap_fb_redirect(url or ""))
    return bool(h) and any(d in h for d in BOOKING_PLATFORM_DOMAINS)


def is_neutral_link(url: str) -> bool:
    h = host_of(unwrap_fb_redirect(url or ""))
    return bool(h) and any(h == d or h.endswith("." + d) or d in h for d in NEUTRAL_DOMAINS)


def is_facebook(url: str) -> bool:
    h = host_of(url or "")
    return h in ("facebook.com", "fb.com", "m.facebook.com", "web.facebook.com", "fb.me") or h.endswith(".facebook.com")


_FB_TAIL = re.compile(r"/(about|posts|photos|videos|reviews|community|reels|home|mentions)$")


def norm_url(url: str) -> str:
    """Canonical key for dedupe (no scheme, no tracking params, no trailing tab)."""
    if not url:
        return ""
    url = unwrap_fb_redirect(url.strip())
    p = urlparse(url if "://" in url else "https://" + url)
    host = p.netloc.lower().removeprefix("www.").removeprefix("m.").removeprefix("web.")
    path = p.path.rstrip("/")
    if host in ("facebook.com", "fb.com"):
        m = re.search(r"/groups/\d+/user/(\d+)", path) or re.search(r"/marketplace/profile/(\d+)", path)
        if m:
            return f"facebook.com/profile.php?id={m.group(1)}"
        if path.endswith("/profile.php"):
            ids = parse_qs(p.query).get("id")
            return f"facebook.com/profile.php?id={ids[0]}" if ids else "facebook.com/profile.php"
        path = _FB_TAIL.sub("", path)
        return "facebook.com" + path.lower()
    if host.endswith("google.com") and "/maps/place/" in path:
        path = path.split("/@")[0].split("/data=")[0]
    return host + path


def fb_link(url: str) -> str:
    """Clean, clickable Facebook profile/page link."""
    n = norm_url(url)
    return "https://www." + n if n.startswith("facebook.com") else url


# ---------------------------------------------------------------- location
def detect_location(text: str) -> str:
    if not text:
        return ""
    t = text.lower()
    best, best_pos = "", len(t) + 1
    for place in PH_PLACES:
        pos = t.find(place.lower())
        if pos != -1 and pos < best_pos:
            best, best_pos = place, pos
    return best


# ------------------------------------------------------------------ scoring
def find_sports(text: str) -> list[str]:
    t = (text or "").lower()
    found: list[str] = []
    if re.search(r"table\s*tennis|ping\s*pong", t):
        found.append("table tennis")
        t = re.sub(r"table\s*tennis|ping\s*pong", " ", t)
    for sport, aliases in SPORT_ALIASES.items():
        if sport == "table tennis":
            continue
        if any(re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", t) for a in aliases):
            found.append(sport)
    return found


@dataclass
class Assessment:
    score: int = 0
    sports: list[str] = field(default_factory=list)
    signals: list[str] = field(default_factory=list)
    disqualified: bool = False


def assess(
    text: str,
    urls: list[str] | tuple[str, ...] = (),
    *,
    hint_sports: list[str] | tuple[str, ...] = (),
    has_contact: bool = False,
    require_rental: bool = False,
) -> Assessment:
    """Score how likely this is a court owner who still books manually.

    text            name / about / post text
    urls            every outbound link found (website, booking buttons, ...)
    require_rental  for free-text posts: must actually talk about renting/booking
    """
    a = Assessment()
    sports = find_sports(text) or list(hint_sports)
    if not sports and _GENERIC_VENUE_RE.search(text):
        sports = ["sports (unspecified)"]
    if not sports:
        a.disqualified = True
        a.signals.append("no sport mentioned")
        return a
    a.sports = sports
    a.score = 1

    estate = _REAL_ESTATE_RE.search(text)
    if estate:
        a.disqualified = True
        a.signals.append(f"real-estate listing, not a court venue ('{estate.group().lower()}')")
        return a

    urls = [u for u in urls if u]
    for u in urls:
        if is_booking_platform(u):
            a.disqualified = True
            a.signals.append(f"has booking platform ({host_of(unwrap_fb_redirect(u))})")
            return a

    own_sites = [u for u in urls if not is_neutral_link(u)]
    rental = bool(_RENTAL_RE.search(text) or _RATE_RE.search(text))
    manual = _MANUAL_RE.search(text)
    new = _NEW_RE.search(text)

    if require_rental and not rental:
        a.disqualified = True
        a.signals.append("post does not mention rental/booking")
        return a
    if require_rental and not _COURT_RENTAL_RE.search(text):
        a.disqualified = True
        a.signals.append("post does not offer a court for rent/booking")
        return a
    plat = _PLATFORM_TEXT_RE.search(text)
    if plat:
        a.disqualified = True
        a.signals.append(f"mentions booking platform ({plat.group().lower()})")
        return a
    service = _SERVICE_RE.search(text)
    if require_rental and service:
        a.score -= 3
        a.signals.append(f"looks like a service/event ('{service.group().lower()}')")
    seeking = _SEEKING_RE.search(text)
    if require_rental and seeking:
        a.score -= 5
        a.signals.append(f"looks like someone seeking a court ('{seeking.group().lower()}')")
    selling = _SELLING_RE.search(text)
    if require_rental and selling:
        a.disqualified = True
        a.signals.append(f"sale post, not a court rental ('{selling.group().lower()}')")
        return a

    if rental:
        a.score += 2
        a.signals.append("rental/booking language")
    if manual:
        a.score += 2
        a.signals.append(f"manual booking ('{manual.group().lower()}')")
    if new:
        a.score += 1
        a.signals.append(f"new venue ('{new.group().lower()}')")
    if own_sites:
        a.score -= 2
        a.signals.append(f"own website ({host_of(own_sites[0])})")
    else:
        a.score += 2
        a.signals.append("no website / booking link")
    if has_contact:
        a.score += 1
        a.signals.append("contact info found")
    if re.search(r"reclub", text, re.I) or any("reclub" in host_of(unwrap_fb_redirect(u)) for u in urls):
        a.signals.append("mentions Reclub (may be open-play only - check)")
    return a


def site_signal(urls) -> tuple[str, str] | None:
    """('booking', host) if a booking platform is linked, ('own', host) for a real website, else None."""
    urls = [u for u in urls if u]
    for u in urls:
        if is_booking_platform(u):
            return "booking", host_of(unwrap_fb_redirect(u))
    for u in urls:
        if not is_neutral_link(u):
            return "own", host_of(unwrap_fb_redirect(u))
    return None


_POSTED_RE = re.compile(
    r"^(just now|yesterday(?: at .+)?|about an? (?:hour|minute)s? ago|\d+\s?(?:mins?|minutes?|hrs?|hours?|days?|weeks?|[mhdwy])(?: ago)?)$",
    re.I,
)


def find_posted(text: str) -> str:
    """Relative post age ('2d', 'Yesterday', 'about an hour ago') if Facebook exposes it in the text.
    Facebook usually does NOT, so this often returns ''. Absolute dates are ignored on purpose
    (they're usually event dates inside the post)."""
    for line in (text or "").splitlines()[:25]:
        line = line.strip()
        if _POSTED_RE.match(line):
            return line
    return ""


def find_address(text: str) -> str:
    """First clean 'street, city, Philippines' line from a Facebook page's Details block."""
    for line in (text or "").splitlines():
        line = line.strip()
        if "Philippines" in line and "·" not in line and "|" not in line and "#" not in line and 8 < len(line) < 160:
            return line
    return ""
