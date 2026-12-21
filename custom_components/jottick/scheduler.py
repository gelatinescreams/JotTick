import logging
import re
import uuid
from datetime import datetime, timedelta

from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)

STORE_KEYS = {
    "reminders": ("jottick_reminder_update", "configs", "sensor.jottick_reminders"),
    "recurring": ("jottick_recurring_update", "configs", "sensor.jottick_recurring"),
    "scheduled_notes": ("jottick_scheduled_notes_update", "schedules", "sensor.jottick_scheduled_notes"),
    "user_devices": ("jottick_user_devices_update", "user_devices", "sensor.jottick_user_devices"),
    "aliases": ("jottick_aliases_update", "aliases", "sensor.jottick_reminder_aliases"),
}

LEGACY_AUTOMATIONS = {
    "reminders": "jottick_check_reminder_notifications",
    "recurring": "jottick_check_recurring_resets",
    "scheduled_notes": "jottick_process_scheduled_notes",
    "notification_actions": "jottick_handle_notification_actions",
}

INTERVALS = {
    "30 minutes": 30,
    "1 hour": 60,
    "2 hours": 120,
    "4 hours": 240,
    "8 hours": 480,
    "12 hours": 720,
    "Once a day": 1440,
}

DAY_OPTIONS = ("every_day", "weekdays", "weekends", "monthly", "monthly_last", "quarterly", "quarterly_last", "yearly")
_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)(:[0-5]\d)?$")
_SKIP_NOTIFY = {"notify", "persistent_notification", "send_message"}
PANEL_PATH = "/jottick"


def recurring_applies_on(config: dict, now) -> bool:
    days = config.get("days", "every_day") or "every_day"
    weekday = now.weekday()
    is_last_day = (now + timedelta(days=1)).day == 1
    try:
        monthly_day = int(config.get("monthly_day", 1) or 1)
        yearly_month = int(config.get("yearly_month", 1) or 1)
        yearly_day = int(config.get("yearly_day", 1) or 1)
    except (TypeError, ValueError):
        monthly_day, yearly_month, yearly_day = 1, 1, 1
    last_of_month = (now.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    monthly_day = min(monthly_day, last_of_month.day)
    if days == "weekdays":
        return weekday < 5
    if days == "weekends":
        return weekday >= 5
    if days == "monthly":
        return now.day == monthly_day
    if days == "monthly_last":
        return is_last_day
    if days == "quarterly":
        return now.month in (1, 4, 7, 10) and now.day == monthly_day
    if days == "quarterly_last":
        return now.month in (3, 6, 9, 12) and is_last_day
    if days == "yearly":
        return now.month == yearly_month and now.day == yearly_day
    if isinstance(days, str) and days.startswith("specific:"):
        wanted = {d.strip() for d in days[len("specific:"):].split(",")}
        return now.strftime("%a") in wanted
    return True


def normalize_time(value) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    match = _TIME_RE.match(text)
    if not match:
        raise ValueError(f"Invalid time {value}, expected HH:MM")
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def split_targets(value) -> list:
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        parts = value
    else:
        parts = str(value).split(",")
    result = []
    for part in parts:
        part = str(part).strip()
        if not part or part == "Nobody":
            continue
        if not part.startswith("notify."):
            part = f"notify.{part}"
        if part not in result:
            result.append(part)
    return result


def parse_last_sent(value):
    if value in (None, "", 0, "0"):
        return None
    if isinstance(value, (int, float)):
        return dt_util.utc_from_timestamp(float(value))
    text = str(value).strip()
    try:
        return dt_util.utc_from_timestamp(float(text))
    except ValueError:
        pass
    parsed = dt_util.parse_datetime(text)
    if parsed is None:
        try:
            parsed = datetime.strptime(text, "%Y-%m-%d %H:%M")
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
    return parsed


def markdown_to_text(text: str) -> str:
    lines = []
    for line in text.replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if stripped.startswith("```") or re.fullmatch(r"(-{3,}|\*{3,})", stripped):
            continue
        line = re.sub(r"^\s*#{1,6}\s+", "", line)
        line = re.sub(r"^\s*>\s?", "", line)
        line = re.sub(r"^\s*[-*+]\s+\[[xX]\]\s+", "☑ ", line)
        line = re.sub(r"^\s*[-*+]\s+\[ \]\s+", "☐ ", line)
        line = re.sub(r"^\s*[-*+]\s+", "• ", line)
        line = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r"\1 (\2)", line)
        line = re.sub(r"(\*\*|__|~~|`)", "", line)
        line = re.sub(r"(?<![\w*])\*([^*]+)\*(?!\w)", r"\1", line)
        lines.append(line)
    return "\n".join(lines).strip()


def flatten(items, prefix=""):
    for i, item in enumerate(items or []):
        path = f"{prefix}.{i}" if prefix else str(i)
        yield path, item
        yield from flatten(item.get("children") or [], path)


class JotTickScheduler:

    def __init__(self, hass: HomeAssistant, coordinator) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self._unsubs = []
        self._last_tick = None

    @property
    def data(self) -> dict:
        return self.coordinator._data

    def store(self, key: str) -> dict:
        value = self.data.get(key)
        if not isinstance(value, dict):
            value = {}
            self.data[key] = value
        return value

    async def async_start(self) -> None:
        for key, (event_type, field, _sensor) in STORE_KEYS.items():
            self._unsubs.append(
                self.hass.bus.async_listen(event_type, self._legacy_listener(key, field))
            )
        self._unsubs.append(
            self.hass.bus.async_listen("mobile_app_notification_action", self._notification_action)
        )
        self._unsubs.append(async_track_time_change(self.hass, self._tick, second=0))
        if self.hass.state is CoreState.running:
            await self._import_legacy()
        else:
            self._unsubs.append(
                self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, self._started)
            )

    def async_stop(self) -> None:
        while self._unsubs:
            unsub = self._unsubs.pop()
            try:
                unsub()
            except ValueError:
                pass

    async def _started(self, _event) -> None:
        await self._import_legacy()

    async def _import_legacy(self) -> None:
        imported = self.data.setdefault("legacy_imported", [])
        changed = False
        for key, (_event_type, field, sensor) in STORE_KEYS.items():
            if key in imported:
                continue
            state = self.hass.states.get(sensor)
            value = state.attributes.get(field) if state else None
            if isinstance(value, dict) and value and not self.store(key):
                self.data[key] = dict(value)
                _LOGGER.info("Imported %s %s from %s", len(value), key, sensor)
            imported.append(key)
            changed = True
        if self._pin_item_ids():
            changed = True
        if changed:
            await self.coordinator.async_save()
        for key in STORE_KEYS:
            self._publish(key)

    def _pin_item_ids(self) -> bool:
        changed = False
        for config in self.store("recurring").values():
            if not isinstance(config, dict) or config.get("item_id") or config.get("item_index") in (None, ""):
                continue
            item_type = str(config.get("type", ""))
            if not item_type.endswith("_item"):
                continue
            parent_id = config.get("parent_id")
            parent = self.coordinator._get_task(parent_id) if item_type.startswith("task") else self.coordinator._get_checklist(parent_id)
            if parent is None:
                continue
            try:
                siblings, idx = self.coordinator._get_item_by_index(parent["items"], str(config["item_index"]))
            except ValueError:
                continue
            if siblings[idx].get("id"):
                config["item_id"] = siblings[idx]["id"]
                changed = True
        return changed

    def _legacy_listener(self, key: str, field: str):
        @callback
        def listener(event) -> None:
            value = event.data.get(field)
            if not isinstance(value, dict):
                return
            if value == self.store(key):
                return
            self.data[key] = dict(value)
            self.hass.async_create_task(self.coordinator.async_save())

        return listener

    def _publish(self, key: str) -> None:
        event_type, field, _sensor = STORE_KEYS[key]
        self.hass.bus.async_fire(event_type, {field: dict(self.store(key))})

    async def _commit(self, *keys) -> None:
        await self.coordinator.async_save()
        for key in keys:
            self._publish(key)

    def legacy_active(self, name: str) -> bool:
        unique_id = LEGACY_AUTOMATIONS.get(name)
        if not unique_id:
            return False
        entity_id = er.async_get(self.hass).async_get_entity_id("automation", "automation", unique_id)
        if entity_id is None:
            return False
        state = self.hass.states.get(entity_id)
        return state is not None and state.state == "on"

    def notifiers(self) -> list:
        services = self.hass.services.async_services_for_domain("notify")
        names = sorted(n for n in services if n not in _SKIP_NOTIFY)
        result = []
        for name in names:
            label = name
            if name.startswith("mobile_app_"):
                label = name[len("mobile_app_"):].replace("_", " ").title()
            result.append({"service": f"notify.{name}", "name": label, "mobile": name.startswith("mobile_app_")})
        return result

    def _valid_targets(self, targets) -> list:
        services = self.hass.services.async_services_for_domain("notify")
        result = []
        for target in split_targets(targets):
            name = target.split(".", 1)[1]
            if name in services and name not in _SKIP_NOTIFY:
                result.append(target)
        return result

    async def _notify(self, targets, title: str, message: str, data: dict = None) -> int:
        sent = 0
        for target in self._valid_targets(targets):
            payload = {"title": title, "message": message or title}
            if data and target.startswith("notify.mobile_app_"):
                payload["data"] = data
            try:
                await self.hass.services.async_call("notify", target.split(".", 1)[1], payload, blocking=True)
                sent += 1
            except Exception as err:
                _LOGGER.warning("JotTick could not notify %s: %s", target, err)
        return sent

    def _validate_targets(self, targets) -> str:
        valid = self._valid_targets(targets)
        if not valid:
            raise ValueError("Pick at least one device that can receive notifications")
        return ",".join(valid)

    async def set_reminder(self, item_id: str, item_type: str, targets, interval: str = "1 hour", days: str = "every_day",
                           start: str = "08:00", end: str = "20:00", custom_title: str = "", custom_message: str = "") -> dict:
        if item_type not in ("checklist", "task"):
            raise ValueError("item_type must be checklist or task")
        self.coordinator._parent_collection(item_type, item_id)
        if interval not in INTERVALS:
            raise ValueError(f"interval must be one of {', '.join(INTERVALS)}")
        if days not in ("every_day", "weekdays", "weekends"):
            raise ValueError("days must be every_day, weekdays or weekends")
        start, end = normalize_time(start or "08:00"), normalize_time(end or "20:00")
        if start > end:
            raise ValueError("The start time must be before the end time")
        old = self.store("reminders").get(item_id, {})
        config = {
            "targets": self._validate_targets(targets),
            "interval": interval,
            "days": days,
            "start": start,
            "end": end,
            "type": item_type,
            "custom_title": custom_title or "",
            "custom_message": custom_message or "",
            "last_sent": old.get("last_sent", ""),
        }
        self.store("reminders")[item_id] = config
        await self._commit("reminders")
        return config

    async def remove_reminder(self, item_id: str) -> bool:
        if self.store("reminders").pop(item_id, None) is None:
            raise ValueError("No reminder for this item")
        await self._commit("reminders")
        return True

    async def set_recurring(self, item_type: str, parent_id: str, reset_times, days: str = "every_day",
                            item_id: str = None, monthly_day=1, yearly_month=1, yearly_day=1) -> dict:
        if item_type not in ("checklist", "task", "checklist_item", "task_item"):
            raise ValueError("item_type must be checklist, task, checklist_item or task_item")
        base_type = item_type.replace("_item", "")
        self.coordinator._parent_collection(base_type, parent_id)
        if isinstance(reset_times, str):
            reset_times = [t for t in reset_times.split(",") if t.strip()]
        times = sorted({normalize_time(t) for t in reset_times or []})
        if not times:
            raise ValueError("Add at least one reset time")
        if not (days in DAY_OPTIONS or (isinstance(days, str) and days.startswith("specific:"))):
            raise ValueError("Unknown repeat option")
        if days.startswith("specific:"):
            wanted = [d.strip() for d in days[len("specific:"):].split(",") if d.strip()]
            allowed = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}
            if not wanted or not set(wanted) <= allowed:
                raise ValueError("Pick at least one weekday")
        monthly_day, yearly_month, yearly_day = int(monthly_day or 1), int(yearly_month or 1), int(yearly_day or 1)
        if not 1 <= monthly_day <= 31 or not 1 <= yearly_month <= 12 or not 1 <= yearly_day <= 31:
            raise ValueError("Day or month out of range")
        config = {
            "type": item_type,
            "days": days,
            "reset_times": times,
            "monthly_day": monthly_day,
            "yearly_month": yearly_month,
            "yearly_day": yearly_day,
        }
        key = parent_id
        if item_type.endswith("_item"):
            if not item_id:
                raise ValueError("item_id is required for a single item")
            path = self.coordinator.resolve_item_path(base_type, parent_id, item_id)
            config.update({"parent_id": parent_id, "item_id": item_id, "item_index": path})
            key = f"{parent_id}:{item_id}"
            for old_key, old in list(self.store("recurring").items()):
                if old_key != key and old.get("parent_id") == parent_id and (old.get("item_id") == item_id or (not old.get("item_id") and old.get("item_index") == path)):
                    del self.store("recurring")[old_key]
        self.store("recurring")[key] = config
        await self._commit("recurring")
        return {"key": key, **config}

    async def remove_recurring(self, key: str) -> bool:
        if self.store("recurring").pop(key, None) is None:
            raise ValueError("No repeat setting with that key")
        await self._commit("recurring")
        return True

    async def schedule_note(self, note_id: str, targets, scheduled_time: str, auto_delete: bool = False,
                            title: str = None, message: str = None) -> dict:
        note = self.coordinator._get_note(note_id)
        if note is None:
            raise ValueError(f"Note {note_id} not found")
        when = dt_util.parse_datetime(str(scheduled_time))
        if when is None:
            raise ValueError("scheduled_time must be a date and time")
        if when.tzinfo is None:
            when = when.replace(tzinfo=dt_util.get_default_time_zone())
        if when < dt_util.now() - timedelta(minutes=1):
            raise ValueError("Pick a time in the future")
        schedule_id = f"{int(dt_util.utcnow().timestamp() * 1000)}_{uuid.uuid4().hex[:4]}"
        schedule = {
            "note_id": note_id,
            "title": title or note.get("title", "Note"),
            "message": message if message is not None else self._note_text(note),
            "targets": self._validate_targets(targets),
            "scheduled_time": when.isoformat(),
            "created": dt_util.now().isoformat(),
            "auto_delete": bool(auto_delete),
        }
        self.store("scheduled_notes")[schedule_id] = schedule
        await self._commit("scheduled_notes")
        return {"schedule_id": schedule_id, **schedule}

    async def cancel_scheduled_note(self, schedule_id: str) -> bool:
        if self.store("scheduled_notes").pop(schedule_id, None) is None:
            raise ValueError("No scheduled note with that ID")
        await self._commit("scheduled_notes")
        return True

    def _note_text(self, note: dict) -> str:
        from . import strip_markup

        content = note.get("content") or ""
        if content.startswith("<!--ENC:"):
            return "This note is locked. Open JotTick to read it."
        if content.startswith("<!--MD-->"):
            content = markdown_to_text(content[len("<!--MD-->"):])
        return strip_markup(content)[:1000]

    async def send_note(self, note_id: str, targets) -> dict:
        note = self.coordinator._get_note(note_id)
        if note is None:
            raise ValueError(f"Note {note_id} not found")
        sent = await self._notify(
            self._validate_targets(targets),
            note.get("title", "Note"),
            self._note_text(note),
            {"tag": f"jottick_note_{note_id}", "url": PANEL_PATH, "clickAction": PANEL_PATH},
        )
        if not sent:
            raise ValueError("The note could not be sent")
        return {"sent": sent}

    async def set_user_device(self, user_id: str, user_name: str, device: str) -> dict:
        devices = self._validate_targets(device)
        self.store("user_devices")[user_id] = {"name": user_name or user_id, "device": devices.split(",")[0]}
        await self._commit("user_devices")
        return self.store("user_devices")[user_id]

    async def remove_user_device(self, user_id: str) -> bool:
        if self.store("user_devices").pop(user_id, None) is None:
            raise ValueError("No device saved for that user")
        await self._commit("user_devices")
        return True

    async def set_aliases(self, names, device: str) -> dict:
        target = self._validate_targets(device).split(",")[0]
        if isinstance(names, str):
            names = names.split(",")
        cleaned = [str(n).strip().lower() for n in names or [] if str(n).strip()]
        if not cleaned:
            raise ValueError("Add at least one name")
        for name in cleaned:
            self.store("aliases")[name] = target
        await self._commit("aliases")
        return dict(self.store("aliases"))

    async def remove_aliases(self, device: str = None, name: str = None) -> bool:
        aliases = self.store("aliases")
        before = len(aliases)
        for key in list(aliases):
            if (name and key == name.strip().lower()) or (device and aliases[key] in split_targets(device)):
                del aliases[key]
        if len(aliases) == before:
            raise ValueError("No matching names")
        await self._commit("aliases")
        return True

    @callback
    def _notification_action(self, event) -> None:
        action = str(event.data.get("action") or "")
        if not action.startswith("JotTick_SNOOZE_") or self.legacy_active("notification_actions"):
            return
        item_id = action[len("JotTick_SNOOZE_"):]
        config = self.store("reminders").get(item_id)
        if config is None:
            return
        config["last_sent"] = dt_util.now().strftime("%Y-%m-%d %H:%M")
        self.hass.async_create_task(self._commit("reminders"))

    async def _tick(self, now) -> None:
        now = dt_util.as_local(now)
        minute_key = now.strftime("%Y-%m-%d %H:%M")
        if self._last_tick == minute_key:
            return
        self._last_tick = minute_key
        for name, runner in (
            ("recurring", self._run_recurring),
            ("scheduled_notes", self._run_scheduled_notes),
            ("reminders", self._run_reminders),
            ("overdue", self._run_overdue),
        ):
            if self.legacy_active(name):
                continue
            try:
                await runner(now)
            except Exception:
                _LOGGER.exception("JotTick %s check failed", name)

    async def run_now(self, now=None) -> None:
        self._last_tick = None
        await self._tick(now or dt_util.now())

    async def _run_recurring(self, now) -> None:
        hhmm = now.strftime("%H:%M")
        changed = False
        for key, config in list(self.store("recurring").items()):
            if not isinstance(config, dict):
                continue
            times = config.get("reset_times") or []
            if isinstance(times, str):
                times = times.split(",")
            if hhmm not in {t.strip()[:5] for t in times} or not recurring_applies_on(config, now):
                continue
            if self._reset(key, config):
                changed = True
        if changed:
            await self.coordinator.async_save()

    def _reset(self, key: str, config: dict) -> bool:
        from . import set_item_status

        item_type = config.get("type", "checklist")
        base = "task" if item_type.startswith("task") else "checklist"
        parent_id = config.get("parent_id") or key
        parent = self.coordinator._get_task(parent_id) if base == "task" else self.coordinator._get_checklist(parent_id)
        if parent is None:
            return False
        targets = []
        if item_type.endswith("_item"):
            path = None
            if config.get("item_id"):
                from . import find_item_path

                path = find_item_path(parent.get("items", []), config["item_id"])
            if path is None and config.get("item_index") is not None and not config.get("item_id"):
                path = str(config["item_index"])
            if path is None:
                return False
            try:
                siblings, idx = self.coordinator._get_item_by_index(parent["items"], path)
            except ValueError:
                return False
            targets = [siblings[idx]]
        else:
            targets = [item for _path, item in flatten(parent.get("items", []))]
        changed = False
        for item in targets:
            if base == "task":
                if item.get("status", "todo") != "todo":
                    set_item_status(item, "todo")
                    changed = True
            elif item.get("completed"):
                item["completed"] = False
                item.pop("completedAt", None)
                changed = True
        if changed:
            from . import now_iso

            parent["updatedAt"] = now_iso()
        return changed

    async def _run_scheduled_notes(self, now) -> None:
        due = []
        for schedule_id, sched in list(self.store("scheduled_notes").items()):
            when = dt_util.parse_datetime(str(sched.get("scheduled_time") or ""))
            if when is None:
                continue
            if when.tzinfo is None:
                when = when.replace(tzinfo=dt_util.get_default_time_zone())
            if when <= now:
                due.append((schedule_id, sched))
        if not due:
            return
        for schedule_id, sched in due:
            await self._notify(
                sched.get("targets"),
                sched.get("title") or "Reminder",
                sched.get("message") or "",
                {"tag": f"jottick_scheduled_{schedule_id}", "url": PANEL_PATH, "clickAction": PANEL_PATH},
            )
            self.store("scheduled_notes").pop(schedule_id, None)
            note_id = sched.get("note_id")
            if sched.get("auto_delete") and note_id and self.coordinator._get_note(note_id):
                await self.coordinator.delete_note(note_id)
        await self._commit("scheduled_notes")

    async def _run_reminders(self, now) -> None:
        if now.minute % 5:
            return
        current = now.strftime("%H:%M")
        weekday = now.weekday()
        sent_any = False
        for item_id, config in list(self.store("reminders").items()):
            if not isinstance(config, dict):
                continue
            days = config.get("days", "every_day")
            if days == "weekdays" and weekday >= 5:
                continue
            if days == "weekends" and weekday < 5:
                continue
            start, end = str(config.get("start") or "08:00")[:5], str(config.get("end") or "20:00")[:5]
            if not start <= current <= end:
                continue
            interval = INTERVALS.get(config.get("interval"), 60)
            last = parse_last_sent(config.get("last_sent"))
            if last is not None and (now - last) < timedelta(minutes=interval) - timedelta(seconds=30):
                continue
            item_type = config.get("type", "checklist")
            parent = self.coordinator._get_task(item_id) if item_type == "task" else self.coordinator._get_checklist(item_id)
            if parent is None:
                continue
            if item_type == "task":
                open_items = [i.get("text", "") for _p, i in flatten(parent.get("items")) if i.get("status") != "completed"]
            else:
                open_items = [i.get("text", "") for _p, i in flatten(parent.get("items")) if not i.get("completed")]
            if not open_items:
                continue
            title = config.get("custom_title") or parent.get("title") or "Reminder"
            message = config.get("custom_message") or "\n".join(f"• {t}" for t in open_items[:20])
            await self._notify(
                config.get("targets") or config.get("target"),
                title,
                message,
                {
                    "tag": f"jottick_{item_id}",
                    "url": PANEL_PATH,
                    "clickAction": PANEL_PATH,
                    "actions": [
                        {"action": "URI", "title": "Open", "uri": PANEL_PATH},
                        {"action": f"JotTick_SNOOZE_{item_id}", "title": "Snooze"},
                    ],
                },
            )
            config["last_sent"] = now.strftime("%Y-%m-%d %H:%M")
            sent_any = True
        if sent_any:
            await self._commit("reminders")

    def _targets_for_item(self, parent_id: str, item: dict) -> list:
        assigned = item.get("assigned_to")
        if assigned:
            puser = self.data.get("points_users", {}).get(assigned) or {}
            if puser.get("linked_device"):
                return split_targets(puser["linked_device"])
        reminder = self.store("reminders").get(parent_id)
        if reminder:
            return split_targets(reminder.get("targets") or reminder.get("target"))
        return []

    async def _run_overdue(self, now) -> None:
        today = now.strftime("%Y-%m-%d")
        changed = False
        for kind, collection in (("checklist", "checklists"), ("task", "tasks")):
            for parent in self.data.get(collection, []):
                for _path, item in flatten(parent.get("items")):
                    if not item.get("notifyOverdue") or not item.get("dueDate"):
                        continue
                    done = item.get("completed") if kind == "checklist" else item.get("status") == "completed"
                    if done or item.get("overdueNotified") == item.get("dueDate"):
                        continue
                    due_at = f"{item['dueDate']} {item.get('dueTime') or '23:59'}"
                    if now.strftime("%Y-%m-%d %H:%M") <= due_at[:16] and item["dueDate"] >= today:
                        continue
                    targets = self._targets_for_item(parent["id"], item)
                    item["overdueNotified"] = item["dueDate"]
                    changed = True
                    if targets:
                        await self._notify(
                            targets,
                            f"Overdue: {item.get('text', 'item')}",
                            f"{parent.get('title', '')} was due {item['dueDate']}" + (f" {item['dueTime']}" if item.get("dueTime") else ""),
                            {"tag": f"jottick_overdue_{item.get('id')}", "url": PANEL_PATH, "clickAction": PANEL_PATH},
                        )
        if changed:
            await self.coordinator.async_save()
