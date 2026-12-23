"""Plan a single exact, capability-checked Assist operation. No network access."""

import re
from dataclasses import dataclass

DOMAINS = set(
    "light climate switch select number time timer button automation sensor binary_sensor weather camera siren todo".split()
)


def norm(s):
    if not isinstance(s, str):
        return ""
    return " ".join(
        re.sub(r"[_/–-]", " ", s.casefold().replace("’", "'")).replace("'", "").split()
    ).strip(" .?!")


def label(r):
    return norm(r["id"].replace(".", " "))


def names(r):
    domain, slug = r["id"].split(".", 1)
    area, dev, name = [norm(r.get(k)) for k in ("area", "device", "name")]
    base = {norm(s) for s in (r.get("aliases") or [])} | {norm(slug), name}
    if dev:
        if name and name != dev:
            base.add(dev + " " + name)
        if domain in ("light", "climate"):
            base.add(dev)
    if area:
        base.update(area + " " + s for s in base.copy() if s and not s.startswith(area))
    base.discard("")
    if domain in ("light", "climate"):
        nouns = (
            ["light", "lights", "bulb"]
            if domain == "light"
            else ["thermostat", "heating", "heater", "radiator"]
        )
        roots = set(base)
        if area and (domain == "climate" or r["platform"] == "group"):
            roots.add(area)
        base.update(x + " " + n for x in roots for n in nouns)
        if domain == "climate":
            base.update(x + " temperature" for x in roots)
    tag = {
        "tuya_local": "local",
        "tuya": "cloud",
        "homekit_controller": "neo",
        "tado_x": "tado",
    }.get(r["platform"])
    if tag:
        base.update(tag + " " + s for s in base.copy())
        base.update(s + " " + tag for s in base.copy())
    return base


@dataclass
class Plan:
    reply: str
    entity: str = ""
    service: str = ""
    data: dict | None = None
    confirm: bool = False


def number(v):
    match = re.fullmatch(
        r"(-?\d+(?:\.\d+)?)(?: ?(?:%|percent|kelvin|k|degrees?(?: celsius)?|°c|minutes?|seconds?))?",
        v,
    )
    return float(match[1]) if match else None


def plan(text, rows):
    q = (
        " ".join(text.lower().strip(" .?!").split())
        .removeprefix("house ")
        .removeprefix("please ")
        .removesuffix(" please")
    )
    verb, target, value = "", "", ""
    for pattern, op in (
        (r"(?:what is|what's|read|check|status of|is) (.+)", "read"),
        (r"(?:list options for|options for|what can i set on) (.+)", "options"),
        (r"(?:turn|switch) (on|off) (.+)", "power"),
        (r"(?:turn|switch) (.+) (on|off)", "reverse"),
        (r"(dim|brighten) (.+?)(?: (to|by) (.+))?", "brightness"),
        (r"(?:set|change|make) (.+?) to (.+)", "set"),
        (r"(start|pause|cancel|resume|press|enable|disable) (.+)", "action"),
    ):
        if m := re.fullmatch(pattern, q):
            verb, target = op, m[1]
            if op in ("power", "action"):
                verb, target = m[1], m[2]
            elif op == "reverse":
                verb = m[2]
            elif op == "set":
                value = m[2]
            elif op == "brightness":
                verb, target, value = (
                    ("set" if m[3] == "to" else m[1]),
                    m[2],
                    m[4] or "20",
                )
            break
    if not verb:
        return Plan(
            "Try set, turn on, turn off, read, or list options for, followed by the device name."
        )
    target = norm(target.removeprefix("the "))
    rows = [r for r in rows if r["id"].split(".")[0] in DOMAINS]
    exact = [r for r in rows if label(r) == target]
    matches = exact or [r for r in rows if target in names(r)]
    if not exact and verb in ("dim", "brighten"):
        matches = [r for r in matches if r["id"].startswith("light.")]
    if not exact and target.endswith(" temperature") and verb == "set":
        matches = [r for r in matches if r["id"].startswith("climate.")]
    if not matches:
        return Plan(
            "I can't find that exact device in Assist. Check its name and exposure."
        )
    if len(matches) > 1:
        return Plan(
            "Please repeat the command with a specific name, such as "
            + " or ".join(label(r) for r in matches[:3])
            + "."
        )
    r = matches[0]
    eid = r["id"]
    domain = eid.split(".")[0]
    attrs = {**(r.get("capabilities") or {}), **r.get("attrs", {})}
    state = r.get("state", "unknown")

    def say(s):
        return Plan(s, eid)

    sensitive = (
        domain in ("automation", "siren", "button")
        or (
            r["platform"] == "reolink"
            and domain == "switch"
            and not eid.endswith(("chime_led", "button_sound"))
        )
        or "child_lock" in eid
        or "play_quick_reply" in eid
    )

    def call(service, **data):
        return Plan(
            f"Requested {verb} for {target}" + (f" to {value}" if value else "") + ".",
            eid,
            service,
            data,
            sensitive,
        )

    if verb == "read":
        if domain == "climate":
            return say(
                f"{target} is {state}. Current temperature {attrs.get('current_temperature', 'unknown')}, target {attrs.get('temperature', 'unknown')}."
            )
        if domain == "light" and state == "on" and attrs.get("brightness") is not None:
            return say(
                f"{target} is on at {round(attrs['brightness'] * 100 / 255)} percent."
            )
        return say(
            f"{target} is {state} {attrs.get('unit_of_measurement', '')}".strip() + "."
        )
    if verb == "options":
        return say(
            str(
                {
                    k: v
                    for k, v in attrs.items()
                    if k
                    in (
                        "min",
                        "max",
                        "step",
                        "options",
                        "min_temp",
                        "max_temp",
                        "preset_modes",
                        "hvac_modes",
                        "supported_color_modes",
                        "min_color_temp_kelvin",
                        "max_color_temp_kelvin",
                        "target_temp_step",
                    )
                }
            )
            if any(
                k in attrs
                for k in ("options", "min", "hvac_modes", "supported_color_modes")
            )
            else "No additional choices reported."
        )
    if domain in ("sensor", "binary_sensor", "camera", "weather", "todo"):
        return say("That control is read only here.")
    if domain == "button" and verb == "press":
        return call("press")
    if domain in ("automation", "siren") and verb in ("on", "off"):
        return call("turn_" + verb)
    if verb in ("on", "off", "enable", "disable") and domain in (
        "light",
        "switch",
        "climate",
    ):
        on = verb in ("on", "enable")
        if domain == "climate" and not (
            (r.get("supported_features") or 0) & (256 if on else 128)
        ):
            return say("That thermostat doesn't advertise this power action.")
        return call("turn_on" if on else "turn_off")
    if domain == "timer" and verb in ("start", "pause", "cancel", "resume"):
        return call("start" if verb == "resume" else verb)
    if verb not in ("set", "dim", "brighten") or (domain != "light" and verb != "set"):
        return say("That action is not supported for this device.")
    n = number(value)
    if domain == "light":
        modes = set(attrs.get("supported_color_modes") or ())
        if verb == "set" and (
            value in ("warm white", "cool white", "daylight", "neutral white")
            or value.endswith(("kelvin", "k"))
        ):
            lo, hi = (
                attrs.get("min_color_temp_kelvin"),
                attrs.get("max_color_temp_kelvin"),
            )
            if "color_temp" not in modes or not lo or not hi:
                return say("White temperature isn't supported.")
            k = {
                "warm white": max(lo, 2700),
                "cool white": min(hi, 5000),
                "daylight": hi,
                "neutral white": 4000,
            }.get(value, n)
            if k is None or not lo <= k <= hi:
                return say(f"Choose {lo} to {hi} kelvin.")
            return call("turn_on", color_temp_kelvin=int(k))
        if n is None:
            return say(
                "Try warm white, cool white, or a brightness percentage. This control doesn't set RGB colors."
            )
        if (
            not modes - {"onoff", "unknown"}
            or not re.fullmatch(r"\d+(?: ?(?:%|percent))?", value)
            or not 1 <= n <= 100
        ):
            return say("Use brightness from 1 to 100 percent on a dimmable light.")
        if verb != "set":
            if state != "on" or attrs.get("brightness") is None:
                return say("Please specify an absolute brightness.")
            n = min(
                100,
                max(
                    1,
                    round(attrs["brightness"] * 100 / 255)
                    + (n if verb == "brighten" else -n),
                ),
            )
        return call("turn_on", brightness_pct=int(n))
    if domain in ("select", "climate"):
        for field, service, key in (
            ("options", "select_option", "option"),
            ("hvac_modes", "set_hvac_mode", "hvac_mode"),
            ("preset_modes", "set_preset_mode", "preset_mode"),
        ):
            if (field == "options") != (domain == "select"):
                continue
            for option in attrs.get(field) or ():
                if norm(value) == norm(option) or (
                    field == "preset_modes" and norm(value) == "preset " + norm(option)
                ):
                    return call(service, **{key: option})
    if domain == "number" and not re.fullmatch(r"-?\d+(?:\.\d+)?", value):
        return say("Please say the number in the units shown in Home Assistant.")
    if domain in ("number", "climate"):
        climate = domain == "climate"
        if climate and not ((r.get("supported_features") or 0) & 1):
            return say("This thermostat has no single temperature target.")
        lo, hi, step = (
            attrs.get(k)
            for k in (
                ("min_temp", "max_temp", "target_temp_step")
                if climate
                else ("min", "max", "step")
            )
        )
        if (
            n is None
            or lo is None
            or hi is None
            or not lo <= n <= hi
            or (step and abs((n - lo) / step - round((n - lo) / step)) > 1e-6)
        ):
            return say(
                f"Choose a value between {lo} and {hi}"
                + (f" in steps of {step}" if step else "")
                + "."
            )
        if climate and not re.fullmatch(
            r"\d+(?:\.\d+)?(?: ?(?:degrees?(?: celsius)?|°c))?", value
        ):
            return say("Please specify a temperature in degrees Celsius.")
        return (
            call("set_temperature", temperature=n)
            if climate
            else call("set_value", value=n)
        )
    if domain == "time" and (m := re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", value)):
        return call("set_value", time=f"{int(m[1]):02}:{m[2]}:00")
    return say("That value isn't supported. Ask for the device options.")
