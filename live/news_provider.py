"""News provider and cache for live trading."""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

import ssl
import certifi

import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

logger = logging.getLogger("tb1.live")


@dataclass(frozen=True)
class Event:
    time_utc: datetime
    currency: str
    impact: str
    title: str


@dataclass(frozen=True)
class NewsCache:
    updated_at: datetime
    events: list[Event]


def _ssl_ctx():
    return ssl.create_default_context(cafile=certifi.where())

def _parse_event(raw: dict) -> Event | None:
    try:
        ts = datetime.fromisoformat(raw["time_utc"])
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return Event(
            time_utc=ts.astimezone(timezone.utc),
            currency=str(raw["currency"]).upper(),
            impact=str(raw.get("impact", "high")).lower(),
            title=str(raw.get("title", "")),
        )
    except Exception:
        return None


class NewsProvider:
    def __init__(self, cache_path: Path, api_key: str | None = None, provider: str | None = None) -> None:
        self._cache_path = cache_path
        self._api_key = api_key
        self._provider = (provider or "tradingeconomics").lower()

    @property
    def cache_path(self) -> Path:
        return self._cache_path

    def load_cache(self) -> NewsCache | None:
        if not self._cache_path.exists():
            logger.info("News cache missing.")
            return None
        raw = json.loads(self._cache_path.read_text(encoding="utf-8"))
        updated_at = datetime.fromisoformat(raw["updated_at"])
        if updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=timezone.utc)
        events = []
        for item in raw.get("events", []):
            ev = _parse_event(item)
            if ev is not None:
                events.append(ev)
        logger.info("Loaded %s events from cache.", len(events))
        return NewsCache(updated_at=updated_at.astimezone(timezone.utc), events=events)

    def save_cache(self, events: Iterable[Event], updated_at: datetime) -> None:
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": updated_at.astimezone(timezone.utc).isoformat(),
            "events": [
                {
                    "time_utc": ev.time_utc.astimezone(timezone.utc).isoformat(),
                    "currency": ev.currency,
                    "impact": ev.impact,
                    "title": ev.title,
                }
                for ev in events
            ],
        }
        tmp_path = self._cache_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        tmp_path.replace(self._cache_path)

    def refresh_cache(self, now_utc: datetime) -> NewsCache | None:
    # --- ForexFactory provider ---
        if self._provider in {"forexfactory", "ff"}:
            logger.info("Refreshing news cache (ForexFactory XML).")
            events = fetch_ff_events(now_utc)
            logger.info("News cache refreshed with %s events.", len(events))
            return NewsCache(updated_at=now_utc, events=events)

    # --- TradingEconomics provider (existing) ---
        if not self._api_key:
            logger.info("News cache refresh skipped: no api_key configured.")
            return None
        if self._provider not in {"tradingeconomics", "te"}:
            logger.info("News cache refresh skipped: provider '%s' not supported.", self._provider)
            return None
        logger.info("Refreshing news cache.")
        start = (now_utc - timedelta(days=1)).date().isoformat()
        end = (now_utc + timedelta(days=7)).date().isoformat()
        events = fetch_high_impact_events(start, end, api_key=self._api_key)
        logger.info("News cache refreshed with %s events.", len(events))
        return NewsCache(updated_at=now_utc, events=events)

    def ensure_cache(self, now_utc: datetime) -> tuple[NewsCache | None, bool]:
        cache = self.load_cache()
        if cache is None:
            refreshed = self.refresh_cache(now_utc)
            if refreshed is not None:
                self.save_cache(refreshed.events, now_utc)
                return refreshed, True
            return None, False
        age = now_utc - cache.updated_at
        if age <= timedelta(hours=1):
            return cache, True
        logger.info("News cache stale (age=%s).", age)
        refreshed = self.refresh_cache(now_utc)
        if refreshed is not None:
            self.save_cache(refreshed.events, now_utc)
            return refreshed, True
        logger.warning("News cache refresh failed; using stale cache.")
        return cache, False


def fetch_high_impact_events(start_date: str, end_date: str, api_key: str) -> list[Event]:
    url = _te_calendar_url(api_key)
    logger.info("Fetching news events from Trading Economics.")
    data = _http_get_json(url)
    events: list[Event] = []
    start_dt = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
    end_dt = datetime.fromisoformat(end_date).replace(tzinfo=timezone.utc) + timedelta(days=1)
    for item in data:
        try:
            importance = int(item.get("Importance", 0))
        except Exception:
            importance = 0
        if importance < 3:
            continue
        ev = _event_from_te(item)
        if ev is not None and start_dt <= ev.time_utc <= end_dt:
            events.append(ev)
    return events


def _te_calendar_url(api_key: str) -> str:
    base = "https://api.tradingeconomics.com/calendar"
    params = urllib.parse.urlencode({"c": api_key, "importance": 3, "f": "json"})
    return f"{base}?{params}"


def _http_get_json(url: str) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "tb1-live/1.0"})
    with urllib.request.urlopen(req, timeout=15, context=_ssl_ctx()) as resp:
        payload = resp.read().decode("utf-8")
    data = json.loads(payload)
    return data if isinstance(data, list) else []


def _event_from_te(item: dict) -> Event | None:
    date_raw = item.get("Date") or item.get("date")
    if not date_raw:
        return None
    try:
        ts = datetime.fromisoformat(str(date_raw))
    except Exception:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    currency = str(item.get("Currency") or "").upper()
    if not currency:
        currency = _currency_from_country(str(item.get("Country") or ""))
    if currency == "":
        return None
    title = str(item.get("Event") or item.get("Category") or "")
    return Event(time_utc=ts.astimezone(timezone.utc), currency=currency, impact="high", title=title)


def _currency_from_country(country: str) -> str:
    mapping = {
        "United States": "USD",
        "United Kingdom": "GBP",
        "Japan": "JPY",
        "Australia": "AUD",
        "Euro Area": "EUR",
        "Germany": "EUR",
        "France": "EUR",
        "Italy": "EUR",
        "Spain": "EUR",
    }
    
    return mapping.get(country.strip(), "")

def fetch_ff_events(now_utc: datetime) -> list[Event]:
    # ForexFactory weekly calendar XML
    url = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
    xml_text = _http_get_text(url)

    root = ET.fromstring(xml_text)
    events: list[Event] = []

    # ForexFactory times are effectively "site time" (commonly treated as London time for trading workflows)
    london = ZoneInfo("Europe/London")

    for node in root.findall(".//event"):
        title = (node.findtext("title") or "").strip()
        currency = (node.findtext("country") or "").strip().upper()  # e.g. USD, EUR
        impact = (node.findtext("impact") or "").strip().lower()     # High/Medium/Low/Holiday
        date_s = (node.findtext("date") or "").strip()               # e.g. 02-23-2026
        time_s = (node.findtext("time") or "").strip().lower()       # e.g. 9:30am, All Day, Tentative

        if not currency or not date_s:
            continue

        # ForexFactory XML date format is usually MM-DD-YYYY
        try:
            d = datetime.strptime(date_s, "%m-%d-%Y").date()
        except Exception:
            continue

        # Handle non-specific times
        if (not time_s) or ("all day" in time_s) or ("tentative" in time_s):
            hh, mm = 0, 0
        else:
            try:
                t = datetime.strptime(time_s.replace(" ", ""), "%I:%M%p").time()
                hh, mm = t.hour, t.minute
            except Exception:
                hh, mm = 0, 0

        dt_london = datetime(d.year, d.month, d.day, hh, mm, tzinfo=london)
        dt_utc = dt_london.astimezone(timezone.utc)

        events.append(Event(time_utc=dt_utc, currency=currency, impact=impact, title=title))

    return events


def _http_get_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "tb1-live/1.0"})
    with urllib.request.urlopen(req, timeout=15, context=_ssl_ctx()) as resp:
        # FF sometimes comes as windows-1252
        return resp.read().decode("windows-1252", errors="replace")
