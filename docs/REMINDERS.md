# Calendar ranges and optional phone reminders

On this development branch you can say “Add team practice to the family calendar on Friday from five to six thirty PM”. You can also give the range after the assistant asks for the time. When both ends are ambiguous it asks for AM or PM. Listen for both times before confirming. Ranges over 12 hours and ranges across daylight saving changes require manual entry.

## Family members

1. Register each consenting phone with the Home Assistant Companion app. Create a separate Local Calendar and an optional to-do list for each person. Expose the calendar and list to Assist.
2. Open **Pop Manager → Family members → Add member** as an administrator.
3. Enter the display name. Under **Also known as**, press Enter after each nickname. For example, Alex Smith can also be Alex and Coach. Names must be unique across the household.
4. Select the room, phone, reminder calendar and task list. Leave an unconfirmed phone unassigned. Choose normal or time-sensitive delivery and whether scheduled reminders should also play on the Pop. The contact field is reserved for future calling.
5. Save. New requests use the updated directory immediately. Edit a member to change a device or remove a nickname. Removing someone leaves their calendar, events and list in Home Assistant.

## Try it

- “Tell Coach to bring milk.” Confirm to send now. “Call Coach to bring milk” offers a reminder instead of placing a phone call.
- “Remind Alex in fifteen minutes to check the oven.” Confirm the time and delivery channels. Leave Home Assistant running. Delivery checks run every 15 seconds with a five-minute catch-up window.
- “Add bread to Coach’s tasks.” This uses the assigned list and respects Assist exposure and account permissions.
- “Send Alex a normal reminder to call.” This overrides time-sensitive delivery once. “Urgently remind Alex” requests a critical notification. Critical sound volume only applies to supported devices with permission.

A trusted speaker is important. Anyone within earshot can address a configured recipient. A nickname identifies the recipient, never the speaker. Scheduled announcements require one paired Assist satellite. Phone delivery requires a registered notify service and a shared local calendar even for immediate requests.

## Storage and upgrades

Home Assistant stores the directory privately under its configuration directory. Back it up with the rest of Home Assistant. An existing valid `recipients.json` is imported once when no directory exists. Subsequent changes go through Pop Manager. Avoid reassigning a calendar containing outstanding reminders to a new person. Future events follow the current calendar assignment. Changing or removing a phone clears outstanding notification snoozes for it.

The reusable integration does not install household dashboards or create personal calendars. Room selection is metadata for compatible custom dashboards. Use fake recipients when testing.
