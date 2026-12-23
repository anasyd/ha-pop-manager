"""Resolve room commands against current speaker metadata and exposed devices."""

import re
from .control import plan, label, norm, Plan


def source_area(request, entities, devices):
    satellite = getattr(request, "satellite_id", None)
    ent = entities.async_get(satellite) if isinstance(satellite, str) else None
    if ent and ent.area_id:
        return ent.area_id
    did = (ent.device_id if ent else None) or request.device_id
    seen = set()
    while did and did not in seen:
        seen.add(did)
        d = devices.async_get(did)
        if not d:
            break
        if d.area_id:
            return d.area_id
        did = d.via_device_id
    return None


def parse(text):
    s = (
        " ".join(text.casefold().strip(" .?!").split())
        .removeprefix("house ")
        .removeprefix("please ")
        .removesuffix(" please")
    )
    s = re.sub(r"^(din|dimm+|them) (?=(?:the )?(?:lights?|lites?) to )", "dim ", s)
    s = re.sub(
        r"^(dim|din|dimm+|brighten) (?:the )?(?:nights|lites?|lights?)\b",
        lambda m: ("brighten" if m[1] == "brighten" else "dim") + " lights",
        s,
    )
    s = re.sub(r"^(?:turn|switch) (.+) (on|off)$", r"turn \2 \1", s)
    m = re.fullmatch(
        r"(turn on|turn off|switch on|switch off|close|shut|open|dim|brighten|set|change|make|lower|raise|read|what is|what's) (?:the )?(.+?)(?: (to|by) (.+))?",
        s,
    )
    if not m:
        return None
    op, target, pre, val = m.groups()
    if op in ("set", "change", "make") and not pre:
        return None
    if (
        op
        in ("open", "close", "shut", "turn on", "turn off", "switch on", "switch off")
        and pre
    ):
        return None
    noun = r"(lights?|bulbs?|heating|thermostat|heater|temperature|fans?)"
    a = re.fullmatch(noun + r"(?: colou?r)? in (?:the )?(.+)", target)
    b = re.fullmatch(r"(?:(.+?) )?" + noun + r"(?: colou?r)?", target)
    if a:
        kind, room = a.groups()
    elif b:
        room, kind = b.groups()
    else:
        return None
    domain = (
        "light"
        if kind.startswith(("light", "bulb"))
        else "fan"
        if kind.startswith("fan")
        else "climate"
    )
    if room in ("this room", "here"):
        room = None
    if domain == "light" and val:
        from .amount import brightness_amount

        level = brightness_amount(val)
        if level is not None:
            val = str(level)
    op = {
        "switch on": "turn on",
        "switch off": "turn off",
        "close": "turn off",
        "shut": "turn off",
        "open": "turn on",
        "lower": "dim",
        "raise": "brighten",
        "change": "set",
        "make": "set",
        "what is": "read",
        "what's": "read",
    }.get(op, op)
    if op in ("dim", "brighten") and pre == "to":
        op = "set"
    return domain, room, op, val


def targets(rows, domain, area):
    # Omit groups that could include a device in another room. Never target a
    # speaker's indicator or configuration lights as room lighting.
    found = [
        r
        for r in rows
        if r["id"].split(".")[0] == domain
        and r["area_id"] == area
        and r["state"] not in ("unknown", "unavailable")
        and not r.get("category")
        and r["platform"] != "group"
        and not r["attrs"].get("entity_id")
        and not (
            domain == "light"
            and re.search(r"\b(ring|indicator|segment|status led)\b", label(r))
        )
    ]

    def key(r):
        return norm(r.get("device") or r.get("name")).removesuffix(" local")

    local = {key(r) for r in found if r["platform"] == "tuya_local" and key(r)}
    return [r for r in found if not (r["platform"] == "tuya" and key(r) in local)]


def prepare(parsed, area, rows):
    domain, _, op, value = parsed
    selected = targets(rows, domain, area)
    if domain == "light" and op in ("dim", "brighten"):
        selected = [r for r in selected if r["state"] == "on"]
    if not selected:
        return "No matching devices are available in that room."
    if domain != "light" and len(selected) > 1:
        return (
            "Please specify which device, "
            + " or ".join(label(r) for r in selected[:3])
            + "."
        )
    if op == "read" and len(selected) > 1:
        return (
            f"{sum(r['state'] == 'on' for r in selected)} lights are on in that room."
        )
    plans = []
    for r in selected:
        if domain == "fan":
            if op not in ("turn on", "turn off"):
                return "Please say turn on or turn off."
            p = Plan("Fan updated.", r["id"], op.replace(" ", "_"), {})
        else:
            suffix = (
                (" by " if op in ("dim", "brighten") else " to ") + value
                if value
                else ""
            )
            p = plan(f"{op} {label(r)}{suffix}", [r])
            if (
                domain == "light"
                and op == "set"
                and not p.service
                and value
                and set(r["attrs"].get("supported_color_modes") or ())
                & {"hs", "xy", "rgb", "rgbw", "rgbww"}
            ):
                from homeassistant.util.color import color_name_to_rgb

                try:
                    rgb = list(color_name_to_rgb(value.replace(" ", "")))
                except ValueError:
                    return p.reply
                p = Plan("Color updated.", r["id"], "turn_on", {"rgb_color": rgb})
        if not p.service or p.confirm:
            return p.reply
        plans.append(p)
    return plans


async def route(hass, request):
    parsed = parse(
        request.text_input if hasattr(request, "text_input") else request.text
    )
    if not parsed:
        return None
    from homeassistant.components.homeassistant import async_should_expose
    from homeassistant.helpers import area_registry, device_registry, entity_registry

    ar, dr, er = (
        area_registry.async_get(hass),
        device_registry.async_get(hass),
        entity_registry.async_get(hass),
    )
    domain, room, op, value = parsed
    if room:
        choices = [
            a
            for a in ar.async_list_areas()
            if norm(room) in {norm(a.name), *(norm(s) for s in (a.aliases or []))}
        ]
        if not choices:
            return None
        if len(choices) != 1:
            return "Which room do you mean?"
        area = choices[0]
    else:
        aid = source_area(request, er, dr)
        area = ar.async_get_area(aid) if aid else None
    if not area:
        return "Which room? Please repeat the command with the room name."
    rows = []
    for state in hass.states.async_all(domain):
        eid = state.entity_id
        ent = er.async_get(eid)
        if (
            not ent
            or ent.disabled_by
            or ent.hidden_by
            or not async_should_expose(hass, "conversation", eid)
        ):
            continue
        dev = dr.async_get(ent.device_id) if ent.device_id else None
        rows.append(
            dict(
                id=eid,
                area_id=ent.area_id or (dev.area_id if dev else None),
                name=state.name,
                device=(dev.name_by_user or dev.name) if dev else "",
                category=ent.entity_category,
                platform=ent.platform,
                attrs={**(ent.capabilities or {}), **state.attributes},
                supported_features=state.attributes.get(
                    "supported_features", ent.supported_features
                ),
                state=state.state,
            )
        )
    plans = prepare(parsed, area.id, rows)
    if isinstance(plans, str):
        return plans
    if not all(hass.services.has_service(domain, p.service) for p in plans):
        return "That action isn't supported."
    for p in plans:
        await hass.services.async_call(
            domain,
            p.service,
            {"entity_id": p.entity, **p.data},
            context=request.context,
            blocking=True,
        )
    if len(plans) == 1 and "brightness_pct" in plans[0].data:
        return (
            f"Set {area.name} brightness to {plans[0].data['brightness_pct']} percent."
        )
    return f"Updated {len(plans)} {'device' if len(plans) == 1 else 'devices'} in {area.name}."
