"""Opt-in named reminders for an existing local calendar and Companion app."""

import asyncio
from datetime import timedelta
import hashlib
import json
import logging
import re
from . import agenda

_LOGGER = logging.getLogger(__name__)
PREFIX = "Reminder · "


class PhoneRoutes(dict):
    """Iterate canonical recipients only, so aliases never duplicate delivery."""

    def __init__(self):
        super().__init__()
        self.aliases = {}


def read_routes(path):
    routes = PhoneRoutes()
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return routes
    if not isinstance(config, dict):
        raise ValueError("Expected a mapping of phone recipients")
    for key, value in config.items():
        if isinstance(value, str):
            value = {"service": value}
        if not isinstance(value, dict) or set(value) - {"aliases", "service"}:
            raise ValueError("Invalid recipient configuration")
        service = value.get("service")
        aliases = value.get("aliases", [])
        if (
            not isinstance(service, str)
            or not re.fullmatch("mobile_app_[a-z0-9_]+", service)
            or not isinstance(aliases, list)
        ):
            raise ValueError("Invalid phone route")
        for name in [key, *aliases]:
            if (
                not isinstance(name, str)
                or not re.fullmatch("[a-z]{1,32}", name)
                or name in {"me", "speaker", "cancel", "stop", "never", "no"}
                or name in routes.aliases
            ):
                raise ValueError("Recipient names must be unique, lowercase words")
            routes.aliases[name] = key
        routes[key] = service
    return routes


def names(phones):
    if hasattr(phones, "members"):
        return {k: v["name"] for k, v in phones.members.items()}
    return {name: name.title() for name in phones}


def parse(text, now, phones, pending=None):
    revision = getattr(phones, "revision", 0)
    if pending and pending.get("_family", 0) != revision:
        return {}, "Family settings changed. Please repeat the request."
    result = _parse(text, now, phones, pending)
    if result and result[0] and revision:
        result[0]["_family"] = revision
    return result


def _parse(text, now, phones, pending=None):
    aliases = getattr(phones, "aliases", {})
    people = names(phones)
    choices = "|".join(map(re.escape, sorted(aliases, key=len, reverse=True)))
    recipient = "(?:" + choices + r"|\w+)" if choices else r"\w+"
    text = " ".join(text.casefold().replace("’", "'").split()).strip(" .?!")
    data = dict(pending or {})
    if text in ("cancel", "stop", "never mind", "no") and pending:
        return {}, "Cancelled."
    if data.get("who") and data["who"] not in people:
        return {}, "That recipient is unavailable."
    if data.get("offer_message"):
        if text not in ("yes", "confirm", "yes please", "go ahead"):
            return {}, "Cancelled."
        text = "tell " + people[data["who"]].casefold() + " to " + data["offer_message"]
        pending = None
        data = {}
    if data.get("start") or data.get("immediate"):
        if text in ("yes", "confirm", "go ahead", "yes please", "save it"):
            return data, None
        return {}, "I didn't save that reminder."
    if not pending:
        call = re.fullmatch(r"(?:please )?call (" + recipient + r") to (.+)", text)
        if call and aliases.get(call[1], call[1]) in people:
            key = aliases.get(call[1], call[1])
            if key not in phones:
                return {}, "Calling is unavailable and this person has no phone."
            return (
                {"who": key, "offer_message": call[2]},
                f"Calling is unavailable. Send {people[key]} a reminder to {call[2]} instead?",
            )
        # Urgency belongs to the instruction, never inferred from message content.
        match = re.search(
            rf"\b(?:(?P<urgent>urgently |quietly |normally )?(?:remind|tell)|(?:set|add|create) (?:a )?reminder for) (?P<who>{recipient})\b(?: (?P<after>urgently|quietly|normally)\b)?",
            text,
        )
        explicit = re.search(
            rf"\b(?:send|give) (?P<who>{recipient}) (?:an? )?(?P<level>normal|regular|time[ -]sensitive|urgent) (?:message|reminder)\b|\b(?:send|set|create|add) (?:an? )?(?P<first>normal|regular|time[ -]sensitive|urgent) (?:message|reminder) (?:to|for) (?P<last>{recipient})\b",
            text,
        )
        if explicit and (not match or explicit.start() < match.start()):
            match = explicit
        if not match:
            return None
        if match.group().split()[:2] == ["tell", "me"]:
            return None
        who = match.groupdict().get("who") or match["last"]
        who = aliases.get(
            who, None if hasattr(phones, "members") and who != "me" else who
        )
        if who not in people and who != "me":
            return None
        level = (
            (match["level"] or match["first"])
            if match is explicit
            else {"urgently": "urgent", "normally": "normal", "quietly": "normal"}.get(
                (match["urgent"] or match["after"] or "").strip()
            )
        )
        urgent = level == "urgent"
        override = {
            "normal": "active",
            "regular": "active",
            "time sensitive": "time-sensitive",
            "time-sensitive": "time-sensitive",
        }.get(level)
        if re.search(
            r"\b(?:don't|do not|never|cancel|stop|delete|remove)\b",
            text[: match.start()],
        ):
            return None
        before = text[: match.start()].strip(" ,")
        if (
            before
            and not re.fullmatch(
                r"(?:please|can you|could you|would you)(?: please)?", before
            )
            and not (agenda.DAY.search(before) or agenda.TIME.search(before))
        ):
            return None
        text = (text[: match.start()] + " " + text[match.end() :]).strip(" ,")
        text = re.sub(
            r"^(?:(?:can you|would you|could you) )?(?:please )?", "", text
        ).strip()
        if who == "me":
            return {
                "await_name": text
            }, "Who is the reminder for? Say a name or say just the speaker."
        data = {"who": who, "minutes": 5, "urgent": urgent, "priority": override}
    elif "await_name" in data:
        if text in ("speaker", "just the speaker", "just speaker", "echo pop"):
            return {"local": data["await_name"]}, None
        who = re.sub(r"^(?:for |it is |i am |it's )", "", text).strip()
        who = aliases.get(who, None if hasattr(phones, "members") else who)
        if who not in people:
            return data, "Please say a household name, or cancel."
        text = data["await_name"]
        data = {"who": who, "minutes": 5}
    if not text:
        return data, "What should I remind them to do?"
    text = re.sub(r"^(?:to|about|that) +", "", text)
    if re.search(r"\b(?:remind|tell|send) \w+\b", text):
        return {}, "Please give one reminder at a time."
    relative = re.search(
        r"\bin (\d+|one|two|three|five|ten|fifteen|twenty|thirty|half an?) (minutes?|hours?)\b",
        text,
    )
    if (
        re.search(r"\bin (?:\w+ ){1,3}(?:seconds?|minutes?|hours?|days?)\b", text)
        and not relative
    ):
        return {}, "Please use a number of minutes or hours."
    text = re.sub(r"(?<![a-z])([ap])\.? ?m\b\.?", r"\1m", text)
    days = list(agenda.DAY.finditer(text))
    clocks = [
        m
        for m in agenda.TIME.finditer(text)
        if m[1] or m[3] or m[5] or m[2] in ("noon", "midnight")
    ]
    if (
        re.search(r"\b(?:at|in) (?:\w+ )?(?:morning|evening|afternoon)\b", text)
        and not clocks
    ):
        return {}, "Please give a specific time."
    if (
        len(days) > 1
        or len(clocks) > 1
        or (
            relative
            and (
                days
                or clocks
                or re.search(r"\bin \w+ (?:minutes?|hours?)\b", text[relative.end() :])
            )
        )
    ):
        return {}, "Please give one reminder time at a time."
    if (
        not days
        and not clocks
        and not relative
        and not pending
        and data["who"] not in phones
    ):
        return {
            **data,
            "title": text,
        }, "No phone assigned. Which day for the calendar reminder?"
    if relative:
        n = relative[1]
        count = (
            int(n)
            if n.isdigit()
            else {
                "one": 1,
                "two": 2,
                "three": 3,
                "five": 5,
                "ten": 10,
                "fifteen": 15,
                "twenty": 20,
                "thirty": 30,
            }.get(n, 0)
        )
        minutes = (
            30
            if n.startswith("half")
            else count * (60 if relative[2].startswith("hour") else 1)
        )
        task = re.sub(
            r"^(?:to|about|that) +",
            "",
            " ".join((text[: relative.start()] + " " + text[relative.end() :]).split()),
        )
        if not task or not 1 <= minutes <= 10080 or data.get("date"):
            return {}, "Please give the task and a delay of one minute to seven days."
        from datetime import timezone

        start = (now.astimezone(timezone.utc) + timedelta(minutes=minutes)).astimezone(
            now.tzinfo
        )
        item = {**data, "start": start.replace(microsecond=0), "title": task}
    elif (
        not days
        and not clocks
        and not data.get("date")
        and "hour" not in data
        and not data.get("title")
        and data["who"] in phones
    ):
        if re.search(
            r"\b(?:later|tonight|morning|afternoon|evening|next week|in \w+ (?:seconds?|minutes?|hours?|days?)|at \d+|every day)\b",
            text,
        ):
            return {}, "Please give a day and a clock time or a delay in minutes."
        task = re.sub(r"^(?:right )?now | (?:right )?now$", "", text).strip()
        if not task or task in ("now", "right now", "to"):
            return data, "What should I remind them to do?"
        proposed = {**data, "title": task, "immediate": True}
        if getattr(phones, "immediate", False):
            return proposed, None
        return (
            proposed,
            f"Send {'an urgent' if proposed.get('urgent') else 'a'} reminder to {people[data['who']]} now to {task}?",
        )
    else:
        if (
            pending
            and data.get("date")
            and not data.get("title")
            and not clocks
            and not days
            and "hour" not in data
        ):
            return {**data, "title": text}, "What time?"
        if clocks and not days and not data.get("date"):
            data["date"] = now.date()
            data["implicit_day"] = True
        try:
            item, prompt = agenda.parse(text, now, data)
        except ValueError as exc:
            if not data.get("implicit_day") or "has passed" not in str(exc):
                raise
            data["date"] = now.date() + timedelta(days=1)
            item, prompt = agenda.parse(text, now, data)
    if "title" in item:
        item["title"] = re.sub(r"^(?:to |about |that )", "", item["title"]).strip()
    if not item.get("title"):
        item.pop("title", None)
        item.pop("start", None)
        return item, "What should I remind them to do?"
    if "start" in item:
        who = item["who"]
        channel = "phone and speaker" if who in phones else "calendar and speaker only"
        if item.get("urgent"):
            channel = "critical phone alert and speaker"
        elif item.get("priority"):
            channel = (
                "normal" if item["priority"] == "active" else "time sensitive"
            ) + " phone reminder and speaker"
        if not getattr(phones, "members", {}).get(who, {}).get("announce", True):
            channel = (
                channel.replace(" and speaker", "")
                if who in phones
                else "calendar only"
            )
        prompt = f"Remind {people[who]} to {item['title']} on {item['start']:%A %d %B at %I:%M %p}, by {channel}?"
    return item, prompt


def local_calendar(hass, eid):
    from homeassistant.helpers import entity_registry

    record = entity_registry.async_get(hass).async_get(eid)
    return bool(record and record.platform == "local_calendar")


async def setup(hass, entry, phones):
    from homeassistant.helpers.event import async_track_time_interval
    from homeassistant.helpers.storage import Store
    from homeassistant.util import dt
    from homeassistant.helpers import entity_registry as er
    from . import phone_reminders

    box = await phone_reminders.setup(hass, entry, phones)

    store = Store(hass, 1, "cactus_needle.personal_sent")
    sent = await store.async_load() or {}
    lock = asyncio.Lock()

    async def tick(now):
        if lock.locked() or hass.is_stopping:
            return
        async with lock:
            from homeassistant.components.homeassistant import async_should_expose

            revision = getattr(phones, "revision", 0)
            people = names(phones)
            members = getattr(phones, "members", {})
            recipients = {
                members.get(k, {}).get("calendar", "calendar." + k): k for k in people
            }
            ids = [
                eid
                for eid in recipients
                if eid
                and local_calendar(hass, eid)
                and hass.states.get(eid)
                and async_should_expose(hass, "conversation", eid)
            ]
            if not ids:
                return
            try:
                events = await hass.services.async_call(
                    "calendar",
                    "get_events",
                    dict(
                        entity_id=ids,
                        start_date_time=(now - timedelta(minutes=5)).isoformat(),
                        end_date_time=(now + timedelta(seconds=1)).isoformat(),
                    ),
                    blocking=True,
                    return_response=True,
                )
            except Exception:
                _LOGGER.warning("Personal calendar check failed")
                return
            ep = hass.config_entries.async_entry_for_domain_unique_id(
                "esphome", entry.runtime_data.mac
            )
            speakers = (
                []
                if not ep
                else [
                    e.entity_id
                    for e in er.async_entries_for_config_entry(
                        er.async_get(hass), ep.entry_id
                    )
                    if e.domain == "assist_satellite" and not e.disabled_by
                ]
            )
            for eid in ids:
                who = recipients[eid]
                for event in events.get(eid, {}).get("events", []):
                    title = event.get("summary", "")
                    if not title.startswith(PREFIX) or "T" not in event["start"]:
                        continue
                    start = dt.parse_datetime(event["start"])
                    if (
                        not start
                        or not start.tzinfo
                        or not timedelta(0) <= now - start < timedelta(minutes=5)
                    ):
                        continue
                    message = title[len(PREFIX) :]
                    channels = []
                    if who in phones:
                        channels.append(
                            (
                                "notify",
                                phones[who],
                                dict(
                                    title="Reminder for " + people[who], message=message
                                ),
                            )
                        )
                    if len(speakers) == 1 and members.get(who, {}).get(
                        "announce", True
                    ):
                        channels.append(
                            (
                                "assist_satellite",
                                "announce",
                                dict(
                                    entity_id=speakers[0],
                                    message="Reminder for "
                                    + people[who]
                                    + ". "
                                    + message,
                                ),
                            )
                        )
                    for domain, service, args in channels:
                        if revision != getattr(phones, "revision", 0):
                            return
                        ident = hashlib.sha256(
                            repr((eid, start.timestamp(), title, service)).encode()
                        ).hexdigest()
                        if ident in sent or not hass.services.has_service(
                            domain, service
                        ):
                            continue
                        try:
                            async with asyncio.timeout(15):
                                if domain == "notify":
                                    if not await box.send(
                                        who,
                                        message,
                                        revision=revision,
                                        urgent=event.get("description")
                                        == "Urgent phone reminder",
                                        priority={
                                            "Normal phone reminder": "active",
                                            "Time sensitive phone reminder": "time-sensitive",
                                        }.get(event.get("description")),
                                    ):
                                        continue
                                else:
                                    await hass.services.async_call(
                                        domain, service, args, blocking=True
                                    )
                        except Exception:
                            _LOGGER.warning("Reminder delivery to %s failed", domain)
                            continue
                        sent[ident] = now.timestamp()
                        await store.async_save(
                            {
                                k: v
                                for k, v in sent.items()
                                if v > now.timestamp() - 86400
                            }
                        )
            for k in list(sent):
                if sent[k] < now.timestamp() - 86400:
                    del sent[k]

    entry.async_on_unload(async_track_time_interval(hass, tick, timedelta(seconds=15)))
    await tick(dt.utcnow())
