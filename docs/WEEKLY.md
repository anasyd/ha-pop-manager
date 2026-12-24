# Weekly calendar events

Choose Cactus Needle Conversation in the Assist pipeline. Share a writable Home Assistant Local Calendar with Assist and assign it to the person in Pop Manager. For shared events, provide calendar.family. The caller must be permitted to control the chosen calendar.

- “Robin has badminton every week.” Answer the weekday and time questions, then confirm.
- “Casey has practice every Saturday at 5 pm.”
- “Add yoga every Monday and Wednesday from 4 to 6 pm.”
- “Move Casey’s practice this Saturday to 6 pm.”
- “Cancel Casey’s practice on 2 January.”

A single time defaults to one hour. Unregistered names appear in the event title on Family, where everyone with access can see them. A registered person without an assigned calendar needs one first. Voice changes require confirmation. Single-session changes require a unique matching event and a recurrence ID. Use the native calendar for full-series edits and recurrence patterns beyond weekly weekdays.

## Optional local extensions

An installation may provide async schedule(hass, request, text, previous) and synchronous answer(text) callbacks in hass.data["cactus_needle.extensions"]. Both are optional. The schedule callback returns None for unrelated speech, or a pair of spoken response and pending state. A pending state starts a same-conversation follow-up for up to 75 seconds. Implement target authorisation, revision checks, validation and confirmation in the local callback. The answer callback returns a string or None. The public component runs without an extension. Local deployments should keep setup routines, device mappings and private data outside the HACS folder.

## One-off household plans

“We have a dinner at the club on Friday at 5 pm” and “Add dinner at the club on Friday at 5 pm” both propose an event on Family. The place stays in the title. Check the date and time in the confirmation before saying yes. The parser can recover a single substituted letter in a weekday after “on”, “this” or “next” before a numeric time or at the end of the sentence.
