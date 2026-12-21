import copy

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN

HISTORY_LIMIT = 300


def _coordinator(hass):
    from . import get_active_coordinator

    return get_active_coordinator(hass)


def build_snapshot(hass: HomeAssistant, coordinator, user) -> dict:
    from . import is_points_admin

    data = coordinator._data
    points_user = None
    if user is not None:
        for pid, puser in data.get("points_users", {}).items():
            if puser.get("linked_ha_user") == user.id:
                points_user = pid
                break
    scheduler = getattr(coordinator, "scheduler", None)
    snapshot = {
        "version": coordinator.version,
        "user": {
            "id": user.id if user else None,
            "name": user.name if user else "",
            "is_admin": bool(user and user.is_admin),
            "is_points_admin": is_points_admin(coordinator, user),
            "points_user": points_user,
        },
        "notes": data.get("notes", []),
        "checklists": data.get("checklists", []),
        "tasks": data.get("tasks", []),
        "ical_sources": coordinator.public_ical_sources(),
        "imported_events": _public_events(data),
        "points_users": data.get("points_users", {}),
        "points_history": data.get("points_history", [])[-HISTORY_LIMIT:],
        "points_prizes": data.get("points_prizes", []),
        "points_admins": data.get("points_admins", []),
        "achievements": data.get("achievements", []),
        "user_achievements": data.get("user_achievements", {}),
        "reminders": data.get("reminders", {}),
        "recurring": data.get("recurring", {}),
        "scheduled_notes": data.get("scheduled_notes", {}),
        "user_devices": data.get("user_devices", {}),
        "aliases": data.get("aliases", {}),
        "self_claim": coordinator.settings.get("points_allow_self_claim") if coordinator.settings else _self_claim(hass),
        "settings": coordinator.settings.all() if coordinator.settings else {},
        "legacy": {name: scheduler.legacy_active(name) for name in ("reminders", "recurring", "scheduled_notes")} if scheduler else {},
    }
    return copy.deepcopy(snapshot)


def _public_events(data: dict) -> list:
    names = {src.get("url"): src.get("name") or "Calendar" for src in data.get("ical_sources", [])}
    result = []
    for event in data.get("imported_events", []):
        clean = {k: v for k, v in event.items() if k != "source_url"}
        clean["source"] = names.get(event.get("source_url"), "Calendar")
        result.append(clean)
    return result


def _self_claim(hass) -> bool:
    state = hass.states.get("input_boolean.jottick_points_allow_self_claim")
    return state is None or state.state != "off"


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(hass, connection, msg):
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "JotTick is not loaded")
        return
    user = connection.user

    @callback
    def forward() -> None:
        current = _coordinator(hass)
        if current is None:
            return
        connection.send_event(msg["id"], build_snapshot(hass, current, user))

    unsub = coordinator.async_add_listener(forward)
    connection.subscriptions[msg["id"]] = unsub
    connection.send_result(msg["id"])
    forward()


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/notifiers"})
@callback
def ws_notifiers(hass, connection, msg):
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "JotTick is not loaded")
        return
    connection.send_result(msg["id"], {"notifiers": coordinator.scheduler.notifiers()})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/ha_users"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_ha_users(hass, connection, msg):
    users = await hass.auth.async_get_users()
    connection.send_result(
        msg["id"],
        {
            "users": [
                {"id": u.id, "name": u.name, "is_admin": u.is_admin, "is_active": u.is_active}
                for u in users
                if not u.system_generated and u.is_active
            ]
        },
    )


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_notifiers)
    websocket_api.async_register_command(hass, ws_ha_users)
