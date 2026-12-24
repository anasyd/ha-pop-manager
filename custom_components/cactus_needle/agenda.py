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


_CLOCK = (
    r"(?:half past )?(?:noon|midnight|\d{1,2}|"
    + "|".join(HOURS)
    + r")(?::\d\d| (?:fifteen|thirty|forty five))?(?: o'clock)?(?: *(?:am|pm|in the morning|in the afternoon|in the evening))?"
)
_RANGE = re.compile(
    rf"(?<![\w:.-])(?:(between) |(?:from|at) )?({_CLOCK})(?: *(?:[-–—]) *| (to|until|till|and) )({_CLOCK})(?![\w:-])",
    re.I,
)


def _clock_choices(raw):
    raw = raw.lower()
    half = raw.startswith("half past ")
    match = TIME.fullmatch(raw.removeprefix("half past "))
    if not match:
        raise ValueError("Invalid clock time")
    _, h, m, word, period = match.groups()
    if h in ("noon", "midnight"):
        if period or m or half or word:
            raise ValueError("Invalid clock time")
        return [720 if h == "noon" else 0]
    hour = int(h) if h.isdigit() else HOURS.index(h) + 1
    if hour > 23 or (period and not 1 <= hour <= 12) or (half and (word or m)):
        raise ValueError("Invalid clock time")
    minutes = (
        30
        if half
        else int(m or {"fifteen": 15, "thirty": 30, "forty five": 45}.get(word, 0))
    )
    if period:
        return [
            hour % 12 * 60 + minutes + (0 if period_answer(period) == "am" else 720)
        ]
    if hour > 12 or h.startswith("0"):
        return [hour * 60 + minutes]
    return [hour % 12 * 60 + minutes + offset for offset in (0, 720)]


def _range(text, data, length):
    matches = [
        m
        for m in _RANGE.finditer(text)
        if bool(m[1]) == ((m[3] or "").lower() == "and")
    ]
    if not matches:
        return text
    if len(matches) != 1 or length or data.get("who"):
        raise ValueError("Please give one calendar range")
    match = matches[0]
    starts, ends = _clock_choices(match[2]), _clock_choices(match[4])
    # Infer the missing period using the shortest forward interval.
    duration, start = min(
        ((end - start) % 1440, start) for start in starts for end in ends
    )
    if not duration or duration > 720:
        raise ValueError("Check the start and end times")
    ambiguous = len(starts) == len(ends) == 2
    data.update(
        hour=(start // 60 or 12) if ambiguous else start // 60,
        minute=start % 60,
        period=None if ambiguous else "24",
        minutes=duration,
        time_range=True,
    )
    return text[: match.start()] + " " + text[match.end() :]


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
    text = _range(text, data, length)
    if data.get("time_range") and TIME.search(text):
        raise ValueError("Only one range per event")
    if prior and "hour" in data and not data.get("period"):
        if period := period_answer(text):
            data["period"] = period
            text = ""
        elif not data.get("time_range") and not TIME.search(text):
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
    title = re.sub(
        r"^(?:for |called |named |saying )| (?:at|on|for)$", "", title, flags=re.I
    )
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
    if data.get("time_range"):
        end = start + timedelta(minutes=data["minutes"])
        if (
            end.utcoffset() != start.utcoffset()
            or end.utcoffset() != end.replace(fold=1).utcoffset()
        ):
            raise ValueError("Time range crosses a clock change")
        day = " the next day" if end.date() != start.date() else ""
        return (
            data,
            f"Add {data['title']} on {start:%A %d %B from %I:%M %p} to {end:%I:%M %p}{day} to Family calendar?",
        )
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

    owner = data.get("who")
    eid = "calendar.family"
    if data.get("event_owner"):
        from .personal import local_calendar
        directory=hass.data.get("cactus_needle.family")
        if directory is None or data.get("event_revision")!=directory.revision:
            return "Family settings changed. Please repeat the event."
        eid=directory.members.get(data["event_owner"],{}).get("calendar")
        if not eid or not local_calendar(hass,eid):
            return "Check this person's calendar in Pop Manager."
    if owner:
        from .personal import PREFIX, local_calendar
        from .phone_reminders import KEY

        box = hass.data.get(KEY)
        if not box or owner not in getattr(box.phones, "members", box.phones):
            return "Unknown recipient."
        member = getattr(box.phones, "members", {}).get(owner, {})
        label = member.get("name", owner.title())
        eid = member.get("calendar", "calendar." + owner)
        if not eid:
            return "Assign a local calendar in Pop Manager first."
        if not local_calendar(hass, eid):
            return "Configure a local calendar for this person first."
        data = {**data, "title": PREFIX + data["title"]}
    ctx = request.context
    if not hass.states.get(eid) or not async_should_expose(hass, assistant, eid):
        return "Please share that calendar with Assist first."
    if ctx.user_id:
        user = await hass.auth.async_get_user(ctx.user_id)
        if (
            not user
            or not user.is_active
            or not user.permissions.check_entity(eid, POLICY_CONTROL)
        ):
            return "You cannot change that calendar."
    if owner and data.get("_family", 0) != getattr(box.phones, "revision", 0):
        return "Family settings changed. Please repeat the request."
    if owner and data.get("immediate"):
        from .phone_reminders import KEY

        box = hass.data.get(KEY)
        options = {"urgent": True} if data.get("urgent") else {}
        if data.get("priority"):
            options["priority"] = data["priority"]
        if box and await box.send(
            owner,
            data["title"][len(PREFIX) :],
            revision=data.get("_family", 0),
            **options,
        ):
            return f"Sent a reminder to {label}’s phone."
        return "I couldn’t send the phone reminder."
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
            return "That event is already on that calendar."
    if owner and data.get("urgent"):
        args["description"] = "Urgent phone reminder"
    elif owner and data.get("priority"):
        args["description"] = (
            "Normal phone reminder"
            if data["priority"] == "active"
            else "Time sensitive phone reminder"
        )
    if data.get("event_owner") and data["event_revision"]!=directory.revision:
        return "Family settings changed. Please repeat the event."
    await hass.services.async_call(
        "calendar",
        "create_event",
        {**args, "summary": data["title"]},
        context=ctx,
        blocking=True,
    )
    if owner:
        return f"Saved on {label}’s calendar for {start:%A at %I:%M %p}."
    return f"Added {data['title']} for {start:%A %d %B at %I:%M %p}."


def _invitation(raw):
    """Treat dated household plans as Family events, subject to read-back."""
    text = " ".join(raw.replace("’", "'").strip(" .!").replace(",", " ").split())
    text = re.sub(r"^(?:alexa|hey jarvis) +(?=we\b|add\b)", "", text, flags=re.I)
    # Only correct a single substituted letter in a date slot. Never rewrite
    # the host, place, or activity, or guess when there is another date.
    if not DAY.search(text):
        def correct(match):
            word = match[2].casefold()
            candidates = [
                day for day in DAYS if len(day) == len(word)
                and sum(a != b for a, b in zip(day.casefold(), word)) == 1
            ]
            return match[1] + candidates[0] if len(candidates) == 1 else match[0]

        text = re.sub(
            r"\b((?:on|this|next) )([a-z]{6,9})(?=$| (?:at |from )?(?:\d|noon\b|midnight\b))",
            correct, text, flags=re.I,
        )
    match = re.fullmatch(
        rf"(?:(?:on )?(?P<day>{DAY.pattern}) )?we(?: have(?: got)?|'ve got| are attending|'re attending) (?P<task>.+)",
        text, re.I,
    )
    if match and DAY.search(text):
        if re.search(r"\b(?:no|not|never|nothing|cancelled|canceled|don't|won't|can't|maybe|might|whether)\b",text,re.I):
            return raw
        task = re.sub(r"^(?:a|an) +", "", match["task"], flags=re.I)
        return "add " + task + (" on " + match["day"] if match["day"] else "")
    return text if DAY.search(text) else raw


def named_event(hass,raw,now,prior=None):
    """A declarative event uses the selected calendar without reminder delivery."""
    if not prior and not raw.rstrip().endswith("?"):
        raw = _invitation(raw)
    directory=hass.data.get("cactus_needle.family")
    event_owner=(prior or {}).get("event_owner")
    source=raw
    if not prior and not raw.rstrip().endswith("?"):
        text = " ".join(raw.replace("’", "'").strip(" .!").replace(",", " ").split())
        aliases = directory.aliases if directory else {}
        names = "|".join(map(re.escape, sorted(aliases, key=len, reverse=True)))
        word = r"[^\W\d_]+(?:['-][^\W\d_]+)*"
        person = (names + "|" if names else "") + word + r"(?: " + word + r"){0,3}"
        match = re.fullmatch(
            rf"(?:(?:on )?(?P<day>{DAY.pattern}) )?(?P<person>{person}) "
            r"(?:has got|has|is going to|is attending) (?P<task>.+)", text, re.I
        )
        if match and DAY.search(text) and not re.search(
            r"\b(?:no|not|cancelled|canceled|never|nothing|doesn't|can't|won't)\b", text, re.I
        ):
            name = match["person"]
            event_owner = aliases.get(name.casefold())
            source = "add " + match["task"] + (" on " + match["day"] if match["day"] else "")
            if not event_owner:
                if re.match(
                    r"^(?:who|what|where|which|why|how|when|does|do|did|is|will|can|tell|remind|the|it|he|she|there|someone|anyone|add|schedule|create|book|put|set|please)\b",
                    name, re.I
                ):
                    return parse(raw, now)
                # Parse the date separately so names like May are never read as dates.
                proposal = parse(source, now)
                if not proposal:
                    return None
                item, prompt = proposal
                if not item.get("title"):
                    return {}, "Please give the person's name, activity and day."
                display = name.title() if name.islower() else name
                title = item["title"]
                item["title"] = f"{display} — {title}"
                return item, prompt.replace(f"Add {title} on ", f"Add {item['title']} on ", 1)
    if not event_owner:
        return parse(raw, now, prior)
    if directory is None or (prior and prior.get("event_revision")!=directory.revision):
        return {}, "Family settings changed. Please repeat the event."
    member=directory.members.get(event_owner)
    if not member or not member["calendar"]:
        return {}, "Assign this person a calendar in Pop Manager first."
    proposal=parse(source,now,prior)
    if not proposal:return {}, "Please give one activity, day and time."
    item,prompt=proposal
    item.update(event_owner=event_owner,event_revision=directory.revision)
    return item,prompt.replace("to Family calendar?",f"to {member['name']}’s calendar?")
