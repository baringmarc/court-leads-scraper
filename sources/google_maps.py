"""Google Maps: public, no login. Finds court venues + phone/website/address."""
from __future__ import annotations

import random
import re
from dataclasses import dataclass
from urllib.parse import quote_plus

from playwright.sync_api import Page


@dataclass
class Place:
    name: str = ""
    category: str = ""
    address: str = ""
    phone: str = ""
    website: str = ""
    reviews: int | None = None
    url: str = ""


def _pause(page: Page, lo: float, hi: float) -> None:
    page.wait_for_timeout(int(random.uniform(lo, hi) * 1000))


def _dismiss_consent(page: Page) -> None:
    for label in ("Accept all", "I agree", "Reject all"):
        try:
            btn = page.get_by_role("button", name=label).first
            if btn.count():
                btn.click(timeout=1500)
                page.wait_for_timeout(800)
                return
        except Exception:
            pass


def search(page: Page, query: str, max_results: int, pause=(2.5, 6.0)) -> list[str]:
    """Return Google Maps place URLs for a query (scrolls the results feed)."""
    page.goto(
        f"https://www.google.com/maps/search/{quote_plus(query)}?hl=en&gl=ph",
        wait_until="domcontentloaded",
        timeout=45000,
    )
    _dismiss_consent(page)
    try:
        page.wait_for_selector('div[role="feed"], h1', timeout=15000)
    except Exception:
        return []

    # A single exact match jumps straight to the place page (no feed).
    if "/maps/place/" in page.url and not page.locator('div[role="feed"]').count():
        return [page.url]

    feed = page.locator('div[role="feed"]').first
    sel = 'div[role="feed"] a[href*="/maps/place/"]'
    last = 0
    for _ in range(12):
        hrefs = page.eval_on_selector_all(sel, "els => [...new Set(els.map(e => e.href))]")
        if len(hrefs) >= max_results:
            break
        if len(hrefs) == last and page.get_by_text("You've reached the end of the list").count():
            break
        last = len(hrefs)
        feed.evaluate("el => el.scrollBy(0, el.scrollHeight)")
        _pause(page, 1.0, 2.0)
    hrefs = page.eval_on_selector_all(sel, "els => [...new Set(els.map(e => e.href))]")
    _pause(page, *pause)
    return hrefs[:max_results]


def _attr(page: Page, selector: str, attr: str = "aria-label") -> str:
    try:
        loc = page.locator(selector).first
        if loc.count():
            return (loc.get_attribute(attr, timeout=2000) or "").strip()
    except Exception:
        pass
    return ""


def get_place(page: Page, url: str, pause=(2.5, 6.0)) -> Place:
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    _dismiss_consent(page)
    p = Place(url=url)
    try:
        page.wait_for_selector("h1", timeout=12000)
        p.name = page.locator("h1").first.inner_text(timeout=3000).strip()
    except Exception:
        return p
    p.url = page.url
    addr = _attr(page, 'button[data-item-id="address"]')
    p.address = re.sub(r"^Address:\s*", "", addr)
    phone = _attr(page, 'button[data-item-id^="phone"]')
    p.phone = re.sub(r"^Phone:\s*", "", phone)
    p.website = _attr(page, 'a[data-item-id="authority"]', "href")
    try:
        cat = page.locator('button[jsaction*="category"]').first
        if cat.count():
            p.category = cat.inner_text(timeout=2000).strip()
    except Exception:
        pass
    rev = _attr(page, 'span[aria-label*="reviews"]')
    m = re.search(r"([\d,]+)\s+reviews?", rev)
    if m:
        p.reviews = int(m.group(1).replace(",", ""))
    _pause(page, *pause)
    return p
