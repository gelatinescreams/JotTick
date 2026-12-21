from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from datetime import datetime, timedelta
import copy
import logging

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def service_device_info(entry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="JotTick",
        entry_type=DeviceEntryType.SERVICE,
    )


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


def today_local_str() -> str:
    return dt_util.now().strftime("%Y-%m-%d")


def local_date(iso_value) -> str:
    if not iso_value or not isinstance(iso_value, str):
        return ""
    parsed = dt_util.parse_datetime(iso_value)
    if parsed is None:
        return iso_value[:10]
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.UTC)
    return dt_util.as_local(parsed).strftime("%Y-%m-%d")


def flatten_items(items, prefix=""):
    result = []
    for i, item in enumerate(items):
        index_path = f"{prefix}{i}" if prefix == "" else f"{prefix}.{i}"
        flat_item = {k: v for k, v in item.items() if k != "children"}
        flat_item["index_path"] = index_path
        flat_item["child_count"] = len(item.get("children") or [])
        result.append(flat_item)
        if item.get("children"):
            result.extend(flatten_items(item["children"], index_path))
    return result


def count_items_recursive(items):
    count = 0
    for item in items:
        count += 1
        if item.get("children"):
            count += count_items_recursive(item["children"])
    return count


def count_completed_recursive(items):
    count = 0
    for item in items:
        if item.get("completed", False) or item.get("status") == "completed":
            count += 1
        if item.get("children"):
            count += count_completed_recursive(item["children"])
    return count


def get_items_with_due_dates(items, today_str=None):
    if today_str is None:
        today_str = today_local_str()

    result = []
    flat = flatten_items(items)
    for item in flat:
        due_date = item.get("dueDate")
        if due_date:
            if not isinstance(due_date, str):
                due_date = str(due_date)
            is_overdue = due_date < today_str
            is_completed = item.get("completed", False) or item.get("status") == "completed"
            result.append({
                "text": item.get("text", ""),
                "index_path": item.get("index_path"),
                "dueDate": due_date,
                "dueTime": item.get("dueTime"),
                "notifyOverdue": item.get("notifyOverdue", False),
                "isOverdue": is_overdue and not is_completed,
                "isCompleted": is_completed,
            })
    return result


def count_overdue_items(items, today_str=None):
    if today_str is None:
        today_str = today_local_str()

    count = 0
    for item in items:
        due_date = item.get("dueDate")
        if due_date is not None and not isinstance(due_date, str):
            due_date = str(due_date)
        is_completed = item.get("completed", False) or item.get("status") == "completed"
        if due_date and due_date < today_str and not is_completed:
            count += 1
        if item.get("children"):
            count += count_overdue_items(item["children"], today_str)
    return count


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data

    sensors = [
        JotTickSensor(coordinator, entry, "total_notes", "Total Notes", "mdi:note-text"),
        JotTickSensor(coordinator, entry, "total_checklists", "Total Checklists", "mdi:format-list-checks"),
        JotTickSensor(coordinator, entry, "total_items", "Total Items", "mdi:checkbox-marked"),
        JotTickSensor(coordinator, entry, "completed_items", "Completed Items", "mdi:check-all"),
        JotTickSensor(coordinator, entry, "pending_items", "Pending Items", "mdi:clock-outline"),
        JotTickSensor(coordinator, entry, "completion_rate", "Completion Rate", "mdi:percent"),
        JotTickSensor(coordinator, entry, "total_tasks", "Total Tasks", "mdi:clipboard-list"),
        JotTickSensor(coordinator, entry, "overdue_items", "Overdue Items", "mdi:alert-circle"),
        JotTickSensor(coordinator, entry, "imported_events", "Imported Events", "mdi:calendar-import"),
        JotTickCalendarEventsSensor(coordinator, entry, hass),
    ]

    async_add_entities(sensors)

    _remove_orphaned_entities(hass, entry, coordinator)
    _update_entities(hass, entry, coordinator, async_add_entities)

    def handle_update():
        _update_entities(hass, entry, coordinator, async_add_entities)
    
    entry.async_on_unload(coordinator.async_add_listener(handle_update))


_ITEM_PREFIXES = ("jottick_note_", "jottick_list_", "jottick_task_")


def _current_item_ids(coordinator):
    data = coordinator.data or {}
    ids = {f"note_{n['id']}" for n in data.get("notes", [])}
    ids.update({f"list_{c['id']}" for c in data.get("checklists", [])})
    ids.update({f"task_{t['id']}" for t in data.get("tasks", [])})
    return ids


def _remove_orphaned_entities(hass, entry, coordinator):
    registry = er.async_get(hass)
    current = {f"jottick_{i}" for i in _current_item_ids(coordinator)}
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg_entry.domain != "sensor":
            continue
        uid = reg_entry.unique_id
        if uid.startswith(_ITEM_PREFIXES) and uid not in current:
            registry.async_remove(reg_entry.entity_id)


def _update_entities(hass, entry, coordinator, async_add_entities):
    notes = coordinator.data.get("notes", [])
    checklists = coordinator.data.get("checklists", [])
    tasks = coordinator.data.get("tasks", [])

    current_ids = _current_item_ids(coordinator)
    tracked_ids = coordinator.tracked_item_ids

    removed_ids = tracked_ids - current_ids
    if removed_ids:
        registry = er.async_get(hass)
        for item_id in removed_ids:
            entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"jottick_{item_id}")
            if entity_id:
                registry.async_remove(entity_id)
        tracked_ids.difference_update(removed_ids)

    new_ids = current_ids - tracked_ids
    if new_ids:
        new_entities = []
        
        for note in notes:
            if f"note_{note['id']}" in new_ids:
                new_entities.append(JotTickNoteSensor(coordinator, entry, note['id'], note['title']))
        
        for checklist in checklists:
            if f"list_{checklist['id']}" in new_ids:
                new_entities.append(JotTickChecklistSensor(coordinator, entry, checklist['id'], checklist['title']))
        
        for task in tasks:
            if f"task_{task['id']}" in new_ids:
                new_entities.append(JotTickTaskSensor(coordinator, entry, task['id'], task['title']))
        
        if new_entities:
            async_add_entities(new_entities)
            tracked_ids.update(new_ids)


class JotTickSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"overdue_items", "sources"})

    def __init__(self, coordinator, entry, sensor_type, name, icon):
        super().__init__(coordinator)
        self._sensor_type = sensor_type
        self._attr_name = name
        self._attr_device_info = service_device_info(entry)
        self._attr_unique_id = f"jottick_{sensor_type}"
        self._attr_icon = icon
        self._attr_state_class = SensorStateClass.MEASUREMENT
        if sensor_type == "completion_rate":
            self._attr_native_unit_of_measurement = PERCENTAGE

    @property
    def native_value(self):
        notes = self.coordinator.data.get("notes", [])
        checklists = self.coordinator.data.get("checklists", [])
        tasks = self.coordinator.data.get("tasks", [])
        
        if self._sensor_type == "total_notes":
            return len(notes)
        elif self._sensor_type == "total_checklists":
            return len(checklists)
        elif self._sensor_type == "total_items":
            total = 0
            for checklist in checklists:
                total += count_items_recursive(checklist.get("items", []))
            return total
        elif self._sensor_type == "completed_items":
            completed = 0
            for checklist in checklists:
                completed += count_completed_recursive(checklist.get("items", []))
            return completed
        elif self._sensor_type == "pending_items":
            total = 0
            completed = 0
            for checklist in checklists:
                items = checklist.get("items", [])
                total += count_items_recursive(items)
                completed += count_completed_recursive(items)
            return total - completed
        elif self._sensor_type == "completion_rate":
            total = 0
            completed = 0
            for checklist in checklists:
                items = checklist.get("items", [])
                total += count_items_recursive(items)
                completed += count_completed_recursive(items)
            return round((completed / total * 100) if total > 0 else 0, 1)
        elif self._sensor_type == "total_tasks":
            return len(tasks)
        elif self._sensor_type == "overdue_items":
            today_str = today_local_str()
            overdue = 0
            for checklist in checklists:
                overdue += count_overdue_items(checklist.get("items", []), today_str)
            for task in tasks:
                overdue += count_overdue_items(task.get("items", []), today_str)
            return overdue
        elif self._sensor_type == "imported_events":
            return len(self.coordinator.data.get("imported_events", []))
        return 0

    @property
    def extra_state_attributes(self):
        if self._sensor_type == "overdue_items":
            today_str = today_local_str()
            overdue_list = []
            
            for checklist in self.coordinator.data.get("checklists", []):
                due_items = get_items_with_due_dates(checklist.get("items", []), today_str)
                for item in due_items:
                    if item["isOverdue"]:
                        overdue_list.append({
                            **item,
                            "parent_type": "list",
                            "parent_id": checklist["id"],
                            "parent_title": checklist.get("title", ""),
                        })
            
            for task in self.coordinator.data.get("tasks", []):
                due_items = get_items_with_due_dates(task.get("items", []), today_str)
                for item in due_items:
                    if item["isOverdue"]:
                        overdue_list.append({
                            **item,
                            "parent_type": "task",
                            "parent_id": task["id"],
                            "parent_title": task.get("title", ""),
                        })
            
            return {
                "overdue_items": overdue_list,
                "count": len(overdue_list),
            }
        
        elif self._sensor_type == "imported_events":
            return {
                "sources": self.coordinator.public_ical_sources(),
                "event_count": len(self.coordinator.data.get("imported_events", [])),
            }
        
        return None


class JotTickNoteSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"content", "images"})

    def __init__(self, coordinator, entry, note_id, title):
        super().__init__(coordinator)
        self.note_id = note_id
        self._title = title
        self._attr_device_info = service_device_info(entry)
        self._attr_unique_id = f"jottick_note_{note_id}"
        self._attr_icon = "mdi:note-text"

    @property
    def name(self):
        item = self._get_note()
        title = item.get("title") if item else None
        return f"Note: {title or self._title}"

    @property
    def native_value(self):
        note = self._get_note()
        return note['title'] if note else self._title

    @property
    def extra_state_attributes(self):
        note = self._get_note()
        if note:
            images = note.get("images", [])
            return {
                "note_id": self.note_id,
                "content": note.get("content", ""),
                "images": copy.deepcopy(images),
                "image_count": len(images),
                "has_images": len(images) > 0,
                "updated": note.get("updatedAt", ""),
                "created": note.get("createdAt", ""),
            }
        return {
            "note_id": self.note_id,
            "content": "",
            "images": [],
            "image_count": 0,
            "has_images": False,
        }

    @property
    def available(self):
        return self._get_note() is not None

    def _get_note(self):
        return self.coordinator._get_note(self.note_id)


class JotTickChecklistSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"items", "flat_items", "due_items"})

    def __init__(self, coordinator, entry, checklist_id, title):
        super().__init__(coordinator)
        self.checklist_id = checklist_id
        self._title = title
        self._attr_device_info = service_device_info(entry)
        self._attr_unique_id = f"jottick_list_{checklist_id}"
        self._attr_icon = "mdi:format-list-checks"

    @property
    def name(self):
        item = self._get_checklist()
        title = item.get("title") if item else None
        return f"List: {title or self._title}"

    @property
    def native_value(self):
        checklist = self._get_checklist()
        if checklist:
            items = checklist.get("items", [])
            completed = count_completed_recursive(items)
            total = count_items_recursive(items)
            return f"{completed}/{total}"
        return "0/0"

    @property
    def extra_state_attributes(self):
        checklist = self._get_checklist()
        if checklist:
            items = checklist.get("items", [])
            completed = count_completed_recursive(items)
            total = count_items_recursive(items)
            today_str = today_local_str()
            due_items = get_items_with_due_dates(items, today_str)
            overdue = count_overdue_items(items, today_str)
            
            return {
                "checklist_id": self.checklist_id,
                "title": checklist.get("title", self._title),
                "type": checklist.get("type", "simple"),
                "items": copy.deepcopy(items),
                "flat_items": copy.deepcopy(flatten_items(items)),
                "completed": completed,
                "total": total,
                "completion_rate": round((completed / total * 100) if total > 0 else 0, 1),
                "due_items": due_items,
                "overdue_count": overdue,
                "updated": checklist.get("updatedAt", ""),
                "created": checklist.get("createdAt", ""),
            }
        return {
            "checklist_id": self.checklist_id, 
            "title": self._title, 
            "items": [], 
            "flat_items": [],
            "due_items": [],
            "overdue_count": 0,
        }

    @property
    def available(self):
        return self._get_checklist() is not None

    def _get_checklist(self):
        return self.coordinator._get_checklist(self.checklist_id)


class JotTickTaskSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"items", "flat_items", "due_items", "statuses", "status_counts"})

    def __init__(self, coordinator, entry, task_id, title):
        super().__init__(coordinator)
        self.task_id = task_id
        self._title = title
        self._attr_device_info = service_device_info(entry)
        self._attr_unique_id = f"jottick_task_{task_id}"
        self._attr_icon = "mdi:clipboard-list"

    @property
    def name(self):
        item = self._get_task()
        title = item.get("title") if item else None
        return f"Task: {title or self._title}"

    @property
    def native_value(self):
        task = self._get_task()
        if task:
            items = task.get("items", [])
            completed = self._count_by_status(items, "completed")
            total = count_items_recursive(items)
            return f"{completed}/{total}"
        return "0/0"

    def _count_by_status(self, items, status):
        count = 0
        for item in items:
            if item.get("status") == status:
                count += 1
            if item.get("children"):
                count += self._count_by_status(item["children"], status)
        return count

    @property
    def extra_state_attributes(self):
        task = self._get_task()
        if task:
            items = task.get("items", [])
            raw_statuses = task.get("statuses", [])
            
            statuses = []
            for i, status in enumerate(raw_statuses):
                if isinstance(status, dict):
                    statuses.append({
                        "id": status.get("id"),
                        "name": status.get("label", status.get("id")),
                        "color": status.get("color"),
                        "order": status.get("order", i)
                    })
            
            if not statuses:
                statuses = [
                    {"id": "todo", "name": "To Do", "order": 0, "color": "#6b7280"},
                    {"id": "in_progress", "name": "In Progress", "order": 1, "color": "#3b82f6"},
                    {"id": "completed", "name": "Completed", "order": 2, "color": "#10b981"}
                ]
            
            status_counts = {s["id"]: self._count_by_status(items, s["id"]) for s in statuses}
            total = count_items_recursive(items)
            completed = self._count_by_status(items, "completed")
            today_str = today_local_str()
            due_items = get_items_with_due_dates(items, today_str)
            overdue = count_overdue_items(items, today_str)
            
            return {
                "task_id": self.task_id,
                "title": task.get("title", self._title),
                "items": copy.deepcopy(items),
                "flat_items": copy.deepcopy(flatten_items(items)),
                "statuses": statuses,
                "status_counts": status_counts,
                "todo": self._count_by_status(items, "todo"),
                "in_progress": self._count_by_status(items, "in_progress"),
                "completed": completed,
                "total": total,
                "completion_rate": round((completed / total * 100) if total > 0 else 0, 1),
                "due_items": due_items,
                "overdue_count": overdue,
                "updated": task.get("updatedAt", ""),
                "created": task.get("createdAt", ""),
            }
        return {
            "task_id": self.task_id,
            "title": self._title,
            "items": [],
            "flat_items": [],
            "statuses": [
                {"id": "todo", "name": "To Do", "order": 0, "color": "#6b7280"},
                {"id": "in_progress", "name": "In Progress", "order": 1, "color": "#3b82f6"},
                {"id": "completed", "name": "Completed", "order": 2, "color": "#10b981"}
            ],
            "due_items": [],
            "overdue_count": 0,
        }

    @property
    def available(self):
        return self._get_task() is not None

    def _get_task(self):
        return self.coordinator._get_task(self.task_id)


CALENDAR_SETTING_ENTITIES = [
    "input_datetime.jottick_calendar_selected_date",
    "sensor.jottick_recurring",
    "sensor.jottick_reminders",
    "sensor.jottick_scheduled_notes",
] + [
    f"input_boolean.jottick_calendar_show_{k}"
    for k in (
        "note_created", "note_edited", "note_reminders", "list_created", "list_edited",
        "task_created", "task_edited", "list_due", "task_due", "imported", "overdue", "completed",
    )
] + [
    f"input_text.jottick_calendar_color_{k}"
    for k in (
        "note_created", "note_edited", "note_reminder", "list_created", "list_edited", "list_due",
        "task_created", "task_edited", "task_due", "task_overdue", "completed", "imported",
    )
]


class JotTickCalendarEventsSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"events", "dates_with_events"})

    async def async_added_to_hass(self):
        await super().async_added_to_hass()

        @callback
        def _settings_changed(_event):
            self._cache = None
            self.async_write_ha_state()

        self.async_on_remove(
            async_track_state_change_event(self.hass, CALENDAR_SETTING_ENTITIES, _settings_changed)
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        self._cache = None
        super()._handle_coordinator_update()

    def _events(self) -> dict:
        if self._cache is None:
            self._cache = self._compute_all_events()
        return self._cache

    def __init__(self, coordinator, entry, hass):
        super().__init__(coordinator)
        self._hass = hass
        self._attr_name = "Calendar Events"
        self._attr_device_info = service_device_info(entry)
        self._attr_unique_id = "jottick_calendar_events"
        self._attr_icon = "mdi:calendar"
        self._cache = None
        self._colors = {
            'note_created': '#9CCAEB',
            'note_edited': '#6BA5D4',
            'note_reminder': '#F7A700',
            'list_created': '#99C66D',
            'list_edited': '#7AAD52',
            'list_due': '#10B981',
            'task_created': '#8B5CF6',
            'task_edited': '#7C3AED',
            'task_due': '#F9E900',
            'overdue': '#EF4444',
            'completed': '#6B7280',
            'recurring': '#22C55E',
            'reminder': '#F59E0B',
            'imported': '#8B5CF6',
        }

    @property
    def native_value(self):
        return sum(len(v) for v in self._events().values())

    def _window_center(self):
        state = self._hass.states.get("input_datetime.jottick_calendar_selected_date")
        if state and state.state not in ("unknown", "unavailable", ""):
            try:
                return datetime.strptime(state.state[:10], "%Y-%m-%d")
            except ValueError:
                pass
        return dt_util.now().replace(tzinfo=None)

    @property
    def extra_state_attributes(self):
        all_events = self._events()
        today_str = today_local_str()
        center = self._window_center()

        first = (center.replace(day=1) - timedelta(days=1)).replace(day=1)
        month = center.month + 2
        year = center.year + (month - 1) // 12
        month = (month - 1) % 12 + 1
        last = datetime(year, month, 1) - timedelta(days=1)

        start_str = first.strftime("%Y-%m-%d")
        end_str = last.strftime("%Y-%m-%d")

        filtered_events = {
            date: evts for date, evts in all_events.items()
            if start_str <= date <= end_str
        }

        return {
            "events": filtered_events,
            "dates_with_events": list(filtered_events.keys()),
            "today": today_str,
            "window_start": start_str,
            "window_end": end_str,
            "total_events": sum(len(v) for v in all_events.values()),
        }

    def _get_color(self, color_input_entity: str, default_key: str) -> str:
        try:
            state = self._hass.states.get(color_input_entity)
            if state and state.state and state.state not in ('unknown', 'unavailable'):
                return state.state
        except Exception:
            pass
        return self._colors.get(default_key, '#666666')

    def _get_toggle(self, toggle_entity: str, default: bool = True) -> bool:
        try:
            state = self._hass.states.get(toggle_entity)
            if state:
                return state.state == 'on'
        except Exception:
            pass
        return default

    def _add_event(self, events: dict, date: str, event: dict):
        if not date:
            return
        if date not in events:
            events[date] = []
        events[date].append(event)

    def _compute_all_events(self) -> dict:
        events = {}
        today_str = today_local_str()
        show_note_created = self._get_toggle('input_boolean.jottick_calendar_show_note_created', True)
        show_note_edited = self._get_toggle('input_boolean.jottick_calendar_show_note_edited', True)
        show_note_reminders = self._get_toggle('input_boolean.jottick_calendar_show_note_reminders', True)
        show_list_created = self._get_toggle('input_boolean.jottick_calendar_show_list_created', True)
        show_list_edited = self._get_toggle('input_boolean.jottick_calendar_show_list_edited', True)
        show_task_created = self._get_toggle('input_boolean.jottick_calendar_show_task_created', True)
        show_task_edited = self._get_toggle('input_boolean.jottick_calendar_show_task_edited', True)
        show_list_due = self._get_toggle('input_boolean.jottick_calendar_show_list_due', True)
        show_task_due = self._get_toggle('input_boolean.jottick_calendar_show_task_due', True)
        show_imported = self._get_toggle('input_boolean.jottick_calendar_show_imported', True)
        show_overdue = self._get_toggle('input_boolean.jottick_calendar_show_overdue', True)
        show_completed = self._get_toggle('input_boolean.jottick_calendar_show_completed', False)
        color_note_created = self._get_color('input_text.jottick_calendar_color_note_created', 'note_created')
        color_note_edited = self._get_color('input_text.jottick_calendar_color_note_edited', 'note_edited')
        color_note_reminder = self._get_color('input_text.jottick_calendar_color_note_reminder', 'note_reminder')
        color_list_created = self._get_color('input_text.jottick_calendar_color_list_created', 'list_created')
        color_list_edited = self._get_color('input_text.jottick_calendar_color_list_edited', 'list_edited')
        color_list_due = self._get_color('input_text.jottick_calendar_color_list_due', 'list_due')
        color_task_created = self._get_color('input_text.jottick_calendar_color_task_created', 'task_created')
        color_task_edited = self._get_color('input_text.jottick_calendar_color_task_edited', 'task_edited')
        color_task_due = self._get_color('input_text.jottick_calendar_color_task_due', 'task_due')
        color_overdue = self._get_color('input_text.jottick_calendar_color_task_overdue', 'overdue')
        color_completed = self._get_color('input_text.jottick_calendar_color_completed', 'completed')
        color_recurring = self._colors['recurring']
        color_reminder = self._colors['reminder']
        color_imported = self._get_color('input_text.jottick_calendar_color_imported', 'imported')
        notes = self.coordinator.data.get("notes", [])
        for note in notes:
            note_id = note.get("id", "")
            note_title = note.get("title", "Untitled Note")
            created = note.get("createdAt", "")
            updated = note.get("updatedAt", "")
            if show_note_created and created:
                cdate = local_date(created)
                self._add_event(events, cdate, {
                    'type': 'note_created',
                    'color': color_note_created,
                    'title': note_title,
                    'date': cdate,
                    'item_id': note_id,
                    'item_type': 'note'
                })
            if show_note_edited and updated and created and local_date(updated) != local_date(created):
                udate = local_date(updated)
                self._add_event(events, udate, {
                    'type': 'note_edited',
                    'color': color_note_edited,
                    'title': note_title,
                    'date': udate,
                    'item_id': note_id,
                    'item_type': 'note'
                })
        if show_note_reminders:
            try:
                sched_sensor = self._hass.states.get('sensor.jottick_scheduled_notes')
                if sched_sensor and sched_sensor.attributes:
                    scheduled_notes = sched_sensor.attributes.get('schedules', {})
                    if isinstance(scheduled_notes, dict):
                        for sched_id, sched in scheduled_notes.items():
                            sched_time = sched.get('scheduled_time', '')
                            if sched_time and 'T' in sched_time:
                                sched_date = sched_time[:10]
                                sched_time_only = sched_time[11:16] if len(sched_time) > 11 else ''
                                parsed = dt_util.parse_datetime(sched_time)
                                if parsed is not None and parsed.tzinfo is not None:
                                    local_dt = dt_util.as_local(parsed)
                                    sched_date = local_dt.strftime("%Y-%m-%d")
                                    sched_time_only = local_dt.strftime("%H:%M")
                                note_id = sched.get('note_id', '')
                                note_title = 'Scheduled Note'
                                for n in notes:
                                    if n.get('id') == note_id:
                                        note_title = n.get('title', note_title)
                                        break
                                self._add_event(events, sched_date, {
                                    'type': 'note_reminder',
                                    'color': color_note_reminder,
                                    'title': note_title,
                                    'date': sched_date,
                                    'time': sched_time_only,
                                    'item_id': note_id,
                                    'item_type': 'note'
                                })
            except Exception as e:
                _LOGGER.debug("Error getting scheduled notes: %s", e)
        checklists = self.coordinator.data.get("checklists", [])
        for checklist in checklists:
            list_id = checklist.get("id", "")
            list_title = checklist.get("title", "Untitled List")
            created = checklist.get("createdAt", "")
            updated = checklist.get("updatedAt", "")
            items = checklist.get("items", [])
            if show_list_created and created:
                cdate = local_date(created)
                self._add_event(events, cdate, {
                    'type': 'list_created',
                    'color': color_list_created,
                    'title': list_title,
                    'date': cdate,
                    'item_id': list_id,
                    'item_type': 'list'
                })
            if show_list_edited and updated and created and local_date(updated) != local_date(created):
                udate = local_date(updated)
                self._add_event(events, udate, {
                    'type': 'list_edited',
                    'color': color_list_edited,
                    'title': list_title + ' (edited)',
                    'date': udate,
                    'item_id': list_id,
                    'item_type': 'list'
                })
            if show_list_due:
                due_items = get_items_with_due_dates(items, today_str)
                for item in due_items:
                    ddate = item.get('dueDate', '')
                    if ddate:
                        is_overdue = item.get('isOverdue', False)
                        is_completed = item.get('isCompleted', False)
                        if is_completed and not show_completed:
                            continue
                        if is_overdue and not is_completed and not show_overdue:
                            continue
                        if is_completed:
                            evt_type = 'list_completed'
                            evt_color = color_completed
                        elif is_overdue:
                            evt_type = 'list_overdue'
                            evt_color = color_overdue
                        else:
                            evt_type = 'list_due'
                            evt_color = color_list_due
                        status_icon = '' if is_completed else ('' if is_overdue else '')
                        self._add_event(events, ddate, {
                            'type': evt_type,
                            'color': evt_color,
                            'title': status_icon + item.get('text', ''),
                            'time': item.get('dueTime', ''),
                            'date': ddate,
                            'parent_title': list_title,
                            'item_id': list_id,
                            'item_type': 'list',
                            'is_completed': is_completed
                        })
        tasks = self.coordinator.data.get("tasks", [])
        for task in tasks:
            task_id = task.get("id", "")
            task_title = task.get("title", "Untitled Task")
            created = task.get("createdAt", "")
            updated = task.get("updatedAt", "")
            items = task.get("items", [])
            if show_task_created and created:
                cdate = local_date(created)
                self._add_event(events, cdate, {
                    'type': 'task_created',
                    'color': color_task_created,
                    'title': task_title,
                    'date': cdate,
                    'item_id': task_id,
                    'item_type': 'task'
                })
            if show_task_edited and updated and created and local_date(updated) != local_date(created):
                udate = local_date(updated)
                self._add_event(events, udate, {
                    'type': 'task_edited',
                    'color': color_task_edited,
                    'title': task_title + ' (edited)',
                    'date': udate,
                    'item_id': task_id,
                    'item_type': 'task'
                })
            if show_task_due:
                due_items = get_items_with_due_dates(items, today_str)
                for item in due_items:
                    ddate = item.get('dueDate', '')
                    if ddate:
                        is_overdue = item.get('isOverdue', False)
                        is_completed = item.get('isCompleted', False)
                        if is_completed and not show_completed:
                            continue
                        if is_overdue and not is_completed and not show_overdue:
                            continue
                        if is_completed:
                            evt_type = 'task_completed'
                            evt_color = color_completed
                        elif is_overdue:
                            evt_type = 'task_overdue'
                            evt_color = color_overdue
                        else:
                            evt_type = 'task_due'
                            evt_color = color_task_due
                        status_icon = '' if is_completed else ('' if is_overdue else '')
                        self._add_event(events, ddate, {
                            'type': evt_type,
                            'color': evt_color,
                            'title': status_icon + item.get('text', ''),
                            'time': item.get('dueTime', ''),
                            'date': ddate,
                            'parent_title': task_title,
                            'item_id': task_id,
                            'item_type': 'task',
                            'is_completed': is_completed
                        })
        try:
            rec_sensor = self._hass.states.get('sensor.jottick_recurring')
            if rec_sensor and rec_sensor.attributes:
                recurring_configs = rec_sensor.attributes.get('configs', {})
                if isinstance(recurring_configs, dict):
                    for item_id, config in recurring_configs.items():
                        if not isinstance(config, dict):
                            continue
                        reset_times = config.get('reset_times', [])
                        applies_today = recurring_applies_on(config, dt_util.now())
                        if applies_today and reset_times:
                            item_title = 'Recurring Reset'
                            for c in checklists:
                                if c.get('id') == item_id:
                                    item_title = c.get('title', item_title)
                                    break
                            else:
                                for t in tasks:
                                    if t.get('id') == item_id:
                                        item_title = t.get('title', item_title)
                                        break
                            times_str = ', '.join(reset_times) if isinstance(reset_times, list) else str(reset_times)
                            self._add_event(events, today_str, {
                                'type': 'recurring',
                                'color': color_recurring,
                                'title': item_title,
                                'date': today_str,
                                'time': times_str,
                                'item_id': item_id,
                                'description': 'Resets: ' + times_str
                            })
        except Exception as e:
            _LOGGER.debug("Error getting recurring configs: %s", e)
        try:
            rem_sensor = self._hass.states.get('sensor.jottick_reminders')
            if rem_sensor and rem_sensor.attributes:
                reminder_configs = rem_sensor.attributes.get('configs', {})
                if isinstance(reminder_configs, dict):
                    today_dow = dt_util.now().weekday()
                    is_weekday = today_dow < 5
                    is_weekend = today_dow >= 5
                    for item_id, config in reminder_configs.items():
                        days_setting = config.get('days', 'weekdays')
                        applies_today = (
                            days_setting == 'every_day' or
                            (days_setting == 'weekdays' and is_weekday) or
                            (days_setting == 'weekends' and is_weekend)
                        )
                        if applies_today:
                            item_title = 'Reminder'
                            for c in checklists:
                                if c.get('id') == item_id:
                                    item_title = c.get('title', item_title)
                                    break
                            else:
                                for t in tasks:
                                    if t.get('id') == item_id:
                                        item_title = t.get('title', item_title)
                                        break
                            interval = config.get('interval', '1 hour')
                            start_time = config.get('start', '09:00')
                            end_time = config.get('end', '21:00')
                            self._add_event(events, today_str, {
                                'type': 'reminder',
                                'color': color_reminder,
                                'title': item_title,
                                'date': today_str,
                                'time': start_time + '-' + end_time,
                                'item_id': item_id,
                                'description': 'Every ' + interval
                            })
        except Exception as e:
            _LOGGER.debug("Error getting reminder configs: %s", e)
        if show_imported:
            imported_events = self.coordinator.data.get("imported_events", [])
            for evt in imported_events:
                evt_date = evt.get('date', '')
                if evt_date:
                    self._add_event(events, evt_date, {
                        'type': 'imported',
                        'color': color_imported,
                        'title': evt.get('title', 'Imported Event'),
                        'date': evt_date,
                        'time': evt.get('time', ''),
                        'location': evt.get('location', ''),
                        'item_type': 'imported',
                        'item_id': evt.get('id', '')
                    })
        return events
