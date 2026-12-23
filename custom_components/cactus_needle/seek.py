"""Explicit speech controls for seeking within the current track."""
from datetime import datetime, timezone
import math
import re

from .amount import brightness_amount


def _seconds(value):
    if re.fullmatch(r"(?:\d{1,2}:)?\d{1,2}:[0-5]\d", value):
        parts = list(map(int, value.split(":")))
        if len(parts) == 3 and parts[1] >= 60:
            return None
        return sum(n * 60**i for i, n in enumerate(reversed(parts)))
    total, last = 0, 3601
    while value:
        part = re.match(r"([a-z0-9-]+(?: [a-z]+)?) (hours?|minutes?|mins?|seconds?|secs?)\b", value)
        if not part:
            return None
        unit = {"h":3600, "m":60, "s":1}[part[2][0]]
        amount = part[1]
        if unit >= last or amount in {"max", "full", "maximum"}:
            return None
        n = 1 if amount in {"a", "an"} else brightness_amount(amount)
        if n is None:
            return None
        total += n * unit
        last = unit
        value = value[part.end():].lstrip(" ,").removeprefix("and ")
    return total


def parse_seek(text):
    q = " ".join(text.casefold().split()).strip(" .,!?").removeprefix("please ").removesuffix(" please")
    absolute = re.fullmatch(r"(?:seek|skip|go|jump|move|fast forward|rewind) to (.+)", q)
    if absolute:
        seconds = _seconds(absolute[1])
        return {"position": seconds} if seconds is not None else None
    if q.startswith("seek ") and (seconds := _seconds(q[5:])):
        return {"offset":seconds}
    direction = r"(fast forward|forwards?|ahead|back(?:wards?)?|rewind)"
    match = re.fullmatch(r"(?:(?:seek|skip|go|jump|move) )?" + direction + r" (?:by )?(.+)", q)
    if match:
        way, value = match.groups()
    elif match := re.fullmatch(r"(?:(?:skip|go|jump|move) )?(.+) " + direction, q):
        value, way = match.groups()
    else:
        return None
    seconds = _seconds(value)
    if seconds:
        return {"offset": -seconds if way.startswith(("back", "rewind")) else seconds}


async def seek_ma(hass, player, context, seek):
    from homeassistant.components.media_player import MediaPlayerEntityFeature

    state = hass.states.get(player)
    if not state or state.state not in {"playing", "paused"}:
        return "There is no active track on the Echo Pop."
    attrs = state.attributes
    if not attrs.get("supported_features", 0) & MediaPlayerEntityFeature.SEEK:
        return "This player does not support seeking."
    if "offset" in seek:
        current = attrs.get("media_position")
        if not isinstance(current, (int, float)) or not math.isfinite(current):
            return "I can’t read the current position."
        stamp = attrs.get("media_position_updated_at")
        if state.state == "playing" and stamp:
            if isinstance(stamp, str):
                stamp = datetime.fromisoformat(stamp)
            if stamp.tzinfo:
                current += max(0, (datetime.now(timezone.utc) - stamp).total_seconds())
        target = max(0, current + seek["offset"])
    else:
        target = seek["position"]
    duration = attrs.get("media_duration")
    if duration and target >= duration:
        return "That’s beyond the end of this track."
    await hass.services.async_call(
        "media_player", "media_seek", {"entity_id": player, "seek_position": target},
        context=context, blocking=True,
    )
    return "Playback position changed."
