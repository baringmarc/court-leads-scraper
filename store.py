"""SQLite memory (what we've already judged) + exporters (Google Sheet / CSV)."""
from __future__ import annotations

import csv
import sqlite3
from datetime import datetime, timedelta

import config
from extract import extract_phones, norm_url
from models import COL_PHONE, COL_URL, SHEET_HEADERS, Lead


class Store:
    def __init__(self) -> None:
        self.db = sqlite3.connect(config.DB_PATH)
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS seen (key TEXT PRIMARY KEY, exported INTEGER, seen_at TEXT);
            CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
            """
        )

    def recently_seen(self, key: str) -> bool:
        """Exported leads are skipped forever; rejected ones are retried after RESEEN_DAYS."""
        row = self.db.execute("SELECT exported, seen_at FROM seen WHERE key=?", (key,)).fetchone()
        if not row:
            return False
        if row[0]:
            return True
        return datetime.fromisoformat(row[1]) > datetime.now() - timedelta(days=config.RESEEN_DAYS)

    def mark(self, keys: set[str], exported: bool) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        for k in keys:
            self.db.execute(
                "INSERT INTO seen(key, exported, seen_at) VALUES(?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET exported=MAX(exported, excluded.exported), seen_at=excluded.seen_at",
                (k, int(exported), now),
            )
        self.db.commit()

    def get_meta(self, k: str, default: str = "") -> str:
        row = self.db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return row[0] if row else default

    def set_meta(self, k: str, v: str) -> None:
        self.db.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))
        self.db.commit()

    def next_places(self, places: list[str], n: int) -> list[str]:
        """Rotate through the place list so the whole country is covered over several days."""
        cursor = int(self.get_meta("city_cursor", "0"))
        batch = [places[(cursor + i) % len(places)] for i in range(min(n, len(places)))]
        self._pending_cursor = (cursor + n) % len(places)
        return batch

    def commit_cursor(self) -> None:
        if hasattr(self, "_pending_cursor"):
            self.set_meta("city_cursor", str(self._pending_cursor))


class SheetExporter:
    def __init__(self) -> None:
        import gspread

        gc = gspread.service_account(filename=config.SERVICE_ACCOUNT_JSON)
        sh = gc.open_by_key(config.SHEET_ID)
        try:
            self.ws = sh.worksheet(config.SHEET_TAB)
        except gspread.WorksheetNotFound:
            self.ws = sh.add_worksheet(title=config.SHEET_TAB, rows=1000, cols=len(SHEET_HEADERS))
        if self.ws.row_values(1) != SHEET_HEADERS:
            self.ws.update(range_name="A1", values=[SHEET_HEADERS])
            self.ws.freeze(rows=1)

    def existing_keys(self) -> set[str]:
        keys: set[str] = set()
        for row in self.ws.get_all_values()[1:]:
            if len(row) > COL_URL and row[COL_URL]:
                keys.add("url:" + norm_url(row[COL_URL]))
            if len(row) > COL_PHONE and row[COL_PHONE]:
                for p in extract_phones(row[COL_PHONE]) or [row[COL_PHONE].strip()]:
                    keys.add("tel:" + p)
        return keys

    def append(self, leads: list[Lead]) -> None:
        if leads:
            # RAW keeps phone numbers as text (no stripped leading zero)
            self.ws.append_rows([l.row() for l in leads], value_input_option="RAW")


class CsvExporter:
    """Fallback when GOOGLE_SHEET_ID isn't set."""

    def existing_keys(self) -> set[str]:
        keys: set[str] = set()
        if config.CSV_PATH.exists():
            with open(config.CSV_PATH, newline="", encoding="utf-8") as f:
                for row in list(csv.reader(f))[1:]:
                    if len(row) > COL_URL and row[COL_URL]:
                        keys.add("url:" + norm_url(row[COL_URL]))
                    if len(row) > COL_PHONE:
                        for p in extract_phones(row[COL_PHONE]):
                            keys.add("tel:" + p)
        return keys

    def append(self, leads: list[Lead]) -> None:
        new = not config.CSV_PATH.exists()
        with open(config.CSV_PATH, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(SHEET_HEADERS)
            for l in leads:
                w.writerow(l.row())


def make_exporter():
    if config.SHEET_ID:
        return SheetExporter()
    print(f"[info] GOOGLE_SHEET_ID not set - writing to {config.CSV_PATH} instead")
    return CsvExporter()
