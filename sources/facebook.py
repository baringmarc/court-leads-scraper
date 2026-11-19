"""Facebook (logged in): page search, post search, group scanning, page enrichment.

Lessons from inspecting live Facebook (Nov 2026):
- Posts are direct children of div[role="feed"], NOT role="article".
- The feed is virtualised: posts scrolled out of view become empty, so we harvest
  WHILE scrolling instead of reading everything at the end.
- Long posts are cut with "See more" - we click it before reading.
- Text is sprinkled with junk ("Facebook" watermark lines, zero-width chars).
- Search results (pages) carry category + address + followers inline.
- We parse visible text / hrefs only, never Facebook's obfuscated CSS classes.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from urllib.parse import quote_plus

from playwright.sync_api import BrowserContext, Page

from extract import clean_text, extract_emails, find_posted, extract_phones, fb_link, norm_url, unwrap_fb_redirect


class FacebookBlocked(Exception):
    """Checkpoint / security check / rate limit - abort the Facebook part of the run."""


@dataclass
class PageInfo:
    url: str
    name: str = ""
    text: str = ""
    phones: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)  # external links (unwrapped)
    walled: bool = False


@dataclass
class Post:
    author_name: str
    author_url: str
    text: str
    post_url: str
    links: list[str]
    posted: str = ""
    found_in: str = ""


@dataclass
class SearchHit:
    name: str
    url: str
    meta: str  # e.g. "Sports & Recreation Venue · 0.6 mi · G.Y Dela Cerna St. Lapu Lapu City · 420 followers"


JS_CLICK_MORE = """
(() => {
  const feed = document.querySelector('div[role="feed"]');
  const root = feed || document;
  let n = 0;
  for (const b of root.querySelectorAll('div[role="button"],span[role="button"]')) {
    if (/^(…\\s*|\\.\\.\\.\\s*)?(see more|tingnan pa|dugang pa|ipakita pa)$/i.test((b.innerText || '').trim())) {
      try { b.click(); n++; } catch (e) {}
    }
  }
  return n;
})()
"""

JS_READ_FEED = """
(() => {
  const feed = document.querySelector('div[role="feed"]');
  const kids = feed
    ? [...feed.children]
    : [...document.querySelectorAll('div[role="article"]')].filter(a => !a.parentElement.closest('div[role="article"]'));
  const out = [];
  for (const k of kids) {
    const t = k.innerText || '';
    if (t.length < 40) continue;
    out.push({
      text: t,
      heads: [...k.querySelectorAll('h2 a[href],h3 a[href],h4 a[href],strong a[href]')].map(a => [a.innerText.trim(), a.href]),
      links: [...k.querySelectorAll('a[href]')].map(a => a.href),
    });
  }
  return out;
})()
"""

JS_SCROLL_FEED = """
(() => {
  const f = document.querySelector('div[role="feed"]');
  if (f && f.lastElementChild) { f.lastElementChild.scrollIntoView({block: 'end'}); }
  else { window.scrollBy(0, 2200); }
})()
"""

JS_READ_GROUPS = r"""
(() => {
  const out = [];
  for (const a of document.querySelectorAll('div[role="main"] a[href*="/groups/"]')) {
    const m = a.href.match(/facebook\.com\/groups\/([^\/?#]+)\/?(?:[?#]|$)/);
    if (!m || ['joins', 'feed', 'discover', 'create', 'notifications'].includes(m[1])) continue;
    const name = (a.innerText || '').split('\n')[0].trim();
    if (name.length > 2) out.push([m[1], name]);
  }
  return out;
})()
"""

JS_READ_SEARCH = """
(() => {
  const feed = document.querySelector('div[role="feed"]');
  if (!feed) return [];
  return [...feed.children].map(k => {
    const a = k.querySelector('a[href]');
    return {text: k.innerText || '', href: a ? a.href : ''};
  }).filter(x => x.href && x.text);
})()
"""

# Facebook's own UI headings that h1 sometimes returns instead of the page name
GENERIC_NAMES = {"notifications", "chats", "facebook", "messenger", "menu", "home", "search", "stories"}

_PERMA = re.compile(r"/(posts|permalink|videos|reel)/|story_fbid|multi_permalinks|permalink\.php|/photo/?\?fbid|photo\.php")

# "Most recent" filter for post search + chronological sort for groups (newest first)
RECENT_POSTS_FILTER = "eyJyZWNlbnRfcG9zdHM6MCI6IntcIm5hbWVcIjpcInJlY2VudF9wb3N0c1wiLFwiYXJnc1wiOlwiXCJ9In0%3D"


class Facebook:
    def __init__(self, ctx: BrowserContext, logged_in: bool, pause=(2.5, 6.0)) -> None:
        self.ctx = ctx
        self.logged_in = logged_in
        self.pause = pause
        self.pages_opened = 0
        self.searches = 0
        self._walls_in_row = 0

    # ----------------------------------------------------------- helpers
    def _sleep(self, page: Page, lo: float | None = None, hi: float | None = None) -> None:
        page.wait_for_timeout(int(random.uniform(lo or self.pause[0], hi or self.pause[1]) * 1000))

    def _guard(self, page: Page) -> None:
        u = page.url.lower()
        if "checkpoint" in u or "/login/device-based" in u or "suspended" in u:
            raise FacebookBlocked(f"Facebook challenge page: {page.url}")
        if self.logged_in and ("/login" in u and "next=" in u):
            raise FacebookBlocked("Facebook session expired - run `python main.py login-fb` again")
        try:
            body = page.locator("body").inner_text(timeout=3000)[:1500].lower()
        except Exception:
            return
        if any(s in body for s in ("temporarily blocked", "you're temporarily restricted", "security check",
                                   "we limit how often", "going too fast")):
            raise FacebookBlocked("Facebook rate-limit / security check detected")

    def _close_popup(self, page: Page) -> None:
        for sel in ('div[role="dialog"] [aria-label="Close"]', '[aria-label="Close"]'):
            try:
                el = page.locator(sel).first
                if el.count():
                    el.click(timeout=1500)
                    page.wait_for_timeout(500)
                    return
            except Exception:
                pass

    def _external_links(self, page: Page) -> list[str]:
        try:
            hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
        except Exception:
            return []
        return _external(hrefs)

    def _harvest_feed(self, page: Page, scrolls: int) -> list[dict]:
        """Scroll the feed, expanding 'See more', collecting each post once."""
        seen: dict[str, dict] = {}
        for i in range(scrolls + 1):
            try:
                if page.evaluate(JS_CLICK_MORE):
                    page.wait_for_timeout(700)
                for item in page.evaluate(JS_READ_FEED):
                    text = clean_text(item["text"])
                    if len(text) < 30:
                        continue
                    key = text[:200]
                    if key not in seen:
                        seen[key] = {**item, "text": text}
            except Exception:
                pass
            if i < scrolls:
                try:
                    page.evaluate(JS_SCROLL_FEED)  # works whichever element is the scroller
                    page.mouse.move(683, 450)
                    page.mouse.wheel(0, 1200)
                except Exception:
                    pass
                self._sleep(page, 1.8, 3.2)
        return list(seen.values())

    @staticmethod
    def _to_post(item: dict) -> Post | None:
        a_name = a_url = ""
        for name, href in item["heads"]:
            n = norm_url(href)
            if not n.startswith("facebook.com"):
                continue
            parts = [p for p in n.split("/")[1:] if p]
            if not parts or parts[0] in ("groups", "marketplace", "search", "hashtag"):
                continue  # bare group / product / search link, not the poster
            a_name, a_url = name, fb_link(href)
            break
        if not a_url:
            return None
        perma = next((l for l in item["links"] if _PERMA.search(l)), "")
        return Post(a_name, a_url, item["text"], perma.split("?")[0] if "story_fbid" not in perma else perma,
                    _external(item["links"]), posted=find_posted(item["text"]))

    # --------------------------------------------------------- public API
    def enrich(self, url: str, fallback_name: str = "") -> PageInfo:
        """Open a page and pull name, about/post text, phone, email, external links."""
        info = PageInfo(url=url, name=fallback_name)
        page = self.ctx.new_page()
        try:
            self._load_page(page, url, info, scrolls=2)
            if not info.phones:  # contact details usually live on the About tab
                about = url.rstrip("/") + ("&sk=about" if "profile.php" in url else "/about")
                self._load_page(page, about, info, append=True)
        finally:
            page.close()
        if not self.logged_in:
            self._walls_in_row = self._walls_in_row + 1 if info.walled else 0
            if self._walls_in_row >= 3:
                raise FacebookBlocked("3 login walls in a row - stopping Facebook page visits for this run")
        return info

    def _load_page(self, page: Page, url: str, info: PageInfo, append: bool = False, scrolls: int = 0) -> None:
        self.pages_opened += 1
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        self._sleep(page, 2.5, 4.5)
        self._close_popup(page)
        self._guard(page)
        for _ in range(scrolls):  # load a couple of recent posts
            page.mouse.wheel(0, 1800)
            self._sleep(page, 1.2, 2.2)
        try:
            page.evaluate(JS_CLICK_MORE)
            page.wait_for_timeout(600)
            body = clean_text(page.locator("body").inner_text(timeout=5000))[:14000]
        except Exception:
            body = ""
        if not append:
            try:
                h1 = page.locator("h1").first
                h1_text = clean_text(h1.inner_text(timeout=1500)) if h1.count() else ""
            except Exception:
                h1_text = ""
            lines = body.split("\n") if body else []
            fi = next((i for i, l in enumerate(lines) if re.search(r"\bfollowers\b", l, re.I)), -1)
            name_before_followers = lines[fi - 1] if fi > 0 else ""  # "Page Name" / "420 followers"
            candidates = [name_before_followers, info.name, h1_text, lines[0] if lines else ""]
            info.name = next((c for c in candidates if c and c.strip().lower() not in GENERIC_NAMES), "")
            info.walled = (not self.logged_in) and ("/login" in page.url.lower() or len(body) < 500)
        info.text = (info.text + "\n" + body) if append else body
        info.phones = list(dict.fromkeys(info.phones + extract_phones(body)))
        info.emails = list(dict.fromkeys(info.emails + extract_emails(body)))
        info.links = list(dict.fromkeys(info.links + self._external_links(page)))
        self._sleep(page)

    def search(self, kind: str, query: str, scrolls: int = 3) -> list[SearchHit]:
        """Facebook search. kind: 'pages' or 'groups'."""
        self.searches += 1
        page = self.ctx.new_page()
        hits: list[SearchHit] = []
        try:
            page.goto(f"https://www.facebook.com/search/{kind}/?q={quote_plus(query)}", wait_until="domcontentloaded", timeout=45000)
            self._sleep(page, 3, 5)
            self._close_popup(page)
            self._guard(page)
            seen: set[str] = set()
            for i in range(scrolls + 1):
                for r in page.evaluate(JS_READ_SEARCH):
                    n = norm_url(r["href"])
                    if not n.startswith("facebook.com") or n in seen:
                        continue
                    parts = [p for p in n.split("/")[1:] if p]
                    if kind == "groups" and not (len(parts) >= 2 and parts[0] == "groups"):
                        continue
                    if kind == "pages" and (not parts or parts[0] in ("groups", "marketplace", "search", "hashtag")):
                        continue
                    lines = clean_text(r["text"]).split("\n")
                    if not lines or lines[0].lower() in ("end of results", "no results found"):
                        continue
                    seen.add(n)
                    hits.append(SearchHit(lines[0], fb_link(r["href"]), " · ".join(lines[1:3])))
                if i < scrolls:
                    page.mouse.wheel(0, 2200)
                    self._sleep(page, 1.5, 2.8)
        finally:
            page.close()
        return hits

    def search_posts(self, query: str, scrolls: int = 3) -> list[Post]:
        """Post search - owners often announce courts in public posts."""
        self.searches += 1
        page = self.ctx.new_page()
        try:
            page.goto(f"https://www.facebook.com/search/posts/?q={quote_plus(query)}&filters={RECENT_POSTS_FILTER}", wait_until="domcontentloaded", timeout=45000)
            self._sleep(page, 3, 5)
            self._close_popup(page)
            self._guard(page)
            items = self._harvest_feed(page, scrolls)
        finally:
            page.close()
        posts = [p for p in (self._to_post(i) for i in items) if p]
        for p in posts:
            p.found_in = f"search: {query}"
        return posts

    def my_groups(self, scrolls: int = 8) -> list[tuple[str, str]]:
        """Every group the logged-in account has joined -> [(url, name)]."""
        page = self.ctx.new_page()
        found: dict[str, str] = {}
        try:
            page.goto("https://www.facebook.com/groups/joins/", wait_until="domcontentloaded", timeout=45000)
            self._sleep(page, 3, 5)
            self._close_popup(page)
            self._guard(page)
            for i in range(scrolls + 1):
                for gid, name in page.evaluate(JS_READ_GROUPS):
                    found.setdefault(gid, name)
                if i < scrolls:
                    page.evaluate("window.scrollBy(0, 2500)")
                    page.mouse.move(683, 450)
                    page.mouse.wheel(0, 2500)
                    self._sleep(page, 1.2, 2.2)
        finally:
            page.close()
        return [(f"https://www.facebook.com/groups/{gid}/", name) for gid, name in found.items()]

    def scan_group(self, url: str, scrolls: int = 6) -> list[Post]:
        """Read recent posts in a group you've joined."""
        page = self.ctx.new_page()
        try:
            sep = "&" if "?" in url else "?"
            page.goto(f"{url}{sep}sorting_setting=CHRONOLOGICAL", wait_until="domcontentloaded", timeout=45000)  # newest first
            self._sleep(page, 3, 5)
            self._close_popup(page)
            self._guard(page)
            items = self._harvest_feed(page, scrolls)
        finally:
            page.close()
        posts = [p for p in (self._to_post(i) for i in items) if p]
        for p in posts:
            p.found_in = url
        return posts


def _external(hrefs: list[str]) -> list[str]:
    out = []
    for h in hrefs:
        h = unwrap_fb_redirect(h)
        if h.startswith("http"):
            host = h.split("/")[2].lower()
            if host != "facebook.com" and not host.endswith(".facebook.com"):
                out.append(h)
    return list(dict.fromkeys(out))
