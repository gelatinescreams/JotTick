<p align="center">
  <img src="assets/logo_readme.png" alt="JotTick Logo" width="100"> 
  <br />
  <h1 align="center">JotTick</h1><br/>
</p>
<p align="center">
<i>Jot notes. Tick tasks. Sync calendars. Get Notified. Simple. Now with gamification.</i>
</p>

A notes, checklists, task management, calendar and chore/gamification integration for Home Assistant. Includes iCal support, per device and list notification controls along with powerful recurring list functionality.

![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.12+-blue)

###### Notes Preview
![Notes Preview](assets/notes-preview.gif)

###### Lists Preview
![Lists Preview](assets/lists-preview.gif)

###### Tasks Preview (2 views standard and kanban)
![Tasks Preview](assets/tasks-preview.gif)

###### Calendar Preview
![Calendar Preview](assets/calendar-preview.png)

###### Gamification/Chores Preview
![Calendar Preview](assets/gamification-preview.gif)

### Demo
[Test drive the features at JotTick.com](https://jottick.com)

### New 1.6.2 12/21/26
* **Security** :
  * Fixed: prize and achievement image uploads, and setting points on an item, now need a Home Assistant admin or a linked points admin
  * Fixed: claiming points can no longer set its own point value or pretend to be an admin
  * Fixed: private iCal links are no longer written to the log or shown in sensor attributes
* **Home Assistant housekeeping** : Lots of cleanup under the hood. Full list in the [changelog](changelog.md)

### 1.6.1 12/18/26
* **Review fixes** :
  * Fixed: removing an achievement with an image no longer blocks Home Assistant's event loop with file I/O. Thank you to @frenck
  * Fixed: removing a note with an image no longer does any file I/O on Home Assistant's event loop. Thank you to @frenck
### 1.6.0 12/10/26
* **Big security update. Please upgrade**
  * Locked down image uploads and file paths so nothing can be written or copied where it should not be; thanks @sparke17
* **Optional AI assistant support** : If you use an AI conversation agent in Home Assistant, new scripts let it read, add, check off and create lists, tasks and notes. Optional. [How to set it up](#ai-assistants)
* **More Assist** : The task status commands finally work. "Set fix bug to in progress on project"
* **Bug squashing** : No more ghost entities, calendar popup, stats, achievements, toggles and Clear buttons all fixed
* **Faster** : No more 30 second polling and the dashboard only watches JotTick
* **Press Enter** to add list items and tasks
* **+ More [changelog.md](changelog.md)**

### Notes
- Create, edit, and delete notes with images
- Dual column layout mimics popular masonry grids
- Send notes directly to mobile devices as notifications at any time
- Lightbox image viewer per note

### Checklists
- Create, edit, and delete checklists
- Check/uncheck items
- Add and remove items
- **Recurring resets** : automatically start a list over at any scheduled time(s)
- **Reminders** : Easy to use, per device, notification schedules on each note list and task
- 1.5 added due dates to list items for calendar view

### Tasks
- Task lists with customizable task statuses
- **Nested sub tasks** infinite levels of nested sub tasks
- Status tracking (To Do, In Progress, Completed, or make your own)
- **Cascade completion** : marking a task complete also completes its subtasks
- Recurring resets and reminders (same as checklists)
- Kanban functions and alternate task view
- 1.5 added due dates to task items for calendar view

### Calendar
- Fully customizable calendar for JotTick
- Inlcudes notes, lists, tasks and imported events
- List and task items can now have due dates
- Import unlimited iCal calendars
- Full built dashboard
- Export HA calendar as .iCal

### Points and Rewards
- Gamification system for lists and tasks
- Create users for Points and Rewards
- Assign point values to list and task items
- Users claim points when completing items. Automated if set to user, manual if open bounty.
- Achievements auto award based on lifetime points
- Prizes with cost tracking and redemption
- Leaderboard shows rankings and lifetime points
- History tracks all point transactions
- Admin controls for managing users, prizes and achievements

### Dashboard
- Prebuilt dashboard with all features
- Follows your Home Assistant theme
- Mobile friendly design

## Requirements

### Home Assistant
- Version 2024.12 or newer

### HACS Frontend Components
Install this via HACS → Frontend:

| Component | Required For |
|-----------|--------------|
| [html template card](https://github.com/PiotrMachowski/Home-Assistant-Lovelace-HTML-Jinja2-Template-card) | Every JotTick dashboard card |

---

## Installation

### Step 1: Add Custom Repository to HACS

1. Open Home Assistant
2. Navigate to HACS in the sidebar
3. Click the three dots menu (top right)
4. Select "Custom repositories"
5. Add the repository:
6. Repository URL: https://github.com/gelatinescreams/JotTick
7. Category: Integration
8. Click "Add"

### Step 2: Install the Integration

#### Option A: HACS (Recommended)
1. Open HACS → Integrations
2. Click the three dots menu → Custom repositories
3. Add this repository URL and select "Integration"
4. Search for "JotTick" and install
5. Restart Home Assistant
6. Continue to step 3

#### Option B: Manual
1. Download the `jottick` folder from this repository
2. Copy it to `config/custom_components/jottick/`
3. Restart Home Assistant

### Step 3: Add the Integration
1. Go to **Settings → Devices & Services**
2. Click **Add Integration**
3. Search for "JotTick"
4. Click to add.

### Packages
1. It is highly recommended to use the package system. More information from Home Assistant about it [here](https://www.home-assistant.io/docs/configuration/packages/)
2. If you use the package system, copy `packages/jottick.yaml` into your packages folder and skip to step 7.
3. The package includes a `recorder:` exclude block for the large JotTick sensors. If your `configuration.yaml` already has its own `recorder: exclude:` section, move those JotTick entries into it and remove the block from the package, since Home Assistant cannot merge two `recorder` sections.

### Step 4: Install Helper Entities
1. Copy the contents of `jottick_input_helpers.yaml` to your `configuration.yaml` or packages folder
2. Restart Home Assistant (or reload Input helpers)

### Step 5: Install Scripts
1. Copy the contents of `jottick_scripts.yaml` to your scripts configuration
2. Reload Scripts (Developer Tools → YAML → Reload Scripts)

### Step 6: Install Automations
1. Copy the contents of `jottick_automations.yaml` to your automations configuration
2. Reload Automations (Developer Tools → YAML → Reload Automations)

### Step 7: Create the Dashboard
1. Go to **Settings → Dashboards**
2. Click **Add Dashboard**
3. Name it "Notes AND Lists AND tasks OMG" (or whatever you prefer)
4. Open the new dashboard
5. Click the three dots menu → **Edit Dashboard**
6. Click the three dots again → **Raw configuration editor**
7. Paste the entire contents of `jottick_dashboard.yaml`
8. Save

---

## Usage

### Notes

**Create a Note:**
1. Go to the Notes tab
2. Enter a title and content
3. Click **Create**

**Edit a Note:**
1. Click **Edit** on any note card
2. Modify the title or content (no character limit!)
3. Click **Save**

**Send to Device:**
1. Click **Send** on any note card
2. Select one or more devices
3. Click **Send Note**

### Checklists

**Create a Checklist:**
Use the service `jottick.create_checklist` with a title:
```yaml
service: jottick.create_checklist
data:
  title: "Grocery List"
```

**Add Items:**
Type in the "Add new item..." field and click **Add Item**

**Check/Uncheck Items:**
Click the checkbox next to any item

**Set Up Recurring Reset:**
1. Click **Reset** on a checklist card
2. Select which days to reset
3. Choose a preset time or enter custom times (comma separated, 24h format)
4. Click **Save**

**Set Up Reminders:**
1. Click **Remind** on a checklist card
2. Select target devices
3. Set interval, active hours, and days
4. Click **Save**

### Tasks

**Create a Task List:**
Use the service `jottick.create_task` with a title:
```yaml
service: jottick.create_task
data:
  title: "Project Tasks"
```

**Add Items:**
Type in the "Add new task..." field, select a status, and click **Add Item**

**Add SubTasks:**
Click the **+** button on any task item to add a subtask beneath it

**Change Status:**
Use the dropdown on any task item to change its status

**Cascade Completion:**
When you mark a task as "Completed", all its direct subtasks are also marked completed

**Custom Statuses:**
1. Click **Columns** on a task card
2. Add new statuses with custom labels
3. Reorder or delete existing statuses

---

## Services

### Notes
| Service | Description |
|---------|-------------|
| `jottick.create_note` | Create a new note |
| `jottick.update_note` | Update note title/content |
| `jottick.delete_note` | Delete a note |
| `jottick.add_note_image` | Add image from base64 data |
| `jottick.add_note_image_from_path` | Add image from file path |
| `jottick.delete_note_image` | Delete image from note |
| `jottick.update_note_image_caption` | Update image caption |
| `jottick.reorder_note_images` | Reorder images in note |
| `script.jottick_send_note_to_devices` | Send note to selected devices |
| `script.jottick_schedule_note` | Schedule note for future delivery |
| `script.jottick_cancel_scheduled_note` | Cancel a scheduled send |

### Checklists
| Service | Description |
|---------|-------------|
| `jottick.create_checklist` | Create a new checklist |
| `jottick.update_checklist` | Update checklist title |
| `jottick.delete_checklist` | Delete a checklist |
| `jottick.add_checklist_item` | Add item to checklist |
| `jottick.delete_checklist_item` | Remove item from checklist |
| `jottick.check_item` | Mark item as checked |
| `jottick.uncheck_item` | Mark item as unchecked |
| `jottick.set_checklist_item_due_date` | Set due date on item |
| `jottick.clear_checklist_item_due_date` | Remove due date from item |
| `script.jottick_reset_checklist` | Uncheck all items |
| `jottick.check_all_items` | Mark all items as checked |
| `jottick.uncheck_all_items` | Mark all items as unchecked |

### Tasks
| Service | Description |
|---------|-------------|
| `jottick.create_task` | Create a new task list |
| `jottick.update_task` | Update task list title |
| `jottick.delete_task` | Delete a task list |
| `jottick.add_task_item` | Add item (optionally as subtask) |
| `jottick.delete_task_item` | Remove task item |
| `jottick.update_task_item_status` | Change item status |
| `jottick.set_task_item_due_date` | Set due date on item |
| `jottick.clear_task_item_due_date` | Remove due date from item |
| `jottick.create_task_status` | Add custom status column |
| `jottick.update_task_status` | Update a status column |
| `jottick.delete_task_status` | Remove a status column |
| `script.jottick_reset_task` | Reset all items to "todo" |

### Calendar & iCal
| Service | Description |
|---------|-------------|
| `jottick.import_ical` | Import events from iCal URL |
| `jottick.remove_ical_import` | Remove imported calendar |
| `jottick.refresh_ical_imports` | Manually refresh all imports |
| `jottick.export_ical` | Export JotTick data as iCal |

### Points and Rewards
| Service | Description |
|---------|-------------|
| `jottick.create_points_user` | Create a points user |
| `jottick.delete_points_user` | Delete a points user |
| `jottick.adjust_user_points` | Add or remove points from user |
| `jottick.reset_user_points` | Reset user points to zero |
| `jottick.set_item_points` | Set point value on list or task item |
| `jottick.claim_item_points` | Claim points for completing item |
| `jottick.create_prize` | Create a redeemable prize |
| `jottick.delete_prize` | Delete a prize |
| `jottick.redeem_prize` | Redeem prize for user |
| `jottick.create_achievement` | Create an achievement trophy |
| `jottick.update_achievement` | Update achievement details |
| `jottick.delete_achievement` | Delete an achievement |
| `jottick.award_achievement` | Award achievement to user |
| `jottick.revoke_achievement` | Remove achievement from user |
| `jottick.add_points_admin` | Add user as points admin |
| `jottick.remove_points_admin` | Remove user from points admins |
| `jottick.clear_points_data` | Clear users, history, prizes, achievements or user achievements |

### Permissions
Most services can be used by anyone who can use your dashboard. These need a Home Assistant admin:
* `jottick.add_note_image_from_path` (the file must be in a folder listed in `allowlist_external_dirs`, such as `/media`)
* `jottick.import_ical`, `jottick.remove_ical_import`, `jottick.refresh_ical_imports`
* `jottick.set_points_admins`, `jottick.add_points_admin`, `jottick.remove_points_admin`

Points admin actions (creating, editing and deleting users, prizes and achievements, uploading prize and achievement images, setting points on items, adjusting, deducting and resetting points, awarding and revoking achievements, clearing points data) need a Home Assistant admin, or a Home Assistant user that is linked to a JotTick points admin (`linked_ha_user` on the points user). When "Allow self claim" is off, claiming points also needs an admin. Automations and scripts without a user are always allowed.

---

## AI Assistants

Optional. If you use an AI conversation agent in Home Assistant (OpenAI, Google Gemini, Ollama, Anthropic or any other that uses the Assist API), JotTick comes with scripts it can use. Not using one? Skip this, nothing else needs them.

| Script | What it does |
|--------|--------------|
| `script.jottick_ai_read` | Reads every list, task list and note |
| `script.jottick_ai_add_list_item` | Adds an item to a list |
| `script.jottick_ai_check_list_item` | Checks an item off (or unchecks it) |
| `script.jottick_ai_add_task` | Adds a task to a task list |
| `script.jottick_ai_set_task_status` | Moves a task to a new status |
| `script.jottick_ai_create` | Creates a list, task list or note |

To turn it on:
1. Go to **Settings → Voice assistants → Expose** and expose the six `jottick_ai` scripts
2. Open your voice assistant and turn on **Prefer handling commands locally** so the built in JotTick commands still answer first
3. Ask away. "What's on my shopping list?" "Make a camping list and add a tent and a lantern"

---

## Data Storage

All data is stored locally in:
```
config/.storage/jottick_data
```

This file contains all your notes, checklists, and tasks in JSON format. Back up this file to preserve your data.

Images are stored in `config/www/community/jottick/` (served by Home Assistant at `/local/community/jottick/`). Calendar exports are stored privately in `config/jottick/calendar/` and downloaded through an expiring link from the dashboard.

---

## Sensors

JotTick creates sensors for each item:

| Sensor | State | Attributes |
|--------|-------|------------|
| `sensor.jottick_note_*` | Note title | content, note_id, timestamps |
| `sensor.jottick_list_*` | checked/total | items, flat_items, checklist_id |
| `sensor.jottick_task_*` | completed/total | items, flat_items, statuses, task_id |
| `sensor.jottick_total_notes` | Count | None |
| `sensor.jottick_total_checklists` | Count | None |
| `sensor.jottick_total_tasks` | Count | None |
| `sensor.jottick_scheduled_notes` | Count | schedules (dict of pending sends) |
| `sensor.jottick_overdue_items` | Count | overdue_items list |
| `sensor.jottick_imported_events` | Count | events, sources |
| `sensor.jottick_calendar_events` | Count | events by date |

---

## Recurring & Reminders

### How Recurring Resets Work
1. Configuration is stored in `input_text.jottick_recurring_configs`
2. An automation checks every minute if any reset is due
3. When triggered, all items are unchecked (checklists) or set to "todo" (tasks)

### How Reminders Work
1. Configuration is stored in `input_text.jottick_reminder_configs`
2. An automation checks at the configured interval
3. If unchecked/incomplete items remain during active hours, a notification is sent

### Preset Times
| Preset | Time(s) |
|--------|---------|
| Morning | 06:00 |
| Noon | 12:00 |
| Evening | 18:00 |
| Night | 21:00 |
| Midnight | 00:00 |
| Morning + Evening | 06:00, 18:00 |
| Three Times Daily | 08:00, 13:00, 20:00 |
| Every 6 Hours | 00:00, 06:00, 12:00, 18:00 |
---

## Credit where credit is due

Thank you to the creator of [Jotty](https://github.com/fccview/jotty) that started my journey into notes, lists and tasks. I also have a plugin that integrates Jotty with Home Assistant [Here](https://github.com/gelatinescreams/HA-HACS-Notes-and-Lists-Jotty-integration) and uses the same core features as this one.

## License

MIT License : see [LICENSE](LICENSE) for details.
