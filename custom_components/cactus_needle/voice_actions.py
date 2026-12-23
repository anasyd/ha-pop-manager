"""Resolve an explicitly chosen Assist entity and a fixed, typed action."""
import re

from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components.homeassistant import async_should_expose
from homeassistant.helpers import entity_registry as er

POWER = {"turn_on": "Turn on", "turn_off": "Turn off"}
ACTIONS = {
    "switch": POWER, "input_boolean": POWER, "light": POWER, "fan": POWER,
    "button": {"press": "Press"}, "input_button": {"press": "Press"},
    "scene": {"turn_on": "Activate"}, "script": {"turn_on": "Run"},
    "select": {"select_option": "Select"}, "input_select": {"select_option": "Select"},
}


def target(hass, eid, assistant="conversation"):
    domain = eid.partition(".")[0]
    state = hass.states.get(eid)
    if domain not in ACTIONS or not state or not async_should_expose(hass, assistant, eid):
        return None
    entry = er.async_get(hass).async_get(eid)
    if not entry or entry.entity_category or entry.disabled_by:
        return None
    if domain == "button" and state.attributes.get("device_class") in {"restart","update","identify"}:
        return None
    choices = dict(ACTIONS[domain])
    options = state.attributes.get("options", []) if domain in ("select","input_select") else []
    if domain == "light" and set(state.attributes.get("supported_color_modes") or []) - {"onoff","unknown"}:
        choices["brightness"] = "Set brightness"
    if domain in ("select","input_select") and not options:
        return None
    choices = {k:v for k,v in choices.items()
               if hass.services.has_service(domain,"turn_on" if k=="brightness" else k)}
    if not choices:
        return None
    return dict(entity=eid, identity=entry.id, name=state.name, choices=choices,
                aliases=sorted(getattr(entry,"aliases",None) or ()),
                options=options, online=state.state!="unavailable")


def catalog(hass):
    rows = []
    for domain in ACTIONS:
        for state in hass.states.async_all(domain):
            if item := target(hass,state.entity_id):
                rows.append(item)
    return sorted(rows,key=lambda x:(x["name"].casefold(),x["entity"]))


def resolve(hass, spec, assistant="conversation"):
    item = target(hass,spec["entity"],assistant)
    if not item or item["identity"] != spec["identity"] or spec["operation"] not in item["choices"]:
        raise ValueError("The selected control changed or is no longer exposed to Assist.")
    verb = spec["operation"]
    args = {"entity_id":item["entity"]}
    label = item["choices"][verb]+" "+item["name"]
    value = spec.get("value","")
    if verb=="brightness":
        if not value.isdecimal() or len(value)>3 or not 1<=int(value)<=100:
            raise ValueError("Enter brightness from 1 to 100.")
        args["brightness_pct"] = int(value)
        label += f" to {int(value)} percent"
        verb = "turn_on"
    elif verb=="select_option":
        if value not in item["options"]:
            raise ValueError("Choose an available option.")
        args["option"] = value
        label = f"Set {item['name']} to {value}"
    elif value:
        raise ValueError("This action takes no extra value.")
    return label, verb, args, item["online"]


async def prepare(hass, request, spec):
    uid = request.context.user_id
    if uid:
        user = await hass.auth.async_get_user(uid)
        if not user or not user.is_active or not user.permissions.check_entity(spec["entity"], POLICY_CONTROL):
            raise ValueError("You cannot control this device.")
    assistant = request.as_llm_context("cactus_needle").assistant
    action = resolve(hass,spec,assistant)
    if not action[-1]:
        raise ValueError("The selected control is unavailable.")
    return action


async def execute(hass, request, spec, label):
    current, service, args, _ = await prepare(hass,request,spec)
    if current != label:
        raise ValueError("The selected action changed. Please try again.")
    domain = spec["entity"].split(".")[0]
    await hass.services.async_call(domain,service,args,context=request.context,blocking=True)
    return "Request sent to Home Assistant."


def routine(hass, phrase):
    """Match an explicit request against live HA names. Never guess a routine."""
    from .manager import normal

    match = re.fullmatch(
        r"(?:please )?(turn on|switch on|activate|run|start|turn off|switch off) (?:the )?(.+)", phrase
    )
    if not match:
        return None
    verb, name = match.groups()
    off = verb in ("turn off", "switch off")
    matches = []
    collision = False
    for domain in ("script", "scene", "input_boolean", "switch", "fan", "light", "cover"):
        for state in hass.states.async_all(domain):
            eid = state.entity_id
            entry = er.async_get(hass).async_get(eid)
            if not entry or not async_should_expose(hass, "conversation", eid):
                continue
            names = [state.name, entry.name, *(entry.aliases or ())]
            if not any(n and normal(n) == name for n in names):
                continue
            if domain not in ("script", "scene", "input_boolean"):
                collision = True
                continue
            matches.append(dict(entity=eid, identity=entry.id,
                                operation="turn_off" if off else "turn_on"))
    if not matches:
        return None
    if collision or len(matches) > 1:
        raise ValueError("More than one control matches. Use a unique alias or a linked phrase.")
    if off and not matches[0]["entity"].startswith("input_boolean."):
        raise ValueError("That routine has no reverse action. Use a separate routine to undo it.")
    return matches[0]
