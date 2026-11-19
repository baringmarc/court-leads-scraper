# Court Leads

Finds Philippine court venues (pickleball, badminton, basketball, tennis, ...) that still take bookings manually,
and appends new ones to a Google Sheet.

## Sources (Facebook-first, logged in)
| Source (`--sources`) | What it does |
|---|---|
| `fb-groups` | Scans recent posts in the groups listed in `groups.txt` (harvests while scrolling, expands "See more") |
| `fb-posts` | Public post search per place: "court for rent", "arkila court", "pa-reserve court", "bagong court grand opening"... |
| `fb-search` | Page search per sport + place, then opens each page (About, links, recent posts) |
| `maps` | Optional Google Maps extra (off by default) |

A venue is a lead when it has **no booking platform** (Reclub, Playtomic, Calendly...), **no real website**
(Facebook/Instagram only counts as none), and shows rental / manual-booking language (English, Tagalog, Cebuano).
Scoring lives in `extract.py`; keywords in `keywords.py`; threshold is `MIN_SCORE` (default 4).

After finding leads, each Facebook lead's profile/page is opened to add phone/email, and venues that already link to a booking platform are dropped (`--no-verify` skips this). The `Evidence` column shows the post text that triggered the lead.

**About dates:** Facebook doesn't expose post dates in the page text, so `Posted (if visible)` is often blank. Groups are read newest-first, and a venue is only ever reported once, so on daily runs `Date Found` is within about a day of the post. The first run is a backlog of unknown age - lower `FB_GROUP_SCROLLS` (default 6) for that run.

## Setup
```bash
cd court-leads
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env        # then fill in GOOGLE_SHEET_ID
```

### Google Sheet
1. Google Cloud Console -> create a project -> enable **Google Sheets API** -> create a **service account** -> download its JSON key as `service_account.json` in this folder.
2. Create an empty Google Sheet, **share it (Editor) with the service account's email**, put the sheet id in `.env`.
3. Headers (`Date Found, Posted (if visible), Name, Profile Link, Phone, Email, Location, Sports, Source, Found In, Post Link, Evidence, Contacted?`) are created automatically.

No sheet configured? It writes `data/leads.csv` instead.

### Facebook groups are picked up automatically
Every group your account has joined whose **name** matches pickleball/badminton/basketball/tennis/court/sports... (see `GROUP_KEYWORDS` in `config.py`) is scanned on each run, in addition to `groups.txt`. Join a new group on Facebook and it's included next run. See what will be scanned with `python main.py my-groups`. Turn off with `AUTO_JOINED_GROUPS=0` in `.env`.

**Reclub** is not treated as a booking system (many venues use it for open play only). Leads that mention it are flagged "mentions Reclub (check)" in the signals.

### Facebook (optional but recommended)
```bash
python main.py login-fb       # opens a browser; log in (use a dedicated account), press Enter
python main.py find-groups    # prints candidate groups; join them, paste URLs into groups.txt
```

## Run
```bash
python main.py run --place "Cebu City" --dry-run --headed   # watch it work, nothing written
python main.py run                                          # real run: groups + post search + page search
python main.py run --sources fb-groups                      # just your groups (cheapest, lowest risk)
python main.py run --sources fb-groups,fb-posts,fb-search,maps
```
The place list rotates automatically so the whole country is covered over ~18 days at 5 places/run.
Raise `CITIES_PER_RUN` to go faster.

## Schedule (daily, 7:30 AM Manila time)
```
30 7 * * * /path/to/court-leads/run_daily.sh >> /path/to/court-leads/data/run.log 2>&1
```
Run it on a machine that is on at that time (your PC, or a small VPS). Facebook sessions run best from the same
machine/IP you logged in from.

## Safety / limits
- Page loads are randomly paced and capped per run (`FB_PAGE_CAP`, `MAPS_DETAIL_CAP`).
- On a Facebook checkpoint / security check the run stops its Facebook part immediately - do not retry repeatedly.
- Collect business contact info only. Respect the Philippine Data Privacy Act when you reach out.
- Selectors (esp. Google Maps `data-item-id`) can change; if a source suddenly returns nothing, run with `--headed` and check.

## Tests
`python -m pytest tests` (covers phone/email extraction, scoring, URL normalisation; the live browser parts must be tried on your machine).
