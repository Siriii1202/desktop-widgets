from datetime import date, datetime, timedelta, timezone

import pytest

from desktop_widgets.outlook import normalize_event


def event(start, end, all_day=False):
    return {
        "id": "event1",
        "subject": "课程",
        "isAllDay": all_day,
        "start": {"dateTime": start.isoformat(), "timeZone": "UTC"},
        "end": {"dateTime": end.isoformat(), "timeZone": "UTC"},
    }


def test_cross_midnight_event_and_cancelled_event():
    start = datetime.now().astimezone().replace(hour=23, minute=0, second=0, microsecond=0)
    end = start + timedelta(hours=2)
    value = event(start, end)
    assert normalize_event(value, end.date())["title"] == "课程"
    value["isCancelled"] = True
    assert normalize_event(value, end.date()) is None


def test_all_day_end_is_exclusive():
    local = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    value = event(local, local + timedelta(days=1), True)
    assert normalize_event(value, local.date()) is not None
    assert normalize_event(value, (local + timedelta(days=1)).date()) is None


def test_utc_converted_to_local_date():
    start = datetime(2026, 12, 1, 23, tzinfo=timezone.utc)
    value = event(start, start + timedelta(minutes=30))
    local_date = start.astimezone().date()
    assert normalize_event(value, local_date) is not None


def test_invalid_event_fails_instead_of_inventing_a_time():
    with pytest.raises((KeyError, ValueError)):
        normalize_event({"id": "invalid"}, date(2026, 12, 1))
