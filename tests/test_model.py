import json
from datetime import date

import pytest

from desktop_widgets.model import Store, StoreError, next_occurrence, progress, rollover


def test_old_account_settings_migrate_without_losing_widgets(tmp_path):
    store = Store(tmp_path)
    record = store.add("note")
    record["html"] = "旧便签保留"
    store.data["outlook"] = {"client_id": "old-id", "calendar_id": "old-calendar"}
    store.save()
    loaded = Store(tmp_path)
    assert loaded.data["outlook"] == {"ics_url": ""}
    assert loaded.data["widgets"][0]["html"] == "旧便签保留"


def test_month_end_does_not_drift_after_february():
    rule = {"kind": "monthly", "anchor": "2027-01-31", "monthday": 31}
    assert next_occurrence(rule, date(2027, 1, 31)) == date(2027, 2, 28)
    assert next_occurrence(rule, date(2027, 2, 28)) == date(2027, 3, 31)


def test_weekly_selection_and_interval():
    rule = {"kind": "weekly", "anchor": "2026-12-01", "weekdays": [0, 4], "interval": 2}
    assert next_occurrence(rule, date(2026, 12, 1)) == date(2026, 12, 4)
    assert next_occurrence(rule, date(2026, 12, 4)) == date(2026, 12, 14)


def test_sleep_skips_missed_cycles_without_duplicates_or_early_reset():
    task = {
        "done": True,
        "rule": {"kind": "daily", "anchor": "2026-12-01"},
        "next_reset": "2026-12-02",
    }
    assert not rollover(task, date(2026, 12, 1))
    assert rollover(task, date(2026, 12, 7))
    assert task["done"] is False
    assert task["next_reset"] == "2026-12-08"
    task["done"] = True
    assert not rollover(task, date(2026, 12, 7))
    assert task["done"] is True


def test_progress_and_empty_list():
    assert progress([]) == (0, 0, 0)
    assert progress([{"done": True}, {"done": False}, {"done": True}]) == (2, 3, 67)


def test_roundtrip_including_archived_and_deleted(tmp_path):
    store = Store(tmp_path)
    note = store.add("note")
    note.update(html="中文便签", visible=False, deleted=True)
    store.save()
    assert Store(tmp_path).data == store.data


def test_corrupt_primary_recovers_backup_without_overwriting_it(tmp_path):
    store = Store(tmp_path)
    store.add("todo")
    store.save()
    store.add("note")
    store.save()
    backup = store.backup.read_bytes()
    store.path.write_text("{broken", encoding="utf-8")
    recovered = Store(tmp_path)
    assert recovered.recovered
    recovered.save()
    assert recovered.backup.read_bytes() == backup
    assert len(recovered.data["widgets"]) == 1


def test_corrupt_data_is_not_silently_erased(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"version": 99, "widgets": []}), encoding="utf-8")
    original = path.read_bytes()
    with pytest.raises(StoreError):
        Store(tmp_path)
    assert path.read_bytes() == original


def test_interrupted_replace_preserves_last_saved_state(tmp_path, monkeypatch):
    store = Store(tmp_path)
    store.add("todo")
    store.save()
    saved = store.path.read_bytes()
    store.add("note")

    def interrupted(*args):
        raise OSError("simulated interruption")

    monkeypatch.setattr("desktop_widgets.model.os.replace", interrupted)
    with pytest.raises(StoreError):
        store.save()
    assert store.path.read_bytes() == saved
    assert len(Store(tmp_path).data["widgets"]) == 1
