"""Local English commands for the paired TECHO5 Echo Pop."""
import re
from dataclasses import dataclass
from .voice_requests import request
from .timer_request import timer_request


@dataclass
class TimerQuestion:
    speech: str
    choices: list


def timer_answer(text, choices):
    reply = " ".join(text.casefold().split()).strip(" .!?").removesuffix(" please")
    if reply in {"never mind", "nevermind", "neither", "none", "cancel", "stop", "forget it"}:
        return None
    short = re.sub(r"^(?:the |my )", "", reply)
    short = re.sub(r" (?:timer|one)$", "", short)
    exact = [row for row in choices if (row.get("label") or "").casefold() == reply]
    found = exact or [row for row in choices if (row.get("label") or "").casefold() == short]
    if len(found) == 1:
        return found[0]
    ordinal = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
    index = ordinal.get(short)
    if re.fullmatch(r"(?:number )?[1-9]\d?", short):
        index = int(short.split()[-1])
    return choices[index - 1] if index and index <= len(choices) else None



def parse_basic(text):
    q = " ".join(text.lower().replace("’", "'").split()).strip(" .!?")
    q = q.removeprefix("please ").removesuffix(" please")
    q = re.sub(r"(?<![a-z])([ap])\.?\s*m\b\.?", r"\1m", q)
    if re.fullmatch(r"(?:(?:can|could|would) you (?:please )?)?(?:tell me |give me )?(?:(?:what's|what is|what|whats) )?(?:the )?(?:current |local )?time(?: is it)?(?: right now| now)?", q):
        return "clock_now", {}
    if parsed := request(q):
        return parsed
    show = r"(?:(?:list|show|read|tell)(?: me)?|what(?:'s| is| are)(?: on| in)?|do i have|are there)(?: all)?(?: my| the| our| any)? "
    if re.fullmatch(show + r"(?:shopping|grocery) list", q):
        return "shopping", {}
    if re.fullmatch(show + r"(?:active |upcoming |set )?alarms?(?: set)?", q):
        return "alarms", {}
    if re.fullmatch(show + r"(?:active |running )?timers?(?: set)?", q) or re.fullmatch(
        r"(?:timer status|how (?:long|much time)(?: is)? left(?: on (?:my |the )?timer)?)", q
    ):
        return "timers", {}
    stop = re.fullmatch(
        r"(?:stop|cancel|delete|clear|remove) (?:(?:all(?: of)? )?(?:my |the |our )?timers|"
        r"(?:my |the |our )?(?:(.+?) timer|timer(?: (?:called |named |for )?(.+))?))", q
    )
    if stop:
        label = stop[1] or stop[2] or ""
        if not label and q.split()[1] == "all":
            return "stop_timer", {"label": "", "all": True}
        return "stop_timer", {"label": label}
    status = re.fullmatch(r"how (?:long|much time)(?: is)? left on (?:my |the )?(.+) timer", q)
    if status:
        return "timers", {"label": status[1]}
    body = re.sub(r"^(?:set|start|create) (?:me )?(?:(?:a|an|the) )?", "", q)
    if timer := timer_request(q):
        return timer
    # Restrict recognition variants to alarm commands with a time preposition.
    body = re.sub(r"^(?:sect (?:an? )?)?(?:alam|alarum|alarm) (?:at|for|adds) ", "alarm at ", body)
    alarm = re.fullmatch(r"(?:alarm|wake me up) (?:(?:for|at) )?(?:(today|tomorrow) (?:at )?)?(.+?)(?: (today|tomorrow|daily|weekdays|weekends|every day))?", body)
    if alarm:
        before, value, after = alarm.groups()
        if before and after:
            return "clarify", {}
        value = re.sub(r" o[' ]?clock\b", "", value)
        words = "one two three four five six seven eight nine ten eleven twelve".split()
        value = re.sub(r"^(" + "|".join(words) + r")\b", lambda m: str(words.index(m[1])+1), value)
        value = re.sub(r"^(\d{1,2})(?: |[.-])([0-5]\d)\b", r"\1:\2", value)
        value = re.sub(r"^(\d{1,2}) (fifteen|thirty|forty five|forty-five)\b",
                       lambda m: m[1]+":"+{"fifteen":"15","thirty":"30"}.get(m[2],"45"),value)
        # Spoken 7:30 does not tell us whether the user means morning or evening.
        if re.fullmatch(r"(?:1[012]|[1-9])(?::[0-5]\d)?", value):
            return "clarify", {"time": value, "days": before or after or "once", "label": ""}
        if not re.fullmatch(r"(?:1[012]|0?[1-9])(?::[0-5]\d)? ?[ap]m|(?:[01]?\d|2[0-3]):[0-5]\d", value):
            return "clarify", {}
        return "alarm_set", {"time": value, "days": before or after or "once", "label": ""}
    if body in ("alarm", "timer"):
        return "clarify", {}
    return None


async def pop_clock(hass, action, data, context):
    if action == "clock_now":
        from homeassistant.util import dt
        return dt.now().strftime("It's %I:%M %p.").replace("It's 0", "It's ")
    if action == "clarify":
        return "Please say a time like 7 AM or a duration like seven minutes."
    if action == "reminder_invalid":
        return "What should I remind you to do, and when?"
    if action == "volume_invalid":
        return "Choose a volume between zero and 100 percent."
    editing = action in ("timer_add", "timer_remove")
    listing = editing or action in ("alarms", "timers", "stop_timer")
    service = "echo_pop_" + ("alarms_list" if listing else action)
    if not hass.services.has_service("esphome", service):
        return "The Echo Pop clock service is unavailable."
    result = await hass.services.async_call(
        "esphome", service, {} if listing else data, context=context, blocking=True, return_response=listing or action in ("reminder_set", "timer_start")
    )
    if action == "reminder_set":
        if not isinstance(result, dict) or not result.get("id"):
            return "I couldn’t verify that reminder. Please check the Pop."
        day = f" {data['days']}" if data.get("days") in {"today", "tomorrow"} else ""
        return f"Reminder set for {data['time']}{day}. {data['label']}."
    if action == "timer_start":
        if not isinstance(result, dict) or not result.get("id"):
            return "I couldn't verify that timer. Please check the timer list."
        title = f"{data['label']} timer" if data["label"] else "Timer"
        return f"{title} set for {data['duration']}."
    if action == "alarm_set":
        from homeassistant.util import dt
        try:
            listing = await hass.services.async_call(
                "esphome", "echo_pop_alarms_list", {}, context=context,
                blocking=True, return_response=True,
            )
            verified = any(alarm_matches(row, data, dt.now().date()) for row in listing.get("alarms") or [])
        except Exception:
            verified = False
        if not verified:
            return "I couldn’t verify that alarm. Please check your alarms before trying again."
        repeat = "" if data["days"] == "once" else " " + data["days"]
        return f"Alarm set for {data['time']}{repeat}."
    key = "timers" if editing or action == "stop_timer" else action
    if not isinstance(result, dict) or key not in result:
        return "I couldn’t read the Echo Pop clock."
    label = data.get("label", "")
    def matches(row):
        return not label or (row.get("label") or "").strip().casefold() == label.casefold()

    ringing = result.get("ringing") or {}
    rows = [row for row in result[key] or [] if matches(row)]
    if action == "stop_timer":
        rows = [row for row in rows if not row.get("silent") and not row.get("owner")]
        if data.get("all"):
            silenced = ringing.get("kind") == "timer"
            if silenced:
                await hass.services.async_call(
                    "button", "press", {"entity_id": "button.echo_pop_stop_alarm_or_timer"},
                    context=context, blocking=True,
                )
            local = [row for row in rows if row.get("local") and row.get("id") not in (None, "", "all")]
            for row in local:
                await hass.services.async_call(
                    "esphome", "echo_pop_timer_cancel", {"id": row["id"]},
                    context=context, blocking=True,
                )
            parts = ["Timer silenced."] if silenced else []
            if local:
                parts.append(f"Canceled {len(local)} timer" + ("." if len(local) == 1 else "s."))
            if len(local) < len(rows):
                parts.append("Home Assistant timers need to be canceled through Assist.")
            return " ".join(parts) or "No active timers."
    if editing or action == "stop_timer":
        if "selected_id" in data:
            rows = [r for r in rows if r.get("id") == data["selected_id"]]
            if len(rows) != 1:
                return "That timer is no longer active. I didn’t cancel anything."
        elif not editing and ringing.get("kind") == "timer" and matches(ringing):
            await hass.services.async_call(
                "button", "press", {"entity_id": "button.echo_pop_stop_alarm_or_timer"},
                context=context, blocking=True,
            )
            return "Timer silenced."
        if not rows:
            return f"No timer named {label}." if label else "No active timers."
        if len(rows) > 1:
            options = []
            for i, row in enumerate(rows, 1):
                name = row.get("label") or "unnamed"
                mins, secs = divmod(int(row["left_seconds"]), 60)
                options.append(f"{i}, {name}, with {mins} minutes and {secs} seconds left")
            verb = "change" if editing else "cancel"
            return TimerQuestion(f"Which timer should I {verb}? " + ". ".join(options) + "?", rows)
        timer = rows[0]
        if not timer.get("local") or not timer.get("id") or timer["id"] == "all":
            return "That timer belongs to Home Assistant. Manage it through Assist."
        if editing:
            edit = "echo_pop_" + action
            if not hass.services.has_service("esphome", edit):
                return "This Pop cannot adjust timers."
            await hass.services.async_call(
                "esphome", edit, {"id": timer["id"], "duration": data["duration"]},
                context=context, blocking=True,
            )
            verb = "Added" if action == "timer_add" else "Removed"
            return f"{verb} {data['duration']}."
        await hass.services.async_call(
            "esphome", "echo_pop_timer_cancel", {"id": timer["id"]},
            context=context, blocking=True,
        )
        return f"Canceled the {timer.get('label') or ''} timer.".replace("  ", " ")
    lines = []
    if ringing.get("kind") == action[:-1] and matches(ringing):
        lines.append("One is ringing now")
    if label and not rows and not lines:
        return f"No timer named {label}."
    for row in rows:
        if action == "alarms":
            if row.get("on") and not row.get("reminder"):
                lines.append(f"{row['time']} {row.get('days') or ''}".strip())
        else:
            minutes, seconds = divmod(int(row["left_seconds"]), 60)
            lines.append(f"{row.get('label') or 'Timer'}: {minutes} minutes {seconds} seconds left" + ("" if row.get("running") else ", paused"))
    return ". ".join(lines) + "." if lines else f"No active {action} on the Echo Pop."

def alarm_matches(row, data, today):
    from datetime import timedelta
    clock = data["time"].replace(" ", "")
    period = clock[-2:] if clock.endswith(("am", "pm")) else ""
    hour, _, minute = clock.removesuffix(period).partition(":")
    hour = int(hour)
    if period:
        hour = hour % 12 + (12 if period == "pm" else 0)
    days = data["days"]
    date = (today + timedelta(days=int(days == "tomorrow"))).isoformat() if days in {"today", "tomorrow"} else ""
    schedule = "every day" if days == "daily" else days
    return (row.get("on") and row.get("next") and not any(row.get(k) for k in ("reminder", "silent", "light_only"))
            and row.get("time") == f"{hour:02d}:{int(minute or 0):02d}"
            and (date or row.get("days") == schedule) and (row.get("date") or "") == date
            and row.get("label","") == data["label"])
