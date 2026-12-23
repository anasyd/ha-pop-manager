"""Brightness and color for explicitly requested, exposed, active lights."""

import re


_SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_LEVELS = {word: i for i, word in enumerate(_SMALL)}
_LEVELS["one hundred"] = 100
for tens, word in enumerate(_TENS, 2):
    _LEVELS[word] = tens * 10
    for unit in range(1, 10):
        _LEVELS[f"{word} {_SMALL[unit]}"] = tens * 10 + unit


def brightness_amount(text):
    amount = re.sub(r"(?:\s*%| percent)$", "", text)
    if re.fullmatch(r"[0-9]{1,3}", amount):
        return int(amount)
    return _LEVELS.get(amount.replace("-", " "))


def parse_brightness(text):
    phrase = (
        " ".join(text.casefold().strip(" .!?").split())
        .removeprefix("please ")
        .removesuffix(" please")
    )
    # Only treat a misheard verb as dim with an explicit numeric target.
    phrase = re.sub(r"^them (?=(?:the )?(?:lights?|bulbs?) to )", "dim ", phrase)
    phrase = re.sub(r"^change (?=.+ to )", "set ", phrase)
    phrase = re.sub(r"^dimm+(?= )", "dim", phrase)
    phrase = re.sub(r"\blite(s?)(?= (?:to|by) |$)", r"light\1", phrase)
    # Only correct the homophone in the short, explicit brightness command.
    phrase = re.sub(
        r"^(dim|brighten) (?:the )?nights(?= (?:to|by) |$)", r"\1 lights", phrase
    )
    match = re.fullmatch(
        r"(dim|din|brighten|lower|raise|set) (?:the )?([\w -]*?)(lights?|bulbs?)(?: (to|by) ([a-z0-9% -]+))?",
        phrase,
    )
    if not match:
        return None
    verb, area, _, mode, value = match.groups()
    if verb == "set" and mode != "to":
        return None
    if verb == "din" and area.strip():
        return None
    amount = brightness_amount(value) if value else 20
    if amount is None:
        return None
    return (
        area.strip(),
        mode == "to",
        amount,
        verb in {"brighten", "raise"},
    )


async def change_brightness(hass, assistant, context, request, *, confirmed_id=None):
    area, absolute, value, up = request
    if not 1 <= value <= 100:
        return "Please choose a brightness from 1 to 100 percent."
    candidates = _lights(hass, assistant, area, confirmed_id)
    if not candidates:
        return "I couldn't find a dimmable light that's on and available to Assist."
    if len(candidates) > 1:
        return "Which light? Please repeat the command with the room or bulb name."
    light = candidates[0]
    level = light.attributes.get("brightness")
    if not absolute and not isinstance(level, (int, float)):
        # Don't silently guess a relative step when Tuya omitted its baseline.
        return (light.entity_id, light.name, 80 if up else 30)
    target = value if absolute else round(level * 100 / 255) + (value if up else -value)
    target = min(100, max(1, target))
    await hass.services.async_call(
        "light",
        "turn_on",
        {"entity_id": light.entity_id, "brightness_pct": target},
        context=context,
        blocking=True,
    )
    return f"Set {light.name} to {target} percent."


def _lights(hass, assistant, area, confirmed_id=None, *, color=False):
    from .exposed import devices

    candidates = []
    for item in devices(hass, assistant, "on"):
        if item["domain"] != "light" or (confirmed_id and item["id"] != confirmed_id):
            continue
        aliases = item["aliases"] | {item["area"]}
        if area and not any(
            name in aliases
            for name in (area, area + " light", area + " lights", area + " bulb")
        ):
            continue
        state = hass.states.get(item["id"])
        if not state or state.state != "on":
            continue
        modes = set(state.attributes.get("supported_color_modes") or [])
        if not modes:
            from homeassistant.helpers import entity_registry as er

            entry = er.async_get(hass).async_get(state.entity_id)
            if entry:
                modes = set(
                    (entry.capabilities or {}).get("supported_color_modes") or []
                )
        if color:
            if modes & {"hs", "xy", "rgb", "rgbw", "rgbww"}:
                candidates.append(state)
        elif (
            modes - {"onoff", "unknown"}
            or state.attributes.get("brightness") is not None
        ):
            candidates.append(state)
    return candidates


def parse_color(text):
    phrase = " ".join(text.casefold().strip(" .!?").split()).removeprefix("please ").removesuffix(" please")
    match = re.fullmatch(
        r"(?:change|set|make|turn|switch) (?:the )?(?:colou?r of (?:the )?)?"
        r"(?:(.+?) )?(?:lights?|bulbs?)(?: colou?r)? (?:to )?([a-z ]+)", phrase
    )
    if not match or match[2] in {"on", "off"}:
        return None
    return match[1] or "", match[2]


async def change_color(hass, assistant, context, request):
    from homeassistant.util.color import color_name_to_rgb

    area, name = request
    try:
        rgb = list(color_name_to_rgb(name.replace(" ", "")))
    except ValueError:
        return "I didn't recognize that light color. Please say a color like red or blue."
    candidates = _lights(hass, assistant, area, color=True)
    if not candidates:
        return "I couldn't find an active color light available to Assist."
    if len(candidates) != 1:
        return "Which light? Please repeat the color command with the room or bulb name."
    light = candidates[0]
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": light.entity_id, "rgb_color": rgb},
        context=context, blocking=True,
    )
    return f"Set {light.name} to {name}."
