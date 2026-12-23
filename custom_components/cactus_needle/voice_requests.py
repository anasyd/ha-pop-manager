"""Strict requests handled before model selection."""
import re


_DURATION = r"([1-9]\d{0,3}|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|forty-five|sixty) (?:more |extra )?(hours?|minutes?|seconds?)"
_TIMER = r"(?:my |the |a )?(?:(.+?) )?timer"


def reminder_when(text, day=None):
    text = text.strip(" .,?!").lower().replace("a.m", "am").replace("p.m", "pm")
    relative = re.fullmatch(r"(?:in )?" + _DURATION, text)
    if relative and not day:
        return {"time": "in " + " ".join(relative.groups()), "days": "once"}
    # Normalise spoken times without treating an ambiguous hour as AM.
    hours = "one two three four five six seven eight nine ten eleven twelve".split()
    text = re.sub(r"\b(" + "|".join(hours) + r")\b", lambda m: str(hours.index(m[1])+1), text)
    text = re.sub(r" o['’ ]?clock\b", "", text)
    text = re.sub(r"(\d) (fifteen|thirty|forty[- ]five)\b",
                  lambda m: m[1] + ":" + {"fifteen":"15","thirty":"30"}.get(m[2], "45"), text)
    clock = re.fullmatch(r"(?:(today|tomorrow) )?(?:at )?((?:1[012]|0?[1-9])(?::[0-5]\d)? ?[ap]m|(?:[01]?\d|2[0-3]):[0-5]\d)(?: (today|tomorrow))?", text)
    if clock and not (clock[1] and clock[3]):
        return {"time": clock[2], "days": clock[1] or clock[3] or day or "once"}


def request(q):
    vol = re.fullmatch(r"(?:(?:set|increase|raise|turn|change|lower) (?:the )?)?volume(?: to| at)? (max(?:imum)?|full|one hundred|\d{1,3})(?: ?%| percent)?", q)
    if vol:
        percent = int(vol[1]) if vol[1].isdigit() else 100
        if percent > 100:
            return "volume_invalid", {}
        return "volume_set", {"percent": percent}
    for action, verb, prep in [("timer_add", "add", "to"), ("timer_remove", "subtract|remove", "from")]:
        change = "extend|increase" if action == "timer_add" else "reduce|shorten|decrease"
        m = re.fullmatch(r"(?:" + change + ") " + _TIMER + r" (?:by|and (?:" + verb + r")) " + _DURATION, q)
        if m:
            return action, {"label": m[1] or "", "duration": m[2] + " " + m[3]}
        m = re.fullmatch(r"(?:" + verb + ") " + _DURATION + " " + prep + " " + _TIMER, q)
        if m:
            return action, {"label": m[3] or "", "duration": m[1] + " " + m[2]}
    if m := re.fullmatch(r"set (?:a )?time over " + _DURATION, q):
        return "confirm_timer", {"duration": " ".join(m.groups()), "label": ""}
    if q.startswith("remind me "):
        parts = re.split(r"\bto ", q[10:], maxsplit=1)
        if len(parts) != 2 or not parts[1].strip():
            return "reminder_invalid", {}
        prefix, task = parts[0].strip(" ,"), parts[1]
        day = prefix if prefix in {"today", "tomorrow"} else None
        when = reminder_when(prefix)
        if not prefix or day:
            for match in re.finditer(r" (?:at|in|tomorrow|today)\b", task):
                suffix = task[match.start():].strip()
                when = reminder_when(suffix, day)
                if when or suffix in {"today", "tomorrow"}:
                    if not when:
                        day = suffix
                    task = task[:match.start()].rstrip(" ,")
                    break
        data = {"label": task.strip(), "ring_on": ""}
        if not when:
            if day:
                data["days"] = day
            return "ask_reminder", data
        return "reminder_set", {**data, **when}
