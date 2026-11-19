#!/usr/bin/env python3
"""Court-owner lead finder.

  python main.py login-fb            # one-time: log in to Facebook, saves session
  python main.py find-groups         # (needs login) list candidate FB groups for groups.txt
  python main.py run                 # daily job: FB groups + FB post search + FB page search -> Sheet/CSV
  python main.py run --place "Cebu City" --dry-run --headed     # try it out, writes nothing
"""
from __future__ import annotations

import argparse
import os
import re
import sys

from playwright.sync_api import sync_playwright

import config as cfg
from extract import (
    assess, clean_text, detect_location, find_address, extract_emails, extract_phones, fb_link, find_sports,
    is_facebook, norm_url, site_signal,
)
from keywords import NATIONWIDE_QUERIES, PH_PLACES, SEARCH_SPORTS
from models import Lead
from sources import google_maps as gm
from sources.facebook import Facebook, FacebookBlocked
from store import Store, make_exporter

PAUSE = (cfg.PAUSE_MIN, cfg.PAUSE_MAX)
VENUE_CATEGORY = re.compile(r"court|sport|arena|club|complex|gym|facility|field|center|centre", re.I)


def new_ctx(browser, state: str | None = None):
    return browser.new_context(
        locale="en-PH", timezone_id="Asia/Manila", viewport={"width": 1366, "height": 900}, storage_state=state
    )


def uniq(items):
    return list(dict.fromkeys(i for i in items if i))


# ------------------------------------------------------------------ sources
def run_maps(ctx, fb, store, places, known, state) -> list[Lead]:
    page = ctx.new_page()
    leads: list[Lead] = []
    opened = 0
    for place_name in places:
        queries = [(f"{s} court {place_name}", [s]) for s in SEARCH_SPORTS]
        queries.append((f"court for rent {place_name}", []))
        for q, hint in queries:
            print(f"[maps] {q}")
            try:
                urls = gm.search(page, q, cfg.MAPS_RESULTS_PER_QUERY, PAUSE)
            except Exception as e:
                print(f"  ! search failed: {e}")
                continue
            for u in urls:
                key = "url:" + norm_url(u)
                if key in known or store.recently_seen(key):
                    continue
                if opened >= cfg.MAPS_DETAIL_CAP:
                    print("[maps] detail cap reached")
                    return leads
                try:
                    p = gm.get_place(page, u, PAUSE)
                except Exception as e:
                    print(f"  ! place failed: {e}")
                    continue
                opened += 1
                lead = judge_maps_place(p, hint, fb, state)
                store.mark({key}, exported=False)  # remembered as "judged"; exporter marks winners
                if lead:
                    leads.append(lead)
    return leads


def judge_maps_place(p: gm.Place, hint, fb, state) -> Lead | None:
    if not p.name:
        return None
    base = f"{p.name} {p.category}"
    if not find_sports(base) and not (hint and VENUE_CATEGORY.search(p.category)):
        return None  # a restaurant etc. that happened to be in the results

    phones = extract_phones(p.phone) or ([re.sub(r"\D", "", p.phone)] if p.phone else [])
    urls = [p.website] if p.website else []
    emails: list[str] = []
    text = base
    profile = p.url

    if p.website and is_facebook(p.website):
        profile = fb_link(p.website)
        if fb and state["fb_ok"] and fb.pages_opened < cfg.FB_PAGE_CAP:
            try:
                info = fb.enrich(profile)
                text += "\n" + info.text
                urls += info.links
                phones = uniq(phones + info.phones)
                emails = info.emails
            except FacebookBlocked as e:
                print(f"[fb] {e}")
                state["fb_ok"] = False

    a = assess(text, urls, hint_sports=hint, has_contact=bool(phones or emails))
    if p.reviews is not None and p.reviews <= 10 and not a.disqualified:
        a.score += 1
        a.signals.append(f"only {p.reviews} reviews (likely new)")
    if a.disqualified or a.score < cfg.MIN_SCORE:
        return None
    return Lead(
        name=p.name, profile_url=profile, phone=phones, email=emails,
        location=p.address or detect_location(text), sports=a.sports,
        source="google_maps" + ("+facebook" if profile != p.url else ""),
        score=a.score, signals=a.signals,
    )


def _location_from_meta(meta: str) -> str:
    """Search hits look like 'Sports & Recreation Venue · 0.6 mi · G.Y Dela Cerna St. Lapu Lapu City, ... Philippines · 420 followers'."""
    for seg in meta.split(" · "):
        if "Philippines" in seg and "#" not in seg:
            return seg.strip()
    return detect_location(meta)


def _fb_budget_left(fb: Facebook, state) -> bool:
    return state["fb_ok"] and fb.pages_opened < cfg.FB_PAGE_CAP and fb.searches < cfg.FB_SEARCH_CAP


def run_fb_search(fb: Facebook, store, places, known, state) -> list[Lead]:
    """Facebook PAGE search: sport x place -> open each page -> judge."""
    leads: list[Lead] = []
    for place_name in places:
        for sport in SEARCH_SPORTS:
            if not _fb_budget_left(fb, state):
                return leads
            q = f"{sport} court {place_name}"
            print(f"[fb-search] {q}")
            try:
                hits = fb.search("pages", q)
            except FacebookBlocked as e:
                print(f"[fb] {e}")
                state["fb_ok"] = False
                return leads
            for hit in hits:
                key = "url:" + norm_url(hit.url)
                if key in known or store.recently_seen(key):
                    continue
                if fb.pages_opened >= cfg.FB_PAGE_CAP:
                    break
                try:
                    info = fb.enrich(hit.url, hit.name)
                except FacebookBlocked as e:
                    print(f"[fb] {e}")
                    state["fb_ok"] = False
                    return leads
                store.mark({key}, exported=False)
                text = f"{hit.name}\n{hit.meta}\n{info.text}"
                a = assess(text, info.links, has_contact=bool(info.phones or info.emails))
                if a.disqualified or a.score < cfg.MIN_SCORE:
                    continue
                leads.append(Lead(
                    name=info.name or hit.name, profile_url=hit.url, phone=info.phones, email=info.emails,
                    location=_location_from_meta(hit.meta) or find_address(info.text) or detect_location(info.text), sports=a.sports,
                    source="facebook_page", score=a.score, signals=a.signals,
                ))
    return leads


# Phrases for public post search (English / Tagalog / Cebuano); {p} = place
POST_QUERIES = [
    "court for rent {p}", "arkila court {p}", "pa-reserve court {p}",
    # NOTE: no "paupahan court" - "paupahan" means any rental, so it returns condo/house ads (Nov 2026).
    "bagong court {p} grand opening", "pickleball court rental {p} pm to reserve",
]


def leads_from_posts(posts, source, store, known) -> list[Lead]:
    out: list[Lead] = []
    for post in posts:
        key = "url:" + norm_url(post.author_url)
        if key in known or store.recently_seen(key):
            continue
        phones, emails = extract_phones(post.text), extract_emails(post.text)
        a = assess(post.text, post.links, has_contact=bool(phones or emails), require_rental=True)
        if a.disqualified or a.score < cfg.MIN_SCORE:
            continue
        out.append(Lead(
            name=post.author_name, profile_url=post.author_url, phone=phones, email=emails,
            location=detect_location(post.text), sports=a.sports, source=source,
            score=a.score, signals=a.signals, post_url=post.post_url, posted=post.posted, found_in=post.found_in,
            evidence=" ".join(clean_text(post.text).split())[:240],
        ))
    return out


def verify_leads(fb: Facebook, leads: list[Lead], store, state) -> list[Lead]:
    """Open each lead's Facebook profile/page: add phone/email/location, drop venues that already
    have a booking platform, penalise ones with their own website."""
    kept: list[Lead] = []
    for l in sorted(leads, key=lambda x: -x.score):
        if not (l.source.startswith("facebook") and is_facebook(l.profile_url)) or not _fb_budget_left(fb, state):
            l.signals.append("profile not verified")
            kept.append(l)
            continue
        try:
            print(f"[verify] {l.name}")
            info = fb.enrich(l.profile_url, l.name)
        except FacebookBlocked as e:
            print(f"[fb] {e}")
            state["fb_ok"] = False
            l.signals.append("profile not verified")
            kept.append(l)
            continue
        sig = site_signal(info.links)
        if sig and sig[0] == "booking":
            print(f"   dropped: already uses {sig[1]}")
            store.mark(l.keys(), exported=False)
            continue
        if sig and sig[0] == "own":
            l.score -= 2
            l.signals.append(f"profile links to own website ({sig[1]})")
        l.phone = uniq(l.phone + info.phones)
        l.email = uniq(l.email + info.emails)
        l.location = find_address(info.text) or l.location or detect_location(info.text)
        if (l.phone or l.email) and "contact info found" not in l.signals:
            l.score += 1
            l.signals.append("contact info on profile")
        if l.score < cfg.MIN_SCORE:
            print("   dropped: score fell below threshold")
            store.mark(l.keys(), exported=False)
            continue
        kept.append(l)
    return kept


def run_fb_posts(fb: Facebook, store, places, known, state) -> list[Lead]:
    """Facebook POST search: rental / opening phrases per place."""
    leads: list[Lead] = []
    for place_name in places:
        for tmpl in POST_QUERIES:
            if not _fb_budget_left(fb, state):
                return leads
            q = tmpl.format(p=place_name)
            print(f"[fb-posts] {q}")
            try:
                posts = fb.search_posts(q)
            except FacebookBlocked as e:
                print(f"[fb] {e}")
                state["fb_ok"] = False
                return leads
            leads += leads_from_posts(posts, "facebook_post", store, known)
    return leads


def load_groups(fb: Facebook, state) -> list[tuple[str, str]]:
    """groups.txt + (optionally) every joined group whose name looks sports-related."""
    groups: dict[str, tuple[str, str]] = {}
    if cfg.GROUPS_FILE.exists():
        for line in cfg.GROUPS_FILE.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                url = line.split("#")[0].strip()
                groups[norm_url(url)] = (url, "groups.txt")
    if cfg.AUTO_JOINED_GROUPS and fb.logged_in and state["fb_ok"]:
        try:
            for url, name in fb.my_groups():
                if cfg.GROUP_KEYWORDS.search(name) and norm_url(url) not in groups:
                    groups[norm_url(url)] = (url, name)
                    print(f"[fb-groups] auto-added joined group: {name}")
        except FacebookBlocked as e:
            print(f"[fb] {e}")
            state["fb_ok"] = False
        except Exception as e:
            print(f"[fb-groups] could not list joined groups: {e}")
    return list(groups.values())


def run_fb_groups(fb: Facebook, store, known, state) -> list[Lead]:
    leads: list[Lead] = []
    for g, label in load_groups(fb, state):
        if not state["fb_ok"]:
            break
        print(f"[fb-groups] {label} - {g}")
        try:
            posts = fb.scan_group(g, cfg.FB_GROUP_SCROLLS)
        except FacebookBlocked as e:
            print(f"[fb] {e}")
            state["fb_ok"] = False
            break
        print(f"   {len(posts)} posts read" + ("  (0 posts: private group you haven't joined, or pending approval?)" if not posts else ""))
        leads += leads_from_posts(posts, "facebook_group", store, known)
    return leads


# ----------------------------------------------------------------- commands
def dedupe_leads(leads: list[Lead], store: Store, known: set[str]) -> list[Lead]:
    fresh: list[Lead] = []
    seen = set(known)
    for l in sorted(leads, key=lambda x: -x.score):
        ks = l.keys()
        if ks & seen or any(store.recently_seen(k) and k.startswith("tel:") for k in ks):
            continue
        seen |= ks
        fresh.append(l)
    return fresh


def finalize(leads: list[Lead], store: Store, exporter, known: set[str], dry: bool) -> None:
    fresh = dedupe_leads(leads, store, known)

    print(f"\n=== {len(fresh)} new lead(s) ===")
    for l in fresh:
        print(f"[{l.score}] {l.name} | {', '.join(l.phone) or '-'} | {l.location or '-'} | {l.profile_url}")
        print(f"     {l.source}: {'; '.join(l.signals)}")
        print(f"     posted: {l.posted or 'unknown'} | found in: {l.found_in or '-'} | post: {l.post_url or '-'}")
        if l.evidence:
            print(f"     > {l.evidence[:160]}")
    if dry:
        print("(dry run - nothing written)")
        return
    exporter.append(fresh)
    for l in fresh:
        store.mark(l.keys(), exported=True)
    print(f"Wrote {len(fresh)} lead(s).")


def cmd_run(args) -> int:
    if args.min_score is not None:
        cfg.MIN_SCORE = args.min_score
    sources = {s.strip() for s in args.sources.split(",")}
    store = Store()
    exporter = None if args.dry_run and not cfg.SHEET_ID else make_exporter()
    known = exporter.existing_keys() if exporter else set()
    if args.place:
        places = args.place
    else:
        places = store.next_places(PH_PLACES, args.places or cfg.CITIES_PER_RUN) + NATIONWIDE_QUERIES
    print(f"Places this run: {', '.join(places)}" + ("" if not args.dry_run else "   (dry run: rotation not advanced)"))

    state = {"fb_ok": True}
    leads: list[Lead] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        maps_ctx = new_ctx(browser)  # never logged in
        fb_state = str(cfg.FB_STATE_PATH) if cfg.FB_STATE_PATH.exists() else None
        fb_ctx = new_ctx(browser, fb_state)
        logged_in = any(c["name"] == "c_user" for c in fb_ctx.cookies())
        fb = Facebook(fb_ctx, logged_in, PAUSE)
        if not logged_in:
            print("[fb] not logged in: guest mode (public page reads only). Run `python main.py login-fb` for search/groups.")

        try:
            if "fb-groups" in sources and logged_in and state["fb_ok"]:
                leads += run_fb_groups(fb, store, known, state)
            if "fb-posts" in sources and logged_in and state["fb_ok"]:
                leads += run_fb_posts(fb, store, places, known, state)
            if "fb-search" in sources and logged_in and state["fb_ok"]:
                leads += run_fb_search(fb, store, places, known, state)
            if "maps" in sources:
                leads += run_maps(maps_ctx, fb, store, places, known, state)
            if logged_in and state["fb_ok"] and not args.no_verify:
                leads = verify_leads(fb, dedupe_leads(leads, store, known), store, state)
        finally:
            browser.close()

    finalize(leads, store, exporter, known, args.dry_run)
    if not args.dry_run and not args.place:
        store.commit_cursor()
    return 0


def cmd_login(_args) -> int:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False)
        ctx = new_ctx(browser)
        page = ctx.new_page()
        page.goto("https://www.facebook.com/login")
        input("Log in in the browser window (finish any 2FA), then press Enter here... ")
        ctx.storage_state(path=str(cfg.FB_STATE_PATH))
        os.chmod(cfg.FB_STATE_PATH, 0o600)
        browser.close()
    print(f"Saved session to {cfg.FB_STATE_PATH}")
    return 0


def cmd_find_groups(args) -> int:
    if not cfg.FB_STATE_PATH.exists():
        print("Run `python main.py login-fb` first.")
        return 1
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        ctx = new_ctx(browser, str(cfg.FB_STATE_PATH))
        fb = Facebook(ctx, True, PAUSE)
        try:
            for s in SEARCH_SPORTS:
                for q in (f"{s} philippines", f"{s} court cebu", f"{s} court manila"):
                    for hit in fb.search("groups", q):
                        print(f"{hit.url}   # {hit.name} | {hit.meta}")
        except FacebookBlocked as e:
            print(f"[fb] {e}")
        browser.close()
    print("\nCopy the groups you want into groups.txt (join them with your account first).")
    return 0


def cmd_my_groups(args) -> int:
    if not cfg.FB_STATE_PATH.exists():
        print("Run `python main.py login-fb` first.")
        return 1
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        ctx = new_ctx(browser, str(cfg.FB_STATE_PATH))
        fb = Facebook(ctx, True, PAUSE)
        try:
            mine = fb.my_groups()
        except FacebookBlocked as e:
            print(f"[fb] {e}")
            mine = []
        browser.close()
    rel = [(u, n) for u, n in mine if cfg.GROUP_KEYWORDS.search(n)]
    print(f"{len(mine)} joined groups, {len(rel)} look sports-related (these are scanned automatically):")
    for u, n in rel:
        print(f"  {n}  {u}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="scrape and export new leads")
    r.add_argument("--sources", default="fb-groups,fb-posts,fb-search", help="any of: fb-groups, fb-posts, fb-search, maps")
    r.add_argument("--place", action="append", help="override rotation, e.g. --place 'Cebu City' (repeatable)")
    r.add_argument("--places", type=int, help="how many rotating places to search this run (default CITIES_PER_RUN=6)")
    r.add_argument("--min-score", type=int)
    r.add_argument("--headed", action="store_true", help="show the browser")
    r.add_argument("--no-verify", action="store_true", help="skip opening each lead's profile")
    r.add_argument("--dry-run", action="store_true", help="print leads, write nothing")
    r.set_defaults(fn=cmd_run)
    sub.add_parser("login-fb", help="save a Facebook session").set_defaults(fn=cmd_login)
    mg = sub.add_parser("my-groups", help="show which joined groups will be scanned automatically")
    mg.add_argument("--headed", action="store_true")
    mg.set_defaults(fn=cmd_my_groups)
    g = sub.add_parser("find-groups", help="suggest Facebook groups to scan")
    g.add_argument("--headed", action="store_true")
    g.set_defaults(fn=cmd_find_groups)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
