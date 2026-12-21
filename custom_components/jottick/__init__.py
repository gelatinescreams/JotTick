import logging
import uuid
import os
import base64
import shutil
import copy
import re
import html
import tempfile
import aiohttp
from calendar import monthrange
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.helpers.http import KEY_AUTHENTICATED, KEY_HASS
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import DOMAIN, STORAGE_KEY, STORAGE_VERSION
from .panel import async_register_panel, async_remove_panel
from .scheduler import JotTickScheduler
from .settings import POINTS_KEYS, JotTickSettings
from .schemas import SERVICE_SCHEMAS
from .websocket import async_register_websocket

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.CALENDAR, Platform.TODO]

IMAGES_DIR = "jottick/images"
LEGACY_IMAGES_DIR = "www/community/jottick/images"
LEGACY_POINTS_DIR = "www/community/jottick/points"
LEGACY_ROOT_DIR = "www/community/jottick"
MEDIA_URL = "/api/jottick/media"
LEGACY_IMAGES_URL = "/local/community/jottick/images/"
LEGACY_POINTS_URL = "/local/community/jottick/points/"
PRIVATE_DIR = "jottick"
CALENDAR_DIR = "jottick/calendar"
UPLOAD_TMP_DIR = "jottick/tmp"
LEGACY_CALENDAR_DIR = "www/community/jottick/calendar"
POINTS_DIR = "jottick/points"

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
MIME_TO_EXT = {"jpeg": ".jpg", "jpg": ".jpg", "png": ".png", "gif": ".gif", "webp": ".webp", "bmp": ".bmp"}
MAX_ICAL_SIZE = 10 * 1024 * 1024
MAX_RRULE_ITERATIONS = 2000
MAX_HISTORY_ENTRIES = 1000
MAX_HISTORY_EVENT_ENTRIES = 200
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_TAG_RE = re.compile(r"<[^>]*>")


def generate_id() -> str:
    return str(uuid.uuid4())


def generate_item_id() -> str:
    return uuid.uuid4().hex[:12]


def ensure_item_ids(items, seen=None) -> bool:
    if seen is None:
        seen = set()
    changed = False
    for item in items or []:
        if not isinstance(item, dict):
            continue
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id or item_id in seen:
            item_id = generate_item_id()
            while item_id in seen:
                item_id = generate_item_id()
            item["id"] = item_id
            changed = True
        seen.add(item_id)
        if item.get("children"):
            if ensure_item_ids(item["children"], seen):
                changed = True
    return changed


def _apply_due(item: dict, due_date, due_time) -> None:
    if not due_date:
        return
    due_date = str(due_date)[:10]
    try:
        datetime.strptime(due_date, "%Y-%m-%d")
    except ValueError as err:
        raise ValueError("due_date must look like 2026-12-31") from err
    item["dueDate"] = due_date
    if due_time:
        due_time = str(due_time)[:5]
        if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", due_time):
            raise ValueError("due_time must look like 18:30")
        item["dueTime"] = due_time


def set_item_status(item: dict, status: str) -> None:
    if status == "completed":
        if item.get("status") != "completed" or not item.get("completedAt"):
            item["completedAt"] = now_iso()
    else:
        item.pop("completedAt", None)
    item["status"] = status


def regenerate_item_ids(items) -> None:
    for item in items or []:
        item["id"] = generate_item_id()
        for key in ("points_claimed", "points_claimed_by", "points_claimed_at", "overdueNotified"):
            item.pop(key, None)
        if item.get("children"):
            regenerate_item_ids(item["children"])


def find_item_path(items, item_id: str, prefix: str = ""):
    for i, item in enumerate(items or []):
        path = f"{prefix}.{i}" if prefix else str(i)
        if item.get("id") == item_id:
            return path
        found = find_item_path(item.get("children") or [], item_id, path)
        if found is not None:
            return found
    return None


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def validate_id(value, label: str = "id") -> str:
    if not isinstance(value, str) or not _SAFE_ID_RE.match(value):
        raise ValueError(f"Invalid {label}")
    return value


def safe_filename_stem(value: str, default: str = "jottick_calendar") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", value or "")[:64]
    return cleaned or default


def looks_like_image(data: bytes) -> bool:
    return (
        data[:3] == b"\xff\xd8\xff"
        or data[:8] == b"\x89PNG\r\n\x1a\n"
        or data[:6] in (b"GIF87a", b"GIF89a")
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
        or data[:2] == b"BM"
    )


def redact_url(url) -> str:
    try:
        parts = urlsplit(url or "")
    except ValueError:
        return "(hidden)"
    if not parts.hostname:
        return "(hidden)"
    return f"{parts.scheme}://{parts.hostname}/..."


def strip_markup(text: str) -> str:
    if not text:
        return text
    text = html.unescape(_TAG_RE.sub("", text))
    return text.replace("<", "").replace(">", "")


async def fetch_ical(hass, url: str) -> str:
    if not isinstance(url, str) or not url.lower().startswith(("http://", "https://", "webcal://")):
        raise ValueError("iCal URL must start with http://, https:// or webcal://")
    if url.lower().startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]
    session = async_get_clientsession(hass)
    async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as response:
        if response.status != 200:
            raise ValueError(f"Failed to fetch iCal: HTTP {response.status}")
        if response.content_length and response.content_length > MAX_ICAL_SIZE:
            raise ValueError("iCal file is too large (10MB max)")
        chunks = []
        size = 0
        async for chunk in response.content.iter_chunked(65536):
            size += len(chunk)
            if size > MAX_ICAL_SIZE:
                raise ValueError("iCal file is too large (10MB max)")
            chunks.append(chunk)
        raw = b"".join(chunks)
        return raw.decode(response.get_encoding() if response.charset else "utf-8", errors="replace")


def get_active_coordinator(hass):
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state not in (ConfigEntryState.LOADED, ConfigEntryState.SETUP_IN_PROGRESS):
            continue
        coordinator = getattr(entry, "runtime_data", None)
        if isinstance(coordinator, JotTickCoordinator):
            return coordinator
    return None


def is_points_admin(coordinator, user) -> bool:
    if user is None:
        return False
    if user.is_admin:
        return True
    data = coordinator._data
    for admin_id in data.get("points_admins", []):
        linked = data.get("points_users", {}).get(admin_id, {}).get("linked_ha_user")
        if linked and linked == user.id:
            return True
    return False


def parse_ical_datetime(dt_value) -> tuple:
    if dt_value is None:
        return None, None
    
    if hasattr(dt_value, 'dt'):
        dt_value = dt_value.dt
    
    if isinstance(dt_value, datetime):
        return dt_value.strftime("%Y-%m-%d"), dt_value.strftime("%H:%M")
    elif hasattr(dt_value, 'strftime'):
        return dt_value.strftime("%Y-%m-%d"), None
    
    return None, None


def generate_ical_uid(item_type: str, item_id: str) -> str:
    return f"{item_type}-{item_id}@jottick"


def escape_ical_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\\", "\\\\")
    text = text.replace(";", "\\;")
    text = text.replace(",", "\\,")
    text = text.replace("\n", "\\n")
    return text


def format_ical_datetime(date_str: str, time_str: str = None) -> str:
    if time_str:
        dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
        return dt.strftime("%Y%m%dT%H%M%S")
    else:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return dt.strftime("%Y%m%d")


MAX_UPLOAD_SIZE = 50 * 1024 * 1024


def _open_upload_temp(directory: str):
    os.makedirs(directory, exist_ok=True)
    fd, path = tempfile.mkstemp(dir=directory, suffix=".upload")
    return os.fdopen(fd, "wb"), path


def _remove_quiet(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _move_upload(tmp_path: str, directory: str, name: str) -> None:
    os.makedirs(directory, exist_ok=True)
    os.replace(tmp_path, os.path.join(directory, name))


def _clear_upload_temp(directory: str) -> None:
    if not os.path.isdir(directory):
        return
    for name in os.listdir(directory):
        if name.endswith(".upload"):
            _remove_quiet(os.path.join(directory, name))


async def _read_upload(hass, request, id_field: str):
    reader = await request.multipart()
    fields = {}
    tmp_path = None
    filename = ""
    head = b""
    try:
        while True:
            part = await reader.next()
            if part is None:
                break
            if part.name == "file" and tmp_path is None:
                filename = part.filename or ""
                handle, tmp_path = await hass.async_add_executor_job(
                    _open_upload_temp, hass.config.path(UPLOAD_TMP_DIR)
                )
                size = 0
                try:
                    while True:
                        chunk = await part.read_chunk(256 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > MAX_UPLOAD_SIZE:
                            raise ValueError(f"File too large. Maximum size is {MAX_UPLOAD_SIZE // (1024 * 1024)}MB")
                        if len(head) < 16:
                            head += chunk[: 16 - len(head)]
                        await hass.async_add_executor_job(handle.write, chunk)
                finally:
                    await hass.async_add_executor_job(handle.close)
            elif part.name and part.name != "file":
                fields[part.name] = (await part.text())[:256]

        item_id = fields.get(id_field)
        if not item_id:
            raise ValueError(f"{id_field} required")
        validate_id(item_id, id_field)
        if tmp_path is None:
            raise ValueError("file required")

        ext = os.path.splitext(filename)[1].lower() or ".jpg"
        if ext not in ALLOWED_IMAGE_EXTENSIONS or not looks_like_image(head):
            raise ValueError("Invalid file type")
        if ext == ".jpeg":
            ext = ".jpg"
    except BaseException:
        if tmp_path is not None:
            await hass.async_add_executor_job(_remove_quiet, tmp_path)
        raise
    return item_id, tmp_path, ext


def _write_file(directory: str, name: str, content: bytes) -> None:
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, name), "wb") as f:
        f.write(content)


class _JotTickView(HomeAssistantView):
    requires_auth = True

    @staticmethod
    def _coordinator(request):
        coordinator = get_active_coordinator(request.app[KEY_HASS])
        if coordinator is None:
            raise ValueError("JotTick is not loaded")
        return coordinator


class JotTickUploadView(_JotTickView):
    url = "/api/jottick/upload"
    name = "api:jottick:upload"

    async def post(self, request):
        try:
            coordinator = self._coordinator(request)
            hass = coordinator.hass
            note_id, tmp_path, ext = await _read_upload(hass, request, "note_id")
            note = coordinator._get_note(note_id)
            if note is None:
                await hass.async_add_executor_job(_remove_quiet, tmp_path)
                return web.json_response({"success": False, "error": "Note not found"}, status=404)

            image_id = generate_id()[:8]
            safe_filename = f"{note_id}_{image_id}{ext}"
            images_path = hass.config.path(IMAGES_DIR)
            await hass.async_add_executor_job(_move_upload, tmp_path, images_path, safe_filename)

            image_record = {
                "id": image_id,
                "filename": safe_filename,
                "url": f"{MEDIA_URL}/images/{safe_filename}",
                "caption": "",
                "addedAt": now_iso(),
            }
            note.setdefault("images", []).append(image_record)
            note["updatedAt"] = now_iso()
            await coordinator.async_save()

            return web.json_response({"success": True, "image": image_record})

        except ValueError as e:
            return web.json_response({"success": False, "error": str(e)}, status=400)
        except Exception as e:
            _LOGGER.exception("Upload error")
            return web.json_response({"success": False, "error": "Upload failed"}, status=500)


class JotTickDeleteImageView(_JotTickView):
    url = "/api/jottick/delete-image"
    name = "api:jottick:delete_image"

    async def post(self, request):
        try:
            coordinator = self._coordinator(request)
            data = await request.json()
            if not isinstance(data, dict):
                return web.json_response({"success": False, "error": "note_id and image_id required"}, status=400)
            note_id = data.get("note_id")
            image_id = data.get("image_id")
            if not note_id or not image_id:
                return web.json_response({"success": False, "error": "note_id and image_id required"}, status=400)
            await coordinator.delete_note_image(note_id, image_id)
            return web.json_response({"success": True})
        except ValueError as e:
            return web.json_response({"success": False, "error": str(e)}, status=404)
        except Exception:
            _LOGGER.exception("Delete image error")
            return web.json_response({"success": False, "error": "Delete failed"}, status=500)


class JotTickMediaView(HomeAssistantView):
    url = MEDIA_URL + "/{kind}/{filename}"
    name = "api:jottick:media"
    requires_auth = False

    async def get(self, request, kind, filename):
        if not request.get(KEY_AUTHENTICATED):
            return web.Response(status=404)
        folders = {"images": IMAGES_DIR, "points": POINTS_DIR}
        if kind not in folders:
            return web.Response(status=404)
        name = os.path.basename(filename)
        if name != filename or name.startswith(".") or os.path.splitext(name)[1].lower() not in ALLOWED_IMAGE_EXTENSIONS:
            return web.Response(status=404)
        hass = request.app[KEY_HASS]
        base = os.path.realpath(hass.config.path(folders[kind]))
        path = os.path.realpath(os.path.join(base, name))
        if not path.startswith(base + os.sep):
            return web.Response(status=404)
        exists = await hass.async_add_executor_job(os.path.isfile, path)
        if not exists:
            return web.Response(status=404)
        return web.FileResponse(path, headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"})


def _migrate_media_files(hass) -> int:
    moved = 0
    for legacy, target in ((LEGACY_IMAGES_DIR, IMAGES_DIR), (LEGACY_POINTS_DIR, POINTS_DIR)):
        src = hass.config.path(legacy)
        if not os.path.isdir(src):
            continue
        dst = hass.config.path(target)
        os.makedirs(dst, exist_ok=True)
        for name in os.listdir(src):
            source = os.path.join(src, name)
            if not os.path.isfile(source):
                continue
            destination = os.path.join(dst, name)
            if os.path.exists(destination):
                os.remove(source)
            else:
                shutil.move(source, destination)
                moved += 1
    for legacy in (LEGACY_IMAGES_DIR, LEGACY_POINTS_DIR, LEGACY_CALENDAR_DIR, LEGACY_ROOT_DIR):
        path = hass.config.path(legacy)
        try:
            if os.path.isdir(path) and not os.listdir(path):
                os.rmdir(path)
        except OSError:
            pass
    return moved


def _rewrite_media_urls(data: dict) -> bool:
    changed = False

    def fix(value):
        nonlocal changed
        if isinstance(value, str) and ("/local/community/jottick/" in value):
            changed = True
            return value.replace(LEGACY_IMAGES_URL, f"{MEDIA_URL}/images/").replace(LEGACY_POINTS_URL, f"{MEDIA_URL}/points/")
        return value

    for note in data.get("notes", []):
        note["content"] = fix(note.get("content"))
        for img in note.get("images", []) or []:
            img["url"] = fix(img.get("url"))
    for key in ("points_prizes", "achievements"):
        for entry in data.get(key, []) or []:
            if entry.get("image"):
                entry["image"] = fix(entry["image"])
    return changed


class JotTickCalendarExportView(_JotTickView):
    url = "/api/jottick/calendar/{filename}.ics"
    name = "api:jottick:calendar_export"

    async def get(self, request, filename):
        try:
            coordinator = self._coordinator(request)
            safe_name = safe_filename_stem(filename)
            calendar_path = coordinator.hass.config.path(CALENDAR_DIR)
            file_path = os.path.join(calendar_path, f"{safe_name}.ics")

            def read_file():
                if not os.path.exists(file_path):
                    return None
                with open(file_path, "r", encoding="utf-8") as f:
                    return f.read()

            content = await coordinator.hass.async_add_executor_job(read_file)
            if content is None:
                await coordinator.export_ical(filename=safe_name)
                content = await coordinator.hass.async_add_executor_job(read_file)

            return web.Response(
                text=content or "",
                content_type="text/calendar",
                charset="utf-8",
                headers={"Content-Disposition": f'attachment; filename="{safe_name}.ics"'},
            )
        except Exception:
            _LOGGER.exception("Calendar export error")
            return web.Response(text="Calendar export failed", status=500)


class _JotTickPointsImageView(_JotTickView):
    id_field = ""
    prefix = ""
    collection = ""
    event = ""

    async def post(self, request):
        try:
            coordinator = self._coordinator(request)
            hass = coordinator.hass
            if not is_points_admin(coordinator, request.get("hass_user")):
                return web.json_response({"success": False, "error": "Not allowed"}, status=403)
            item_id, tmp_path, ext = await _read_upload(hass, request, self.id_field)
            target = next(
                (x for x in coordinator._data.get(self.collection, []) if x.get("id") == item_id),
                None,
            )
            if target is None:
                await hass.async_add_executor_job(_remove_quiet, tmp_path)
                return web.json_response({"success": False, "error": "Not found"}, status=404)

            safe_filename = f"{self.prefix}_{item_id}{ext}"
            points_path = hass.config.path(POINTS_DIR)
            await hass.async_add_executor_job(_move_upload, tmp_path, points_path, safe_filename)

            image_url = f"{MEDIA_URL}/points/{safe_filename}?v={generate_id()[:6]}"
            target["image"] = image_url
            await coordinator.async_save()
            coordinator.hass.bus.async_fire(self.event, {self.collection.replace("points_", ""): coordinator._data.get(self.collection, [])})

            return web.json_response({"success": True, "image_url": image_url})

        except ValueError as e:
            return web.json_response({"success": False, "error": str(e)}, status=400)
        except Exception:
            _LOGGER.exception("%s upload error", self.prefix)
            return web.json_response({"success": False, "error": "Upload failed"}, status=500)


class JotTickPrizeUploadView(_JotTickPointsImageView):
    url = "/api/jottick/prize-upload"
    name = "api:jottick:prize_upload"
    id_field = "prize_id"
    prefix = "prize"
    collection = "points_prizes"
    event = "jottick_points_prizes_update"


class JotTickAchievementUploadView(_JotTickPointsImageView):
    url = "/api/jottick/achievement-upload"
    name = "api:jottick:achievement_upload"
    id_field = "achievement_id"
    prefix = "achievement"
    collection = "achievements"
    event = "jottick_achievements_update"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    hass.http.register_view(JotTickUploadView())
    hass.http.register_view(JotTickDeleteImageView())
    hass.http.register_view(JotTickCalendarExportView())
    hass.http.register_view(JotTickPrizeUploadView())
    hass.http.register_view(JotTickAchievementUploadView())
    hass.http.register_view(JotTickMediaView())
    async_setup_services(hass)
    async_register_websocket(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
    stored_data = await store.async_load()

    if stored_data is None:
        stored_data = {}
        await store.async_save(stored_data)

    for key in ("notes", "checklists", "tasks", "ical_sources", "imported_events", "points_history", "points_prizes", "points_admins", "achievements"):
        stored_data.setdefault(key, [])
    for key in ("points_users", "user_achievements"):
        stored_data.setdefault(key, {})

    def prepare_dirs():
        for rel in (IMAGES_DIR, CALENDAR_DIR, POINTS_DIR, UPLOAD_TMP_DIR):
            os.makedirs(hass.config.path(rel), exist_ok=True)
        _clear_upload_temp(hass.config.path(UPLOAD_TMP_DIR))
        legacy = hass.config.path(LEGACY_CALENDAR_DIR)
        if os.path.isdir(legacy):
            for name in os.listdir(legacy):
                if name.endswith(".ics"):
                    try:
                        os.remove(os.path.join(legacy, name))
                    except OSError as err:
                        _LOGGER.warning("Could not remove legacy export %s: %s", name, err)

    await hass.async_add_executor_job(prepare_dirs)
    moved = await hass.async_add_executor_job(_migrate_media_files, hass)
    if moved:
        _LOGGER.info("Moved %s JotTick images out of the public www folder", moved)
    if _rewrite_media_urls(stored_data):
        await store.async_save(stored_data)

    coordinator = JotTickCoordinator(hass, entry, store, stored_data)
    integration = await async_get_integration(hass, DOMAIN)
    coordinator.version = str(integration.version or "0")
    coordinator.scheduler = JotTickScheduler(hass, coordinator)
    coordinator.settings = JotTickSettings(hass, coordinator)
    entry.runtime_data = coordinator

    @callback
    def _new_day(_now):
        coordinator.async_set_updated_data(coordinator._format_data())

    entry.async_on_unload(async_track_time_change(hass, _new_day, hour=0, minute=0, second=5))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await coordinator.scheduler.async_start()
    entry.async_on_unload(coordinator.scheduler.async_stop)
    await coordinator.settings.async_start()
    entry.async_on_unload(coordinator.settings.async_stop)
    await async_register_panel(hass, coordinator.version)
    entry.async_on_unload(lambda: async_remove_panel(hass))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_flush()
    return unload_ok


def _remove_achievement_images(img_path: str) -> None:
    for ext in ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'):
        try:
            os.remove(img_path + ext)
        except FileNotFoundError:
            pass
        except OSError as err:
            _LOGGER.error("Failed to delete achievement image %s: %s", img_path + ext, err)


class JotTickCoordinator(DataUpdateCoordinator):

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, store: Store, initial_data: dict):
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN)
        self.store = store
        self.version = "0"
        self.scheduler = None
        self.settings = None
        self._data = initial_data
        self.tracked_item_ids = set()
        self.ical_calendar_entities = {}
        self._note_index = {}
        self._checklist_index = {}
        self._task_index = {}
        self._migrate_data()
        self._rebuild_indexes()
        self.data = self._format_data()

    def _rebuild_indexes(self):
        self._note_index = {n["id"]: n for n in self._data.get("notes", [])}
        self._checklist_index = {c["id"]: c for c in self._data.get("checklists", [])}
        self._task_index = {t["id"]: t for t in self._data.get("tasks", [])}

    def _get_note(self, note_id: str):
        return self._note_index.get(note_id)

    def _get_checklist(self, checklist_id: str):
        return self._checklist_index.get(checklist_id)

    def _get_task(self, task_id: str):
        return self._task_index.get(task_id)

    def _migrate_data(self):
        def fix_item_fields(items):
            for item in items:
                if "points" in item:
                    pts = item["points"]
                    if pts is None or pts == "":
                        del item["points"]
                    elif isinstance(pts, str):
                        try:
                            item["points"] = int(pts)
                        except ValueError:
                            del item["points"]
                if "dueDate" in item:
                    dd = item["dueDate"]
                    if dd is None or dd == "" or dd == 0 or dd == "0":
                        del item["dueDate"]
                    elif not isinstance(dd, str):
                        item["dueDate"] = str(dd)
                    elif len(dd) < 10 or dd[4] != '-':
                        del item["dueDate"]
                if "children" in item and item["children"]:
                    fix_item_fields(item["children"])

        for checklist in self._data.get("checklists", []):
            fix_item_fields(checklist.get("items", []))
            ensure_item_ids(checklist.get("items", []))

        for task in self._data.get("tasks", []):
            fix_item_fields(task.get("items", []))
            ensure_item_ids(task.get("items", []))

        for key in ("reminders", "recurring", "scheduled_notes", "user_devices", "aliases"):
            if not isinstance(self._data.get(key), dict):
                self._data[key] = {}

    def _format_data(self) -> dict:
        return {
            "notes": self._data.get("notes", []),
            "checklists": self._data.get("checklists", []),
            "tasks": self._data.get("tasks", []),
            "ical_sources": self._data.get("ical_sources", []),
            "imported_events": self._data.get("imported_events", []),
            "points_users": self._data.get("points_users", {}),
            "points_history": self._data.get("points_history", []),
            "points_prizes": self._data.get("points_prizes", []),
            "points_admins": self._data.get("points_admins", []),
            "achievements": self._data.get("achievements", []),
            "user_achievements": self._data.get("user_achievements", {}),
        }

    async def _async_update_data(self) -> dict:
        return self._format_data()

    async def async_save(self):
        self.store.async_delay_save(lambda: self._data, 1)
        self._rebuild_indexes()
        self.data = self._format_data()
        self.async_set_updated_data(self.data)

    async def async_flush(self):
        await self.store.async_save(self._data)

    def _append_history(self, entry: dict) -> None:
        history = self._data["points_history"]
        history.append(entry)
        if len(history) > MAX_HISTORY_ENTRIES:
            del history[: len(history) - MAX_HISTORY_ENTRIES]

    def _fire_history(self) -> None:
        self.hass.bus.async_fire("jottick_points_history_update", {
            "history": self._data["points_history"][-MAX_HISTORY_EVENT_ENTRIES:]
        })

    def public_ical_sources(self) -> list:
        return [
            {
                "id": source.get("id"),
                "name": source.get("name"),
                "url": redact_url(source.get("url")),
                "auto_refresh": source.get("auto_refresh", True),
                "last_refresh": source.get("last_refresh"),
                "event_count": source.get("event_count", 0),
            }
            for source in self._data.get("ical_sources", [])
        ]

    async def _remove_unreferenced_images(self, images: list) -> None:
        in_use = {
            img.get("filename")
            for note in self._data.get("notes", [])
            for img in note.get("images", [])
        }
        images_path = self.hass.config.path(IMAGES_DIR)
        names = []
        for img in images:
            name = os.path.basename(img.get("filename") or "")
            if name and name not in in_use:
                names.append(name)

        def remove_files():
            base = os.path.realpath(images_path)
            for path in (os.path.join(base, name) for name in names):
                try:
                    os.remove(path)
                except FileNotFoundError:
                    pass
                except OSError as err:
                    _LOGGER.error("Failed to delete image %s: %s", path, err)

        if names:
            await self.hass.async_add_executor_job(remove_files)

    async def create_note(self, title: str, content: str = "", note_id: str = None) -> dict:
        if note_id:
            validate_id(note_id, "note_id")
            if self._get_note(note_id):
                raise ValueError(f"Note {note_id} already exists")
        note = {
            "id": note_id if note_id else generate_id(),
            "title": title,
            "content": content,
            "images": [],
            "createdAt": now_iso(),
            "updatedAt": now_iso(),
        }
        self._data["notes"].append(note)
        await self.async_save()
        return note

    async def update_note(self, note_id: str, title: str = None, content: str = None) -> dict:
        note = self._get_note(note_id)
        if not note:
            raise ValueError(f"Note {note_id} not found")
        if title is not None:
            note["title"] = title
        if content is not None:
            note["content"] = content
        note["updatedAt"] = now_iso()
        await self.async_save()
        return note

    async def delete_note(self, note_id: str) -> bool:
        for i, note in enumerate(self._data["notes"]):
            if note["id"] == note_id:
                del self._data["notes"][i]
                self._forget_configs(note_id)
                await self._remove_unreferenced_images(note.get("images", []))
                await self.async_save()
                return True
        raise ValueError(f"Note {note_id} not found")

    async def add_note_image(self, note_id: str, image_data: str, filename: str = None, caption: str = "") -> dict:
        for note in self._data["notes"]:
            if note["id"] == note_id:
                if "images" not in note:
                    note["images"] = []
                
                image_id = generate_id()[:8]
                
                validate_id(note_id, "note_id")
                if not isinstance(image_data, str) or not image_data:
                    raise ValueError("image_data required")
                if len(image_data) > MAX_UPLOAD_SIZE * 4 // 3 + 1024:
                    raise ValueError("Image too large")

                ext = ".jpg"
                if image_data.startswith("data:"):
                    mime_part = image_data.split(";")[0]
                    if "/" in mime_part:
                        ext = MIME_TO_EXT.get(mime_part.split("/")[1].lower(), "")
                elif filename:
                    ext = os.path.splitext(filename)[1].lower() or ".jpg"
                if ext == ".jpeg":
                    ext = ".jpg"
                if ext not in ALLOWED_IMAGE_EXTENSIONS:
                    raise ValueError("Invalid image type")

                safe_filename = f"{note_id}_{image_id}{ext}"
                images_path = self.hass.config.path(IMAGES_DIR)

                try:
                    base64_data = image_data.split(",", 1)[1] if "," in image_data else image_data
                    padding = 4 - len(base64_data) % 4
                    if padding != 4:
                        base64_data += "=" * padding
                    image_bytes = base64.b64decode(base64_data)
                except (ValueError, TypeError) as e:
                    raise ValueError(f"Invalid image data: {e}") from e
                if not looks_like_image(image_bytes):
                    raise ValueError("Invalid image data")

                await self.hass.async_add_executor_job(_write_file, images_path, safe_filename, image_bytes)
                
                image_record = {
                    "id": image_id,
                    "filename": safe_filename,
                    "url": f"{MEDIA_URL}/images/{safe_filename}",
                    "caption": caption,
                    "addedAt": now_iso(),
                }
                
                note["images"].append(image_record)
                note["updatedAt"] = now_iso()
                await self.async_save()
                return image_record
        
        raise ValueError(f"Note {note_id} not found")

    async def add_note_image_from_path(self, note_id: str, source_path: str, caption: str = "") -> dict:
        for note in self._data["notes"]:
            if note["id"] == note_id:
                if "images" not in note:
                    note["images"] = []
                
                validate_id(note_id, "note_id")
                if not isinstance(source_path, str) or not source_path:
                    raise ValueError("source_path required")
                if not self.hass.config.is_allowed_path(source_path):
                    raise ValueError("source_path is not in an allowed directory (allowlist_external_dirs)")

                ext = os.path.splitext(source_path)[1].lower()
                if ext == ".jpeg":
                    ext = ".jpg"
                if ext not in ALLOWED_IMAGE_EXTENSIONS:
                    raise ValueError("Invalid image type")

                image_id = generate_id()[:8]
                safe_filename = f"{note_id}_{image_id}{ext}"
                images_path = self.hass.config.path(IMAGES_DIR)

                def copy_file():
                    if not os.path.isfile(source_path):
                        raise ValueError("Source file not found")
                    if os.path.getsize(source_path) > MAX_UPLOAD_SIZE:
                        raise ValueError("Image too large")
                    with open(source_path, "rb") as f:
                        head = f.read(16)
                    if not looks_like_image(head):
                        raise ValueError("Invalid image data")
                    os.makedirs(images_path, exist_ok=True)
                    shutil.copyfile(source_path, os.path.join(images_path, safe_filename))

                try:
                    await self.hass.async_add_executor_job(copy_file)
                except OSError as e:
                    raise ValueError(f"Failed to copy image: {e}") from e
                
                image_record = {
                    "id": image_id,
                    "filename": safe_filename,
                    "url": f"{MEDIA_URL}/images/{safe_filename}",
                    "caption": caption,
                    "addedAt": now_iso(),
                }
                
                note["images"].append(image_record)
                note["updatedAt"] = now_iso()
                await self.async_save()
                return image_record
        
        raise ValueError(f"Note {note_id} not found")

    async def delete_note_image(self, note_id: str, image_id: str) -> bool:
        for note in self._data["notes"]:
            if note["id"] == note_id:
                images = note.get("images", [])
                for i, img in enumerate(images):
                    if img["id"] == image_id:
                        del images[i]
                        await self._remove_unreferenced_images([img])
                        note["updatedAt"] = now_iso()
                        await self.async_save()
                        return True
                
                raise ValueError(f"Image {image_id} not found in note")
        
        raise ValueError(f"Note {note_id} not found")

    async def update_note_image_caption(self, note_id: str, image_id: str, caption: str) -> dict:
        for note in self._data["notes"]:
            if note["id"] == note_id:
                images = note.get("images", [])
                for img in images:
                    if img["id"] == image_id:
                        img["caption"] = caption
                        note["updatedAt"] = now_iso()
                        await self.async_save()
                        return img
                
                raise ValueError(f"Image {image_id} not found in note")
        
        raise ValueError(f"Note {note_id} not found")

    async def reorder_note_images(self, note_id: str, image_ids: list) -> bool:
        for note in self._data["notes"]:
            if note["id"] == note_id:
                images = note.get("images", [])
                
                img_lookup = {img["id"]: img for img in images}
                
                new_order = []
                for img_id in image_ids:
                    if img_id in img_lookup:
                        new_order.append(img_lookup[img_id])
                
                for img in images:
                    if img["id"] not in image_ids:
                        new_order.append(img)
                
                note["images"] = new_order
                note["updatedAt"] = now_iso()
                await self.async_save()
                return True
        
        raise ValueError(f"Note {note_id} not found")
        
    async def create_checklist(self, title: str, list_type: str = "simple") -> dict:
        checklist = {
            "id": generate_id(),
            "title": title,
            "type": list_type,
            "items": [],
            "createdAt": now_iso(),
            "updatedAt": now_iso(),
        }
        self._data["checklists"].append(checklist)
        await self.async_save()
        return checklist

    async def update_checklist(self, checklist_id: str, title: str = None) -> dict:
        for checklist in self._data["checklists"]:
            if checklist["id"] == checklist_id:
                if title is not None:
                    checklist["title"] = title
                checklist["updatedAt"] = now_iso()
                await self.async_save()
                return checklist
        raise ValueError(f"Checklist {checklist_id} not found")

    async def delete_checklist(self, checklist_id: str) -> bool:
        for i, checklist in enumerate(self._data["checklists"]):
            if checklist["id"] == checklist_id:
                del self._data["checklists"][i]
                self._forget_configs(checklist_id)
                await self.async_save()
                return True
        raise ValueError(f"Checklist {checklist_id} not found")

    async def add_checklist_item(self, checklist_id: str, text: str, status: str = None, parent_index: str = None, points: int = None, assigned_to: str = None, due_date: str = None, due_time: str = None) -> dict:
        for checklist in self._data["checklists"]:
            if checklist["id"] == checklist_id:
                new_item = {"id": generate_item_id(), "text": text, "completed": False, "children": [], "createdAt": now_iso()}
                if status:
                    new_item["status"] = status
                if points is not None:
                    new_item["points"] = points
                if assigned_to:
                    new_item["assigned_to"] = assigned_to
                _apply_due(new_item, due_date, due_time)

                if parent_index is not None:
                    items = checklist["items"]
                    indices = [int(i) for i in str(parent_index).split(".")]
                    target = items
                    for idx in indices[:-1]:
                        target = target[idx].setdefault("children", [])
                    target[indices[-1]].setdefault("children", []).append(new_item)
                else:
                    checklist["items"].append(new_item)

                checklist["updatedAt"] = now_iso()
                await self.async_save()
                return new_item
        raise ValueError(f"Checklist {checklist_id} not found")

    def _get_item_by_index(self, items: list, index_path: str) -> tuple:
        try:
            indices = [int(i) for i in str(index_path).split(".")]
        except ValueError:
            raise ValueError(f"Invalid item index format: {index_path}. Expected format like '0' or '0.1.2'")
        
        target_list = items
        for i, idx in enumerate(indices[:-1]):
            if idx < 0 or idx >= len(target_list):
                raise ValueError(f"Item index {idx} out of range at level {i}")
            if "children" not in target_list[idx]:
                target_list[idx]["children"] = []
            target_list = target_list[idx]["children"]
        
        final_idx = indices[-1]
        if final_idx < 0 or final_idx >= len(target_list):
            raise ValueError(f"Item index {final_idx} out of range")
        
        return target_list, final_idx

    async def check_item(self, checklist_id: str, item_index: str, user_id: str = None) -> bool:
        checklist = self._get_checklist(checklist_id)
        if not checklist:
            raise ValueError(f"Checklist {checklist_id} not found")
        target_list, idx = self._get_item_by_index(checklist["items"], item_index)
        item = target_list[idx]
        item["completed"] = True
        item["completedAt"] = now_iso()

        claim_user = None
        item_points = item.get("points", 0)
        if item_points is not None and item_points != "":
            item_points = int(item_points)
        else:
            item_points = 0
        assigned_to = item.get("assigned_to", "")
        if item_points > 0 and not item.get("points_claimed"):
            claim_user = assigned_to or user_id
            if claim_user and claim_user in self._data["points_users"]:
                item["points_claimed"] = True
                item["points_claimed_by"] = claim_user
                item["points_claimed_at"] = now_iso()
                self._data["points_users"][claim_user]["points"] = self._data["points_users"][claim_user].get("points", 0) + item_points
                self._data["points_users"][claim_user]["lifetime_points"] = self._data["points_users"][claim_user].get("lifetime_points", 0) + item_points
                self._append_history({
                    "id": generate_id()[:8],
                    "user_id": claim_user,
                    "user_name": self._data["points_users"][claim_user].get("name", ""),
                    "amount": item_points,
                    "reason": f"Completed: {item.get('text', 'item')}",
                    "item_type": "checklist",
                    "parent_id": checklist_id,
                    "item_index": item_index,
                    "timestamp": now_iso(),
                })
                self.hass.bus.async_fire("jottick_points_users_update", {"users": self._data["points_users"]})
                self._fire_history()

        checklist["updatedAt"] = now_iso()
        await self.async_save()
        if claim_user:
            await self.check_auto_achievements(claim_user)
        return True

    async def uncheck_item(self, checklist_id: str, item_index: str) -> bool:
        checklist = self._get_checklist(checklist_id)
        if not checklist:
            raise ValueError(f"Checklist {checklist_id} not found")
        target_list, idx = self._get_item_by_index(checklist["items"], item_index)
        target_list[idx]["completed"] = False
        target_list[idx].pop("completedAt", None)
        checklist["updatedAt"] = now_iso()
        await self.async_save()
        return True
    
    async def check_all_items(self, checklist_id: str) -> bool:
        def check_recursive(items):
            for item in items:
                if not item.get("completed"):
                    item["completedAt"] = now_iso()
                item["completed"] = True
                if "children" in item and item["children"]:
                    check_recursive(item["children"])
        
        for checklist in self._data["checklists"]:
            if checklist["id"] == checklist_id:
                check_recursive(checklist["items"])
                checklist["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Checklist {checklist_id} not found")

    async def uncheck_all_items(self, checklist_id: str) -> bool:
        def uncheck_recursive(items):
            for item in items:
                item["completed"] = False
                item.pop("completedAt", None)
                if "children" in item and item["children"]:
                    uncheck_recursive(item["children"])
        
        for checklist in self._data["checklists"]:
            if checklist["id"] == checklist_id:
                uncheck_recursive(checklist["items"])
                checklist["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Checklist {checklist_id} not found")
        
    async def delete_checklist_item(self, checklist_id: str, item_index: str) -> bool:
        for checklist in self._data["checklists"]:
            if checklist["id"] == checklist_id:
                target_list, idx = self._get_item_by_index(checklist["items"], item_index)
                del target_list[idx]
                checklist["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Checklist {checklist_id} not found")

    async def set_checklist_item_due_date(
        self, 
        checklist_id: str, 
        item_index: str, 
        due_date: str, 
        due_time: str = None,
        notify_overdue: bool = False
    ) -> bool:
        for checklist in self._data["checklists"]:
            if checklist["id"] == checklist_id:
                target_list, idx = self._get_item_by_index(checklist["items"], item_index)
                target_list[idx]["dueDate"] = due_date
                if due_time:
                    target_list[idx]["dueTime"] = due_time
                elif "dueTime" in target_list[idx]:
                    del target_list[idx]["dueTime"]
                target_list[idx]["notifyOverdue"] = notify_overdue
                checklist["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Checklist {checklist_id} not found")

    async def clear_checklist_item_due_date(self, checklist_id: str, item_index: str) -> bool:
        for checklist in self._data["checklists"]:
            if checklist["id"] == checklist_id:
                target_list, idx = self._get_item_by_index(checklist["items"], item_index)
                if "dueDate" in target_list[idx]:
                    del target_list[idx]["dueDate"]
                if "dueTime" in target_list[idx]:
                    del target_list[idx]["dueTime"]
                if "notifyOverdue" in target_list[idx]:
                    del target_list[idx]["notifyOverdue"]
                checklist["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Checklist {checklist_id} not found")
    
    def _apply_assignee(self, item: dict, assigned_to) -> None:
        if assigned_to is None:
            return
        if assigned_to == "":
            item.pop("assigned_to", None)
            return
        if assigned_to not in self._data.get("points_users", {}):
            raise ValueError(f"Points user {assigned_to} not found")
        item["assigned_to"] = assigned_to

    async def update_checklist_item(self, checklist_id: str, item_index: str, text: str = None, completed: bool = None, assigned_to: str = None) -> bool:
        for checklist in self._data["checklists"]:
            if checklist["id"] == checklist_id:
                target_list, idx = self._get_item_by_index(checklist["items"], item_index)
                self._apply_assignee(target_list[idx], assigned_to)
                if text is not None:
                    target_list[idx]["text"] = text
                if completed is not None:
                    if completed and not target_list[idx].get("completed"):
                        target_list[idx]["completedAt"] = now_iso()
                    elif not completed:
                        target_list[idx].pop("completedAt", None)
                    target_list[idx]["completed"] = completed
                checklist["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Checklist {checklist_id} not found")

    async def reorder_checklist_items(self, checklist_id: str, item_indices: list) -> bool:
        for checklist in self._data["checklists"]:
            if checklist["id"] == checklist_id:
                items = checklist["items"]
                try:
                    new_order = [items[int(i)] for i in item_indices]
                except (IndexError, ValueError) as e:
                    raise ValueError(f"Invalid item indices: {e}")
                if sorted(int(i) for i in item_indices) != list(range(len(items))):
                    raise ValueError("Item indices must list every item exactly once")
                checklist["items"] = new_order
                checklist["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Checklist {checklist_id} not found")
    
    async def create_task(self, title: str) -> dict:
        task = {
            "id": generate_id(),
            "title": title,
            "items": [],
            "statuses": [
                {"id": "todo", "label": "To Do", "color": "#6b7280", "order": 0},
                {"id": "in_progress", "label": "In Progress", "color": "#3b82f6", "order": 1},
                {"id": "completed", "label": "Completed", "color": "#10b981", "order": 2},
            ],
            "createdAt": now_iso(),
            "updatedAt": now_iso(),
        }
        self._data["tasks"].append(task)
        await self.async_save()
        return task

    async def update_task(self, task_id: str, title: str = None) -> dict:
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                if title is not None:
                    task["title"] = title
                task["updatedAt"] = now_iso()
                await self.async_save()
                return task
        raise ValueError(f"Task {task_id} not found")

    async def delete_task(self, task_id: str) -> bool:
        for i, task in enumerate(self._data["tasks"]):
            if task["id"] == task_id:
                del self._data["tasks"][i]
                self._forget_configs(task_id)
                await self.async_save()
                return True
        raise ValueError(f"Task {task_id} not found")

    async def add_task_item(self, task_id: str, text: str, status: str = "todo", parent_index: str = None, points: int = None, assigned_to: str = None, due_date: str = None, due_time: str = None) -> dict:
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                new_item = {"id": generate_item_id(), "text": text, "status": status, "children": [], "createdAt": now_iso()}
                if points is not None:
                    new_item["points"] = points
                if assigned_to:
                    new_item["assigned_to"] = assigned_to
                _apply_due(new_item, due_date, due_time)

                if parent_index is not None:
                    items = task["items"]
                    indices = [int(i) for i in str(parent_index).split(".")]
                    target = items
                    for idx in indices[:-1]:
                        target = target[idx].setdefault("children", [])
                    target[indices[-1]].setdefault("children", []).append(new_item)
                else:
                    task["items"].append(new_item)

                task["updatedAt"] = now_iso()
                await self.async_save()
                return new_item
        raise ValueError(f"Task {task_id} not found")

    async def update_task_item_status(self, task_id: str, item_index: str, status: str, user_id: str = None) -> bool:
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                target_list, idx = self._get_item_by_index(task["items"], item_index)
                item = target_list[idx]
                set_item_status(item, status)

                claim_user = None
                if status == "completed":
                    item_points = item.get("points", 0)
                    if item_points is not None and item_points != "":
                        item_points = int(item_points)
                    else:
                        item_points = 0
                    assigned_to = item.get("assigned_to", "")
                    if item_points > 0 and not item.get("points_claimed"):
                        claim_user = assigned_to or user_id
                        if claim_user and claim_user in self._data["points_users"]:
                            item["points_claimed"] = True
                            item["points_claimed_by"] = claim_user
                            item["points_claimed_at"] = now_iso()
                            self._data["points_users"][claim_user]["points"] = self._data["points_users"][claim_user].get("points", 0) + item_points
                            self._data["points_users"][claim_user]["lifetime_points"] = self._data["points_users"][claim_user].get("lifetime_points", 0) + item_points
                            self._append_history({
                                "id": generate_id()[:8],
                                "user_id": claim_user,
                                "user_name": self._data["points_users"][claim_user].get("name", ""),
                                "amount": item_points,
                                "reason": f"Completed: {item.get('text', 'item')}",
                                "item_type": "task",
                                "parent_id": task_id,
                                "item_index": item_index,
                                "timestamp": now_iso(),
                            })
                            self.hass.bus.async_fire("jottick_points_users_update", {"users": self._data["points_users"]})
                            self._fire_history()

                    def cascade_complete(items):
                        for child in items:
                            set_item_status(child, "completed")
                            if child.get("children"):
                                cascade_complete(child["children"])
                    cascade_complete(item.get("children", []))

                task["updatedAt"] = now_iso()
                await self.async_save()
                if claim_user:
                    await self.check_auto_achievements(claim_user)
                return True
        raise ValueError(f"Task {task_id} not found")

    async def delete_task_item(self, task_id: str, item_index: str) -> bool:
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                target_list, idx = self._get_item_by_index(task["items"], item_index)
                del target_list[idx]
                task["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Task {task_id} not found")

    async def create_task_status(self, task_id: str, status_id: str, label: str, color: str = None, order: int = None) -> dict:
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                new_status = {
                    "id": status_id,
                    "label": label,
                    "color": color or "#6b7280",
                    "order": order if order is not None else len(task.get("statuses", [])),
                }
                task.setdefault("statuses", []).append(new_status)
                task["updatedAt"] = now_iso()
                await self.async_save()
                return new_status
        raise ValueError(f"Task {task_id} not found")

    async def update_task_status(self, task_id: str, status_id: str, label: str = None, color: str = None, order: int = None) -> dict:
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                for status in task.get("statuses", []):
                    if status["id"] == status_id:
                        if label is not None:
                            status["label"] = label
                        if color is not None:
                            status["color"] = color
                        if order is not None:
                            status["order"] = order
                        task["updatedAt"] = now_iso()
                        await self.async_save()
                        return status
                raise ValueError(f"Status {status_id} not found")
        raise ValueError(f"Task {task_id} not found")

    async def delete_task_status(self, task_id: str, status_id: str, move_to: str = None) -> bool:
        if status_id in ("todo", "completed"):
            raise ValueError("The To Do and Completed statuses cannot be deleted")
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                statuses = task.get("statuses", [])
                for i, status in enumerate(statuses):
                    if status["id"] == status_id:
                        remaining = [s["id"] for s in statuses if s["id"] != status_id]
                        target = move_to if move_to in remaining else ("todo" if "todo" in remaining else (remaining[0] if remaining else "todo"))

                        def reassign(items):
                            for item in items:
                                if item.get("status") == status_id:
                                    set_item_status(item, target)
                                if item.get("children"):
                                    reassign(item["children"])

                        reassign(task.get("items", []))
                        del statuses[i]
                        task["updatedAt"] = now_iso()
                        await self.async_save()
                        return True
                raise ValueError(f"Status {status_id} not found")
        raise ValueError(f"Task {task_id} not found")

    def _default_points(self, kind: str) -> int:
        if self.settings is None:
            return 0
        key = "points_default_task_item" if kind == "task" else "points_default_list_item"
        try:
            return int(self.settings.get(key) or 0)
        except (TypeError, ValueError):
            return 0

    def _forget_configs(self, owner_id: str) -> None:
        changed = set()
        if self._data.get("reminders", {}).pop(owner_id, None) is not None:
            changed.add("reminders")
        recurring = self._data.get("recurring", {})
        for key in [k for k, v in recurring.items() if k == owner_id or (isinstance(v, dict) and v.get("parent_id") == owner_id)]:
            del recurring[key]
            changed.add("recurring")
        schedules = self._data.get("scheduled_notes", {})
        for key in [k for k, v in schedules.items() if isinstance(v, dict) and v.get("note_id") == owner_id]:
            del schedules[key]
            changed.add("scheduled_notes")
        if self.scheduler is not None:
            for key in changed:
                self.scheduler._publish(key)

    def _parent_collection(self, item_type: str, parent_id: str) -> dict:
        if item_type in ("checklist", "list"):
            parent = self._get_checklist(parent_id)
        elif item_type == "task":
            parent = self._get_task(parent_id)
        else:
            raise ValueError(f"Unknown item type {item_type}")
        if parent is None:
            raise ValueError(f"{item_type.title()} {parent_id} not found")
        return parent

    def resolve_item_path(self, item_type: str, parent_id: str, item_id: str) -> str:
        parent = self._parent_collection(item_type, parent_id)
        path = find_item_path(parent.get("items", []), item_id)
        if path is None:
            raise ValueError(f"Item {item_id} not found")
        return path

    async def move_item(self, item_type: str, parent_id: str, item_id: str, previous_item_id: str = None) -> bool:
        parent = self._parent_collection(item_type, parent_id)
        path = find_item_path(parent.get("items", []), item_id)
        if path is None:
            raise ValueError(f"Item {item_id} not found")
        siblings, idx = self._get_item_by_index(parent["items"], path)
        item = siblings.pop(idx)
        if previous_item_id:
            prev_idx = next((i for i, x in enumerate(siblings) if x.get("id") == previous_item_id), None)
            if prev_idx is None:
                siblings.insert(idx, item)
                raise ValueError("Items must share the same parent to be moved")
            siblings.insert(prev_idx + 1, item)
        else:
            siblings.insert(0, item)
        parent["updatedAt"] = now_iso()
        await self.async_save()
        return True

    async def set_task_item_due_date(
        self, 
        task_id: str, 
        item_index: str, 
        due_date: str, 
        due_time: str = None,
        notify_overdue: bool = False
    ) -> bool:
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                target_list, idx = self._get_item_by_index(task["items"], item_index)
                target_list[idx]["dueDate"] = due_date
                if due_time:
                    target_list[idx]["dueTime"] = due_time
                elif "dueTime" in target_list[idx]:
                    del target_list[idx]["dueTime"]
                target_list[idx]["notifyOverdue"] = notify_overdue
                task["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Task {task_id} not found")

    async def clear_task_item_due_date(self, task_id: str, item_index: str) -> bool:
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                target_list, idx = self._get_item_by_index(task["items"], item_index)
                if "dueDate" in target_list[idx]:
                    del target_list[idx]["dueDate"]
                if "dueTime" in target_list[idx]:
                    del target_list[idx]["dueTime"]
                if "notifyOverdue" in target_list[idx]:
                    del target_list[idx]["notifyOverdue"]
                task["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Task {task_id} not found")
    
    async def update_task_item(self, task_id: str, item_index: str, text: str = None, status: str = None, assigned_to: str = None) -> bool:
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                target_list, idx = self._get_item_by_index(task["items"], item_index)
                self._apply_assignee(target_list[idx], assigned_to)
                if text is not None:
                    target_list[idx]["text"] = text
                if status is not None:
                    set_item_status(target_list[idx], status)
                    if status == "completed":
                        def cascade_complete(items):
                            for item in items:
                                set_item_status(item, "completed")
                                if item.get("children"):
                                    cascade_complete(item["children"])
                        cascade_complete(target_list[idx].get("children", []))
                task["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Task {task_id} not found")

    async def reorder_task_items(self, task_id: str, item_indices: list) -> bool:
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                items = task["items"]
                try:
                    new_order = [items[int(i)] for i in item_indices]
                except (IndexError, ValueError) as e:
                    raise ValueError(f"Invalid item indices: {e}")
                if sorted(int(i) for i in item_indices) != list(range(len(items))):
                    raise ValueError("Item indices must list every item exactly once")
                task["items"] = new_order
                task["updatedAt"] = now_iso()
                await self.async_save()
                return True
        raise ValueError(f"Task {task_id} not found")

    async def duplicate_note(self, note_id: str, new_title: str = None) -> dict:
        for note in self._data["notes"]:
            if note["id"] == note_id:
                new_note = copy.deepcopy(note)
                new_note["id"] = generate_id()
                new_note["title"] = new_title or f"{note['title']} (copy)"
                new_note["createdAt"] = now_iso()
                new_note["updatedAt"] = now_iso()
                self._data["notes"].append(new_note)
                await self.async_save()
                return new_note
        raise ValueError(f"Note {note_id} not found")

    async def duplicate_checklist(self, checklist_id: str, new_title: str = None) -> dict:
        for checklist in self._data["checklists"]:
            if checklist["id"] == checklist_id:
                new_checklist = copy.deepcopy(checklist)
                new_checklist["id"] = generate_id()
                regenerate_item_ids(new_checklist.get("items", []))
                new_checklist["title"] = new_title or f"{checklist['title']} (copy)"
                new_checklist["createdAt"] = now_iso()
                new_checklist["updatedAt"] = now_iso()
                self._data["checklists"].append(new_checklist)
                await self.async_save()
                return new_checklist
        raise ValueError(f"Checklist {checklist_id} not found")

    async def duplicate_task(self, task_id: str, new_title: str = None) -> dict:
        for task in self._data["tasks"]:
            if task["id"] == task_id:
                new_task = copy.deepcopy(task)
                new_task["id"] = generate_id()
                regenerate_item_ids(new_task.get("items", []))
                new_task["title"] = new_title or f"{task['title']} (copy)"
                new_task["createdAt"] = now_iso()
                new_task["updatedAt"] = now_iso()
                self._data["tasks"].append(new_task)
                await self.async_save()
                return new_task
        raise ValueError(f"Task {task_id} not found")

    async def create_points_user(self, name: str, user_id: str = None, linked_ha_user: str = None, linked_device: str = None) -> dict:
        if not user_id:
            user_id = generate_id()[:8]
        validate_id(user_id, "user_id")

        if user_id in self._data["points_users"]:
            raise ValueError(f"User ID {user_id} already exists")

        user = {
            "id": user_id,
            "name": name,
            "points": 0,
            "lifetime_points": 0,
            "linked_ha_user": linked_ha_user,
            "linked_device": linked_device,
            "created_at": now_iso(),
        }

        self._data["points_users"][user_id] = user
        await self.async_save()

        self.hass.bus.async_fire("jottick_points_users_update", {
            "users": self._data["points_users"]
        })

        return user

    async def update_points_user(self, user_id: str, name: str = None, linked_ha_user: str = None, linked_device: str = None) -> dict:
        if user_id not in self._data["points_users"]:
            raise ValueError(f"User {user_id} not found")

        user = self._data["points_users"][user_id]
        if name is not None:
            user["name"] = name
        if linked_ha_user is not None:
            user["linked_ha_user"] = linked_ha_user
        if linked_device is not None:
            user["linked_device"] = linked_device

        await self.async_save()

        self.hass.bus.async_fire("jottick_points_users_update", {
            "users": self._data["points_users"]
        })

        return user

    async def delete_points_user(self, user_id: str) -> bool:
        if user_id not in self._data["points_users"]:
            raise ValueError(f"User {user_id} not found")

        del self._data["points_users"][user_id]
        await self.async_save()

        self.hass.bus.async_fire("jottick_points_users_update", {
            "users": self._data["points_users"]
        })

        return True

    async def adjust_user_points(self, user_id: str, amount: int, reason: str = "", admin_id: str = None) -> dict:
        if user_id not in self._data["points_users"]:
            raise ValueError(f"User {user_id} not found")

        user = self._data["points_users"][user_id]
        old_points = user["points"]
        user["points"] += amount

        if amount > 0:
            user["lifetime_points"] = user.get("lifetime_points", 0) + amount

        history_entry = {
            "id": generate_id()[:8],
            "user_id": user_id,
            "user_name": user["name"],
            "amount": amount,
            "old_balance": old_points,
            "new_balance": user["points"],
            "reason": reason,
            "type": "adjustment",
            "admin_id": admin_id,
            "timestamp": now_iso(),
        }

        self._append_history(history_entry)


        await self.async_save()

        self.hass.bus.async_fire("jottick_points_users_update", {
            "users": self._data["points_users"]
        })
        self._fire_history()

        if amount > 0:
            await self.check_auto_achievements(user_id)

        return user

    async def claim_item_points(
        self,
        user_id: str,
        item_type: str,
        parent_id: str,
        item_index: str,
        points: int = None,
        claimed_by_admin: str = None
    ) -> dict:
        if user_id not in self._data["points_users"]:
            raise ValueError(f"User {user_id} not found")

        item_text = ""
        parent_title = ""

        if item_type == "checklist":
            for checklist in self._data["checklists"]:
                if checklist["id"] == parent_id:
                    target_list, idx = self._get_item_by_index(checklist["items"], item_index)
                    item = target_list[idx]
                    item_text = item.get("text", "")
                    parent_title = checklist.get("title", "")

                    if item.get("points_claimed"):
                        raise ValueError("Points already claimed for this item")

                    assigned_to = item.get("assigned_to", "")
                    if assigned_to and assigned_to != user_id and not claimed_by_admin:
                        assigned_user = self._data["points_users"].get(assigned_to, {})
                        raise ValueError(f"This item is assigned to {assigned_user.get('name', 'another user')}. Only they can claim it.")

                    if points is None:
                        points = item.get("points")
                        if points is not None and points != "":
                            points = int(points)
                        else:
                            points = self._default_points("checklist")

                    if points == 0:
                        raise ValueError("This item has no points assigned")

                    item["points_claimed"] = True
                    item["points_claimed_by"] = user_id
                    item["points_claimed_at"] = now_iso()
                    checklist["updatedAt"] = now_iso()
                    break
            else:
                raise ValueError(f"Checklist {parent_id} not found")

        elif item_type == "task":
            for task in self._data["tasks"]:
                if task["id"] == parent_id:
                    target_list, idx = self._get_item_by_index(task["items"], item_index)
                    item = target_list[idx]
                    item_text = item.get("text", "")
                    parent_title = task.get("title", "")

                    if item.get("points_claimed"):
                        raise ValueError("Points already claimed for this item")

                    assigned_to = item.get("assigned_to", "")
                    if assigned_to and assigned_to != user_id and not claimed_by_admin:
                        assigned_user = self._data["points_users"].get(assigned_to, {})
                        raise ValueError(f"This item is assigned to {assigned_user.get('name', 'another user')}. Only they can claim it.")

                    if points is None:
                        points = item.get("points")
                        if points is not None and points != "":
                            points = int(points)
                        else:
                            points = self._default_points("task")

                    if points == 0:
                        raise ValueError("This item has no points assigned")

                    item["points_claimed"] = True
                    item["points_claimed_by"] = user_id
                    item["points_claimed_at"] = now_iso()
                    task["updatedAt"] = now_iso()
                    break
            else:
                raise ValueError(f"Task {parent_id} not found")
        else:
            raise ValueError(f"Unknown item type: {item_type}")

        user = self._data["points_users"][user_id]
        old_points = user["points"]
        user["points"] += points
        user["lifetime_points"] = user.get("lifetime_points", 0) + points

        history_entry = {
            "id": generate_id()[:8],
            "user_id": user_id,
            "user_name": user["name"],
            "amount": points,
            "old_balance": old_points,
            "new_balance": user["points"],
            "reason": f"Completed: {item_text}" if item_text else "Item completed",
            "type": "claim",
            "item_type": item_type,
            "parent_id": parent_id,
            "parent_title": parent_title,
            "item_index": item_index,
            "claimed_by_admin": claimed_by_admin,
            "timestamp": now_iso(),
        }

        self._append_history(history_entry)


        await self.async_save()

        self.hass.bus.async_fire("jottick_points_users_update", {
            "users": self._data["points_users"]
        })
        self._fire_history()

        await self.check_auto_achievements(user_id)

        return {"user": user, "points_earned": points, "history_entry": history_entry}

    async def set_item_points(self, item_type: str, parent_id: str, item_index: str, points: int) -> bool:
        if item_type == "checklist":
            for checklist in self._data["checklists"]:
                if checklist["id"] == parent_id:
                    target_list, idx = self._get_item_by_index(checklist["items"], item_index)
                    target_list[idx]["points"] = points
                    checklist["updatedAt"] = now_iso()
                    await self.async_save()
                    return True
            raise ValueError(f"Checklist {parent_id} not found")

        elif item_type == "task":
            for task in self._data["tasks"]:
                if task["id"] == parent_id:
                    target_list, idx = self._get_item_by_index(task["items"], item_index)
                    target_list[idx]["points"] = points
                    task["updatedAt"] = now_iso()
                    await self.async_save()
                    return True
            raise ValueError(f"Task {parent_id} not found")

        raise ValueError(f"Unknown item type: {item_type}")

    async def create_prize(self, name: str, cost: int, description: str = "", quantity: int = -1) -> dict:
        prize = {
            "id": generate_id()[:8],
            "name": name,
            "description": description,
            "cost": cost,
            "quantity": quantity,
            "redeemed_count": 0,
            "created_at": now_iso(),
        }

        self._data["points_prizes"].append(prize)
        await self.async_save()

        self.hass.bus.async_fire("jottick_points_prizes_update", {
            "prizes": self._data["points_prizes"]
        })

        return prize

    async def update_prize(self, prize_id: str, name: str = None, cost: int = None, description: str = None, quantity: int = None) -> dict:
        for prize in self._data["points_prizes"]:
            if prize["id"] == prize_id:
                if name is not None:
                    prize["name"] = name
                if cost is not None:
                    prize["cost"] = cost
                if description is not None:
                    prize["description"] = description
                if quantity is not None:
                    prize["quantity"] = quantity

                await self.async_save()

                self.hass.bus.async_fire("jottick_points_prizes_update", {
                    "prizes": self._data["points_prizes"]
                })

                return prize

        raise ValueError(f"Prize {prize_id} not found")

    async def delete_prize(self, prize_id: str) -> bool:
        for i, prize in enumerate(self._data["points_prizes"]):
            if prize["id"] == prize_id:
                del self._data["points_prizes"][i]
                await self.async_save()

                self.hass.bus.async_fire("jottick_points_prizes_update", {
                    "prizes": self._data["points_prizes"]
                })

                return True

        raise ValueError(f"Prize {prize_id} not found")

    async def redeem_prize(self, user_id: str, prize_id: str) -> dict:
        if user_id not in self._data["points_users"]:
            raise ValueError(f"User {user_id} not found")

        prize = None
        for p in self._data["points_prizes"]:
            if p["id"] == prize_id:
                prize = p
                break

        if prize is None:
            raise ValueError(f"Prize {prize_id} not found")

        user = self._data["points_users"][user_id]

        if user["points"] < prize["cost"]:
            raise ValueError(f"Insufficient points. Need {prize['cost']}, have {user['points']}")

        if prize["quantity"] != -1 and prize["quantity"] <= prize.get("redeemed_count", 0):
            raise ValueError("Prize is out of stock")

        old_points = user["points"]
        user["points"] -= prize["cost"]
        prize["redeemed_count"] = prize.get("redeemed_count", 0) + 1

        history_entry = {
            "id": generate_id()[:8],
            "user_id": user_id,
            "user_name": user["name"],
            "amount": -prize["cost"],
            "old_balance": old_points,
            "new_balance": user["points"],
            "reason": f"Redeemed: {prize['name']}",
            "type": "redemption",
            "prize_id": prize_id,
            "prize_name": prize["name"],
            "timestamp": now_iso(),
        }

        self._append_history(history_entry)


        await self.async_save()

        self.hass.bus.async_fire("jottick_points_users_update", {
            "users": self._data["points_users"]
        })
        self.hass.bus.async_fire("jottick_points_prizes_update", {
            "prizes": self._data["points_prizes"]
        })
        self._fire_history()

        return {"user": user, "prize": prize, "history_entry": history_entry}

    async def set_points_admins(self, admin_ids: list) -> list:
        self._data["points_admins"] = admin_ids
        await self.async_save()

        self.hass.bus.async_fire("jottick_points_admins_update", {
            "admins": self._data["points_admins"]
        })

        return admin_ids

    async def add_points_admin(self, admin_id: str) -> list:
        if admin_id not in self._data["points_admins"]:
            self._data["points_admins"].append(admin_id)
            await self.async_save()

            self.hass.bus.async_fire("jottick_points_admins_update", {
                "admins": self._data["points_admins"]
            })

        return self._data["points_admins"]

    async def remove_points_admin(self, admin_id: str) -> list:
        if admin_id in self._data["points_admins"]:
            self._data["points_admins"].remove(admin_id)
            await self.async_save()

            self.hass.bus.async_fire("jottick_points_admins_update", {
                "admins": self._data["points_admins"]
            })

        return self._data["points_admins"]

    async def reset_user_points(self, user_id: str, admin_id: str = None) -> dict:
        if user_id not in self._data["points_users"]:
            raise ValueError(f"User {user_id} not found")

        user = self._data["points_users"][user_id]
        old_points = user["points"]
        user["points"] = 0

        history_entry = {
            "id": generate_id()[:8],
            "user_id": user_id,
            "user_name": user["name"],
            "amount": -old_points,
            "old_balance": old_points,
            "new_balance": 0,
            "reason": "Points reset by admin",
            "type": "reset",
            "admin_id": admin_id,
            "timestamp": now_iso(),
        }

        self._append_history(history_entry)

        await self.async_save()

        self.hass.bus.async_fire("jottick_points_users_update", {
            "users": self._data["points_users"]
        })
        self._fire_history()

        return user

    async def deduct_user_points(self, user_id: str, amount: int, reason: str, admin_id: str = None) -> dict:
        if user_id not in self._data["points_users"]:
            raise ValueError(f"User {user_id} not found")

        if amount is None:
            raise ValueError("Amount is required")

        if amount <= 0:
            raise ValueError("Amount must be positive")

        user = self._data["points_users"][user_id]
        old_points = user["points"]
        user["points"] = max(0, user["points"] - amount)

        history_entry = {
            "id": generate_id()[:8],
            "user_id": user_id,
            "user_name": user["name"],
            "amount": -amount,
            "old_balance": old_points,
            "new_balance": user["points"],
            "reason": reason or "Points deducted",
            "type": "penalty",
            "admin_id": admin_id,
            "timestamp": now_iso(),
        }

        self._append_history(history_entry)


        await self.async_save()

        self.hass.bus.async_fire("jottick_points_users_update", {
            "users": self._data["points_users"]
        })
        self._fire_history()

        return {"user": user, "points_deducted": amount, "history_entry": history_entry}

    async def create_achievement(self, name: str, description: str = "", points_threshold: int = 0, achievement_id: str = None) -> dict:
        if not achievement_id:
            achievement_id = generate_id()[:8]
        validate_id(achievement_id, "achievement_id")

        for a in self._data.get("achievements", []):
            if a["id"] == achievement_id:
                raise ValueError(f"Achievement ID {achievement_id} already exists")

        achievement = {
            "id": achievement_id,
            "name": name,
            "description": description,
            "image": "",
            "points_threshold": points_threshold,
            "created_at": now_iso(),
        }

        if "achievements" not in self._data:
            self._data["achievements"] = []
        self._data["achievements"].append(achievement)
        await self.async_save()

        self.hass.bus.async_fire("jottick_achievements_update", {
            "achievements": self._data["achievements"]
        })

        return achievement

    async def update_achievement(self, achievement_id: str, name: str = None, description: str = None, points_threshold: int = None) -> dict:
        for achievement in self._data.get("achievements", []):
            if achievement["id"] == achievement_id:
                if name is not None:
                    achievement["name"] = name
                if description is not None:
                    achievement["description"] = description
                if points_threshold is not None:
                    achievement["points_threshold"] = points_threshold

                await self.async_save()

                self.hass.bus.async_fire("jottick_achievements_update", {
                    "achievements": self._data["achievements"]
                })

                return achievement

        raise ValueError(f"Achievement {achievement_id} not found")

    async def delete_achievement(self, achievement_id: str) -> bool:
        achievements = self._data.get("achievements", [])
        for i, achievement in enumerate(achievements):
            if achievement["id"] == achievement_id:
                if achievement.get("image"):
                    img_path = self.hass.config.path(POINTS_DIR, f"achievement_{achievement_id}")
                    await self.hass.async_add_executor_job(_remove_achievement_images, img_path)

                del achievements[i]
                await self.async_save()

                self.hass.bus.async_fire("jottick_achievements_update", {
                    "achievements": self._data["achievements"]
                })

                return True

        raise ValueError(f"Achievement {achievement_id} not found")

    async def award_achievement(self, user_id: str, achievement_id: str, admin_id: str = None) -> dict:
        if user_id not in self._data["points_users"]:
            raise ValueError(f"User {user_id} not found")

        achievement = None
        for a in self._data.get("achievements", []):
            if a["id"] == achievement_id:
                achievement = a
                break

        if achievement is None:
            raise ValueError(f"Achievement {achievement_id} not found")

        if "user_achievements" not in self._data:
            self._data["user_achievements"] = {}
        if user_id not in self._data["user_achievements"]:
            self._data["user_achievements"][user_id] = []

        for ua in self._data["user_achievements"][user_id]:
            if ua["achievement_id"] == achievement_id:
                raise ValueError("User already has this achievement")

        user_achievement = {
            "achievement_id": achievement_id,
            "awarded_at": now_iso(),
            "awarded_by": admin_id,
        }

        self._data["user_achievements"][user_id].append(user_achievement)

        await self.async_save()

        self.hass.bus.async_fire("jottick_user_achievements_update", {
            "user_achievements": self._data["user_achievements"]
        })

        user = self._data["points_users"][user_id]
        return {"user": user, "achievement": achievement}

    async def revoke_achievement(self, user_id: str, achievement_id: str) -> bool:
        if user_id not in self._data.get("user_achievements", {}):
            raise ValueError(f"User {user_id} has no achievements")

        user_achievements = self._data["user_achievements"][user_id]
        for i, ua in enumerate(user_achievements):
            if ua["achievement_id"] == achievement_id:
                del user_achievements[i]
                await self.async_save()

                self.hass.bus.async_fire("jottick_user_achievements_update", {
                    "user_achievements": self._data["user_achievements"]
                })

                return True

        raise ValueError("User does not have this achievement")

    async def clear_points_data(self, scope: str) -> None:
        scopes = {
            "users": ("points_users", {}, "jottick_points_users_update", "users"),
            "history": ("points_history", [], "jottick_points_history_update", "history"),
            "prizes": ("points_prizes", [], "jottick_points_prizes_update", "prizes"),
            "achievements": ("achievements", [], "jottick_achievements_update", "achievements"),
            "user_achievements": ("user_achievements", {}, "jottick_user_achievements_update", "user_achievements"),
        }
        if scope not in scopes:
            raise ValueError(f"Unknown scope: {scope}")
        key, empty, event, field = scopes[scope]
        self._data[key] = copy.deepcopy(empty)
        if scope == "users":
            self._data["user_achievements"] = {}
            self._data["points_admins"] = []
            self.hass.bus.async_fire("jottick_user_achievements_update", {"user_achievements": {}})
            self.hass.bus.async_fire("jottick_points_admins_update", {"admins": []})
        await self.async_save()
        self.hass.bus.async_fire(event, {field: copy.deepcopy(empty)})

    async def check_auto_achievements(self, user_id: str) -> list:
        if user_id not in self._data.get("points_users", {}):
            return []

        user = self._data["points_users"][user_id]
        lifetime_points = user.get("lifetime_points", 0)

        user_achievement_ids = set()
        for ua in self._data.get("user_achievements", {}).get(user_id, []):
            user_achievement_ids.add(ua["achievement_id"])

        awarded = []
        for achievement in self._data.get("achievements", []):
            threshold = achievement.get("points_threshold", 0)
            if threshold <= 0 or achievement["id"] in user_achievement_ids:
                continue

            if lifetime_points >= threshold:
                if "user_achievements" not in self._data:
                    self._data["user_achievements"] = {}
                if user_id not in self._data["user_achievements"]:
                    self._data["user_achievements"][user_id] = []

                user_achievement = {
                    "achievement_id": achievement["id"],
                    "awarded_at": now_iso(),
                    "awarded_by": "auto",
                }
                self._data["user_achievements"][user_id].append(user_achievement)
                awarded.append(achievement)

        if awarded:
            await self.async_save()
            self.hass.bus.async_fire("jottick_user_achievements_update", {
                "user_achievements": self._data["user_achievements"]
            })

        return awarded

    async def import_ical(self, url: str, name: str = None, auto_refresh: bool = True) -> dict:
        try:
            for source in self._data.get("ical_sources", []):
                if source["url"] == url:
                    raise ValueError(f"iCal source already imported: {url}")
            
            ical_data = await fetch_ical(self.hass, url)
            events = await self.hass.async_add_executor_job(self._parse_ical_data, ical_data, url)
            
            source_record = {
                "id": generate_id()[:8],
                "url": url,
                "name": strip_markup(name or url.split("/")[-1].replace(".ics", ""))[:100] or "Imported",
                "auto_refresh": auto_refresh,
                "last_refresh": now_iso(),
                "event_count": len(events),
            }
            
            if "ical_sources" not in self._data:
                self._data["ical_sources"] = []
            self._data["ical_sources"].append(source_record)
            
            if "imported_events" not in self._data:
                self._data["imported_events"] = []
            self._data["imported_events"].extend(events)
            
            await self.async_save()
            
            self.hass.bus.async_fire("jottick_ical_sources_update", {
                "sources": self.public_ical_sources()
            })
            self.hass.bus.async_fire("jottick_imported_events_update", {
                "event_count": len(self._data["imported_events"])
            })

            return source_record
            
        except (aiohttp.ClientError, TimeoutError) as e:
            _LOGGER.error("Failed to fetch iCal from %s: %s", redact_url(url), type(e).__name__)
            raise ValueError(f"Failed to fetch iCal: {e}") from e

    def _parse_ical_datetime(self, dt_line: str, event_data: str) -> tuple:
        date_str = None
        time_str = None
        is_all_day = False

        if 'VALUE=DATE' in dt_line and 'VALUE=DATE-TIME' not in dt_line:
            is_all_day = True
            match = re.search(r':(\d{8})$', dt_line)
            if match:
                dt_val = match.group(1)
                date_str = f"{dt_val[:4]}-{dt_val[4:6]}-{dt_val[6:8]}"
            return date_str, None, is_all_day

        tzid = None
        tzid_match = re.search(r'TZID=([^:;]+)', dt_line)
        if tzid_match:
            tzid = tzid_match.group(1)

        value_match = re.search(r':(\d{8}(?:T\d{6}Z?)?)$', dt_line)
        if not value_match:
            return None, None, False

        dt_val = value_match.group(1)

        if len(dt_val) >= 8:
            date_str = f"{dt_val[:4]}-{dt_val[4:6]}-{dt_val[6:8]}"

        if len(dt_val) >= 15:
            hour = int(dt_val[9:11])
            minute = int(dt_val[11:13])
            second = int(dt_val[13:15]) if len(dt_val) >= 15 else 0

            is_utc = dt_val.endswith('Z')

            try:
                dt = datetime(
                    int(dt_val[:4]), int(dt_val[4:6]), int(dt_val[6:8]),
                    hour, minute, second
                )

                if is_utc:
                    dt = dt.replace(tzinfo=ZoneInfo('UTC'))
                    local_tz = self.hass.config.time_zone
                    if local_tz:
                        try:
                            dt = dt.astimezone(ZoneInfo(local_tz))
                        except Exception:
                            pass
                elif tzid:
                    try:
                        dt = dt.replace(tzinfo=ZoneInfo(tzid))
                        local_tz = self.hass.config.time_zone
                        if local_tz:
                            dt = dt.astimezone(ZoneInfo(local_tz))
                    except Exception:
                        pass

                date_str = dt.strftime("%Y-%m-%d")
                time_str = dt.strftime("%H:%M")
            except Exception as e:
                _LOGGER.debug("Error parsing datetime %s: %s", dt_val, e)
                time_str = f"{dt_val[9:11]}:{dt_val[11:13]}"

        return date_str, time_str, is_all_day

    def _parse_ical_data(self, ical_data: str, source_url: str) -> list:
        events = []

        ical_data = re.sub(r'\r?\n[ \t]', '', ical_data)
        ical_data = ical_data.replace('\r\n', '\n').replace('\r', '\n')

        vtimezone_pattern = re.compile(r'BEGIN:VTIMEZONE(.*?)END:VTIMEZONE', re.DOTALL)
        timezones = {}
        for tz_match in vtimezone_pattern.finditer(ical_data):
            tz_data = tz_match.group(1)
            tzid_match = re.search(r'^TZID:(.+?)$', tz_data, re.MULTILINE)
            if tzid_match:
                timezones[tzid_match.group(1).strip()] = tz_data

        vevent_pattern = re.compile(r'BEGIN:VEVENT(.*?)END:VEVENT', re.DOTALL)

        for match in vevent_pattern.finditer(ical_data):
            event_data = match.group(1)

            event = {
                "id": f"imported_{generate_id()[:8]}",
                "source_url": source_url,
                "editable": False,
            }

            uid_match = re.search(r'^UID[;:](.+?)$', event_data, re.MULTILINE)
            if uid_match:
                uid_val = uid_match.group(1).strip()
                if ':' in uid_val:
                    uid_val = uid_val.split(':', 1)[-1]
                event["original_uid"] = uid_val

            summary_match = re.search(r'^SUMMARY[;:](.+?)$', event_data, re.MULTILINE)
            if summary_match:
                title = summary_match.group(1).strip()
                if ';' in title.split(':')[0] if ':' in title else False:
                    title = title.split(':', 1)[-1] if ':' in title else title
                elif ':' in title and not title.startswith('\\'):
                    parts = title.split(':')
                    if len(parts) > 1 and '=' in parts[0]:
                        title = ':'.join(parts[1:])
                event["title"] = strip_markup(title.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").replace("\\\\", "\\"))[:300]
            else:
                event["title"] = "Untitled Event"

            desc_match = re.search(r'^DESCRIPTION[;:](.+?)$', event_data, re.MULTILINE)
            if desc_match:
                desc = desc_match.group(1).strip()
                if ':' in desc:
                    parts = desc.split(':')
                    if len(parts) > 1 and '=' in parts[0]:
                        desc = ':'.join(parts[1:])
                event["description"] = strip_markup(desc.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\"))[:2000]

            dtstart_match = re.search(r'^(DTSTART[^:\n]*:\S+)$', event_data, re.MULTILINE)
            if dtstart_match:
                dtstart_line = dtstart_match.group(1)
                start_date, start_time, is_all_day = self._parse_ical_datetime(dtstart_line, event_data)
                if start_date:
                    event["date"] = start_date
                    if start_time and not is_all_day:
                        event["time"] = start_time
                    event["all_day"] = is_all_day

            dtend_match = re.search(r'^(DTEND[^:\n]*:\S+)$', event_data, re.MULTILINE)
            if dtend_match:
                dtend_line = dtend_match.group(1)
                end_date, end_time, end_is_all_day = self._parse_ical_datetime(dtend_line, event_data)
                if end_date:
                    event["end_date"] = end_date
                    if end_time and not end_is_all_day:
                        event["end_time"] = end_time

            if "end_date" not in event:
                duration_match = re.search(r'^DURATION:(.+?)$', event_data, re.MULTILINE)
                if duration_match and "date" in event:
                    duration = duration_match.group(1).strip()
                    try:
                        days = 0
                        hours = 0
                        minutes = 0

                        day_match = re.search(r'(\d+)D', duration)
                        if day_match:
                            days = int(day_match.group(1))

                        hour_match = re.search(r'(\d+)H', duration)
                        if hour_match:
                            hours = int(hour_match.group(1))

                        min_match = re.search(r'(\d+)M', duration)
                        if min_match and 'T' in duration:
                            minutes = int(min_match.group(1))

                        start_dt = datetime.strptime(event["date"], "%Y-%m-%d")
                        if event.get("time"):
                            start_dt = datetime.strptime(f"{event['date']} {event['time']}", "%Y-%m-%d %H:%M")

                        end_dt = start_dt + timedelta(days=days, hours=hours, minutes=minutes)
                        event["end_date"] = end_dt.strftime("%Y-%m-%d")
                        if hours or minutes:
                            event["end_time"] = end_dt.strftime("%H:%M")
                    except Exception as e:
                        _LOGGER.debug("Error parsing duration %s: %s", duration, e)

            location_match = re.search(r'^LOCATION[;:](.+?)$', event_data, re.MULTILINE)
            if location_match:
                loc = location_match.group(1).strip()
                if ':' in loc:
                    parts = loc.split(':')
                    if len(parts) > 1 and '=' in parts[0]:
                        loc = ':'.join(parts[1:])
                event["location"] = strip_markup(loc.replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\"))[:300]

            rrule_match = re.search(r'^RRULE:(.+?)$', event_data, re.MULTILINE)
            if rrule_match:
                rrule = rrule_match.group(1).strip()
                event["rrule"] = rrule

                excluded = set()
                for exdate_line in re.findall(r'^EXDATE[^:\n]*:(.+?)$', event_data, re.MULTILINE):
                    for value in re.findall(r'\d{8}', exdate_line):
                        excluded.add(f"{value[:4]}-{value[4:6]}-{value[6:8]}")

                recurring_events = [
                    e for e in self._expand_rrule(event, rrule)
                    if e.get("date") not in excluded
                ]
                if recurring_events:
                    events.extend(recurring_events)
                continue

            status_match = re.search(r'^STATUS:(.+?)$', event_data, re.MULTILINE)
            if status_match:
                event["status"] = status_match.group(1).strip()

            categories_match = re.search(r'^CATEGORIES[;:](.+?)$', event_data, re.MULTILINE)
            if categories_match:
                cats = categories_match.group(1).strip()
                if ':' in cats:
                    parts = cats.split(':')
                    if len(parts) > 1 and '=' in parts[0]:
                        cats = ':'.join(parts[1:])
                event["categories"] = [strip_markup(c.strip())[:50] for c in cats.split(',')][:20]

            if "date" in event:
                events.append(event)

        _LOGGER.debug("Parsed %s events from iCal source %s", len(events), redact_url(source_url))
        return events

    def _expand_rrule(self, base_event: dict, rrule: str, max_instances: int = 52) -> list:
        events = []

        try:
            rrule_parts = {}
            for part in rrule.split(';'):
                if '=' in part:
                    key, value = part.split('=', 1)
                    rrule_parts[key] = value

            freq = rrule_parts.get('FREQ', 'DAILY')
            count = int(rrule_parts.get('COUNT', max_instances))
            interval = max(1, int(rrule_parts.get('INTERVAL', 1)))
            until = rrule_parts.get('UNTIL')
            byday = rrule_parts.get('BYDAY', '').split(',') if 'BYDAY' in rrule_parts else []

            count = min(count, max_instances)

            base_date = datetime.strptime(base_event["date"], "%Y-%m-%d")
            base_time = base_event.get("time")
            span = timedelta(0)
            if base_event.get("end_date"):
                try:
                    span = datetime.strptime(base_event["end_date"], "%Y-%m-%d") - base_date
                except ValueError:
                    span = timedelta(0)

            until_date = None
            if until:
                try:
                    if len(until) == 8:
                        until_date = datetime.strptime(until, "%Y%m%d")
                    elif len(until) >= 15:
                        until_date = datetime.strptime(until[:15], "%Y%m%dT%H%M%S")
                except Exception:
                    pass

            day_map = {'MO': 0, 'TU': 1, 'WE': 2, 'TH': 3, 'FR': 4, 'SA': 5, 'SU': 6}

            current_date = base_date
            generated = 0
            iterations = 0

            while generated < count and iterations < MAX_RRULE_ITERATIONS:
                iterations += 1
                if until_date and current_date > until_date:
                    break

                if freq == 'WEEKLY' and byday:
                    week_start = current_date - timedelta(days=current_date.weekday())
                    for day_code in byday:
                        clean_day = ''.join(c for c in day_code if c.isalpha())
                        if clean_day in day_map:
                            day_offset = day_map[clean_day]
                            event_date = week_start + timedelta(days=day_offset)

                            if event_date >= base_date and generated < count:
                                if until_date and event_date > until_date:
                                    continue

                                new_event = base_event.copy()
                                new_event["id"] = f"imported_{generate_id()[:8]}"
                                new_event["date"] = event_date.strftime("%Y-%m-%d")
                                if "end_date" in base_event:
                                    new_event["end_date"] = (event_date + span).strftime("%Y-%m-%d")
                                new_event["recurring"] = True
                                events.append(new_event)
                                generated += 1

                    current_date += timedelta(weeks=interval)
                else:
                    new_event = base_event.copy()
                    new_event["id"] = f"imported_{generate_id()[:8]}"
                    new_event["date"] = current_date.strftime("%Y-%m-%d")
                    if "end_date" in base_event:
                        new_event["end_date"] = (current_date + span).strftime("%Y-%m-%d")
                    new_event["recurring"] = True
                    events.append(new_event)
                    generated += 1

                    if freq == 'DAILY':
                        current_date += timedelta(days=interval)
                    elif freq == 'WEEKLY':
                        current_date += timedelta(weeks=interval)
                    elif freq == 'MONTHLY':
                        month = current_date.month + interval
                        year = current_date.year + (month - 1) // 12
                        month = ((month - 1) % 12) + 1
                        day = min(base_date.day, monthrange(year, month)[1])
                        current_date = current_date.replace(year=year, month=month, day=day)
                    elif freq == 'YEARLY':
                        year = current_date.year + interval
                        day = min(base_date.day, monthrange(year, current_date.month)[1])
                        current_date = current_date.replace(year=year, day=day)
                    else:
                        break

        except Exception as e:
            _LOGGER.debug("Error expanding RRULE %s: %s", rrule, e)
            return [base_event]

        return events if events else [base_event]

    async def remove_ical_import(self, url: str = None, source_id: str = None) -> bool:
        if not url and not source_id:
            raise ValueError("source_id or url required")
        sources = self._data.get("ical_sources", [])
        for i, source in enumerate(sources):
            if (source_id and source.get("id") == source_id) or (url and source["url"] == url):
                url = source["url"]
                del sources[i]
                break
        else:
            raise ValueError("iCal source not found")
        
        self._data["imported_events"] = [
            e for e in self._data.get("imported_events", [])
            if e.get("source_url") != url
        ]
        
        await self.async_save()
        
        self.hass.bus.async_fire("jottick_ical_sources_update", {
            "sources": self.public_ical_sources()
        })
        self.hass.bus.async_fire("jottick_imported_events_update", {
            "event_count": len(self._data["imported_events"])
        })

        return True

    async def refresh_ical_imports(self) -> dict:
        results = {"refreshed": 0, "errors": []}
        
        for source in self._data.get("ical_sources", []):
            if not source.get("auto_refresh", True):
                continue
            
            try:
                ical_data = await fetch_ical(self.hass, source["url"])
                events = await self.hass.async_add_executor_job(self._parse_ical_data, ical_data, source["url"])

                self._data["imported_events"] = [
                    e for e in self._data.get("imported_events", [])
                    if e.get("source_url") != source["url"]
                ]
                self._data["imported_events"].extend(events)

                source["last_refresh"] = now_iso()
                source["event_count"] = len(events)
                
                results["refreshed"] += 1
                
            except (ValueError, aiohttp.ClientError, TimeoutError) as e:
                _LOGGER.error("Failed to refresh iCal from %s: %s", redact_url(source["url"]), type(e).__name__)
                results["errors"].append({
                    "id": source.get("id"),
                    "url": redact_url(source["url"]),
                    "error": str(e)
                })
                for event in self._data.get("imported_events", []):
                    if event.get("source_url") == source["url"]:
                        event["editable"] = True
        
        await self.async_save()
        
        self.hass.bus.async_fire("jottick_ical_sources_update", {
            "sources": self.public_ical_sources()
        })
        self.hass.bus.async_fire("jottick_imported_events_update", {
            "event_count": len(self._data["imported_events"])
        })

        return results

    async def export_ical(
        self, 
        filename: str = "jottick_calendar",
        include_notes: bool = True,
        include_lists: bool = True,
        include_tasks: bool = True,
        include_reminders: bool = True
    ) -> str:
        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//JotTick//Home Assistant//EN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
            "X-WR-CALNAME:JotTick Calendar",
        ]
        
        now_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        
        if include_notes:
            for note in self._data.get("notes", []):
                created = note.get("createdAt", "")
                updated = note.get("updatedAt", "")
                
                if created:
                    try:
                        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                        date_str = dt.strftime("%Y%m%d")
                        lines.extend([
                            "BEGIN:VEVENT",
                            f"UID:{generate_ical_uid('note-created', note['id'])}",
                            f"DTSTAMP:{now_stamp}",
                            f"DTSTART;VALUE=DATE:{date_str}",
                            f"SUMMARY:📝 Note Created: {escape_ical_text(note.get('title', 'Untitled'))}",
                            f"DESCRIPTION:Note created in JotTick",
                            "CATEGORIES:JotTick,Note,Created",
                            "END:VEVENT",
                        ])
                    except Exception:
                        pass
                
                if updated and updated != created:
                    try:
                        dt = datetime.fromisoformat(updated.replace("Z", "+00:00"))
                        date_str = dt.strftime("%Y%m%d")
                        lines.extend([
                            "BEGIN:VEVENT",
                            f"UID:{generate_ical_uid('note-edited', note['id'])}",
                            f"DTSTAMP:{now_stamp}",
                            f"DTSTART;VALUE=DATE:{date_str}",
                            f"SUMMARY:✏️ Note Edited: {escape_ical_text(note.get('title', 'Untitled'))}",
                            f"DESCRIPTION:Note last edited in JotTick",
                            "CATEGORIES:JotTick,Note,Edited",
                            "END:VEVENT",
                        ])
                    except Exception:
                        pass
        
        if include_lists:
            for checklist in self._data.get("checklists", []):
                created = checklist.get("createdAt", "")
                updated = checklist.get("updatedAt", "")
                
                if created:
                    try:
                        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                        date_str = dt.strftime("%Y%m%d")
                        lines.extend([
                            "BEGIN:VEVENT",
                            f"UID:{generate_ical_uid('list-created', checklist['id'])}",
                            f"DTSTAMP:{now_stamp}",
                            f"DTSTART;VALUE=DATE:{date_str}",
                            f"SUMMARY:📋 List Created: {escape_ical_text(checklist.get('title', 'Untitled'))}",
                            f"DESCRIPTION:Checklist created in JotTick",
                            "CATEGORIES:JotTick,List,Created",
                            "END:VEVENT",
                        ])
                    except Exception:
                        pass
                
                if updated and updated != created:
                    try:
                        dt = datetime.fromisoformat(updated.replace("Z", "+00:00"))
                        date_str = dt.strftime("%Y%m%d")
                        lines.extend([
                            "BEGIN:VEVENT",
                            f"UID:{generate_ical_uid('list-edited', checklist['id'])}",
                            f"DTSTAMP:{now_stamp}",
                            f"DTSTART;VALUE=DATE:{date_str}",
                            f"SUMMARY:✏️ List Edited: {escape_ical_text(checklist.get('title', 'Untitled'))}",
                            f"DESCRIPTION:Checklist last edited in JotTick",
                            "CATEGORIES:JotTick,List,Edited",
                            "END:VEVENT",
                        ])
                    except Exception:
                        pass
                
                self._export_items_due_dates(lines, checklist.get("items", []), checklist, "list", now_stamp)
        
        if include_tasks:
            for task in self._data.get("tasks", []):
                created = task.get("createdAt", "")
                updated = task.get("updatedAt", "")
                
                if created:
                    try:
                        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                        date_str = dt.strftime("%Y%m%d")
                        lines.extend([
                            "BEGIN:VEVENT",
                            f"UID:{generate_ical_uid('task-created', task['id'])}",
                            f"DTSTAMP:{now_stamp}",
                            f"DTSTART;VALUE=DATE:{date_str}",
                            f"SUMMARY:✅ Task Created: {escape_ical_text(task.get('title', 'Untitled'))}",
                            f"DESCRIPTION:Task list created in JotTick",
                            "CATEGORIES:JotTick,Task,Created",
                            "END:VEVENT",
                        ])
                    except Exception:
                        pass
                
                if updated and updated != created:
                    try:
                        dt = datetime.fromisoformat(updated.replace("Z", "+00:00"))
                        date_str = dt.strftime("%Y%m%d")
                        lines.extend([
                            "BEGIN:VEVENT",
                            f"UID:{generate_ical_uid('task-edited', task['id'])}",
                            f"DTSTAMP:{now_stamp}",
                            f"DTSTART;VALUE=DATE:{date_str}",
                            f"SUMMARY:✏️ Task Edited: {escape_ical_text(task.get('title', 'Untitled'))}",
                            f"DESCRIPTION:Task list last edited in JotTick",
                            "CATEGORIES:JotTick,Task,Edited",
                            "END:VEVENT",
                        ])
                    except Exception:
                        pass
                
                self._export_items_due_dates(lines, task.get("items", []), task, "task", now_stamp)
        
        if include_reminders:
            reminder_sensor = self.hass.states.get("sensor.jottick_reminders")
            if reminder_sensor:
                configs = reminder_sensor.attributes.get("configs", {})
                for item_id, config in configs.items():
                    if config.get("enabled"):
                        lines.extend([
                            "BEGIN:VEVENT",
                            f"UID:{generate_ical_uid('reminder', item_id)}",
                            f"DTSTAMP:{now_stamp}",
                            f"DTSTART;VALUE=DATE:{dt_util.now().strftime('%Y%m%d')}",
                            f"SUMMARY:🔔 Reminder: {escape_ical_text(config.get('title', 'Reminder'))}",
                            f"DESCRIPTION:JotTick reminder - {config.get('interval', 'recurring')}",
                            "CATEGORIES:JotTick,Reminder",
                            "END:VEVENT",
                        ])
        
        lines.append("END:VCALENDAR")
        
        filename = safe_filename_stem(filename)
        calendar_path = self.hass.config.path(CALENDAR_DIR)
        content = "\r\n".join(lines).encode("utf-8")
        await self.hass.async_add_executor_job(_write_file, calendar_path, f"{filename}.ics", content)

        return f"/api/jottick/calendar/{filename}.ics"

    def _export_items_due_dates(self, lines: list, items: list, parent: dict, item_type: str, now_stamp: str, prefix: str = ""):
        for i, item in enumerate(items):
            index_path = f"{prefix}{i}" if not prefix else f"{prefix}.{i}"

            due_date = item.get("dueDate")
            if due_date and isinstance(due_date, str) and len(due_date) >= 10 and due_date[4] == '-':
                due_time = item.get("dueTime")
                item_text = item.get("text", "Untitled")
                parent_title = parent.get("title", "Untitled")
                
                if due_time:
                    dt_str = format_ical_datetime(due_date, due_time)
                    lines.extend([
                        "BEGIN:VEVENT",
                        f"UID:{generate_ical_uid(f'{item_type}-due', f'{parent["id"]}-{index_path}')}",
                        f"DTSTAMP:{now_stamp}",
                        f"DTSTART:{dt_str}",
                        f"SUMMARY:📅 Due: {escape_ical_text(item_text)}",
                        f"DESCRIPTION:From {item_type}: {escape_ical_text(parent_title)}",
                        f"CATEGORIES:JotTick,{item_type.title()},Due",
                        "END:VEVENT",
                    ])
                else:
                    dt_str = format_ical_datetime(due_date)
                    lines.extend([
                        "BEGIN:VEVENT",
                        f"UID:{generate_ical_uid(f'{item_type}-due', f'{parent["id"]}-{index_path}')}",
                        f"DTSTAMP:{now_stamp}",
                        f"DTSTART;VALUE=DATE:{dt_str}",
                        f"SUMMARY:📅 Due: {escape_ical_text(item_text)}",
                        f"DESCRIPTION:From {item_type}: {escape_ical_text(parent_title)}",
                        f"CATEGORIES:JotTick,{item_type.title()},Due",
                        "END:VEVENT",
                    ])
            
            if item.get("children"):
                self._export_items_due_dates(lines, item["children"], parent, item_type, now_stamp, f"{index_path}.")


HA_ADMIN_SERVICES = {
    "clear_schedules",
    "add_note_image_from_path",
    "import_ical",
    "remove_ical_import",
    "refresh_ical_imports",
    "set_points_admins",
    "add_points_admin",
    "remove_points_admin",
}
POINTS_ADMIN_SERVICES = {
    "create_points_user",
    "update_points_user",
    "delete_points_user",
    "adjust_user_points",
    "reset_user_points",
    "deduct_user_points",
    "set_item_points",
    "create_prize",
    "update_prize",
    "delete_prize",
    "create_achievement",
    "update_achievement",
    "delete_achievement",
    "award_achievement",
    "revoke_achievement",
    "clear_points_data",
}


async def _caller_is_points_admin(hass, call: ServiceCall) -> bool:
    user_id = call.context.user_id
    if user_id is None:
        return True
    user = await hass.auth.async_get_user(user_id)
    coordinator = get_active_coordinator(hass)
    if coordinator is None:
        return user is not None and user.is_admin
    return is_points_admin(coordinator, user)


async def _check_permission(hass, name: str, call: ServiceCall) -> None:
    if name == "claim_item_points":
        coordinator = get_active_coordinator(hass)
        if coordinator is None or coordinator.settings is None:
            self_claim = hass.states.get("input_boolean.jottick_points_allow_self_claim")
            allowed = self_claim is None or self_claim.state != "off"
        else:
            allowed = bool(coordinator.settings.get("points_allow_self_claim"))
        if allowed:
            return
    elif name == "update_settings":
        values = call.data.get("settings") or {}
        if not isinstance(values, dict) or not POINTS_KEYS.intersection(values):
            return
        if call.context.user_id is None or await _caller_is_points_admin(hass, call):
            return
        raise Unauthorized(context=call.context)
    elif name not in HA_ADMIN_SERVICES and name not in POINTS_ADMIN_SERVICES:
        return
    user_id = call.context.user_id
    if user_id is None:
        return
    if name in HA_ADMIN_SERVICES:
        user = await hass.auth.async_get_user(user_id)
        if user is not None and user.is_admin:
            return
    elif await _caller_is_points_admin(hass, call):
        return
    raise Unauthorized(context=call.context)


def _to_int(value, label: str, optional: bool = False):
    if value is None or (isinstance(value, str) and not value.strip()):
        if optional:
            return None
        raise ValueError(f"{label} is required")
    try:
        return int(float(value))
    except (TypeError, ValueError) as err:
        raise ValueError(f"{label} must be a number") from err


class _CallView:
    def __init__(self, call: ServiceCall, data: dict):
        self.data = data
        self.context = call.context
        self.return_response = call.return_response
        self.domain = call.domain
        self.service = call.service


_NO_ID_RESOLVE = {
    "move_item",
    "set_reminder",
    "remove_reminder",
    "set_recurring",
    "remove_recurring",
}

_ITEM_PARENT_KEYS = {
    "checklist_id": "checklist",
    "task_id": "task",
}


def _resolve_item_ids(coordinator, data: dict) -> dict:
    if not any(k in data for k in ("item_id", "parent_item_id", "item_ids")):
        return data
    data = dict(data)
    if data.get("item_type") and data.get("parent_id"):
        item_type, parent_id = data["item_type"], data["parent_id"]
    else:
        item_type = parent_id = None
        for key, kind in _ITEM_PARENT_KEYS.items():
            if data.get(key):
                item_type, parent_id = kind, data[key]
                break
    if item_type is None:
        return data
    if data.get("item_id") and not data.get("item_index"):
        data["item_index"] = coordinator.resolve_item_path(item_type, parent_id, data["item_id"])
    if data.get("parent_item_id") and not data.get("parent_index"):
        data["parent_index"] = coordinator.resolve_item_path(item_type, parent_id, data["parent_item_id"])
    if data.get("item_ids") and not data.get("item_indices"):
        ids = data["item_ids"]
        if isinstance(ids, str):
            ids = [x.strip() for x in ids.split(",") if x.strip()]
        data["item_indices"] = [coordinator.resolve_item_path(item_type, parent_id, x) for x in ids]
    return data


def _caller_points_user(coordinator, user_id: str):
    if not user_id:
        return None
    for pid, puser in coordinator._data.get("points_users", {}).items():
        if puser.get("linked_ha_user") == user_id:
            return pid
    return None


def _response(result):
    if result is None:
        return {"success": True}
    if isinstance(result, dict):
        return result
    if isinstance(result, bool):
        return {"success": result}
    return {"result": result}


def _wrap_service(hass, name: str, handler):
    async def wrapped(call: ServiceCall):
        await _check_permission(hass, name, call)
        coordinator = get_active_coordinator(hass)
        if coordinator is None:
            raise ServiceValidationError("JotTick is not loaded")
        try:
            data = dict(call.data)
            if name not in _NO_ID_RESOLVE:
                data = _resolve_item_ids(coordinator, data)
            result = await handler(_CallView(call, data))
        except (ValueError, KeyError, TypeError, IndexError) as err:
            raise ServiceValidationError(f"JotTick {name}: {err}") from err
        if call.return_response:
            return _response(copy.deepcopy(result) if isinstance(result, (dict, list)) else result)
        return None

    return wrapped


@callback
def async_setup_services(hass: HomeAssistant) -> None:

    def get_coordinator() -> JotTickCoordinator:
        coordinator = get_active_coordinator(hass)
        if coordinator is None:
            raise ServiceValidationError("JotTick is not loaded")
        return coordinator
        
    async def handle_create_note(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.create_note(
            title=call.data.get("title"),
            content=call.data.get("content", ""),
            note_id=call.data.get("note_id"),
        )

    async def handle_update_note(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.update_note(
            note_id=call.data.get("note_id"),
            title=call.data.get("title"),
            content=call.data.get("content"),
        )

    async def handle_delete_note(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.delete_note(note_id=call.data.get("note_id"))

    async def handle_add_note_image(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.add_note_image(
            note_id=call.data.get("note_id"),
            image_data=call.data.get("image_data"),
            filename=call.data.get("filename"),
            caption=call.data.get("caption", ""),
        )

    async def handle_add_note_image_from_path(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.add_note_image_from_path(
            note_id=call.data.get("note_id"),
            source_path=call.data.get("source_path"),
            caption=call.data.get("caption", ""),
        )

    async def handle_delete_note_image(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.delete_note_image(
            note_id=call.data.get("note_id"),
            image_id=call.data.get("image_id"),
        )

    async def handle_update_note_image_caption(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.update_note_image_caption(
            note_id=call.data.get("note_id"),
            image_id=call.data.get("image_id"),
            caption=call.data.get("caption", ""),
        )

    async def handle_reorder_note_images(call: ServiceCall):
        coordinator = get_coordinator()
        image_ids = call.data.get("image_ids", [])
        if isinstance(image_ids, str):
            image_ids = [x.strip() for x in image_ids.split(",")]
        return await coordinator.reorder_note_images(
            note_id=call.data.get("note_id"),
            image_ids=image_ids,
        )
      
    async def handle_create_checklist(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.create_checklist(
            title=call.data.get("title"),
            list_type=call.data.get("type", "simple"),
        )

    async def handle_update_checklist(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.update_checklist(
            checklist_id=call.data.get("checklist_id"),
            title=call.data.get("title"),
        )
    
    async def handle_check_all_items(call: ServiceCall):
        coordinator = get_coordinator()
        checklist_id = call.data["checklist_id"]
        return await coordinator.check_all_items(checklist_id)

    async def handle_uncheck_all_items(call: ServiceCall):
        coordinator = get_coordinator()
        checklist_id = call.data["checklist_id"]
        return await coordinator.uncheck_all_items(checklist_id)
        
    async def handle_delete_checklist(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.delete_checklist(checklist_id=call.data.get("checklist_id"))

    async def handle_add_checklist_item(call: ServiceCall):
        coordinator = get_coordinator()
        points = call.data.get("points")
        if points is not None:
            points = int(points) if str(points).strip() else None
        return await coordinator.add_checklist_item(
            checklist_id=call.data.get("checklist_id"),
            text=call.data.get("text"),
            status=call.data.get("status"),
            parent_index=call.data.get("parent_index"),
            points=points,
            assigned_to=call.data.get("assigned_to") or None,
            due_date=call.data.get("due_date") or None,
            due_time=call.data.get("due_time") or None,
        )

    async def handle_check_item(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.check_item(
            checklist_id=call.data.get("checklist_id"),
            item_index=str(call.data.get("item_index")),
            user_id=_caller_points_user(coordinator, call.context.user_id),
        )

    async def handle_uncheck_item(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.uncheck_item(
            checklist_id=call.data.get("checklist_id"),
            item_index=str(call.data.get("item_index")),
        )

    async def handle_delete_checklist_item(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.delete_checklist_item(
            checklist_id=call.data.get("checklist_id"),
            item_index=str(call.data.get("item_index")),
        )

    async def handle_set_checklist_item_due_date(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.set_checklist_item_due_date(
            checklist_id=call.data.get("checklist_id"),
            item_index=str(call.data.get("item_index")),
            due_date=call.data.get("due_date"),
            due_time=call.data.get("due_time"),
            notify_overdue=call.data.get("notify_overdue", False),
        )

    async def handle_clear_checklist_item_due_date(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.clear_checklist_item_due_date(
            checklist_id=call.data.get("checklist_id"),
            item_index=str(call.data.get("item_index")),
        )
    
    async def handle_update_checklist_item(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.update_checklist_item(
            checklist_id=call.data.get("checklist_id"),
            item_index=str(call.data.get("item_index")),
            text=call.data.get("text"),
            completed=call.data.get("completed"),
            assigned_to=call.data.get("assigned_to"),
        )

    async def handle_reorder_checklist_items(call: ServiceCall):
        coordinator = get_coordinator()
        indices = call.data.get("item_indices", "")
        if isinstance(indices, str):
            indices = [i.strip() for i in indices.split(",")]
        return await coordinator.reorder_checklist_items(
            checklist_id=call.data.get("checklist_id"),
            item_indices=indices,
        )
        
    async def handle_create_task(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.create_task(title=call.data.get("title"))

    async def handle_update_task(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.update_task(
            task_id=call.data.get("task_id"),
            title=call.data.get("title"),
        )

    async def handle_delete_task(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.delete_task(task_id=call.data.get("task_id"))

    async def handle_add_task_item(call: ServiceCall):
        coordinator = get_coordinator()
        points = call.data.get("points")
        if points is not None:
            points = int(points) if str(points).strip() else None
        return await coordinator.add_task_item(
            task_id=call.data.get("task_id"),
            text=call.data.get("text"),
            status=call.data.get("status", "todo"),
            parent_index=call.data.get("parent_index"),
            points=points,
            assigned_to=call.data.get("assigned_to") or None,
            due_date=call.data.get("due_date") or None,
            due_time=call.data.get("due_time") or None,
        )

    async def handle_update_task_item_status(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.update_task_item_status(
            task_id=call.data.get("task_id"),
            item_index=str(call.data.get("item_index")),
            status=call.data.get("status"),
            user_id=_caller_points_user(coordinator, call.context.user_id),
        )

    async def handle_delete_task_item(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.delete_task_item(
            task_id=call.data.get("task_id"),
            item_index=str(call.data.get("item_index")),
        )

    async def handle_create_task_status(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.create_task_status(
            task_id=call.data.get("task_id"),
            status_id=call.data.get("status_id"),
            label=call.data.get("label"),
            color=call.data.get("color"),
            order=call.data.get("order"),
        )

    async def handle_update_task_status(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.update_task_status(
            task_id=call.data.get("task_id"),
            status_id=call.data.get("status_id"),
            label=call.data.get("label"),
            color=call.data.get("color"),
            order=call.data.get("order"),
        )

    async def handle_delete_task_status(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.delete_task_status(
            task_id=call.data.get("task_id"),
            status_id=call.data.get("status_id"),
            move_to=call.data.get("move_to") or None,
        )

    def get_scheduler():
        return get_coordinator().scheduler

    async def handle_set_reminder(call: ServiceCall):
        return await get_scheduler().set_reminder(
            item_id=call.data.get("item_id") or call.data.get("checklist_id") or call.data.get("task_id"),
            item_type=call.data.get("item_type", "checklist"),
            targets=call.data.get("targets"),
            interval=call.data.get("interval") or "1 hour",
            days=call.data.get("days") or "every_day",
            start=call.data.get("start") or "08:00",
            end=call.data.get("end") or "20:00",
            custom_title=call.data.get("custom_title") or "",
            custom_message=call.data.get("custom_message") or "",
        )

    async def handle_remove_reminder(call: ServiceCall):
        return await get_scheduler().remove_reminder(call.data.get("item_id"))

    async def handle_set_recurring(call: ServiceCall):
        return await get_scheduler().set_recurring(
            item_type=call.data.get("item_type"),
            parent_id=call.data.get("parent_id"),
            reset_times=call.data.get("reset_times"),
            days=call.data.get("days") or "every_day",
            item_id=call.data.get("item_id") or None,
            monthly_day=call.data.get("monthly_day") or 1,
            yearly_month=call.data.get("yearly_month") or 1,
            yearly_day=call.data.get("yearly_day") or 1,
        )

    async def handle_remove_recurring(call: ServiceCall):
        return await get_scheduler().remove_recurring(call.data.get("key"))

    async def handle_schedule_note(call: ServiceCall):
        return await get_scheduler().schedule_note(
            note_id=call.data.get("note_id"),
            targets=call.data.get("targets"),
            scheduled_time=call.data.get("scheduled_time"),
            auto_delete=bool(call.data.get("auto_delete", False)),
            title=call.data.get("title") or None,
            message=call.data.get("message"),
        )

    async def handle_cancel_scheduled_note(call: ServiceCall):
        return await get_scheduler().cancel_scheduled_note(call.data.get("schedule_id"))

    async def handle_send_note(call: ServiceCall):
        return await get_scheduler().send_note(call.data.get("note_id"), call.data.get("targets"))

    async def handle_set_user_device(call: ServiceCall):
        return await get_scheduler().set_user_device(
            call.data.get("user_id"), call.data.get("user_name") or "", call.data.get("device")
        )

    async def handle_remove_user_device(call: ServiceCall):
        return await get_scheduler().remove_user_device(call.data.get("user_id"))

    async def handle_set_aliases(call: ServiceCall):
        return await get_scheduler().set_aliases(call.data.get("names"), call.data.get("device"))

    async def handle_remove_aliases(call: ServiceCall):
        return await get_scheduler().remove_aliases(call.data.get("device") or None, call.data.get("name") or None)

    async def handle_update_settings(call: ServiceCall):
        return await get_coordinator().settings.update(call.data.get("settings") or {})

    async def handle_clear_schedules(call: ServiceCall):
        scope = call.data.get("scope")
        keys = {"reminders": "reminders", "recurring": "recurring", "scheduled_notes": "scheduled_notes"}
        if scope not in keys:
            raise ValueError("scope must be reminders, recurring or scheduled_notes")
        coordinator = get_coordinator()
        coordinator._data[keys[scope]] = {}
        await coordinator.scheduler._commit(keys[scope])
        return {"cleared": scope}

    async def handle_move_item(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.move_item(
            item_type=call.data.get("item_type"),
            parent_id=call.data.get("parent_id"),
            item_id=call.data.get("item_id"),
            previous_item_id=call.data.get("previous_item_id") or None,
        )

    async def handle_set_task_item_due_date(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.set_task_item_due_date(
            task_id=call.data.get("task_id"),
            item_index=str(call.data.get("item_index")),
            due_date=call.data.get("due_date"),
            due_time=call.data.get("due_time"),
            notify_overdue=call.data.get("notify_overdue", False),
        )

    async def handle_clear_task_item_due_date(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.clear_task_item_due_date(
            task_id=call.data.get("task_id"),
            item_index=str(call.data.get("item_index")),
        )
    
    async def handle_update_task_item(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.update_task_item(
            task_id=call.data.get("task_id"),
            item_index=str(call.data.get("item_index")),
            text=call.data.get("text"),
            status=call.data.get("status"),
            assigned_to=call.data.get("assigned_to"),
        )

    async def handle_reorder_task_items(call: ServiceCall):
        coordinator = get_coordinator()
        indices = call.data.get("item_indices", "")
        if isinstance(indices, str):
            indices = [i.strip() for i in indices.split(",")]
        return await coordinator.reorder_task_items(
            task_id=call.data.get("task_id"),
            item_indices=indices,
        )

    async def handle_duplicate_note(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.duplicate_note(
            note_id=call.data.get("note_id"),
            new_title=call.data.get("new_title"),
        )

    async def handle_duplicate_checklist(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.duplicate_checklist(
            checklist_id=call.data.get("checklist_id"),
            new_title=call.data.get("new_title"),
        )

    async def handle_duplicate_task(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.duplicate_task(
            task_id=call.data.get("task_id"),
            new_title=call.data.get("new_title"),
        )
        
    async def handle_import_ical(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.import_ical(
            url=call.data.get("url"),
            name=call.data.get("name"),
            auto_refresh=call.data.get("auto_refresh", True),
        )

    async def handle_remove_ical_import(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.remove_ical_import(
            url=call.data.get("url"),
            source_id=call.data.get("source_id"),
        )

    async def handle_refresh_ical_imports(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.refresh_ical_imports()

    async def handle_export_ical(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.export_ical(
            filename=call.data.get("filename", "jottick_calendar"),
            include_notes=call.data.get("include_notes", True),
            include_lists=call.data.get("include_lists", True),
            include_tasks=call.data.get("include_tasks", True),
            include_reminders=call.data.get("include_reminders", True),
        )

    async def handle_create_points_user(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.create_points_user(
            name=call.data.get("name"),
            user_id=call.data.get("user_id"),
            linked_ha_user=call.data.get("linked_ha_user"),
            linked_device=call.data.get("linked_device"),
        )

    async def handle_update_points_user(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.update_points_user(
            user_id=call.data.get("user_id"),
            name=call.data.get("name"),
            linked_ha_user=call.data.get("linked_ha_user"),
            linked_device=call.data.get("linked_device"),
        )

    async def handle_delete_points_user(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.delete_points_user(user_id=call.data.get("user_id"))

    async def handle_adjust_user_points(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.adjust_user_points(
            user_id=call.data.get("user_id"),
            amount=_to_int(call.data.get("amount"), "amount"),
            reason=call.data.get("reason", ""),
            admin_id=call.data.get("admin_id"),
        )

    async def handle_claim_item_points(call: ServiceCall):
        coordinator = get_coordinator()
        points = None
        claimed_by_admin = None
        if await _caller_is_points_admin(hass, call):
            points = _to_int(call.data.get("points"), "points", optional=True)
            claimed_by_admin = call.data.get("claimed_by_admin") or None
        return await coordinator.claim_item_points(
            user_id=call.data.get("user_id"),
            item_type=call.data.get("item_type"),
            parent_id=call.data.get("parent_id"),
            item_index=str(call.data.get("item_index")),
            points=points,
            claimed_by_admin=claimed_by_admin,
        )

    async def handle_set_item_points(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.set_item_points(
            item_type=call.data.get("item_type"),
            parent_id=call.data.get("parent_id"),
            item_index=str(call.data.get("item_index")),
            points=_to_int(call.data.get("points"), "points", optional=True),
        )

    async def handle_create_prize(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.create_prize(
            name=call.data.get("name"),
            cost=_to_int(call.data.get("cost"), "cost"),
            description=call.data.get("description", ""),
            quantity=_to_int(call.data.get("quantity", -1), "quantity"),
        )

    async def handle_update_prize(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.update_prize(
            prize_id=call.data.get("prize_id"),
            name=call.data.get("name"),
            cost=_to_int(call.data.get("cost"), "cost", optional=True),
            description=call.data.get("description"),
            quantity=_to_int(call.data.get("quantity"), "quantity", optional=True),
        )

    async def handle_delete_prize(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.delete_prize(prize_id=call.data.get("prize_id"))

    async def handle_redeem_prize(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.redeem_prize(
            user_id=call.data.get("user_id"),
            prize_id=call.data.get("prize_id"),
        )

    async def handle_set_points_admins(call: ServiceCall):
        coordinator = get_coordinator()
        admin_ids = call.data.get("admin_ids", [])
        if isinstance(admin_ids, str):
            admin_ids = [x.strip() for x in admin_ids.split(",")]
        return await coordinator.set_points_admins(admin_ids=admin_ids)

    async def handle_add_points_admin(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.add_points_admin(admin_id=call.data.get("admin_id"))

    async def handle_remove_points_admin(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.remove_points_admin(admin_id=call.data.get("admin_id"))

    async def handle_reset_user_points(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.reset_user_points(
            user_id=call.data.get("user_id"),
            admin_id=call.data.get("admin_id"),
        )

    async def handle_deduct_user_points(call: ServiceCall):
        coordinator = get_coordinator()
        amount = call.data.get("amount")
        if amount is not None:
            amount = int(amount) if str(amount).strip() else None
        return await coordinator.deduct_user_points(
            user_id=call.data.get("user_id"),
            amount=amount,
            reason=call.data.get("reason", ""),
            admin_id=call.data.get("admin_id"),
        )

    async def handle_create_achievement(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.create_achievement(
            name=call.data.get("name"),
            description=call.data.get("description", ""),
            points_threshold=_to_int(call.data.get("points_threshold", 0), "points_threshold"),
            achievement_id=call.data.get("achievement_id"),
        )

    async def handle_update_achievement(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.update_achievement(
            achievement_id=call.data.get("achievement_id"),
            name=call.data.get("name"),
            description=call.data.get("description"),
            points_threshold=_to_int(call.data.get("points_threshold"), "points_threshold", optional=True),
        )

    async def handle_delete_achievement(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.delete_achievement(achievement_id=call.data.get("achievement_id"))

    async def handle_award_achievement(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.award_achievement(
            user_id=call.data.get("user_id"),
            achievement_id=call.data.get("achievement_id"),
            admin_id=call.data.get("admin_id"),
        )

    async def handle_clear_points_data(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.clear_points_data(scope=call.data.get("scope"))

    async def handle_revoke_achievement(call: ServiceCall):
        coordinator = get_coordinator()
        return await coordinator.revoke_achievement(
            user_id=call.data.get("user_id"),
            achievement_id=call.data.get("achievement_id"),
        )

    services = {
        "create_note": handle_create_note,
        "update_note": handle_update_note,
        "delete_note": handle_delete_note,
        "add_note_image": handle_add_note_image,
        "add_note_image_from_path": handle_add_note_image_from_path,
        "delete_note_image": handle_delete_note_image,
        "update_note_image_caption": handle_update_note_image_caption,
        "reorder_note_images": handle_reorder_note_images,
        "create_checklist": handle_create_checklist,
        "update_checklist": handle_update_checklist,
        "delete_checklist": handle_delete_checklist,
        "add_checklist_item": handle_add_checklist_item,
        "check_item": handle_check_item,
        "uncheck_item": handle_uncheck_item,
        "delete_checklist_item": handle_delete_checklist_item,
        "set_checklist_item_due_date": handle_set_checklist_item_due_date,
        "clear_checklist_item_due_date": handle_clear_checklist_item_due_date,
        "check_all_items": handle_check_all_items,
        "uncheck_all_items": handle_uncheck_all_items,
        "update_checklist_item": handle_update_checklist_item,
        "reorder_checklist_items": handle_reorder_checklist_items,
        "update_task_item": handle_update_task_item,
        "reorder_task_items": handle_reorder_task_items,
        "duplicate_note": handle_duplicate_note,
        "duplicate_checklist": handle_duplicate_checklist,
        "duplicate_task": handle_duplicate_task,
        "create_task": handle_create_task,
        "update_task": handle_update_task,
        "delete_task": handle_delete_task,
        "add_task_item": handle_add_task_item,
        "update_task_item_status": handle_update_task_item_status,
        "delete_task_item": handle_delete_task_item,
        "create_task_status": handle_create_task_status,
        "update_task_status": handle_update_task_status,
        "delete_task_status": handle_delete_task_status,
        "set_task_item_due_date": handle_set_task_item_due_date,
        "clear_task_item_due_date": handle_clear_task_item_due_date,
        "import_ical": handle_import_ical,
        "remove_ical_import": handle_remove_ical_import,
        "refresh_ical_imports": handle_refresh_ical_imports,
        "export_ical": handle_export_ical,
        "create_points_user": handle_create_points_user,
        "update_points_user": handle_update_points_user,
        "delete_points_user": handle_delete_points_user,
        "adjust_user_points": handle_adjust_user_points,
        "claim_item_points": handle_claim_item_points,
        "set_item_points": handle_set_item_points,
        "create_prize": handle_create_prize,
        "update_prize": handle_update_prize,
        "delete_prize": handle_delete_prize,
        "redeem_prize": handle_redeem_prize,
        "set_points_admins": handle_set_points_admins,
        "add_points_admin": handle_add_points_admin,
        "remove_points_admin": handle_remove_points_admin,
        "reset_user_points": handle_reset_user_points,
        "deduct_user_points": handle_deduct_user_points,
        "create_achievement": handle_create_achievement,
        "update_achievement": handle_update_achievement,
        "delete_achievement": handle_delete_achievement,
        "award_achievement": handle_award_achievement,
        "revoke_achievement": handle_revoke_achievement,
        "clear_points_data": handle_clear_points_data,
        "move_item": handle_move_item,
        "update_settings": handle_update_settings,
        "clear_schedules": handle_clear_schedules,
        "set_reminder": handle_set_reminder,
        "remove_reminder": handle_remove_reminder,
        "set_recurring": handle_set_recurring,
        "remove_recurring": handle_remove_recurring,
        "schedule_note": handle_schedule_note,
        "cancel_scheduled_note": handle_cancel_scheduled_note,
        "send_note": handle_send_note,
        "set_user_device": handle_set_user_device,
        "remove_user_device": handle_remove_user_device,
        "set_aliases": handle_set_aliases,
        "remove_aliases": handle_remove_aliases,
    }

    for name, handler in services.items():
        hass.services.async_register(
            DOMAIN,
            name,
            _wrap_service(hass, name, handler),
            schema=SERVICE_SCHEMAS[name],
            supports_response=SupportsResponse.OPTIONAL,
        )
