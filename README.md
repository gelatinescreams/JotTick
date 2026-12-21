<p align="center">
  <img src="assets/logo_readme.png" alt="JotTick Logo" width="100"> 
  <br />
  <h1 align="center">JotTick</h1><br/>
</p>
<p align="center">
<i>Jot notes. Tick tasks. Sync calendars. Get Notified. Simple. Now with gamification.</i>
</p>

A notes, checklists, task management, calendar and chore/gamification integration for Home Assistant. Includes iCal support, per device and list notification controls along with powerful recurring list functionality.

![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.11+-blue)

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

### New 2.0.0 12/21/26
**A note before you update** : 1.6.2 went out first today as a security update on purpose. 2.0.0 moves JotTick to the newer Home Assistant and the new built in Marketplace (what HACS became), so it needs Home Assistant 2026.11 or newer. I know that leaves some LTS users behind. If you look at my commits you will see I work on hobby projects more this time of year, because all my bosses are MIA for a few weeks during the holidays, so this is when I update my own homelab and everything else. To those of you who remain on LTS, 1.6.2 is as far as we go. Thank you.

* **JotTick in your sidebar** : A brand new JotTick page in the Home Assistant sidebar with Lists, Tasks (list or board), Notes, Calendar, Points, Stats and Settings.
* **Knows who tapped** : Checking off an unassigned item with points now gives the points to the person linked to your Home Assistant user. Assigned items still pay the person they are for
* **Runs on its own** : Reminders, repeats, scheduled notes and overdue alerts now run inside JotTick instead of 4 big automations. Your old settings move over by themselves
* **Private photos** : Note, prize and achievement pictures moved out of the public `www` folder. You need to be signed in to see them
* **To do lists** : Every list also shows up as a Home Assistant to do list, so the to do card, Assist and automations can use it
* **Classic dashboard fixes** : Hide completed, the monthly day picker, 21st/22nd/23rd, Kanban grandkids, Markdown styles, calendar highlight, prize stock and long items. Full list in the [changelog](changelog.md)
* **Upgrade Information** : Replace everything in custom_components/jottick/ and packages/jottick.yaml (or jottick_automations.yaml), then restart. The classic dashboard is optional now

### 1.6.2 12/21/26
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
- JotTick page in the sidebar with every feature, no setup
- Classic prebuilt dashboard still included if you like it
- Follows your Home Assistant theme
- Mobile friendly design

## Requirements

### Home Assistant
- Version 2026.11 or newer
- On an older Home Assistant? Stay on JotTick 1.6.2, it has the latest security fixes

### Marketplace Components
Only needed for the classic dashboard. The JotTick sidebar page needs nothing extra. Install this from **Settings → Marketplace**:

| Component | Required For |
|-----------|--------------|
| [html template card](https://github.com/PiotrMachowski/Home-Assistant-Lovelace-HTML-Jinja2-Template-card) | Every classic dashboard card |

The Marketplace adds the dashboard resource for you. If you manage dashboard resources in YAML, it shows you the line to add instead.

---

## Installation

### Step 1: Install from the Marketplace
HACS is built into Home Assistant now as the Marketplace (2026.11 and newer).

1. Go to **Settings → Marketplace**
2. Click **Add from link** in the top right
3. Paste `https://github.com/gelatinescreams/JotTick` and click **Add**
4. Open JotTick in the list and click **Install**

The first time you add something from a link, the Marketplace asks you to connect a GitHub account. Just follow along.

Already had JotTick in HACS? It came over to the Marketplace by itself, nothing to redo. Updates show up like before.

#### Manual install
1. Download the `custom_components/jottick` folder from this repository
2. Copy it to `config/custom_components/jottick/`
3. Restart Home Assistant

### Step 2: Add the Integration
The Marketplace usually opens the setup for you right after the install. If it did not, or you installed by hand:
1. Go to **Settings → Devices & Services**
2. Click **Add Integration**
3. Search for "JotTick"
4. Click to add

If Home Assistant needs a restart first, a repair under **Settings → System → Repairs** tells you and can restart for you.

### Step 3: Open JotTick
JotTick is in your sidebar now. That is it. No YAML, no dashboard to paste.

---

### Optional extras
Everything below is only for the classic dashboard and the AI scripts. Skip it if you only use the sidebar page.

#### Packages
1. It is highly recommended to use the package system. More information from Home Assistant about it [here](https://www.home-assistant.io/docs/configuration/packages/)
2. Copy `packages/jottick.yaml` into your packages folder and restart. That gives you the helpers, scripts and automations in one go
3. The package includes a `recorder:` exclude block for the large JotTick sensors. If your `configuration.yaml` already has its own `recorder: exclude:` section, move those JotTick entries into it and remove the block from the package, since Home Assistant cannot merge two `recorder` sections

#### Not using packages?
1. Copy `jottick_input_helpers.yaml` into your `configuration.yaml` and reload Input helpers
2. Copy `jottick_scripts.yaml` into your scripts and reload Scripts
3. Copy `jottick_automations.yaml` into your automations and reload Automations

#### Classic dashboard
1. Install the html template card (see [Marketplace Components](#marketplace-components))
2. Go to **Settings → Dashboards** and click **Add Dashboard**
3. Name it "Notes AND Lists AND tasks OMG" (or whatever you prefer)
4. Open it, click the three dots → **Edit Dashboard**, then the three dots again → **Raw configuration editor**
5. Paste the entire contents of `jottick_dashboard.yaml` and save

#### Assist and voice
The voice commands live in `custom_sentences/` and `intent_script.yaml`. See [assist_README.md](assist_README.md) for the setup and what you can say.

---

### Upgrading from 1.6.x
1. Replace everything in `custom_components/jottick/`
2. If you use the package or the split YAML files, replace `packages/jottick.yaml` (or `jottick_automations.yaml`). Four automations are gone because JotTick runs reminders, repeats and scheduled notes itself now
3. Using the classic dashboard? Replace it with the new `jottick_dashboard.yaml` too
4. Restart Home Assistant

Your reminders, repeats, scheduled notes, phones and Assist names come over by themselves. Your photos move from `www/community/jottick` to a private folder by themselves too. If you forget step 2, JotTick notices the old automations are still on and leaves those jobs to them so nothing fires twice.

---

## Usage
Everything happens on the JotTick page in your sidebar. Tabs across the top: Lists, Tasks, Notes, Calendar, Points, Stats and Settings. On a phone the tabs turn into icons.

Tip: the **⋮** button next to anything opens everything you can do with it. The **＋** at the top makes a new list, task list or note, or one from a template (Shopping List, Packing List, To Do Today, Quick Note, Reminder note, Meal Plan).

### Lists
* **New list** : click **+ New list**
* **Add items** : type in the box and press Enter. The **▾** next to it lets you set a due date, time, who it is for and points in one go
* **Check off** : tap the checkbox
* **Rename** : tap the text, change it, press Enter
* **Sub items** : **⋮** on an item → **Add a sub item**
* **Reorder** : drag the handle, or **⋮** → **Move up / Move down**
* **Due dates** : **⋮** → **Set a due date**. Turn on "Notify when overdue" to get a heads up on your phone when it is late
* **Repeat one item** : **⋮** → **Repeat this item**. Every day, weekdays, weekends, certain days, monthly, quarterly or yearly, at one or more times. Use Quick pick for the usual ones like twice a day or every 6 hours
* **Claim points for someone** : **⋮** → **Claim points for someone**. Handy on a shared tablet
* **Repeat the whole list** : list **⋮** → **Repeat**. Every item gets unchecked at the times you pick
* **Reminders** : list **⋮** → **Reminder**. Pick phones, how often and the hours. You get nagged while there are open items
* **Filters** : All, Open, Due today, Overdue and Mine (items assigned to you). Hide done hides checked items
* **Check all / Uncheck all / Duplicate / Delete** : all in the list **⋮**
* **Deleted something by mistake?** Hit **Undo** on the message at the bottom

### Tasks
Same as Lists, plus statuses.
* **List or Board** : switch with the buttons under the add box. The board can be side by side or stacked, and cards show their sub items
* **Hide done** works here too
* **Starting status** : the **▾** next to the add box lets you pick the status a new task starts in
* **Change status** : use the dropdown on the item, or drag the card to another column on the board
* **On a phone** : tap a card and pick **Move to ...**
* **Columns** : **+ Column** on the board. Column **⋮** lets you rename, recolor, move or delete it. Deleting a column moves its cards to the column you pick. To Do and Completed always stay
* **Cascade completion** : marking a task Completed also completes its sub items

### Notes
* **New note** : click **+ New note**, add a title and write. Markdown is the default (`**bold**`, `# heading`, `- [ ] task`), or switch to HTML
* **Photos** : **Add photos** while writing, or note **⋮** → **Add photos** later. Tap a photo to caption it, move it or delete it
* **Lock** : tick "Lock with a password" while writing, or note **⋮** → **Lock with a password**. Nobody can read it without the password and it cannot be recovered, so do not forget it
* **Search** : the search box looks through titles and text (locked notes only once you unlock them)
* **Send to a phone** : note **⋮** → **Send to a phone now**, or **Schedule a send** for later. You can have the note delete itself after it is sent

### Calendar
* Shows due dates from lists and tasks, imported calendars and scheduled note sends
* Tap a day to see what is on it and the next two weeks under the calendar
* **+ Add item due** puts a new item on any list or task list, due that day
* Each person gets their own month, so flipping months does not move everyone else's calendar
* Shows when notes, lists and task lists were created or edited too. Pick what shows, the colors and whether weeks start on Sunday or Monday under **Settings → Calendar look**

### Points
* **My points** : your balance, what you earned in total and how close you are to the next prize. Shows up once your Home Assistant user is linked to a points person
* **Prize shop** : redeem prizes. Pick **Who is buying** to redeem for someone else. Out of stock and cannot afford are shown right on the prize
* **Leaderboard** and **History**
* **Everyone's achievements** : who earned what, with the pictures. Points admins can take one back from here
* **Manage** (points admins only) : people, prizes, achievements, pictures, adding or removing points, who is a points admin, and the points settings (on or off, show on lists and tasks, self claim, leaderboard, history and default points)
* Checking off an item with points pays the person it is for. If nobody is assigned, it pays the person linked to whoever tapped it

### Settings
* Every reminder, repeat and scheduled send in one place
* Save your phone and add names for Assist ("remind mom...")
* Import, refresh or remove iCal calendars (admins) and download an iCal file with the name and parts you pick
* Calendar look: week start, what shows and the colors
* Clear all reminders, repeats or scheduled sends, and clear points data (admins)

### Classic dashboard
Still works the same as before if you installed it. Everything you do there shows up on the sidebar page and the other way around.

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
| `jottick.send_note` | Send a note to phones now |
| `jottick.schedule_note` | Send a note at a set time |
| `jottick.cancel_scheduled_note` | Cancel a scheduled send |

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
| `jottick.check_all_items` | Mark all items as checked |
| `jottick.uncheck_all_items` | Mark all items as unchecked |
| `jottick.update_checklist_item` | Rename, check or assign an item |
| `jottick.move_item` | Move an item next to another one |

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
| `jottick.delete_task_status` | Remove a status column. Its items move to To Do or the column you pick |
| `jottick.update_task_item` | Rename, change status or assign an item |

### Reminders and Repeats
| Service | Description |
|---------|-------------|
| `jottick.set_reminder` | Nag phones while a list or task list has open items |
| `jottick.remove_reminder` | Turn a reminder off |
| `jottick.set_recurring` | Reset a list, task list or one item on a schedule |
| `jottick.remove_recurring` | Stop a repeat |
| `jottick.set_user_device` | Save which phone belongs to a Home Assistant user |
| `jottick.set_aliases` | Names Assist can use for a phone, like mom or kitchen |

Items now have a stable `item_id`. Every item service takes `item_id` instead of `item_index`, and `item_index` still works. Every service can also return its result (`return_response: true`).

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

This file has all your notes, lists, tasks, points, reminders and repeats in JSON. Back up this file to keep your data.

Photos are stored privately in `config/jottick/images/` and `config/jottick/points/`. You have to be signed in to Home Assistant to see them. Calendar exports are stored privately in `config/jottick/calendar/`.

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
1. Repeats are saved in JotTick itself (`config/.storage/jottick_data`)
2. JotTick checks every minute if a reset is due
3. When it is, items get unchecked (lists) or set back to To Do (tasks). Repeats on a single item follow that item, even if you delete or move items above it

### How Reminders Work
1. Reminders are saved in JotTick itself too
2. Every 5 minutes JotTick checks which reminders are due, based on the interval, days and hours you picked
3. If there are still open items, a notification goes out listing them, with Open and Snooze buttons

### Preset Times (classic dashboard)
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
