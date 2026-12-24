"""Private actionable push reminders. One pending action pair per notification."""

import asyncio
import logging
import secrets
import time

_LOGGER = logging.getLogger(__name__)
KEY = "cactus_needle.phone_outbox"


class Outbox:
    def __init__(self, hass, store, phones):
        self.hass, self.store, self.phones = hass, store, phones
        self.rows = {}
        self.lock = asyncio.Lock()

        self.options = {}

    def settings(self):
        if hasattr(self.phones, "members"):
            return {
                k: {
                    field: self.phones.members[k][field]
                    for field in ("volume", "priority")
                }
                for k in self.phones
            }
        return {
            person: self.options.get(
                person, {"priority": "time-sensitive", "volume": 60}
            )
            for person in self.phones
        }

    async def configure(self, person, priority, volume):
        if (
            person not in self.phones
            or priority not in ("active", "time-sensitive")
            or type(volume) is not int
            or not 1 <= volume <= 100
        ):
            raise ValueError("Choose a registered person, priority and volume.")
        async with self.lock:
            updated = {**self.options, person: {"priority": priority, "volume": volume}}
            await self.preferences.async_save(updated)
            self.options = updated

    async def send(self, who, message, urgent=False, priority=None, revision=0):
        async with self.lock:
            if revision != getattr(self.phones, "revision", 0):
                return False
            return await self._send(who, message, urgent=urgent, priority=priority)

    async def _send(self, who, message, previous=None, urgent=False, priority=None):
        service = self.phones.get(who)
        if not service or not self.hass.services.has_service("notify", service):
            return False
        token = secrets.token_hex(16)
        tag = self.rows[previous].get("tag", previous) if previous else token
        options = self.settings()[who]
        if priority not in ("active", "time-sensitive"):
            priority = options["priority"]
        push = {"interruption-level": priority}
        if urgent:
            push = {
                "interruption-level": "critical",
                "sound": {
                    "name": "default",
                    "critical": 1,
                    "volume": options["volume"] / 100,
                },
            }
        payload = dict(
            title="Reminder for "
            + getattr(self.phones, "members", {}).get(who, {}).get("name", who.title()),
            message=message,
            data={
                "push": push,
                "tag": "pop_reminder_" + tag,
                "actions": [
                    {"action": "POP_DONE_" + token, "title": "Mark as done"},
                    {"action": "POP_LATER_" + token, "title": "Remind me in 15 min"},
                ],
            },
        )
        try:
            async with asyncio.timeout(12):
                await self.hass.services.async_call(
                    "notify", service, payload, blocking=True
                )
        except Exception:
            _LOGGER.warning("Phone reminder request failed")
            return False
        if previous:
            self.rows.pop(previous, None)
        self.rows[token] = dict(
            service=service,
            who=who,
            message=message,
            expires=time.time() + 86400,
            tag=tag,
            urgent=urgent,
            priority=priority,
        )
        await self.store.async_save(self.rows)
        return True

    async def action(self, event):
        action = event.data.get("action")
        if not isinstance(action, str) or not action.startswith(
            ("POP_DONE_", "POP_LATER_")
        ):
            return
        token = action.split("_", 2)[2]
        async with self.lock:
            row = self.rows.get(token)
            if not row or "due" in row or row["expires"] < time.time():
                return
            if action.startswith("POP_LATER_"):
                row.update(due=time.time() + 900, expires=time.time() + 1800)
            else:
                del self.rows[token]
            await self.store.async_save(self.rows)

    async def tick(self):
        async with self.lock:
            now = time.time()
            for token, row in list(self.rows.items()):
                if row["expires"] < now:
                    del self.rows[token]
                    await self.store.async_save(self.rows)
                elif row.get("due", float("inf")) <= now:
                    if not await self._send(
                        row["who"],
                        row["message"],
                        token,
                        urgent=row.get("urgent", False),
                        priority=row.get("priority"),
                    ):
                        row["due"] = now + 60


async def setup(hass, entry, phones):
    from homeassistant.helpers.storage import Store
    from homeassistant.helpers.event import async_track_time_interval
    from datetime import timedelta

    box = Outbox(
        hass, Store(hass, 1, "cactus_needle.phone_reminders", private=True), phones
    )
    box.rows = await box.store.async_load() or {}
    # A queued message must never follow a newly assigned phone.
    box.rows = {
        k: r
        for k, r in box.rows.items()
        if r.get("service") and r["service"] == phones.get(r["who"])
    }
    box.preferences = Store(
        hass, 1, "cactus_needle.phone_preferences", private=True, atomic_writes=True
    )
    box.options = await box.preferences.async_load() or {}
    hass.data[KEY] = box
    entry.async_on_unload(lambda: hass.data.pop(KEY, None))
    entry.async_on_unload(
        hass.bus.async_listen("mobile_app_notification_action", box.action)
    )

    async def poll(now):
        await box.tick()

    entry.async_on_unload(async_track_time_interval(hass, poll, timedelta(seconds=15)))
    return box
