"""Read-only Microsoft Graph access with a Windows DPAPI-protected token cache."""

from __future__ import annotations

import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

import msal
import requests
from msal_extensions import FilePersistenceWithDataProtection, PersistedTokenCache

SCOPES = ["Calendars.ReadBasic"]
GRAPH = "https://graph.microsoft.com/v1.0"


class ConnectionRequired(Exception):
    pass


def graph_time(value: dict) -> datetime:
    text = value["dateTime"]
    # Graph sometimes uses seven fractional digits; Python accepts microseconds.
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        zone = value.get("timeZone", "UTC")
        if zone in ("UTC", "Etc/UTC"):
            moment = moment.replace(tzinfo=timezone.utc)
        else:
            moment = moment.replace(tzinfo=ZoneInfo(zone))
    return moment.astimezone()


def normalize_event(event: dict, today: date) -> dict | None:
    if event.get("isCancelled"):
        return None
    start, end = graph_time(event["start"]), graph_time(event["end"])
    # All-day end dates are exclusive, including events spanning several days.
    if event.get("isAllDay"):
        if not start.date() <= today < end.date():
            return None
    elif end.date() < today or start.date() > today:
        return None
    elif end.date() == today and end.time() == time.min:
        return None
    return {
        "id": event["id"],
        "title": event.get("subject") or "（无标题）",
        "location": event.get("location", {}).get("displayName", ""),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "all_day": bool(event.get("isAllDay")),
    }


class Outlook:
    def __init__(self, directory: Path, client_id: str):
        if not client_id:
            raise ConnectionRequired("请先在 Outlook 设置中填写应用 ID 并连接账户。")
        if sys.platform != "win32":
            raise ConnectionRequired("此版本的加密登录存储仅支持 Windows。")
        cache = PersistedTokenCache(
            FilePersistenceWithDataProtection(str(directory / "tokens.bin"))
        )
        self.app = msal.PublicClientApplication(
            client_id,
            authority="https://login.microsoftonline.com/common",
            token_cache=cache,
            timeout=20,
        )

    def disconnect(self):
        for account in self.app.get_accounts():
            self.app.remove_account(account)

    def begin_login(self) -> dict:
        flow = self.app.initiate_device_flow(scopes=SCOPES)
        if "user_code" not in flow:
            raise ConnectionRequired("无法开始微软登录，请检查应用 ID、网络及公共客户端设置。")
        return flow

    def finish_login(self, flow: dict):
        result = self.app.acquire_token_by_device_flow(flow)
        if "access_token" not in result:
            raise ConnectionRequired("登录尚未完成或授权已取消，请重新连接。")

    def token(self) -> str:
        accounts = self.app.get_accounts()
        result = self.app.acquire_token_silent(SCOPES, account=accounts[0]) if accounts else None
        if not result or "access_token" not in result:
            raise ConnectionRequired("请连接 Outlook；已有登录可能已过期。")
        return result["access_token"]

    def _get_all(self, path: str, params: dict | None = None) -> list[dict]:
        headers = {"Authorization": f"Bearer {self.token()}", "Prefer": 'outlook.timezone="UTC"'}
        url, items = GRAPH + path, []
        while url:
            # Never forward an access token to a different host via a nextLink.
            parsed = urlparse(url)
            if parsed.scheme != "https" or parsed.netloc != "graph.microsoft.com":
                raise ConnectionRequired("微软服务返回了无效的分页地址。")
            response = requests.get(
                url, params=params, headers=headers, timeout=25, allow_redirects=False
            )
            if response.status_code in (401, 403):
                raise ConnectionRequired("日历读取未获授权，请检查权限或重新连接。")
            response.raise_for_status()
            data = response.json()
            items.extend(data.get("value", []))
            url, params = data.get("@odata.nextLink"), None
        return items

    def calendars(self) -> list[dict]:
        return self._get_all("/me/calendars", {"$select": "id,name"})

    def today(self, calendar_id: str = "", today: date | None = None) -> list[dict]:
        today = today or date.today()
        # astimezone() on each naive midnight preserves DST changes across days.
        start = datetime.combine(today, time.min).astimezone()
        end = datetime.combine(today + timedelta(days=1), time.min).astimezone()
        path = (
            f"/me/calendars/{quote(calendar_id, safe='')}/calendarView"
            if calendar_id
            else "/me/calendarView"
        )
        raw = self._get_all(
            path,
            {
                "startDateTime": start.isoformat(),
                "endDateTime": end.isoformat(),
                "$select": "id,subject,start,end,location,isAllDay,isCancelled",
                "$top": "100",
            },
        )
        events = [item for event in raw if (item := normalize_event(event, today)) is not None]
        return sorted(events, key=lambda event: (not event["all_day"], event["start"]))
