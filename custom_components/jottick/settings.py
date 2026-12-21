import logging
import re

from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event

_LOGGER = logging.getLogger(__name__)

CALENDAR_TYPES = {
    "note_created": ("note_created", "note_created", "#9CCAEB", True),
    "note_edited": ("note_edited", "note_edited", "#6BA5D4", True),
    "note_reminder": ("note_reminders", "note_reminder", "#F7A700", True),
    "list_created": ("list_created", "list_created", "#99C66D", True),
    "list_edited": ("list_edited", "list_edited", "#7AAD52", True),
    "list_due": ("list_due", "list_due", "#10B981", True),
    "task_created": ("task_created", "task_created", "#8B5CF6", True),
    "task_edited": ("task_edited", "task_edited", "#7C3AED", True),
    "task_due": ("task_due", "task_due", "#F9E900", True),
    "overdue": ("overdue", "task_overdue", "#EF4444", True),
    "completed": ("completed", "completed", "#6B7280", False),
    "imported": ("imported", "imported", "#8B5CF6", True),
}

SETTINGS = {
    "points_enabled": ("input_boolean.jottick_points_enabled", "bool", True),
    "points_show_on_lists": ("input_boolean.jottick_points_show_on_lists", "bool", True),
    "points_show_on_tasks": ("input_boolean.jottick_points_show_on_tasks", "bool", True),
    "points_allow_self_claim": ("input_boolean.jottick_points_allow_self_claim", "bool", True),
    "points_show_leaderboard": ("input_boolean.jottick_points_show_leaderboard", "bool", True),
    "points_show_history": ("input_boolean.jottick_points_show_history", "bool", True),
    "points_default_list_item": ("input_number.jottick_points_default_list_item", "int", 0),
    "points_default_task_item": ("input_number.jottick_points_default_task_item", "int", 0),
    "calendar_week_start": ("input_select.jottick_calendar_week_start", "week", "sunday"),
}
for _key, (_show, _color, _default_color, _default_show) in CALENDAR_TYPES.items():
    SETTINGS[f"calendar_show_{_key}"] = (f"input_boolean.jottick_calendar_show_{_show}", "bool", _default_show)
    SETTINGS[f"calendar_color_{_key}"] = (f"input_text.jottick_calendar_color_{_color}", "color", _default_color)

ENTITY_TO_KEY = {entity: key for key, (entity, _kind, _default) in SETTINGS.items()}
POINTS_KEYS = {k for k in SETTINGS if k.startswith("points_")}
_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _parse(kind: str, value):
    if kind == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in ("on", "true", "1", "yes"):
            return True
        if isinstance(value, str) and value.lower() in ("off", "false", "0", "no"):
            return False
        if isinstance(value, (int, float)):
            return bool(value)
        raise ValueError("expected on or off")
    if kind == "int":
        number = int(float(value))
        if not 0 <= number <= 100000:
            raise ValueError("expected 0 to 100000")
        return number
    if kind == "week":
        text = str(value).strip().lower()
        if text not in ("sunday", "monday"):
            raise ValueError("expected sunday or monday")
        return text
    if kind == "color":
        text = str(value).strip()
        if not _COLOR_RE.match(text):
            raise ValueError("expected a color like #3b82f6")
        return text.upper()
    raise ValueError("unknown setting")


class JotTickSettings:

    def __init__(self, hass: HomeAssistant, coordinator) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self._unsubs = []

    @property
    def store(self) -> dict:
        value = self.coordinator._data.get("settings")
        if not isinstance(value, dict):
            value = {}
            self.coordinator._data["settings"] = value
        return value

    def get(self, key: str):
        entity_id, kind, default = SETTINGS[key]
        if key in self.store:
            return self.store[key]
        state = self.hass.states.get(entity_id)
        if state is not None and state.state not in ("unknown", "unavailable", ""):
            try:
                return _parse(kind, state.state)
            except (TypeError, ValueError):
                pass
        return default

    def get_by_entity(self, entity_id: str, default=None):
        key = ENTITY_TO_KEY.get(entity_id)
        if key is None:
            state = self.hass.states.get(entity_id)
            return state.state if state else default
        return self.get(key)

    def all(self) -> dict:
        return {key: self.get(key) for key in SETTINGS}

    async def async_start(self) -> None:
        self._unsubs.append(
            async_track_state_change_event(self.hass, list(ENTITY_TO_KEY), self._helper_changed)
        )
        if self.hass.state is CoreState.running:
            await self._import_helpers()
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
        await self._import_helpers()

    async def _import_helpers(self) -> None:
        changed = False
        for key, (entity_id, kind, _default) in SETTINGS.items():
            if key in self.store:
                continue
            state = self.hass.states.get(entity_id)
            if state is None or state.state in ("unknown", "unavailable", ""):
                continue
            try:
                self.store[key] = _parse(kind, state.state)
                changed = True
            except (TypeError, ValueError):
                continue
        if changed:
            await self.coordinator.async_save()

    @callback
    def _helper_changed(self, event) -> None:
        new = event.data.get("new_state")
        key = ENTITY_TO_KEY.get(event.data.get("entity_id"))
        if key is None or new is None or new.state in ("unknown", "unavailable", ""):
            return
        _entity, kind, _default = SETTINGS[key]
        try:
            value = _parse(kind, new.state)
        except (TypeError, ValueError):
            return
        if self.store.get(key) == value:
            return
        self.store[key] = value
        self.hass.async_create_task(self.coordinator.async_save())

    async def update(self, values: dict) -> dict:
        if not isinstance(values, dict) or not values:
            raise ValueError("Nothing to change")
        parsed = {}
        for key, value in values.items():
            if key not in SETTINGS:
                raise ValueError(f"Unknown setting {key}")
            _entity, kind, _default = SETTINGS[key]
            try:
                parsed[key] = _parse(kind, value)
            except (TypeError, ValueError) as err:
                raise ValueError(f"{key}: {err}") from err
        self.store.update(parsed)
        await self.coordinator.async_save()
        for key, value in parsed.items():
            await self._mirror(key, value)
        return self.all()

    async def _mirror(self, key: str, value) -> None:
        entity_id, kind, _default = SETTINGS[key]
        state = self.hass.states.get(entity_id)
        if state is None:
            return
        domain = entity_id.split(".", 1)[0]
        try:
            if kind == "bool":
                if (state.state == "on") != value:
                    await self.hass.services.async_call(domain, "turn_on" if value else "turn_off", {"entity_id": entity_id}, blocking=True)
            elif kind == "int":
                await self.hass.services.async_call(domain, "set_value", {"entity_id": entity_id, "value": value}, blocking=True)
            elif kind == "week":
                options = [str(o) for o in state.attributes.get("options", [])]
                match = next((o for o in options if o.lower() == value), None)
                if match and state.state != match:
                    await self.hass.services.async_call(domain, "select_option", {"entity_id": entity_id, "option": match}, blocking=True)
            elif kind == "color":
                if state.state.upper() != value:
                    await self.hass.services.async_call(domain, "set_value", {"entity_id": entity_id, "value": value}, blocking=True)
        except Exception as err:
            _LOGGER.debug("Could not mirror %s to %s: %s", key, entity_id, err)
