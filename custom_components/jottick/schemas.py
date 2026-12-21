import voluptuous as vol

from homeassistant.helpers import config_validation as cv

LIST_FIELDS = frozenset({"admin_ids", "image_ids", "item_indices"})


def _text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise vol.Invalid("expected text")
    return str(value)


def _list_or_text(value):
    if isinstance(value, list):
        return value
    return _text(value)


def _any(value):
    return value


def _required(validator):
    def validate(value):
        if value is None:
            raise vol.Invalid("value is required")
        return validator(value)

    return validate


def _optional(validator):
    def validate(value):
        if value is None or value == "":
            return value
        return validator(value)

    return validate


_TYPES = {"text": _text, "list": _list_or_text, "bool": cv.boolean, "any": _any}

SERVICE_FIELDS = {
    "create_note": {"title": (True, "text"), "content": (False, "text"), "note_id": (False, "text")},
    "update_note": {"note_id": (True, "text"), "title": (False, "text"), "content": (False, "text")},
    "delete_note": {"note_id": (True, "text")},
    "add_note_image": {"note_id": (True, "text"), "image_data": (True, "text"), "filename": (False, "text"), "caption": (False, "text")},
    "add_note_image_from_path": {"note_id": (True, "text"), "source_path": (True, "text"), "caption": (False, "text")},
    "delete_note_image": {"note_id": (True, "text"), "image_id": (True, "text")},
    "update_note_image_caption": {"note_id": (True, "text"), "image_id": (True, "text"), "caption": (True, "text")},
    "reorder_note_images": {"note_id": (True, "text"), "image_ids": (True, "list")},
    "create_checklist": {"title": (True, "text"), "type": (False, "text")},
    "update_checklist": {"checklist_id": (True, "text"), "title": (False, "text")},
    "delete_checklist": {"checklist_id": (True, "text")},
    "add_checklist_item": {"checklist_id": (True, "text"), "text": (True, "text"), "status": (False, "text"), "parent_index": (False, "text")},
    "check_item": {"checklist_id": (True, "text"), "item_index": (True, "text")},
    "uncheck_item": {"checklist_id": (True, "text"), "item_index": (True, "text")},
    "check_all_items": {"checklist_id": (True, "text")},
    "uncheck_all_items": {"checklist_id": (True, "text")},
    "delete_checklist_item": {"checklist_id": (True, "text"), "item_index": (True, "text")},
    "set_checklist_item_due_date": {"checklist_id": (True, "text"), "item_index": (True, "text"), "due_date": (True, "any"), "due_time": (False, "any"), "notify_overdue": (False, "bool")},
    "clear_checklist_item_due_date": {"checklist_id": (True, "text"), "item_index": (True, "text")},
    "update_checklist_item": {"checklist_id": (True, "text"), "item_index": (True, "text"), "text": (False, "text"), "completed": (False, "bool")},
    "reorder_checklist_items": {"checklist_id": (True, "text"), "item_indices": (True, "list")},
    "create_task": {"title": (True, "text")},
    "update_task": {"task_id": (True, "text"), "title": (False, "text")},
    "delete_task": {"task_id": (True, "text")},
    "add_task_item": {"task_id": (True, "text"), "text": (True, "text"), "status": (False, "text"), "parent_index": (False, "text")},
    "update_task_item_status": {"task_id": (True, "text"), "item_index": (True, "text"), "status": (True, "text")},
    "delete_task_item": {"task_id": (True, "text"), "item_index": (True, "text")},
    "create_task_status": {"task_id": (True, "text"), "status_id": (True, "text"), "label": (True, "text"), "color": (False, "text"), "order": (False, "any")},
    "update_task_status": {"task_id": (True, "text"), "status_id": (True, "text"), "label": (False, "text"), "color": (False, "text"), "order": (False, "any")},
    "delete_task_status": {"task_id": (True, "text"), "status_id": (True, "text")},
    "set_task_item_due_date": {"task_id": (True, "text"), "item_index": (True, "text"), "due_date": (True, "any"), "due_time": (False, "any"), "notify_overdue": (False, "bool")},
    "clear_task_item_due_date": {"task_id": (True, "text"), "item_index": (True, "text")},
    "update_task_item": {"task_id": (True, "text"), "item_index": (True, "text"), "text": (False, "text"), "status": (False, "text")},
    "reorder_task_items": {"task_id": (True, "text"), "item_indices": (True, "list")},
    "import_ical": {"url": (True, "text"), "name": (False, "text"), "auto_refresh": (False, "bool")},
    "remove_ical_import": {"source_id": (False, "text"), "url": (False, "text")},
    "refresh_ical_imports": {},
    "export_ical": {"filename": (False, "text"), "include_notes": (False, "bool"), "include_lists": (False, "bool"), "include_tasks": (False, "bool"), "include_reminders": (False, "bool")},
    "duplicate_note": {"note_id": (True, "text"), "new_title": (False, "text")},
    "duplicate_checklist": {"checklist_id": (True, "text"), "new_title": (False, "text")},
    "duplicate_task": {"task_id": (True, "text"), "new_title": (False, "text")},
    "create_points_user": {"name": (True, "text"), "user_id": (False, "text"), "linked_ha_user": (False, "text"), "linked_device": (False, "text")},
    "update_points_user": {"user_id": (True, "text"), "name": (False, "text"), "linked_ha_user": (False, "text"), "linked_device": (False, "text")},
    "delete_points_user": {"user_id": (True, "text")},
    "adjust_user_points": {"user_id": (True, "text"), "amount": (True, "any"), "reason": (False, "text"), "admin_id": (False, "text")},
    "claim_item_points": {"user_id": (True, "text"), "item_type": (True, "text"), "parent_id": (True, "text"), "item_index": (True, "text"), "points": (False, "any"), "claimed_by_admin": (False, "text")},
    "set_item_points": {"item_type": (True, "text"), "parent_id": (True, "text"), "item_index": (True, "text"), "points": (False, "any")},
    "create_prize": {"name": (True, "text"), "cost": (True, "any"), "description": (False, "text"), "quantity": (False, "any")},
    "update_prize": {"prize_id": (True, "text"), "name": (False, "text"), "cost": (False, "any"), "description": (False, "text"), "quantity": (False, "any")},
    "delete_prize": {"prize_id": (True, "text")},
    "redeem_prize": {"user_id": (True, "text"), "prize_id": (True, "text")},
    "set_points_admins": {"admin_ids": (True, "list")},
    "add_points_admin": {"admin_id": (True, "text")},
    "remove_points_admin": {"admin_id": (True, "text")},
    "reset_user_points": {"user_id": (True, "text"), "admin_id": (False, "text")},
    "deduct_user_points": {"user_id": (True, "text"), "amount": (False, "any"), "reason": (False, "text"), "admin_id": (False, "text")},
    "create_achievement": {"name": (True, "text"), "description": (False, "text"), "points_threshold": (False, "any"), "achievement_id": (False, "text")},
    "update_achievement": {"achievement_id": (True, "text"), "name": (False, "text"), "description": (False, "text"), "points_threshold": (False, "any")},
    "delete_achievement": {"achievement_id": (True, "text")},
    "award_achievement": {"user_id": (True, "text"), "achievement_id": (True, "text"), "admin_id": (False, "text")},
    "revoke_achievement": {"user_id": (True, "text"), "achievement_id": (True, "text")},
    "clear_points_data": {"scope": (True, "text")},
}


def _build(fields: dict) -> vol.Schema:
    schema = {}
    for name, (required, kind) in fields.items():
        validator = _TYPES[kind]
        if required:
            schema[vol.Required(name)] = _required(validator)
        else:
            schema[vol.Optional(name)] = _optional(validator)
    return vol.Schema(schema, extra=vol.ALLOW_EXTRA)


SERVICE_SCHEMAS = {name: _build(fields) for name, fields in SERVICE_FIELDS.items()}
