"""Split a spoken duration from a free-form label before calling TECHO5."""

import re

_NUMBER = (
    r"(?:[0-9]{1,5}|one hundred|an?|half(?: an?)?|one|two|three|four|five|six|"
    r"seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    r"seventeen|eighteen|nineteen|(?:twenty|thirty|forty|fifty|sixty|seventy|"
    r"eighty|ninety)(?:[ -](?:one|two|three|four|five|six|seven|eight|nine))?)"
)
_PART = _NUMBER + r"(?: and a half)?[ -](?:hours?|minutes?|seconds?|mins?|secs?)"
_LENGTH = re.compile(
    r"(?<![\w.-])" + _PART + r"(?:,? (?:and )?" + _PART + r"){0,2}(?: and a half)?\b"
)
_LABEL = r"([\w][\w '’-]{0,63})"
_CANCEL = re.compile(
    r"\b(?:cancel|delete|stop|remove|pause|resume|left|don't|not|never)\b"
)


def timer_request(q):
    if len(q) > 250:
        return None
    body = re.sub(r"^(?:set|start|create) (?:me )?(?:(?:a|an|the) )?", "", q)
    if _CANCEL.search(q):
        return None
    times = list(_LENGTH.finditer(body))
    if len(times) != 1:
        if re.match(r"timer\b", body) or body.endswith(" timer") and body != q:
            return "clarify", {}
        return None
    match = times[0]
    duration = match.group().replace("-", " ").replace(",", "")
    if not re.match(r"^(?:1|one|a|an|half) ", duration):
        duration = re.sub(r"^(.*?)(hours?|minutes?|seconds?)\b", lambda m: m[1] + m[2].rstrip("s") + "s", duration, count=1)
    before = body[: match.start()].strip(" ,")
    after = body[match.end() :].strip(" ,")
    data = {"duration": duration, "label": ""}
    if before in ("timer", "timer for", "timer in", "alarm for", "alarm in", "alarm"):
        tail = after
    elif before in ("", "a", "an") and re.match(r"timer\b", after):
        tail = after[5:].strip(" ,")
    elif before == "" and after == "alarm" and body != q:
        tail = ""
    else:
        for pattern in (
            r"timer (?:called|named|for) " + _LABEL + r" (?:for|in)",
            _LABEL + r" timer(?: for| in)?",
        ):
            if not after and (name := re.fullmatch(pattern, before)):
                if re.search(
                    r"\b(?:is|what|was|how|when|timer|alarm|for|set|start)\b", name[1]
                ):
                    break
                return "timer_start", {**data, "label": name[1].strip()}
        if before in ("time for", "time over") and body != q:
            if name := re.fullmatch(r"(?:called|named|for) " + _LABEL, after):
                return "confirm_timer", {**data, "label": name[1].strip()}
        # Only propose a duration for damaged transcripts. Never infer a name
        # from an uncertain fragment or start anything on a question.
        if re.search(r"\b(?:timer|times?|timmer\w*)\b", q) and not re.search(
            r"\b(?:play|remind|add|alarm|weather|light|volume|shopping|movie)\b", q
        ):
            return "confirm_timer", data
        return None
    if not tail:
        return "timer_start", data
    if tail in ("called", "named", "for"):
        return "ask_timer_name", data
    if name := re.fullmatch(r"(?:called|named|for) " + _LABEL, tail):
        return "timer_start", {**data, "label": name[1].strip()}
    return "confirm_timer", data
