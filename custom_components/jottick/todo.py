import datetime as dt

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .sensor import service_device_info

PREFIX = "jottick_todo_"


def _walk(items, prefix="", parent_text=None):
    for i, item in enumerate(items or []):
        path = f"{prefix}.{i}" if prefix else str(i)
        yield path, item, parent_text
        yield from _walk(item.get("children") or [], path, item.get("text", ""))


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    tracked: set = set()
    registry = er.async_get(hass)
    current = {c["id"] for c in coordinator._data.get("checklists", [])}
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg_entry.domain == "todo" and reg_entry.unique_id.startswith(PREFIX):
            if reg_entry.unique_id[len(PREFIX):] not in current:
                registry.async_remove(reg_entry.entity_id)

    @callback
    def sync() -> None:
        ids = {c["id"]: c for c in coordinator._data.get("checklists", [])}
        removed = tracked - set(ids)
        for checklist_id in removed:
            entity_id = registry.async_get_entity_id("todo", DOMAIN, f"{PREFIX}{checklist_id}")
            if entity_id:
                registry.async_remove(entity_id)
        tracked.difference_update(removed)
        new = [JotTickTodoList(coordinator, entry, c["id"], c.get("title", "List")) for cid, c in ids.items() if cid not in tracked]
        if new:
            tracked.update(e.checklist_id for e in new)
            async_add_entities(new)

    sync()
    entry.async_on_unload(coordinator.async_add_listener(sync))


class JotTickTodoList(CoordinatorEntity, TodoListEntity):
    _attr_has_entity_name = True
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
        | TodoListEntityFeature.MOVE_TODO_ITEM
        | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM
        | TodoListEntityFeature.SET_DUE_DATETIME_ON_ITEM
    )

    def __init__(self, coordinator, entry, checklist_id: str, title: str) -> None:
        super().__init__(coordinator)
        self.checklist_id = checklist_id
        self._title = title
        self._attr_unique_id = f"{PREFIX}{checklist_id}"
        self._attr_device_info = service_device_info(entry)
        self._attr_icon = "mdi:format-list-checks"

    @property
    def name(self):
        checklist = self._checklist()
        return f"To do: {(checklist or {}).get('title') or self._title}"

    @property
    def available(self) -> bool:
        return self._checklist() is not None

    def _checklist(self):
        return self.coordinator._get_checklist(self.checklist_id)

    @property
    def todo_items(self):
        checklist = self._checklist()
        if checklist is None:
            return []
        result = []
        for _path, item, parent_text in _walk(checklist.get("items")):
            due = None
            if item.get("dueDate"):
                try:
                    day = dt.date.fromisoformat(item["dueDate"][:10])
                    if item.get("dueTime"):
                        hour, minute = (int(x) for x in item["dueTime"][:5].split(":"))
                        due = dt.datetime.combine(day, dt.time(hour, minute), tzinfo=dt_util.get_default_time_zone())
                    else:
                        due = day
                except ValueError:
                    due = None
            completed_at = None
            if item.get("completedAt"):
                parsed = dt_util.parse_datetime(item["completedAt"].replace("Z", "+00:00"))
                completed_at = parsed
            result.append(
                TodoItem(
                    summary=item.get("text", ""),
                    uid=item.get("id"),
                    status=TodoItemStatus.COMPLETED if item.get("completed") else TodoItemStatus.NEEDS_ACTION,
                    due=due,
                    description=f"Under: {parent_text}" if parent_text else None,
                    completed=completed_at,
                )
            )
        return result

    def _path(self, uid: str) -> str:
        return self.coordinator.resolve_item_path("checklist", self.checklist_id, uid)

    def _caller(self):
        from . import _caller_points_user

        context = self._context
        return _caller_points_user(self.coordinator, context.user_id if context else None)

    @staticmethod
    def _due_parts(due):
        if due is None:
            return None, None
        if isinstance(due, dt.datetime):
            local = dt_util.as_local(due)
            return local.strftime("%Y-%m-%d"), local.strftime("%H:%M")
        return due.isoformat(), None

    async def async_create_todo_item(self, item: TodoItem) -> None:
        due_date, due_time = self._due_parts(item.due)
        await self.coordinator.add_checklist_item(
            self.checklist_id, item.summary or "", due_date=due_date, due_time=due_time
        )

    async def async_update_todo_item(self, item: TodoItem) -> None:
        path = self._path(item.uid)
        checklist = self._checklist()
        siblings, idx = self.coordinator._get_item_by_index(checklist["items"], path)
        current = siblings[idx]
        if item.summary is not None and item.summary != current.get("text"):
            await self.coordinator.update_checklist_item(self.checklist_id, path, text=item.summary)
        want_done = item.status == TodoItemStatus.COMPLETED
        if want_done and not current.get("completed"):
            await self.coordinator.check_item(self.checklist_id, path, user_id=self._caller())
        elif not want_done and current.get("completed"):
            await self.coordinator.uncheck_item(self.checklist_id, path)
        due_date, due_time = self._due_parts(item.due)
        if due_date and (due_date != current.get("dueDate") or due_time != current.get("dueTime")):
            await self.coordinator.set_checklist_item_due_date(
                self.checklist_id, path, due_date, due_time, current.get("notifyOverdue", False)
            )
        elif not due_date and current.get("dueDate"):
            await self.coordinator.clear_checklist_item_due_date(self.checklist_id, path)

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        paths = [self._path(uid) for uid in uids]
        paths.sort(key=lambda p: [int(x) for x in p.split(".")], reverse=True)
        for path in paths:
            await self.coordinator.delete_checklist_item(self.checklist_id, path)

    async def async_move_todo_item(self, uid: str, previous_uid: str | None = None) -> None:
        await self.coordinator.move_item("checklist", self.checklist_id, uid, previous_uid)
