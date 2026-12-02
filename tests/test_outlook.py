from datetime import date
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest
import requests

from desktop_widgets.outlook import (
    OutlookSubscription,
    SubscriptionError,
    parse_calendar,
    subscription_url,
)

URL = "https://outlook.live.com/owa/calendar/test/calendar.ics"
DAY = date(2026, 12, 2)
UTC = ZoneInfo("UTC")


def calendar(*events):
    body = "\r\n".join("BEGIN:VEVENT\r\n" + event + "\r\nEND:VEVENT" for event in events)
    return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n" + body + "\r\nEND:VCALENDAR").encode()


def test_cross_midnight_and_midnight_exclusion_in_local_zone():
    content = calendar(
        "UID:cross\nDTSTART:20261201T150000Z\nDTEND:20261201T170000Z\nSUMMARY:跨天",
        "UID:end\nDTSTART:20261201T140000Z\nDTEND:20261201T160000Z\nSUMMARY:午夜结束",
    )
    events = parse_calendar(content, DAY, ZoneInfo("Asia/Shanghai"))
    assert [event["title"] for event in events] == ["跨天"]
    assert events[0]["end"].endswith("01:00:00+08:00")


def test_all_day_exclusive_end_and_default_duration():
    content = calendar("UID:day\nDTSTART;VALUE=DATE:20261202\nSUMMARY:全天")
    events = parse_calendar(content, DAY, UTC)
    assert events[0]["all_day"]
    assert events[0]["end"].startswith("2026-12-03T00:00")
    assert parse_calendar(content, date(2026, 12, 3), UTC) == []


def test_recurrence_exclusions_overrides_and_cancellation():
    master = (
        "UID:repeat\nDTSTART:20261201T090000Z\nDTEND:20261201T100000Z\n"
        "RRULE:FREQ=DAILY;COUNT=5\nEXDATE:20261204T090000Z\nSUMMARY:原时间"
    )
    changed = (
        "UID:repeat\nRECURRENCE-ID:20261202T090000Z\nDTSTART:20261202T110000Z\n"
        "DTEND:20261202T120000Z\nSUMMARY:改期\nLOCATION:图书馆"
    )
    cancelled = (
        "UID:repeat\nRECURRENCE-ID:20261203T090000Z\nDTSTART:20261203T090000Z\n"
        "DTEND:20261203T100000Z\nSTATUS:CANCELLED"
    )
    content = calendar(master, changed, cancelled)
    events = parse_calendar(content, DAY, UTC)
    assert len(events) == 1
    assert events[0]["title"] == "改期" and events[0]["location"] == "图书馆"
    assert "11:00:00" in events[0]["start"]
    assert parse_calendar(content, date(2026, 12, 3), UTC) == []
    assert parse_calendar(content, date(2026, 12, 4), UTC) == []


def test_timezone_recurrence_preserves_wall_time_across_dst():
    content = calendar(
        "UID:dst\nDTSTART;TZID=America/New_York:20260307T080000\n"
        "DTEND;TZID=America/New_York:20260307T090000\nRRULE:FREQ=DAILY;COUNT=3"
    )
    event = parse_calendar(content, date(2026, 3, 8), ZoneInfo("America/New_York"))[0]
    assert event["start"] == "2026-03-08T08:00:00-04:00"


def test_floating_time_uses_local_zone_and_folded_title():
    content = calendar(
        "UID:floating\nDTSTART:20261202T090000\nDTEND:20261202T100000\nSUMMARY:阅读\n 英文文章"
    )
    event = parse_calendar(content, DAY, ZoneInfo("Asia/Shanghai"))[0]
    assert event["start"] == "2026-12-02T09:00:00+08:00"
    assert event["title"] == "阅读英文文章"


@pytest.mark.parametrize("value", [b"<html>login</html>", calendar("UID:bad\nSUMMARY:缺少时间")])
def test_invalid_calendar_is_not_reported_as_empty(value):
    with pytest.raises(SubscriptionError):
        parse_calendar(value, DAY, UTC)


@pytest.mark.parametrize(
    "url",
    [
        "http://outlook.live.com/x.ics",
        "https://evil.test/x.ics",
        "https://outlook.live.com/x.html",
        "https://u@outlook.live.com/x.ics",
        "https://outlook.live.com:444/x.ics",
    ],
)
def test_invalid_urls_rejected_before_fetching(url):
    with pytest.raises(SubscriptionError):
        subscription_url(url)


def test_webcal_and_whitespace_normalized():
    assert subscription_url(" " + URL.replace("https://", "webcal://") + "\n") == URL


def test_fetches_calendar_without_authentication_or_redirects(monkeypatch):
    response = MagicMock()
    response.__enter__.return_value = response
    response.status_code = 200
    response.iter_content.return_value = [calendar()]
    get = MagicMock(return_value=response)
    monkeypatch.setattr(requests, "get", get)
    assert OutlookSubscription(URL).today(DAY) == []
    assert get.call_args.kwargs["allow_redirects"] is False
    assert "Authorization" not in get.call_args.kwargs["headers"]
    response.__exit__.assert_called_once()


def test_network_error_does_not_expose_link(monkeypatch):
    monkeypatch.setattr(requests, "get", MagicMock(side_effect=requests.Timeout(URL)))
    with pytest.raises(SubscriptionError) as caught:
        OutlookSubscription(URL).today(DAY)
    assert URL not in str(caught.value)


@pytest.mark.parametrize("status", [302, 403, 404, 500])
def test_http_failures_are_safe_and_not_empty_calendar(monkeypatch, status):
    response = MagicMock()
    response.__enter__.return_value = response
    response.status_code = status
    monkeypatch.setattr(requests, "get", MagicMock(return_value=response))
    with pytest.raises(SubscriptionError) as caught:
        OutlookSubscription(URL).today(DAY)
    assert URL not in str(caught.value)
    response.iter_content.assert_not_called()


def test_oversized_calendar_stops_downloading(monkeypatch):
    monkeypatch.setattr("desktop_widgets.outlook.MAX_BYTES", 10)
    response = MagicMock()
    response.__enter__.return_value = response
    response.status_code = 200
    response.iter_content.return_value = [b"01234567890"]
    monkeypatch.setattr(requests, "get", MagicMock(return_value=response))
    with pytest.raises(SubscriptionError, match="过大"):
        OutlookSubscription(URL).today(DAY)
    response.__exit__.assert_called_once()
