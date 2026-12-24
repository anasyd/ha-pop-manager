"""Weekly local calendar events. Always read back, never update a series by UID alone."""

import re
from datetime import datetime, time, timedelta
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components.calendar.const import DATA_COMPONENT
from homeassistant.components.homeassistant import async_should_expose
from . import agenda, personal

NAMES = agenda.DAYS
CODES = "MO TU WE TH FR SA SU".split()
WD = r"\b(" + "|".join(NAMES) + r")s?\b"
FREQ = r"\b(?:every week|each week|weekly|every|each|weekdays|weekends)\b"
YES = {"yes", "yes please", "confirm", "go ahead", "save it", "do it"}
NO = {"no", "stop", "cancel", "never mind", "forget it", "no thanks"}
EXCLUDE = r"\b(?:lights?|lamps?|fans?|bulbs?|switch(?:es)?|outlets?|plugs?|humidifiers?|heating|heat|thermostat|heater|lighting|helper|remind|reminder|alarm|timer|turn|switch|volume|playlist|shopping|list|play)\b"


def days(text):
    if re.search(r"\bweekdays\b", text, re.I):
        return list(range(5))
    if re.search(r"\bweekends\b", text, re.I):
        return [5, 6]
    return sorted({NAMES.index(d.title()) for d in re.findall(WD, text, re.I)})


def target(hass, item):
    if not item.get("event_owner"):
        return "calendar.family", "Family"
    directory = hass.data.get("cactus_needle.family")
    if not directory or directory.revision != item["event_revision"]:
        raise ValueError("Directory changed")
    member = directory.members[item["event_owner"]]
    return member["calendar"], member["name"]


async def calendar_for(hass, req, assistant, item):
    eid, name = target(hass, item)
    if (
        not eid
        or not personal.local_calendar(hass, eid)
        or not async_should_expose(hass, assistant, eid)
    ):
        return None
    uid = req.context.user_id
    if uid:
        user = await hass.auth.async_get_user(uid)
        if (
            not user
            or not user.is_active
            or not user.permissions.check_entity(eid, POLICY_CONTROL)
        ):
            return None
    return hass.data[DATA_COMPONENT].get_entity(eid)


def creation(text, now, state, hass):
    if "event" not in state:
        original = state.get("original", text)
        ds = days(text)
        if not ds and "original" in state:
            return "Please repeat the event and include a weekday.", None
        if not ds:
            return "Which day of the week?", {"original": original, "op": "add"}
        if re.search(
            r"\b(?:except|until|other|fortnightly|alternating|only|not|never|cancelled|every \d+|for \w+ weeks?|starting|through|daily)\b",
            original,
            re.I,
        ):
            return (
                "Please give a weekly event with specific weekdays and no end date.",
                None,
            )
        if re.search(WD + r"\s*(?:-|to|through)\s*" + WD, original, re.I):
            return "Please list the weekdays individually.", None
        state["days"] = ds
        raw = original if "original" not in state else original + " " + text
        if re.search(
            r"\b(?:no|not|except|unless|never|don.t|instead|every other|skip|every two)\b",
            raw,
            re.I,
        ):
            return "Please give a single weekly pattern.", None
        raw = re.sub(FREQ, " ", raw, flags=re.I)
        raw = re.sub(
            r"(?:\bon\s+)?" + WD + r"(?:\s*(?:,|and)?\s*" + WD + r")*",
            " ",
            raw,
            flags=re.I,
        )
        raw = " ".join(raw.replace(",", " ").split()).strip(" .")
        if agenda.DAY.search(raw):
            return "Please give just the weekdays for this series.", None
        # Parse against a future weekday, then choose the first upcoming start.
        future = now.date() + timedelta(
            days=min((d - now.weekday()) % 7 or 7 for d in ds)
        )
        text = raw + " on " + future.isoformat()
    result = agenda.named_event(hass, text, now, state.get("event"))
    if not result:
        return "Please give the name, activity and weekday.", None
    item, prompt = result
    if not item:
        return prompt, None
    state["event"] = item
    if not item.get("start"):
        return prompt, state
    ds = state["days"]
    start = item["start"]
    if start.weekday() not in ds:
        raise ValueError
    for offset in range(8):
        date = now.date() + timedelta(days=offset)
        candidate = datetime.combine(date, start.timetz())
        if date.weekday() in ds and candidate > now:
            break
    else:
        raise ValueError
    end = candidate + timedelta(minutes=item["minutes"])
    if (
        candidate.utcoffset() != candidate.replace(fold=1).utcoffset()
        or candidate.utcoffset() != end.utcoffset()
    ):
        raise ValueError
    item["start"] = candidate
    _, name = target(hass, item)
    state["confirm"] = True
    when = " and ".join(NAMES[i] for i in ds)
    return (
        f"Add {item['title']} to {name} calendar every {when} from {candidate:%H:%M} to {end:%H:%M}, starting {candidate:%d %B}?",
        state,
    )


def edit_request(hass, text, now):
    m = re.fullmatch(
        r"(?:please )?(cancel|remove|delete|move|reschedule|change|shift) (.+)", text
    )
    if not m:
        return None
    op = "cancel" if m[1] in ("cancel", "remove", "delete") else "move"
    left = m[2]
    destination = ""
    if op == "move":
        left, sep, destination = left.partition(" to ")
        if not sep:
            return None
    day = agenda.DAY.search(left)
    if not day:
        return None
    if re.search(r"\b(all|series|every|future|weekly|except|not)\b", left):
        return {"op": "unsupported"}
    title = " ".join((left[: day.start()] + " " + left[day.end() :]).split())
    title = re.sub(
        r"\b(?:the|on|for|from|just|occurrence|event|this|only)\b", " ", title
    )
    title = " ".join(title.replace("'s ", " ").removesuffix("'s").split())
    if agenda.DAY.search(left[day.end() :]):
        raise ValueError
    data = dict(
        op=op, day=agenda.date_value(day[0], now.date()), destination=destination
    )
    directory = hass.data.get("cactus_needle.family")
    if directory:
        for alias in sorted(directory.aliases, key=len, reverse=True):
            if title.startswith(alias + " "):
                data.update(
                    event_owner=directory.aliases[alias],
                    event_revision=directory.revision,
                )
                title = title[len(alias) :].strip()
                break
    if not title or agenda.DAY.search(title):
        return {"op": "unsupported"}
    data["title"] = title
    return data


def canonical(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


async def edit(hass, req, assistant, state, now, answer):
    cal = await calendar_for(hass, req, assistant, state)
    if not cal:
        return "Please check calendar access. Nothing changed.", None
    day = datetime.combine(state["day"], time.min, now.tzinfo)
    events = await cal.async_get_events(hass, day, day + timedelta(days=1))
    matches = [
        e
        for e in events
        if isinstance(e.start, datetime)
        and e.start_datetime_local.date() == day.date()
        and canonical(e.summary) == canonical(state["title"])
    ]
    if len(matches) != 1:
        return (
            "I couldn't identify one matching event. Please give its full name and date.",
            None,
        )
    event = matches[0]
    if not event.recurrence_id or not event.uid:
        if (
            state["op"] == "move"
            and "identity" not in state
            and not state.get("event_owner")
        ):
            return None
        return (
            "I couldn't identify a single recurring session. Calendar unchanged.",
            None,
        )
    identity = (
        event.uid,
        event.recurrence_id,
        event.start,
        event.end,
        event.summary,
        event.description,
        event.location,
    )
    if state.setdefault("identity", identity) != identity:
        return "The event changed. Please ask again.", None
    old = event.start_datetime_local
    if old <= now:
        return "That occurrence has already started.", None
    _, name = target(hass, state)
    label = f"{event.summary} on {old:%A %d %B at %H:%M} in {name}"
    if state.get("confirm"):
        if state["op"] == "cancel":
            await cal.async_delete_event(event.uid, recurrence_id=event.recurrence_id)
            return "Cancelled only " + label + ".", None
        if state["start"] <= now:
            raise ValueError
        args = dict(summary=event.summary, dtstart=state["start"], dtend=state["end"])
        for k in ("description", "location"):
            if getattr(event, k):
                args[k] = getattr(event, k)
        await cal.async_update_event(event.uid, args, recurrence_id=event.recurrence_id)
        return "Moved just that occurrence.", None
    if state["op"] == "cancel":
        state["confirm"] = True
        return "Cancel only " + label + "?", state
    dest = state["destination"]
    if state.get("asking"):
        dest = answer
    date = agenda.DAY.search(dest)
    if date:
        state["newday"] = agenda.date_value(date[0], now.date())
        dest = (dest[: date.start()] + " " + dest[date.end() :]).strip()
    when = state.get("newday", day.date())
    length = int((event.end - event.start).total_seconds() / 60)
    if dest:
        prior = state.get("clock") or dict(date=when, title="session", minutes=length)
        clock, prompt = agenda.parse(dest, now, prior)
        if not clock.get("start"):
            state.update(asking=True, clock=clock)
            return prompt, state
        start = clock["start"]
        length = clock["minutes"]
    elif date:
        start = datetime.combine(when, old.timetz())
    else:
        raise ValueError
    end = start + timedelta(minutes=length)
    if (
        start <= now
        or start == old
        and end == event.end
        or start.utcoffset() != start.replace(fold=1).utcoffset()
        or start.utcoffset() != end.utcoffset()
    ):
        raise ValueError
    state.update(confirm=True, start=start, end=end)
    return f"Move only {label} to {start:%A %d %B from %H:%M} to {end:%H:%M}?", state


async def handle(hass, req, assistant, raw, now, prior=None):
    text = " ".join(raw.replace("’", "'").strip(" .!?").split())
    q = text.casefold()
    if prior and (q in NO or prior.get("confirm") and q not in YES):
        return "Calendar unchanged.", None
    if not prior:
        if (
            re.search(
                r"\b(?:stop|cancel|remove|delete|move|reschedule|change|shift)\b", q
            )
            and re.search(r"\b(?:all|every|weekly|series|future)\b", q)
            and not re.search(EXCLUDE, q)
        ):
            if re.search(r"\b(?:event|occurrences?|series|sessions?)\b", q) or days(q):
                return "Please specify just one occurrence by date.", None
        if re.search(EXCLUDE, q) or raw.rstrip().endswith("?"):
            return None
        state = edit_request(hass, q, now)
        if not state:
            if not re.search(FREQ, q) or not re.search(
                r"\b(?:has|is going to|is attending|add|schedule|book|create|plan|put)\b",
                q,
            ):
                return None
            state = {"op": "add"}
    else:
        state = dict(prior)
    if state["op"] == "unsupported":
        return "Please specify just one occurrence.", None
    if state["op"] != "add":
        return await edit(hass, req, assistant, state, now, q)
    if not state.get("confirm"):
        return creation(text, now, state, hass)
    item = state["event"]
    cal = await calendar_for(hass, req, assistant, item)
    if not cal:
        return "Please check calendar access. Nothing changed.", None
    start = item["start"]
    if start <= now:
        raise ValueError
    events = await cal.async_get_events(hass, start, start + timedelta(days=7))
    if any(
        canonical(e.summary) == canonical(item["title"])
        and isinstance(e.start, datetime)
        and e.start_datetime_local.weekday() in state["days"]
        and e.start_datetime_local.time() == start.time()
        for e in events
    ):
        return "That calendar already has a matching session.", None
    await cal.async_create_event(
        summary=item["title"],
        dtstart=start,
        dtend=start + timedelta(minutes=item["minutes"]),
        rrule="FREQ=WEEKLY;BYDAY=" + ",".join(CODES[d] for d in state["days"]),
    )
    return f"Added {item['title']} as a weekly event.", None
