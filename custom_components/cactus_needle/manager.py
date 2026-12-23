"""Admin-only local Pop management panel. No command interpreter or terminal."""

import asyncio
from collections import deque
from pathlib import Path

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store


PATH = "pop-manager"
JS = "/cactus_needle_static/pop-manager.js"
KEY = "cactus_needle.manager"
ACTIONS = ("restart", "install", "update", "rollback")
MODELS = ("whistle", "needle")


def _sensors(hass, mac):
    paired = hass.config_entries.async_entry_for_domain_unique_id("esphome", mac)
    if not paired:
        return {}
    names = {"last heard": "heard", "last reply": "reply"}
    return {
        entity.entity_id: names[entity.original_name.lower()]
        for entity in er.async_entries_for_config_entry(
            er.async_get(hass), paired.entry_id
        )
        if entity.domain == "sensor" and (entity.original_name or "").lower() in names
    }


class Manager:
    def __init__(self, hass, mac):
        self.mac = mac
        self.hass = hass
        self.store = Store(hass, 1, KEY, private=True, atomic_writes=True)
        self.history = deque(maxlen=12)
        self.lock = asyncio.Lock()
        self.unsubscribe = None
        self.revision = 0

    @callback
    def track(self, enabled):
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None
        if not enabled:
            self.history.clear()
            return
        sensors = _sensors(self.hass, self.mac)
        if not sensors:
            return

        @callback
        def record(event):
            state = event.data["new_state"]
            old = event.data["old_state"]
            if not state or not old or old.state == state.state or not self.unsubscribe:
                return
            if (
                state.state in ("", "unknown", "unavailable")
                or old.state == "unavailable"
            ):
                return
            self.history.appendleft(
                {
                    "kind": sensors[state.entity_id],
                    "text": state.state[:256],
                    "at": event.time_fired.isoformat(),
                }
            )

        self.unsubscribe = async_track_state_change_event(
            self.hass, list(sensors), record
        )

    def snapshot(self):
        data = self.hass.data
        return dict(
            vocabulary=data["pop_manager_vocab"],
            fallback=data["pop_manager_fallback"],
            timing=data.get("pop_manager_timings", {}),
            revision=self.revision,
            tracking=bool(self.unsubscribe),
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
                await self.store.async_save(
                    dict(
                        vocabulary=vocab, fallback=fallback, revision=self.revision + 1
                    )
                )
                data["pop_manager_vocab"] = vocab
                data["pop_manager_fallback"] = fallback
                self.revision += 1
                return self.snapshot()
            if action == "track":
                self.track(msg["enabled"])
                if msg["enabled"] and not self.unsubscribe:
                    raise ValueError(
                        "Pair this Pop and enable Last heard and Last reply in ESPHome first."
                    )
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
        vol.Required("action"): vol.In(("view", "status", "save", "track", *ACTIONS)),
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
            if msg["action"] in ("save", "track")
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
        module_url=JS + "?v=1",
        require_admin=True,
    )
    hass.data[KEY] = manager

    @callback
    def unload():
        manager.track(False)
        hass.data.pop(KEY, None)
        frontend.async_remove_panel(hass, PATH)

    entry.async_on_unload(unload)
