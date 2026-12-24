# Calendar ranges and optional phone reminders

On this development branch you can say “Add team practice to the family calendar on Friday from five to six thirty PM”. You can also give the range after the assistant asks for the time. When both ends are ambiguous it asks for AM or PM. Listen for both times before confirming. Ranges over 12 hours and ranges across daylight saving changes require manual entry.

## Enable a recipient

Phone delivery is off by default. Only configure a consenting recipient on a trusted speaker. Anyone within earshot can make a request or hear a scheduled announcement. There is no speaker identification.

1. Register the recipient’s Home Assistant Companion app. Find its notify action in Developer Tools. The iPhone priority settings below apply to iOS.
2. Create a dedicated Local Calendar in Home Assistant, for example calendar.alex. Expose it to Assist and limit who may edit it. Anyone who can add events titled with the prefix “Reminder · ” to that calendar can cause an alert. Do not use a shared feed.
3. Create the private file /config/.pop_voice/recipients.json on the server. Use the calendar suffix as the spoken name and the mobile notification service without the notify prefix. Use lowercase letters for names, up to 32 characters. Keep this file out of source control.

```json
{"alex": "mobile_app_example"}
```

4. Restart Core and open Pop Manager → Phone reminders as an administrator. Choose Normal or Time Sensitive and set the critical sound volume. On the iPhone, allow the requested notification types and configure the relevant Focus modes.
5. Try “Remind Alex to bring milk and bread”. The public build asks for confirmation before sending. “Send Alex a normal reminder to call” overrides the priority once. “Urgently remind Alex to call” requests a Critical Alert. Use separate requests for different deadlines.

Scheduled requests such as “Remind Alex in 15 minutes to call” create a calendar event after confirmation. Explicit priority is stored in the event description. The scheduler checks every 15 seconds, catches up for five minutes and can announce the reminder on the paired satellite. An accepted notification request does not guarantee delivery. Done dismisses the reminder action. Snoozing requests another phone notification in 15 minutes. Pending action records can contain message text for 24 hours. Calendar history has its own retention.

Before changing a recipient, remove their outstanding calendar reminders and update the mapping. Reload the integration or restart Core. Old snoozes for a different phone service are discarded. Remove the file and restart to disable all phone routes.

## Upgrade boundary

This source branch does not provision household calendars, dashboard cards, local prayer schedules or tablet timer sounds. Back up customised installations before testing. Use an isolated instance and fake recipients for automated tests.

## Multiple names for one recipient

The short mapping above still works. To add nicknames, use this form in the private recipients file and restart Core.

```json
{"alex":{"service":"mobile_app_example","aliases":["lex","coach"]}}
```

“Tell Coach to call Lex” addresses Alex and preserves “call Lex” in the message. The same nicknames work when answering a recipient question. Use unique single words with lowercase letters a–z. Conflicting names disable phone routing until corrected. Only the primary name needs a calendar. Calling contacts use a separate phone book.
