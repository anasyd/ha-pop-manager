"""Exact list selection and separate HA items for spoken enumerations."""

import re

from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components.homeassistant import async_should_expose
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.helpers import entity_registry as er


def key(name):
    text = re.sub(r"\bto[- ]do\b", "todo", name.casefold())
    text = re.sub(r"^(?:(?:the|my|our|a|an) )+", "", " ".join(text.split()))
    text = text.removesuffix(" list")
    return {
        "grocery": "shopping",
        "groceries": "shopping",
        "tasks": "todo",
        "list": "todo",
    }.get(text, text)


# Segment only runs completely covered by known groceries. Longest phrase wins.
GROCERIES = set(
    "milk chai palak spinach bread flour sugar butter salt eggs apples bananas oranges onions tomatoes rice atta dal tea coffee potatoes ginger garlic carrots yoghurt yogurt chicken paneer coriander cumin cheese ghee keema chillies lemons lentils pepper mangoes potatoes honey beans bananas oats fish cream oil pasta water".split()
) | {
    "whole milk",
    "whole wheat bread",
    "green tea",
    "red onions",
    "green chillies",
    "dragon fruit",
    "olive oil",
    "ice cream",
    "tea bags",
    "cream cheese",
    "milk powder",
    "brown sugar",
    "tea leaves",
    "bread flour",
    "coconut milk",
    "rice flour",
    "peanut butter",
    "oat milk",
    "almond milk",
    "semi skimmed milk",
    "rice milk",
    "coffee beans",
    "milk chocolate",
    "chicken stock",
    "green beans",
    "chai tea",
    "milk bread",
}


def groceries(text):
    words = text.split()
    parts = []
    while words:
        for n in range(min(3, len(words)), 0, -1):
            item = " ".join(words[:n])
            if item.casefold() in GROCERIES:
                parts.append(item)
                words = words[n:]
                break
        else:
            return [text]
    return parts


def parse(text):
    text = re.sub(
        r"^please | please$",
        "",
        " ".join(text.replace("’", "'").strip(" .!?").split()),
        flags=re.I,
    )
    text = re.sub(r"^ad ", "add ", text, flags=re.I)
    if re.fullmatch(
        r"(?:show|read|list|view|what are|what's on|tell me)(?: me)?(?: all)?(?: my| the| our)?(?: to[- ]?do)? lists",
        text,
        re.I,
    ):
        return "lists", "", ""
    if m := re.fullmatch(
        r"(?:create|make|start|add) (?:a |an |my |the )?(?:new )?(?:(?:to[- ]?do )?list (?:called |named |for )?(.+)|(.+?) list)",
        text,
        re.I,
    ):
        if not re.search(r"\b(?:to|onto|on|into) (?!do\b)", text, re.I):
            return "create", key(m[1] or m[2]), ""
    if m := re.fullmatch(
        r"(add|put|check off|mark|complete|remove|delete) (.+?) (?:to|from|off|in|on|onto|into) (.+?)(?: as (?:done|complete|completed))?",
        text,
        re.I,
    ):
        if re.search(r"(?:\blist|\bto[- ]?do|\btasks)$", m[3], re.I):
            action = m[1].lower()
            return (
                (
                    "add"
                    if action in ("add", "put")
                    else "remove"
                    if action in ("remove", "delete")
                    else "complete"
                ),
                key(m[3]),
                m[2],
            )
    if m := re.fullmatch(
        r"(?:what(?:'s| is| do (?:i|we) have) (?:in|on)|show(?: me)?|read(?: me)?|view|list|tell me(?: what's (?:on|in))?) (.+?(?:list|tasks|to[- ]?do))",
        text,
        re.I,
    ):
        return "show", key(m[1]), ""
    return None


async def add_items(hass, context, eid, label, text):
    # Preserve multiword items. Quotes can protect a single compound name.
    text = text.strip()
    if not text or re.search(r"\band then\b", text, re.I):
        return "Please give me just the items to add."
    if text.startswith('"') and text.endswith('"') and text.count('"') == 2:
        items = [text[1:-1].strip()]
    else:
        items = [
            i.strip()
            for i in re.split(r"\s*[,;]\s*(?:and\s+)?|\s+and\s+", text, flags=re.I)
            if i.strip()
        ]
        if key(label) == "shopping":
            items = [part for item in items for part in groceries(item)]
    if (
        not items
        or len(items) > 25
        or any(not item or len(item) > 255 for item in items)
    ):
        return "Please give me between one and 25 short items."
    for i, item in enumerate(items):
        try:
            await hass.services.async_call(
                "todo",
                "add_item",
                {"entity_id": eid, "item": item},
                context=context,
                blocking=True,
            )
        except Exception:
            return f"Added {i} of {len(items)} items. I couldn't confirm {item}. Check {label} before retrying."
    return f"Added {', '.join(items)} to {label}."


async def create(hass, assistant, request, name, user):
    if not re.fullmatch(r"[\w][\w '’-]{0,47}", name) or not any(
        c.isalpha() for c in name
    ):
        return "Please give the list a short name."
    registry = er.async_get(hass)
    if request.context.user_id:
        allowed = bool(user and user.is_admin and user.is_active)
    else:
        sid = getattr(request, "satellite_id", None)
        satellite = (
            registry.async_get(sid)
            if sid and sid.startswith("assist_satellite.")
            else None
        )
        allowed = bool(
            satellite
            and satellite.platform == "esphome"
            and satellite.device_id
            and satellite.device_id == request.device_id
            and hass.states.get(sid)
        )
    if not allowed:
        return (
            "Create lists from an administrator account or the paired voice satellite."
        )
    if any(key(x.name) == name for x in hass.states.async_all("todo")):
        return "That list name is already in use."
    if len(hass.config_entries.async_entries("local_todo")) >= 50:
        return "The voice list limit has been reached."
    label = "To-do List" if name == "todo" else name.title() + " List"
    result = await hass.config_entries.flow.async_init(
        "local_todo", context={"source": "user"}, data={"todo_list_name": label}
    )
    if result["type"] != "create_entry":
        return "I couldn't create that list. Check for a duplicate name."
    entries = [
        e
        for e in er.async_entries_for_config_entry(registry, result["result"].entry_id)
        if e.domain == "todo" and hass.states.get(e.entity_id)
    ]
    if len(entries) != 1:
        return "List saved. Check its setup in Home Assistant."
    async_expose_entity(hass, assistant, entries[0].entity_id, True)
    return f"Created {label}."


async def handle(hass, request, assistant):
    parsed = parse(request.text)
    if not parsed:
        return None
    action, name, item = parsed
    ctx = request.context
    user = await hass.auth.async_get_user(ctx.user_id) if ctx.user_id else None
    if ctx.user_id and (not user or not user.is_active):
        return "Sign in to manage lists."
    if action == "create":
        return await create(hass, assistant, request, name, user)
    policy = POLICY_READ if action in ("show", "lists") else POLICY_CONTROL
    rows = [
        s
        for s in hass.states.async_all("todo")
        if async_should_expose(hass, assistant, s.entity_id)
        and (not user or user.permissions.check_entity(s.entity_id, policy))
    ]
    if action == "lists":
        return (
            "Your lists are " + ", ".join(s.name for s in rows) + "."
            if rows
            else "No lists are shared with Assist."
        )
    targets = [s for s in rows if key(s.name) == name]
    directory = getattr(hass, "data", {}).get("cactus_needle.family")
    if directory and isinstance(directory.aliases, dict):
        alias = re.sub(r"(?:'s)?(?: tasks?)?$", "", name).strip()
        member = directory.members.get(directory.aliases.get(alias))
        if member:
            targets = [s for s in rows if s.entity_id == member["todo"]]
            if not targets:
                return "Assign a task list and share it with Assist first."
    if not targets and action == "add" and name not in {"shopping", "todo"}:
        return None
    if len(targets) != 1:
        return f"I couldn't find one {name} list shared with Assist."
    target = targets[0]
    if target.state in ("unavailable", "unknown"):
        return f"{target.name} is unavailable."
    eid = target.entity_id
    if action == "add":
        return await add_items(hass, ctx, eid, target.name, item)
    result = await hass.services.async_call(
        "todo",
        "get_items",
        {"entity_id": eid},
        context=ctx,
        blocking=True,
        return_response=True,
    )
    items = [row for row in result[eid]["items"] if row.get("status") != "completed"]
    if action == "show":
        if not items:
            return f"{target.name} is empty."
        return (
            f"{target.name}: "
            + ", ".join(i["summary"] for i in items[:15])
            + (f" and {len(items) - 15} more." if len(items) > 15 else ".")
        )
    matches = [i for i in items if i["summary"].casefold() == item.casefold()]
    if len(matches) != 1 or not matches[0].get("uid"):
        return f"I couldn't find one exact match in {target.name}."
    uid = matches[0]["uid"]
    if action == "complete":
        await hass.services.async_call(
            "todo",
            "update_item",
            {"entity_id": eid, "item": uid, "status": "completed"},
            context=ctx,
            blocking=True,
        )
        return f"Checked off {item}."
    await hass.services.async_call(
        "todo",
        "remove_item",
        {"entity_id": eid, "item": [uid]},
        context=ctx,
        blocking=True,
    )
    return f"Removed {item} from {target.name}."
