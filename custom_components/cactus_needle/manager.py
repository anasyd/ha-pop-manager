"""Admin-only local Pop management panel. No command interpreter or terminal."""

import asyncio
from datetime import datetime, timezone
from uuid import uuid4
from collections import deque
from pathlib import Path

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store


PATH = "pop-manager"
JS = "/cactus_needle_static/pop-manager.js"
KEY = "cactus_needle.manager"
ACTIONS = ("restart", "install", "update", "rollback")
MODELS = ("whistle", "needle")


def normal(text):
    return " ".join(text.casefold().split()).strip(" .!?")


def outcome(reply, follow_up=False):
    if follow_up:
        return "Needs clarification"
    text = normal(reply).replace("’", "'")
    if any(term in text for term in (
        "can't", "cannot", "couldn't", "failed", "unavailable", "didn't",
        "not found", "not set", "don't understand", "did not", "no matching",
        "no available", "unable to", "not permitted", "no exposed",
    )):
        return "Possible failure"
    return "Replied"


class Manager:
    def __init__(self, hass, mac):
        self.mac = mac
        self.hass = hass
        self.store = Store(hass, 1, KEY, private=True, atomic_writes=True)
        self.history = deque(maxlen=12)
        self.lock = asyncio.Lock()
        self.tracking = False
        self.revision = 0
        self.rules = {}
        self.bindings = {}

    @callback
    def track(self, enabled):
        self.tracking = enabled
        if not enabled:
            self.history.clear()

    def owns(self, request):
        paired = self.hass.config_entries.async_entry_for_domain_unique_id("esphome", self.mac)
        if not paired:
            return False
        device_id = request.device_id
        if not device_id and getattr(request, "satellite_id", None):
            entity = er.async_get(self.hass).async_get(request.satellite_id)
            device_id = entity.device_id if entity else None
        device = dr.async_get(self.hass).async_get(device_id) if device_id else None
        return bool(device and paired.entry_id in device.config_entries)

    def record(self, text, reply, follow_up=False):
        if self.tracking:
            self.history.appendleft(dict(
                id=uuid4().hex, text=text[:256], reply=reply[:512],
                editable=len(text)<=256 and not follow_up,
                status=outcome(reply,follow_up), at=datetime.now(timezone.utc).isoformat(),
            ))

    async def persist(self, vocab, fallback, rules, bindings=None):
        if bindings is None:
            bindings = self.bindings
        await self.store.async_save(dict(vocabulary=vocab, fallback=fallback,
                                         revision=self.revision+1, rules=rules, bindings=bindings))
        self.bindings = bindings
        self.rules = rules
        self.revision += 1

    def snapshot(self):
        data = self.hass.data
        return dict(
            family=data["cactus_needle.family"].view() if "cactus_needle.family" in data else None,
            phones=data["cactus_needle.phone_outbox"].settings() if "cactus_needle.phone_outbox" in data else {},
            vocabulary=data["pop_manager_vocab"],
            fallback=data["pop_manager_fallback"],
            timing=data.get("pop_manager_timings", {}),
            revision=self.revision,
            tracking=self.tracking,
            rules=dict(self.rules),
            bindings=dict(self.bindings),
            history=list(self.history),
        )

    async def run(self, msg):
        action = msg["action"]
        data = self.hass.data
        if action == "view":
            return self.snapshot()
        if self.lock.locked():
            raise ValueError("A change is in progress. Try again shortly.")
        async with self.lock:
            if action in ("family_save","family_remove"):
                directory=data.get("cactus_needle.family")
                box=data.get("cactus_needle.phone_outbox")
                if directory is None or box is None:
                    raise ValueError("Family settings unavailable.")
                await directory.edit(msg,box)
                return self.snapshot()
            if action == "phone_settings":
                if "cactus_needle.family" in data:
                    raise ValueError("Refresh Pop Manager.")
                box = data.get("cactus_needle.phone_outbox")
                if not box:
                    raise ValueError("Phone reminders unavailable.")
                await box.configure(msg.get("person"),msg.get("priority"),msg.get("volume"))
                return self.snapshot()
            if action == "targets":
                from .voice_actions import catalog
                return {"targets":catalog(self.hass)}
            if action in ("bind","unbind"):
                from .voice_actions import resolve
                if msg.get("revision") != self.revision:
                    raise ValueError("Settings changed. Refresh before saving.")
                bindings = dict(self.bindings)
                previous = msg.get("previous","")
                if previous:
                    if previous not in bindings:
                        raise ValueError("This mapping has already changed.")
                    bindings.pop(previous)
                if action=="bind":
                    heard = normal(msg.get("heard",""))
                    if (not heard or len(heard)>256 or not heard.isprintable() or
                        heard in ("yes","confirm","no","yes please","cancel","stop","go ahead","never mind")):
                        raise ValueError("Use a complete voice command.")
                    if heard in bindings or heard in self.rules:
                        raise ValueError("This phrase already has a mapping or correction.")
                    if len(bindings)>=100:
                        raise ValueError("Remove an old mapping first.")
                    spec = {k:msg.get(k,"") for k in ("entity","identity","operation","value")}
                    label, _, _, _ = resolve(self.hass,spec)
                    bindings[heard] = dict(spec,label=label)
                elif not previous:
                    raise ValueError("Choose a mapping to remove.")
                await self.persist(data["pop_manager_vocab"],data["pop_manager_fallback"],self.rules,bindings)
                return self.snapshot()
            if action == "save":
                if msg.get("revision") != self.revision:
                    raise ValueError(
                        "Settings changed in another tab. Reload before saving."
                    )
                vocab = msg["vocabulary"].strip()
                if len(vocab.encode()) > 8192 or any(
                    ord(c) < 32 and c != "\n" for c in vocab
                ):
                    raise ValueError(
                        "Use up to 8192 bytes of plain text with line breaks."
                    )
                fallback = msg["fallback"]
                await self.persist(vocab, fallback, self.rules)
                data["pop_manager_vocab"] = vocab
                data["pop_manager_fallback"] = fallback
                return self.snapshot()
            if action == "track":
                self.track(msg["enabled"])
                return self.snapshot()
            if action in ("dismiss", "teach", "forget"):
                rules = dict(self.rules)
                if action in ("dismiss", "teach"):
                    row = next((r for r in self.history if r["id"] == msg.get("row")), None)
                    if not row:
                        raise ValueError("That command is no longer in recent activity.")
                    if action == "dismiss":
                        self.history.remove(row)
                        return self.snapshot()
                    heard = normal(row["text"])
                    replacement = msg.get("replacement","").strip()
                    if (not row["editable"] or not heard or len(heard)>256
                            or heard in {"yes","no","stop","cancel","confirm","never mind","go ahead"}
                            or not normal(replacement) or normal(replacement)==heard
                            or len(replacement)>256 or not replacement.isprintable()):
                        raise ValueError("Use a different, complete command.")
                    if heard in self.bindings:
                        raise ValueError("Remove the voice action for this phrase first.")
                    if heard not in rules and len(rules)>=100:
                        raise ValueError("Remove an old correction first.")
                    rules[heard] = replacement
                else:
                    if msg.get("heard") not in rules:
                        raise ValueError("Correction already removed.")
                    rules.pop(msg["heard"])
                if msg.get("revision")!=self.revision:
                    raise ValueError("Settings changed. Refresh and try again.")
                await self.persist(data["pop_manager_vocab"], data["pop_manager_fallback"], rules)
                if action == "teach" and row in self.history:
                    self.history.remove(row)
                return self.snapshot()
            handler = data.get("pop_manager_action")
            if not handler:
                if action == "status":
                    return {"connection": "No management link"}
                raise ValueError("Management link unavailable.")
            async with asyncio.timeout(15 if action == "status" else 180):
                status = await handler("status", "all")
                if action == "status":
                    return status
                model = msg["model"]
                allowed = status.get("models", {}).get(model, {}).get("actions", [])
                if (
                    action not in ACTIONS
                    or model not in MODELS
                    or action not in allowed
                ):
                    raise ValueError("That operation is unavailable for this model.")
                return await handler(action, model)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "cactus_needle/manager",
        vol.Required("action"): vol.In(("view", "family_save","family_remove","phone_settings", "status", "save", "track", "teach", "dismiss", "forget", "targets", "bind", "unbind", *ACTIONS)),
        vol.Optional("member"):dict,
        vol.Optional("person"): vol.All(str,vol.Length(max=32)),
        vol.Optional("priority"): vol.In(("active","time-sensitive")),
        vol.Optional("volume"): vol.All(int,vol.Range(min=1,max=100)),
        vol.Optional("previous"): vol.All(str, vol.Length(max=256)),
        vol.Optional("entity"): vol.All(str, vol.Length(max=256)),
        vol.Optional("identity"): vol.All(str, vol.Length(max=256)),
        vol.Optional("operation"): vol.All(str, vol.Length(max=256)),
        vol.Optional("value"): vol.All(str, vol.Length(max=256)),
        vol.Optional("row"): vol.All(str, vol.Length(max=32)),
        vol.Optional("heard"): vol.All(str, vol.Length(max=256)),
        vol.Optional("replacement"): vol.All(str, vol.Length(max=256)),
        vol.Optional("enabled"): bool,
        vol.Optional("model"): vol.In(MODELS),
        vol.Optional("vocabulary"): vol.All(str, vol.Length(max=8192)),
        vol.Optional("fallback"): bool,
        vol.Optional("revision"): int,
    }
)
@websocket_api.async_response
async def command(hass, connection, msg):
    if not connection.user or not connection.user.is_admin:
        connection.send_error(
            msg["id"], "unauthorized", "Administrator access required."
        )
        return
    manager = hass.data.get(KEY)
    if not manager:
        connection.send_error(msg["id"], "unavailable", "Pop Manager is unavailable.")
        return
    try:
        result = await manager.run(msg)
    except ValueError as exc:
        message = (
            str(exc)
            if msg["action"] in ("family_save","family_remove","save", "track", "teach", "dismiss", "forget", "bind", "unbind")
            else "Operation unavailable. Check the model status."
        )
        connection.send_error(msg["id"], "invalid_request", message)
    except Exception:
        connection.send_error(
            msg["id"],
            "operation_failed",
            "Request failed. Check the device connection and try again.",
        )
    else:
        connection.send_result(msg["id"], result)


async def async_setup(hass, entry):
    if KEY in hass.data:
        return
    if not hass.data.get(KEY + ".registered"):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(JS, str(Path(__file__).with_name("manager.js")), False)]
        )
        websocket_api.async_register_command(hass, command)
        hass.data[KEY + ".registered"] = True
    manager = Manager(hass, entry.runtime_data.mac)
    settings = await manager.store.async_load() or {}
    manager.bindings = settings.get("bindings", {})
    manager.rules = settings.get("rules", {})
    manager.revision = settings.get("revision", 0)
    hass.data["pop_manager_vocab"] = settings.get(
        "vocabulary", hass.data.get("pop_manager_vocab", "")
    )
    hass.data["pop_manager_fallback"] = settings.get("fallback", False)
    await panel_custom.async_register_panel(
        hass,
        PATH,
        "cactus-pop-manager",
        sidebar_title="Pop Manager",
        sidebar_icon="mdi:speaker-wireless",
        module_url=JS + "?v=7",
        require_admin=True,
    )
    hass.data[KEY] = manager

    @callback
    def unload():
        manager.track(False)
        hass.data.pop(KEY, None)
        frontend.async_remove_panel(hass, PATH)

    entry.async_on_unload(unload)
