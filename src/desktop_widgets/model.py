"""Pure task recurrence logic and atomic local persistence."""

from __future__ import annotations

import calendar
import copy
import json
import os
import shutil
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4


def uid() -> str:
    return uuid4().hex


def add_months(day: date, count: int, preferred_day: int | None = None) -> date:
    month = day.year * 12 + day.month - 1 + count
    year, month0 = divmod(month, 12)
    month = month0 + 1
    return date(year, month, min(preferred_day or day.day, calendar.monthrange(year, month)[1]))


def next_occurrence(rule: dict, after: date) -> date:
    """Return the first scheduled date strictly after `after`, anchored to rule start."""
    kind = rule.get("kind", "none")
    anchor = date.fromisoformat(rule.get("anchor", after.isoformat()))
    interval = max(1, int(rule.get("interval", 1)))
    if kind == "daily":
        step = max(0, (after - anchor).days // interval + 1)
        return anchor + timedelta(days=step * interval)
    if kind == "weekly":
        days = rule.get("weekdays") or [anchor.weekday()]
        monday = anchor - timedelta(days=anchor.weekday())
        candidate = max(after + timedelta(days=1), anchor)
        for _ in range(interval * 7 + 8):
            week = (candidate - monday).days // 7
            if week % interval == 0 and candidate.weekday() in days:
                return candidate
            candidate += timedelta(days=1)
        raise ValueError("No valid weekday in recurrence")
    if kind == "monthly":
        preferred = int(rule.get("monthday", anchor.day))
        months = max(0, (after.year - anchor.year) * 12 + after.month - anchor.month)
        months -= months % interval
        candidate = add_months(anchor, months, preferred)
        if candidate <= after or candidate < anchor:
            candidate = add_months(anchor, months + interval, preferred)
        return candidate
    raise ValueError(f"Unknown recurrence kind: {kind}")


def rollover(task: dict, today: date) -> bool:
    """Reset once even when multiple cycles were missed; never duplicate a task."""
    if task.get("rule", {}).get("kind", "none") == "none":
        return False
    due = date.fromisoformat(task["next_reset"])
    if today < due:
        return False
    task["done"] = False
    task["next_reset"] = next_occurrence(task["rule"], today).isoformat()
    return True


def progress(tasks: list[dict]) -> tuple[int, int, int]:
    total = len(tasks)
    done = sum(bool(task.get("done")) for task in tasks)
    return done, total, round(done / total * 100) if total else 0


def new_widget(kind: str, index: int = 0) -> dict:
    colors = {"todo": "#E4EAE3", "note": "#F1E1E7", "agenda": "#E3E8F3", "photo": "#FFFFFF"}
    titles = {"todo": "我的待办", "note": "随手记", "agenda": "当天日程", "photo": "照片"}
    return {
        "id": uid(),
        "kind": kind,
        "title": titles[kind],
        "color": colors[kind],
        "opacity": 100 if kind == "photo" else 78,
        "blur": kind != "photo",
        "topmost": False,
        "locked": False,
        "visible": True,
        "deleted": False,
        "geometry": [80 + index * 44, 100 + index * 40, 350, 430],
        "tasks": [],
        "html": "",
        "photo": "",
        "events": [],
        "synced_at": "",
        "synced_day": "",
    }


class StoreError(Exception):
    """A persistence error that must be shown to the user."""


class Store:
    def __init__(self, directory: Path):
        self.directory = directory.resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.assets = self.directory / "images"
        self.assets.mkdir(exist_ok=True)
        self.path = self.directory / "state.json"
        self.backup = self.directory / "state.backup.json"
        self.data = {"version": 1, "widgets": [], "outlook": {"ics_url": ""}}
        self.recovered = False
        if self.path.exists():
            try:
                self.data = self._read(self.path)
            except (OSError, ValueError, TypeError, KeyError):
                try:
                    self.data = self._read(self.backup)
                    self.recovered = True
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    raise StoreError("数据文件无法读取，已保留原文件。请先备份后检查。") from exc

    @staticmethod
    def _read(path: Path) -> dict:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["version"] != 1 or not isinstance(data["widgets"], list):
            raise ValueError("Unsupported state")
        # Keep widgets intact while retiring the old account/app registration settings.
        settings = data.get("outlook", {})
        if not isinstance(settings, dict) or not isinstance(settings.get("ics_url", ""), str):
            raise ValueError("Invalid subscription settings")
        data["outlook"] = {"ics_url": settings.get("ics_url", "")}
        seen = set()
        for widget in data["widgets"]:
            if widget["kind"] not in ("todo", "note", "agenda", "photo") or widget["id"] in seen:
                raise ValueError("Invalid widget")
            seen.add(widget["id"])
            if len(widget["geometry"]) != 4:
                raise ValueError("Invalid geometry")
        return data

    def save(self) -> None:
        temp = self.path.with_suffix(".tmp")
        try:
            with temp.open("w", encoding="utf-8") as handle:
                json.dump(self.data, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            # Never replace a good backup with a corrupt primary after recovery.
            if self.path.exists() and not self.recovered:
                shutil.copy2(self.path, self.backup)
            os.replace(temp, self.path)
            self.recovered = False
        except OSError as exc:
            raise StoreError("保存失败；上一份已保存的数据仍保留。请检查空间和目录权限。") from exc

    def add(self, kind: str) -> dict:
        widget = new_widget(kind, len(self.data["widgets"]))
        self.data["widgets"].append(widget)
        return widget

    def snapshot(self) -> dict:
        return copy.deepcopy(self.data)
