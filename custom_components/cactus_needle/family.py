"""Private household directory. Only the manager's admin socket can edit it."""

import re
import uuid
from homeassistant.helpers import area_registry
from homeassistant.helpers.storage import Store
from .personal import PhoneRoutes, local_calendar

KEY = "cactus_needle.family"
FIELDS = ("phone", "calendar", "todo", "area")


def clean(value):
    if not isinstance(value, str) or len(value) > 80:
        raise ValueError("Use a short name or contact.")
    return " ".join(value.replace("’", "'").split())


def validate(rows, previous, options):
    used = set()
    for key, row in rows.items():
        if not isinstance(row, dict) or set(row) - set(FIELDS) - {
            "name",
            "aliases",
            "priority",
            "volume",
            "announce",
            "contact",
        }:
            raise ValueError("Invalid member fields.")
        old = previous.get(key, {})
        row["name"] = clean(row.get("name"))
        if not isinstance(row.get("aliases"), list):
            raise ValueError("Enter aliases separately.")
        row["aliases"] = [clean(n) for n in row["aliases"]]
        for name in [row["name"], *row["aliases"]]:
            name = name.casefold()
            if not re.fullmatch(r"[^\W\d_][\w '-]*", name) or name in {
                "me",
                "just speaker",
                "just the speaker",
                "echo pop",
                "speaker",
                "never mind",
                "cancel",
                "stop",
                "no",
                "yes",
                "never",
            }:
                raise ValueError("Use a name or nickname other than a voice command.")
            if name in used:
                raise ValueError("Each name and alias must be unique.")
            used.add(name)
        for field in FIELDS:
            value = row.get(field, "")
            if not isinstance(value, str) or (
                value and value != old.get(field) and value not in options[field]
            ):
                raise ValueError("Select a registered " + field + ".")
            if value and field in ("calendar", "todo", "phone"):
                if value in used:
                    raise ValueError(
                        "That phone, calendar or list is already assigned."
                    )
                used.add(value)
            row[field] = value
        if (
            row.get("priority") not in ("active", "time-sensitive")
            or type(row.get("volume")) is not int
            or not 1 <= row["volume"] <= 100
            or type(row.get("announce")) is not bool
        ):
            raise ValueError("Check reminder preferences.")
        row["contact"] = clean(row.get("contact", ""))


class Family(PhoneRoutes):
    def __init__(self, hass):
        super().__init__()
        self.hass = hass
        self.store = Store(hass, 1, KEY, private=True, atomic_writes=True)

    def apply(self, data):
        self.members = data["members"]
        self.revision = data["revision"]
        self.immediate = data.get("immediate", False)
        self.aliases = {
            n.casefold(): k
            for k, m in self.members.items()
            for n in [m["name"], *m["aliases"]]
        }
        self.clear()
        self.update({k: m["phone"] for k, m in self.members.items() if m["phone"]})

    async def load(self, legacy):
        data = await self.store.async_load()
        if data is None:
            prefs = (
                await Store(
                    self.hass, 1, "cactus_needle.phone_preferences", private=True
                ).async_load()
                or {}
            )
            rows = {
                k: dict(
                    name=k.title(),
                    aliases=[n for n, v in legacy.aliases.items() if v == k and n != k],
                    phone=p,
                    calendar="calendar." + k,
                    todo="",
                    area="",
                    announce=True,
                    priority=prefs.get(k, {}).get("priority", "time-sensitive"),
                    volume=prefs.get(k, {}).get("volume", 60),
                    contact="",
                )
                for k, p in legacy.items()
            }
            data = dict(revision=1, members=rows)
            if rows:
                await self.store.async_save(data)
        self.apply(data)

    def options(self):
        return dict(
            phone={
                s: s[11:].replace("_", " ")
                for s in self.hass.services.async_services().get("notify", {})
                if re.fullmatch("mobile_app_[a-z0-9_]+", s)
            },
            calendar={
                s.entity_id: s.name
                for s in self.hass.states.async_all("calendar")
                if local_calendar(self.hass, s.entity_id)
            },
            todo={s.entity_id: s.name for s in self.hass.states.async_all("todo")},
            area={
                a.id: a.name
                for a in area_registry.async_get(self.hass).async_list_areas()
            },
        )

    def view(self):
        return dict(
            revision=self.revision, members=self.members, options=self.options()
        )

    async def edit(self, msg, box):
        async with box.lock:
            if msg.get("revision") != self.revision:
                raise ValueError("Family changed. Reload before saving.")
            key = msg.get("person")
            rows = {k: dict(v) for k, v in self.members.items()}
            if key and key not in rows:
                raise ValueError("Unknown member.")
            if msg["action"] == "family_remove":
                if not key:
                    raise ValueError("Choose a member.")
                del rows[key]
            else:
                rows[key or uuid.uuid4().hex] = dict(msg.get("member", {}))
            validate(rows, self.members, self.options())
            data = dict(
                revision=self.revision + 1, members=rows, immediate=self.immediate
            )
            await self.store.async_save(data)
            self.apply(data)
            box.rows = {
                k: r
                for k, r in box.rows.items()
                if r.get("service") and r["service"] == self.get(r["who"])
            }
            await box.store.async_save(box.rows)


async def setup(hass, entry, legacy):
    from . import personal

    routes = Family(hass)
    await routes.load(legacy)
    hass.data[KEY] = routes
    entry.async_on_unload(lambda: hass.data.pop(KEY, None))
    await personal.setup(hass, entry, routes)
