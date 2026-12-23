"""Build short-lived candidates from the current Assist exposure policy."""

from homeassistant.components.homeassistant import async_should_expose
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
)
from .matching import words, question, rank_devices


def devices(hass, assistant, action):
    areas, registry, entities = (
        ar.async_get(hass),
        dr.async_get(hass),
        er.async_get(hass),
    )
    rows = []
    for domain in ("light", "fan", "switch", "cover"):
        for state in hass.states.async_all(domain):
            eid = state.entity_id
            if state.state in ("unavailable", "unknown") or not async_should_expose(
                hass, assistant, eid
            ):
                continue
            entry = entities.async_get(eid)
            if not entry or entry.entity_category:
                continue
            noun = domain
            service = "toggle" if action == "toggle" else "turn_" + action
            if domain == "cover":
                noun = state.attributes.get("device_class")
                if noun not in ("blind", "curtain", "shade") or action == "toggle":
                    continue
                service = "open_cover" if action == "on" else "close_cover"
            if not hass.services.has_service(domain, service):
                continue
            dev = registry.async_get(entry.device_id) if entry.device_id else None
            aid = entry.area_id or (dev.area_id if dev else None)
            room = areas.async_get_area(aid) if aid else None
            area = words(room.name) if room else ""
            aliases = {
                words(n) for n in [state.name, entry.name, *(entry.aliases or ())]
                if isinstance(n, str) and n
            }
            if room:
                aliases.add(area + " " + noun + "s")
            if area:
                aliases.update(
                    {area + " " + n for n in aliases if not n.startswith(area + " ")}
                )
                aliases.add(area + " " + noun)
            label = state.name
            if area and area not in words(label):
                label = room.name + " " + label
            rows.append(
                dict(
                    id=eid,
                    domain=domain,
                    service=service,
                    action=action,
                    area=area,
                    noun=noun,
                    aliases=aliases,
                    label=service.replace("_cover", "").replace("_", " ") + " " + label,
                )
            )
    return rows


async def operate(hass, assistant, context, item):
    current = next(
        (r for r in devices(hass, assistant, item["action"]) if r["id"] == item["id"]),
        None,
    )
    if not current or current["label"] != item["label"]:
        return "That device is no longer available."
    await hass.services.async_call(
        current["domain"],
        current["service"],
        {"entity_id": current["id"]},
        blocking=True,
        context=context,
    )
    return "Done."


async def resolve(hass, assistant, context, action, target):
    ranked = rank_devices(target, devices(hass, assistant, action))
    if not ranked:
        return "I couldn’t match an exposed device. Please say its room and name."
    top, item = ranked[0]
    close = [r for score, r in ranked if score >= top - 0.08]
    if (
        top == 1
        and len(close) == 1
        and item["domain"] in ("light", "fan")
        and target != item["area"]
    ):
        return await operate(hass, assistant, context, item)
    for row in close:
        if sum(r["noun"] == row["noun"] for r in close) == 1:
            row["aliases"].update({row["noun"], row["noun"] + "s"})
    return question("device", close)
