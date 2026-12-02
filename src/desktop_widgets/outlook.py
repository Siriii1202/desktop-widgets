"""Read-only Outlook ICS subscriptions, without account login."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from urllib.parse import urlsplit, urlunsplit

import recurring_ical_events
import requests
from icalendar import Calendar
from tzlocal import get_localzone

MAX_BYTES = 10_000_000
HOSTS = {"outlook.live.com", "outlook.office.com", "outlook.office365.com"}


class SubscriptionError(Exception):
    """User-facing error without private URLs."""


def subscription_url(value: str) -> str:
    value = value.strip()
    if value.lower().startswith("webcal://"):
        value = "https://" + value[9:]
    try:
        parsed = urlsplit(value)
        valid = (
            parsed.scheme == "https"
            and parsed.hostname in HOSTS
            and parsed.port in (None, 443)
            and not parsed.username
            and not parsed.password
            and not parsed.fragment
            and parsed.path.lower().endswith(".ics")
            and not any(char.isspace() for char in value)
        )
    except ValueError:
        valid = False
    if not valid:
        raise SubscriptionError("请粘贴 Outlook 发布的完整 ICS 链接，末尾通常为 calendar.ics。")
    return urlunsplit(parsed)


def normalize_event(event, today: date, zone=None) -> dict | None:
    if str(event.get("STATUS", "")).upper() == "CANCELLED":
        return None
    zone = zone or get_localzone()
    start = event.decoded("DTSTART")
    all_day = not isinstance(start, datetime)
    end = event.decoded("DTEND", None)
    if end is None:
        end = start + event.decoded("DURATION", timedelta(days=1) if all_day else timedelta())
    if all_day:
        if isinstance(end, datetime) or end <= start:
            raise ValueError("Invalid all-day range")
        if not start <= today < end:
            return None
        start = datetime.combine(start, time.min, zone)
        end = datetime.combine(end, time.min, zone)
    else:
        if not isinstance(end, datetime):
            raise ValueError("Mixed date types")
        start = start.replace(tzinfo=zone) if start.tzinfo is None else start.astimezone(zone)
        end = end.replace(tzinfo=zone) if end.tzinfo is None else end.astimezone(zone)
        if end < start:
            raise ValueError("Invalid event range")
        midnight = datetime.combine(today, time.min, zone)
        tomorrow = datetime.combine(today + timedelta(days=1), time.min, zone)
        if start >= tomorrow or (end <= midnight if end > start else start < midnight):
            return None
    return {
        "id": str(event.get("UID", "")) + ":" + start.isoformat(),
        "title": str(event.get("SUMMARY", "")) or "（无标题）",
        "location": str(event.get("LOCATION", "")),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "all_day": all_day,
    }


def parse_calendar(content: bytes, today: date, zone=None) -> list[dict]:
    zone = zone or get_localzone()
    try:
        if not content.lstrip(b"\xef\xbb\xbf\r\n \t").startswith(b"BEGIN:VCALENDAR"):
            raise ValueError("Not a calendar")
        calendar = Calendar.from_ical(content)
        for event in calendar.walk("VEVENT"):
            if event.errors or "DTSTART" not in event:
                raise ValueError("Invalid event")
        start = datetime.combine(today, time.min, zone)
        end = datetime.combine(today + timedelta(days=1), time.min, zone)
        occurrences = recurring_ical_events.of(calendar).between(start, end)
        events = [
            result
            for event in occurrences
            if (result := normalize_event(event, today, zone)) is not None
        ]
        return sorted(events, key=lambda item: (not item["all_day"], item["start"]))
    except Exception as exc:
        raise SubscriptionError(
            "日历内容无法解析，请确认使用 ICS 链接，并重新发布后重试。"
        ) from exc


class OutlookSubscription:
    def __init__(self, url: str):
        self.url = subscription_url(url)

    def today(self, today: date | None = None) -> list[dict]:
        try:
            with requests.get(
                self.url,
                timeout=(10, 25),
                stream=True,
                allow_redirects=False,
                headers={"Accept": "text/calendar", "User-Agent": "DesktopWidgets/0.1"},
            ) as response:
                if response.status_code != 200:
                    raise SubscriptionError("订阅读取失败，请检查网络及 Outlook 中的日历发布状态。")
                content = bytearray()
                for chunk in response.iter_content(65536):
                    content.extend(chunk)
                    if len(content) > MAX_BYTES:
                        raise SubscriptionError("日历文件过大，请减少发布范围后重试。")
            return parse_calendar(bytes(content), today or date.today())
        except requests.RequestException as exc:
            raise SubscriptionError("订阅连接失败，请检查网络后重试。已有日程会保留。") from exc
