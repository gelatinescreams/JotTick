### Changelog

### 2.0.0 : 12/21/26
* **A note before you update** : 1.6.2 went out first today as a security update on purpose. 2.0.0 moves JotTick to the newer Home Assistant and the new built in Marketplace (what HACS became), so it needs Home Assistant 2026.11 or newer. I know that leaves some LTS users behind. If you look at my commits you will see I work on hobby projects more this time of year, because all my bosses are MIA for a few weeks during the holidays, so this is when I update my own homelab and everything else. To those of you who remain on LTS, 1.6.2 is as far as we go. Thanks.
* **Requirements**
  * Changed: Home Assistant 2026.11 or newer. Older versions stay on 1.6.2
* **JotTick in your sidebar**
  * Added: a JotTick page in the Home Assistant sidebar. No dashboard YAML, no resources, no HACS cards
  * Added: Lists, Tasks with a list or board view, Notes, Calendar, Points, Stats and Settings
  * Added: drag to reorder, drag cards between columns, tap a card to move it on a phone, filters for open, due today, overdue and mine
  * Added: undo after deleting an item, real dialogs instead of browser popups, every button waits for Home Assistant and shows the error if something fails
  * Added: Markdown notes, locked notes (same lock as before), photo captions and ordering, send now and schedule from the note
  * Added: per person calendar month, agenda view, add an item due on a day
  * Added: My points, prize shop with out of stock and cannot afford states, leaderboard with totals and medals, history, and a Manage area only points admins see
  * Added: claim points for someone from the item menu, and "Who is buying" in the shop, so a shared tablet login works for everyone
  * Added: the points settings (points on or off, show on lists and tasks, self claim, leaderboard, history, default points) and the calendar look (week start, show or hide and color for every event type) on the sidebar page. They stay in sync with the classic dashboard helpers both ways
  * Added: created and edited events for notes, lists and task lists on the calendar
  * Added: the ＋ quick add button with the old Quick tab templates (Shopping List, Packing List, To Do Today, Quick Note, Reminder note, Meal Plan)
  * Added: repeat presets, hide done for tasks, sub items on board cards, side by side or stacked board, iCal export with a file name and what to include, and clear all reminders, repeats or scheduled sends for admins
  * Added: pick the starting status when adding a task, an overdue banner on Lists, Tasks and the Calendar, achievement pictures, an "Everyone's achievements" card, and list, task list and item counts on Stats
* **Backend**
  * Added: every list and task item has a stable ID. Item services take `item_id`, and `item_index` still works
  * Added: services return their result when asked (`return_response`)
  * Added: `jottick.update_settings` (settings live in JotTick now, the old helpers are optional), `clear_schedules`, `move_item`, `set_reminder`, `remove_reminder`, `set_recurring`, `remove_recurring`, `schedule_note`, `cancel_scheduled_note`, `send_note`, `set_user_device`, `remove_user_device`, `set_aliases`, `remove_aliases`
  * Added: add item takes a due date, time, points and person in one call. Update item can change who it is for
  * Added: every list is also a Home Assistant to do list (`todo.jottick_to_do_...`)
  * Added: items remember when they were done, and the item count sensors now count task items too
  * Changed: reminders, repeats, scheduled notes and overdue alerts run inside JotTick. Your old settings are copied over on the first start, and old item repeats get pinned to the item so deleting an item above them no longer moves them
  * Changed: if the old automations are still on, JotTick leaves those jobs to them so nothing fires twice
  * Changed: deleting a status column moves its items to To Do (or the column you pick). To Do and Completed cannot be deleted
  * Changed: deleting a list, task list or note also removes its reminder, repeats and scheduled sends
  * Changed: duplicating a list or task list makes its points claimable again
  * Changed: Markdown notes are sent to phones as clean text without the # and ** marks
* **Points**
  * Changed: checking off an item with points pays the person it is for. If nobody is assigned, it now pays the person linked to whoever tapped it
  * Changed: claiming an item with no points of its own uses the default points setting instead of a fixed 1 (lists) or 5 (tasks)
* **Security**
  * Fixed: note, prize and achievement pictures moved from `www/community/jottick` to a private folder and need a signed in user. Old pictures move over by themselves
  * Fixed: an unsigned picture request gets a plain not found instead of a failed login, so it can never trip the IP ban
  * Fixed: private iCal links never reach the browser, including in imported events
  * Fixed: HTML notes in the sidebar page drop scripts and outside pictures
* **Classic dashboard fixes**
  * Fixed: Hide completed now works in the right column of Lists
  * Fixed: the monthly day picker was missing in the left column so it always saved day 1
  * Fixed: 21th, 22th and 23th. Days 29 to 31 can be picked, shorter months use their last day
  * Fixed: Kanban grandchild items showed under the wrong card or not at all
  * Fixed: Markdown styles never applied, and unlocking a Markdown note showed its marker
  * Fixed: photos could upload before the note existed, and failed uploads counted as done
  * Fixed: the selected calendar day is highlighted, and days from the next and last month can be clicked
  * Fixed: a prize quantity of 0 became unlimited, and out of stock prizes said Redeemed
  * Fixed: User Achievements showed twice
  * Fixed: long items were silently dropped. Actions now call JotTick directly instead of going through text helpers, so there is no 255 character limit and JotTick knows who tapped
  * Fixed: reminders ignored their interval and could send every 5 minutes
* **Upgrade Information**
  * Replace everything in custom_components/jottick/. New files: panel.py, scheduler.py, todo.py, websocket.py and the frontend folder
  * Replace packages/jottick.yaml, or jottick_automations.yaml if you do not use packages. Four automations were removed because JotTick does that work now
  * Optional: replace jottick_dashboard.yaml if you still use the classic dashboard
  * Restart Home Assistant

### 1.6.2 : 12/18/26
* **Security**
  * Fixed: prize and achievement image uploads now need a Home Assistant admin or a linked points admin
  * Fixed: setting points on an item (`jottick.set_item_points`) is now a points admin action
  * Fixed: claiming points can no longer set its own point value or pretend to be an admin. Only admins can override
  * Fixed: private iCal links are no longer written to the log or shown in sensor attributes. Only the host name is shown
  * Fixed: uploads are written to disk as they arrive instead of being held in memory
* **Home Assistant housekeeping**
  * Changed: services are registered once at startup and check what you send. A missing title or ID now gives a real error
  * Changed: no more refreshing every 5 minutes. Overdue items roll over at midnight
  * Changed: renaming a note, list or task now renames its sensor. Entity IDs stay the same
  * Changed: all JotTick entities now sit under one JotTick service device
  * Changed: removing an imported calendar now goes by its ID. The full URL still works in `jottick.remove_ical_import`
  * Changed: points history updates only send the latest 200 entries
  * Changed: template sensors use the current trigger syntax
  * Fixed: monthly and yearly repeats on imported calendars handle leap years and skipped dates
* **Upgrade Information**
  * Replace everything in custom_components/jottick/. There is one new file, schemas.py
  * Replace jottick_dashboard.yaml and packages/jottick.yaml. If you do not use packages, replace jottick_input_helpers.yaml instead
  * Restart Home Assistant

### 1.6.1 : 12/18/26
* **Home Assistant review fixes**
  * Fixed: removing an achievement with an image no longer blocks Home Assistant's event loop with file I/O. Thank you to @frenck
  * Fixed: removing a note with an image no longer does any file I/O on Home Assistant's event loop. Thank you to @frenck
* **Upgrade Information**
  * Only custom_components/jottick/__init__.py and manifest.json changed

### 1.6.0 : 12/10/26
* **Big security update. Please upgrade**
  * Locked down image uploads and file paths so nothing can be written or copied where it should not be; thanks @sparke17
  * Everything you type is now escaped on the dashboard. Titles, items, names, prizes and imported events can no longer run scripts
  * HTML notes now live in a sandbox and markdown links only allow http and https
  * iCal imports are cleaned up, size capped, and one nasty repeat rule can no longer freeze Home Assistant; thanks @howiea
  * Calendar exports are private now. Export, click the download link, done. Old public exports get removed
  * Sensitive services (iCal import, file import, points admin stuff) now need a Home Assistant admin or a linked points admin
* **Optional AI assistant support**
  * If you use an AI conversation agent in Home Assistant (OpenAI, Google Gemini, Ollama, Anthropic, etc), new scripts let it read JotTick, add list items, check items off, add tasks, move tasks, and create lists, task lists and notes
  * Expose the jottick_ai scripts to Assist and "Make a camping list and add a tent"
  * Not using an AI agent? Nothing changes for you
* **More Assist**
  * Added the task commands that were in the docs but never actually worked (oops). "Set fix bug to in progress on project", "Complete call client in work tasks"
  * Now tells you when a list is not found instead of pretending it worked (good old doouble check)
* **Bug squashing**
  * Deleted notes, lists and tasks no longer leave ghost "unavailable" entities behind. Old ones get cleaned up on restart
  * Deleting a list or task also removes its recurring resets and reminders. One stale reset can no longer stop the rest
  * Quarterly (last day) resets now fire at the end of the actual quarter
  * Editing items, due dates and images shows up right away
  * Calendar popup works again, the calendar follows the month you are looking at, and every recurring type shows up
  * Times and dates use your Home Assistant time zone (no more surprise UTC)
  * Imported overnight and multi day events end on the right day, and big feeds no longer get cut off
  * Stats tiles show numbers again
  * User Achievements card, Leaderboard and History toggles, and Allow self claim actually do something now!
  * Clear buttons really clear the data and added extra precaution
  * Refresh Notifiers, quick action names and the iCal import boxes all fixed
* **Faster**
  * No more polling every 30 seconds, saves are batched, and the dashboard only watches JotTick
  * Big attributes are kept out of your recorder database
* **Little things**
  * Press Enter to add list items and tasks
  * New column colors are not black anymore
  * Points, prizes and achievements services now show up properly in Developer Tools

* **Upgrade Information**
  * Core plugin files changed in 1.6.0, replace them all
  * Replace all scripts, automations, inputs, intent_script.yaml and custom_sentences if you use this method
  * (Recommended Method) Replace packages/jottick.yaml if using packages
  * Replace your dashboard with the new jottick_dashboard.yaml
  * Using an AI conversation agent? Turn on "Prefer handling commands locally" in your voice assistant and expose the jottick_ai scripts to Assist
  * Using the old public calendar export link? Hit Export on the calendar tab for a new private one

### 1.5.6 : 4/6/26
* **Added specific day selection for recurring resets**
  * New "Specific days" option added to all list level and item level recurring dropdowns
  * Pick individual days of the week (Mon, Tue, Wed, etc) for any recurring reset
  * Works on checklists, tasks, and individual items across standard and kanban views
* **Added task created/edited calendar toggles and color pickers**
  * Task created and edited events now have their own independent show/hide toggles
  * Customizable colors for task created and edited events in calendar settings
* **Fixed task calendar events using wrong visibility toggles**
  * Task created/edited events were incorrectly controlled by the list created/edited toggles
* **Fixed task calendar event colors were hardcoded**
  * Task created/edited colors now use the same configurable color system as all other event types
* **Replaced bare exception handlers in core plugin**
  * All silent catch all exception handlers now use specific exception types (sorry to the logger!)

* **Upgrade Information**
  * Core plugin files changed in 1.5.6, replace them all
  * Replace all scripts, automations and inputs if you use this method
  * (Recommended Method) Replace packages/jottick.yaml if using packages

### 1.5.5 : 2/13/26
* **Added yearly/annual recurring option**
  * New yearly option added to all list level and item level recurring dropdowns
  * Month and day picker for setting exact yearly date (birthdays, home maintenance, etc)
* **Fixed 3 item level recurring dropdowns missing monthly/quarterly options**
* **Added Home Assistant recorder exclusions**
  * Excludes large JotTick sensors from the recorder database to prevent bloat
  * Applies to list, task, overdue, calendar and imported event sensors
  * This was an edge case for very large lists and notifications

* **Upgrade Information**
  * Core plugin files changed in 1.5.5, replace them all
  * Replace all scripts, automations and inputs if you use this method
  * (Recommended Method) Replace packages/jottick.yaml if using packages

### 1.5.4 : 1/23/26
* **Tweaks, Security and Bug Fixes**
* **Refactored mobile device detection**
  * Uses battery_level/battery_state sensors to find registered mobile devices
  * Displays friendly device names in dropdowns
  * Currently in testing. Please let me know if any devices are not recognized via this method
* **Added monthly and quarterly recurring options**
* **Added hide completed items toggle**
  * New toggle under "New List" to hide completed list items
  * New toggle under "New Task List" to hide completed task items
* **Security improvements**
  * Added 50MB file size limit for image uploads
  * Path sanitization for calendar export filenames
* **Performance improvements**
  * Added dict indexing for O(1) note/checklist/task lookups
  * Optimized sensor attribute access

* **Upgrade Information**
  * Core plugin files changed in 1.5.4, replace them all
  * Replace all scripts, automations and inputs if you use this method
  * (Recommended Method) Replace packages/jottick.yaml if using packages

### 1.5.3 : 1/12/26
* **Added item level recurring resets for individual list and task items**
  * Set recurring reset on any single checklist or task item
  * Independent from whole list/task recurring reset
  * Full dashboard UI with time picker for each item
* **Fixed subtask functionality broken after points update**
  * Fixed type comparison errors with points and due dates
  * Added data migration to clean up invalid stored values
  * Subtasks now properly indent and display
* **Assign dropdown now defaults to first created user instead of Open Bounty**
* **Removed old browser_mod code. Went a different route**

* **Upgrade Information**
  * Core plugin files changed in 1.5.3, replace them all
  * Replace all scripts, automations and inputs if you use this method
  * (Recommended Method) Replace packages/jottick.yaml if using packages
  
### 1.5.2 : 1/08/26
- Version 1.5.2 Added Points and Rewards system for gamification/chores
  - Achievements: Trophies that auto award based on lifetime points. Create achievements with image upload.
  - Rewards/Prizes: Create an awards/prizes store with image upload.
  - Full History: Track points earned, spent, achievements and more. 
  - Admin Controls: Full admin controls including creating users, adding and removing points, and much more.
  - Full featured dashboard.  
- Version 1.5.2 Upgraded the calendar. Now imports into standard Home Assistant calendar.
  - Jottick Notes, Lists and Tasks now show up in Home Assistant calendar.
  - Use any calendar card you want now!
  - Full admin calendar settings on dashboard.
- Version 1.5.2 Clear Data buttons added to Quick Actions tab
  - File paths updated to www/community/jottick per HACS documentation
  - Fixed YAML indentation errors in packages file causing integration not found errors

- **Upgrade Information**
  - This is a major rewrite
  - Core plugin files changed in 1.5.2, replace them all
  - Replace all scripts, automations and inputs
  - Replace packages/jottick.yaml if using packages
  - If you have uploaded images from the previous version, move them from www/jottick/ to www/community/jottick

### 1.5.1 12/29/25
  - Added missing automations not transferred from the test install
  - Fixed 5 automations
- Services created and will be added to dashboard later
  - Added Check All to mark all items in a checklist as complete with one click
  - Added Uncheck All to reset all items in a checklist to unchecked
  - Edit checklist item text without deleting and readding
  - Edit task item text without deleting and readding
  - Reorder checklist items via service call
  - Reorder task items via service call
  - Duplicate notes (with all content and images)
  - Duplicate checklists (with all items and settings)
  - Duplicate task lists (with all items, subtasks, and custom columns)
  - Updated README with all available services
  - Fixed inconsistent datetime(s)
  - Fixed multi level nested tasks
  - Fixed multi level nested completion cascade
  - Fixed reminder interval automation
  - Better validation for item indexes and invalid formats now show helpful error messages instead of crashing
  - Out of range indexes are now caught with clear error messages

- **Upgrade Information**
  - Core plugin file(s) are changed in 1.5.1, please replace them all
  - New Automations were added and 4 were updated. Please replace all automations with the new file
  
### 12/28/25
- **Version 1.5** Added calendar support for notes, lists and tasks. [demo here](https://jottick.com)
  - Added iCAL import and export for JotTick
  - Custom calendar dashboard added to JotTick.
  - Easy to use settings modal for ical, colors and general calendar settings
  - Added due dates to list and task items
  - Fixed mobile image uploads for create note
  - General fixes for HACS, lovelace, htmlcard, markupcard and jinja
- **Upgrade Information**
  - Core plugin files are changed in 1.5. Please replace them all
  - Replace all the scripts, automations and inputs. Many have changed and or fixed

### 12/19/25
- **Version 1.4** Added Kanban drag and drop dashboard to task lists [demo here](https://jottick.com)
- **Version 1.3** Assist, reminders and aliases oh my
- **Natural Language Assist Reminders**: No LLM needed
  - Add aliases (nicknames) for each device "Remind (alias) to X in an hour thirty" and [many more variations here](assist_README.md)
  - Add "me" for each device : "Remind me to X in 30 minutes" and [many more variations here](assist_README.md)
- **Easy to Use Dashboard **: Easily link devices and add aliases. [see here](assets/preview-reminders.png) 
- **Upgrade Information**
  - No core plugin files were changed in 1.3
  - Check all the scripts, automations and inputs. Many have changed.
  
### 12/15/25
- **Version 1.2**
- **Scheduled Note Sending**: Schedule notes to send to devices
  - Easy Datetime picker
  - Per note badge shows pending schedule count(s)
- **Markdown Support**: Toggle between HTML and Markdown when creating notes
  - Renders bold, italic, headers, lists, blockquotes, code, links, horizontal rules
  - "MD" badge for markdown notes
- **Password-Protected Notes**: Encrypt notes with AES/256/GCM
  - Browser side encryption/decryption via Web Crypto API
  - Server never sees plaintext content
- **Upgrade Information**
  - No core plugin files were changed in 1.2
  - Copy the new jottick_scripts.yaml to your scripts
  - Copy the new jottick_automations.yaml to your automations
  - Copy the new template from jottick_input_helpers to your templates section in configuration 
  
###  12/13/25
- **Version 1.1**
- Added full assist integration [read more here @ assist_README.md](assist_README.md)
- Added image uploads to notes
- Added image viewer to notes
- Added extra character sanitization to inputs
- Notes now accept simple html
- *markdown as additional notes option is coming in the next update. currently testing*
- Changed list notification to send unchecked/not completed items in the device notification
- Various dashboard fixes
- **Upgrade Information**
  - Core files were changed in 1.1
  - Copy all plugin files and overwrite or do automated HACS install/upgrade  
  - Copy the new jottick_scripts.yaml to your scripts
  - Copy the new jottick_automations.yaml to your automations
  - Copy the new template from jottick_input_helpers to your templates section in configuration 
  
### New  12/11/25