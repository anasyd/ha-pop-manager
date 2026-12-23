"""Family calendar voice entry. Explicit dates, local wall times and read-back."""

import calendar
import re
from datetime import datetime, timedelta, timezone

DAYS = list(calendar.day_name)
MONTHS = list(calendar.month_name)[1:]
HOURS = "one two three four five six seven eight nine ten eleven twelve".split()
DAY = re.compile(
    r"\b(?:day after tomorrow|today|tomorrow|(?:(?:this|next) )?(?:"
    + "|".join(DAYS)
    + r")|(?:the )?\d{1,2}(?:st|nd|rd|th)? (?:of )?(?:"
    + "|".join(MONTHS)
    + r")(?: \d{4})?|(?:"
    + "|".join(MONTHS)
    + r") \d{1,2}(?:st|nd|rd|th)?(?: \d{4})?|\d{4}-\d{2}-\d{2})\b",
    re.I,
)
TIME = re.compile(
    r"\b(?:(at|from) )?(noon|midnight|\d{1,2}|"
    + "|".join(HOURS)
    + r")(?::([0-5]\d)| (fifteen|thirty|forty five))?(?: o'clock)? *(am|pm|in the morning|in the afternoon|in the evening)?\b",
    re.I,
)


def date_value(raw, today):
    value = raw.lower()
    if value in ("today", "tomorrow", "day after tomorrow"):
        return today + timedelta(
            days=["today", "tomorrow", "day after tomorrow"].index(value)
        )
    last = value.split()[-1].title()
    if last in DAYS:
        diff = (DAYS.index(last) - today.weekday()) % 7
        return today + timedelta(days=diff or (7 if value.startswith("next") else 0))
    if "-" in value:
        return datetime.strptime(value, "%Y-%m-%d").date()
    value = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b|(?:the |of )", "", value)
    parts = value.split()
    if parts[0].isalpha():
        parts[0], parts[1] = parts[1], parts[0]
    result = datetime.strptime(
        " ".join(parts[:2]) + " " + (parts[2] if len(parts) > 2 else str(today.year)),
        "%d %B %Y",
    ).date()
    if len(parts) == 2 and result < today:
        result = result.replace(year=result.year + 1)
    return result


def period_answer(raw):
    reply = " ".join(raw.casefold().split()).strip(" .?!").removesuffix(" please")
    if reply in ("morning", "in the morning"):
        return "am"
    if reply in ("afternoon", "evening", "in the afternoon", "in the evening"):
        return "pm"
    compact = re.sub(r"[. ]", "", reply)
    return compact if compact in ("am", "pm") else None


def parse(raw, now, prior=None):
    text = " ".join(raw.strip(" .?!").replace("’", "'").replace(",", " ").split())
    text = re.sub(r"(?<![a-z])([ap])\.? ?m\b\.?", r"\1m", text, flags=re.I)
    text = re.sub(r"^(?:please |can you |could you )", "", text, flags=re.I)
    data = dict(prior or {})
    if not prior:
        verb = re.match(r"^(add|schedule|book|create|put|plan|set up|set) ", text, re.I)
        if not verb or re.search(
            r"\b(alarm|timer|reminder|list|lights?|volume|temperature|shopping)\b",
            text,
            re.I,
        ):
            return None
        explicit = bool(re.search(r"\b(?:calendar|event|appointment)\b", text, re.I))
        if not explicit and not DAY.search(text):
            return None
        text = text[verb.end() :]
        text = re.sub(
            r"\b(?:(?:on|in|to) )?(?:(?:my|our|the|family) )*(?:calendar)\b",
            " ",
            text,
            flags=re.I,
        )
        text = re.sub(
            r"^(?:(?:an? |new )*event +)?(?:named |called )?",
            "",
            text.strip(),
            flags=re.I,
        )
    length = re.search(
        r"\bfor (\d+|one|two|three|half an?) (hours?|minutes?)\b", text, re.I
    )
    if length:
        n = length[1].lower()
        data["minutes"] = (
            30
            if n.startswith("half")
            else (int(n) if n.isdigit() else HOURS.index(n) + 1)
            * (60 if length[2].lower().startswith("hour") else 1)
        )
        text = text[: length.start()] + " " + text[length.end() :]
    data.setdefault("minutes", 60)
    if not 1 <= data["minutes"] <= 1440:
        raise ValueError("Please choose a duration up to one day.")
    day = DAY.search(text)
    if day:
        data["date"] = date_value(day[0], now.date())
        text = (
            re.sub(r"\b(?:on|for) *$", "", text[: day.start()], flags=re.I)
            + " "
            + text[day.end() :]
        )
    if DAY.search(text):
        raise ValueError("Please give one day at a time.")
    if prior and "hour" in data and not data.get("period"):
        if period := period_answer(text):
            data["period"] = period
            text = ""
        elif not TIME.search(text):
            return data, "I didn’t catch that. Please say AM or PM."
    for t in TIME.finditer(text):
        prefix, h, m, spoken, period = t.groups()
        if not (prefix or m or period or h.lower() in ("noon", "midnight") or prior):
            continue
        h = h.lower()
        hour = (
            HOURS.index(h) + 1
            if h in HOURS
            else int(h)
            if h.isdigit()
            else 12
            if h == "noon"
            else 0
        )
        minute = int(
            m
            or {"fifteen": 15, "thirty": 30, "forty five": 45}.get(
                (spoken or "").lower(), 0
            )
        )
        if period:
            period = "am" if period.lower() in ("am", "in the morning") else "pm"
        if hour > 23 or (period and not 1 <= hour <= 12):
            raise ValueError("Please check the event time.")
        data.update(
            hour=hour,
            minute=minute,
            period=period
            or (
                "24"
                if hour == 0 or hour > 12 or h == "noon" or h.startswith("0")
                else None
            ),
        )
        text = text[: t.start()] + " " + text[t.end() :]
        break
    title = " ".join(text.split()).strip(" .")
    title = re.sub(r"^(?:for |called |named )| (?:at|on|for)$", "", title, flags=re.I)
    if title:
        if "title" in data or re.search(
            r"\b(?:every|weekly|daily|until|recurring)\b|\bto \d", title, re.I
        ):
            raise ValueError("Please give one event with a start time and duration.")
        data["title"] = title
    if not data.get("title"):
        return data, "What should I call the event?"
    if "date" not in data:
        return data, "Which day?"
    if "hour" not in data:
        return data, "What time?"
    if not data["period"]:
        return data, "AM or PM?"
    hour = (
        data["hour"]
        if data["period"] == "24"
        else data["hour"] % 12 + 12 * (data["period"] == "pm")
    )
    start = datetime.combine(
        data["date"], datetime.min.time(), tzinfo=now.tzinfo
    ).replace(hour=hour, minute=data["minute"])
    if (
        start.astimezone(timezone.utc).astimezone(now.tzinfo) != start
        or start.utcoffset() != start.replace(fold=1).utcoffset()
    ):
        raise ValueError(
            "That time changes with daylight saving. Please choose another time."
        )
    if start <= now:
        raise ValueError("That time has passed. Please choose a future time.")
    data["start"] = start
    return (
        data,
        f"Add {data['title']} on {start:%A %d %B at %I:%M %p} for {data['minutes']} minutes to Family calendar?",
    )


async def setup_family(hass):
    from homeassistant.helpers import entity_registry as er
    from homeassistant.components.homeassistant.exposed_entities import (
        async_expose_entity,
    )

    if hass.states.get("calendar.family") or any(
        e.title == "Family" for e in hass.config_entries.async_entries("local_calendar")
    ):
        return
    flow = await hass.config_entries.flow.async_init(
        "local_calendar", context={"source": "user"}, data={"calendar_name": "Family"}
    )
    if flow["type"] == "create_entry":
        for entry in er.async_entries_for_config_entry(
            er.async_get(hass), flow["result"].entry_id
        ):
            if entry.entity_id == "calendar.family":
                async_expose_entity(hass, "conversation", entry.entity_id, True)


async def save(hass, request, assistant, data):
    from homeassistant.auth.permissions.const import POLICY_CONTROL
    from homeassistant.components.homeassistant import async_should_expose
    from homeassistant.util import dt

    eid = "calendar.family"
    ctx = request.context
    if not hass.states.get(eid) or not async_should_expose(hass, assistant, eid):
        return "Please share the Family calendar with Assist first."
    if ctx.user_id:
        user = await hass.auth.async_get_user(ctx.user_id)
        if (
            not user
            or not user.is_active
            or not user.permissions.check_entity(eid, POLICY_CONTROL)
        ):
            return "You cannot change the Family calendar."
    start = data["start"]
    if start <= dt.now():
        return "That time has passed."
    end = (
        start.astimezone(timezone.utc) + timedelta(minutes=data["minutes"])
    ).astimezone(start.tzinfo)
    args = {
        "entity_id": eid,
        "start_date_time": start.isoformat(),
        "end_date_time": end.isoformat(),
    }
    reply = await hass.services.async_call(
        "calendar",
        "get_events",
        args.copy(),
        context=ctx,
        blocking=True,
        return_response=True,
    )
    for event in reply[eid]["events"]:
        if (
            event["summary"].casefold() == data["title"].casefold()
            and datetime.fromisoformat(event["start"]) == start
        ):
            return "That event is already on the Family calendar."
    await hass.services.async_call(
        "calendar",
        "create_event",
        {**args, "summary": data["title"]},
        context=ctx,
        blocking=True,
    )
    return f"Added {data['title']} for {start:%A %d %B at %I:%M %p}."
