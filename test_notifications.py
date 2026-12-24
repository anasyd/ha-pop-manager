"""Test in an isolated HA Core image. All phone and speaker services are fakes."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
from homeassistant.util import dt
from custom_components.cactus_needle import personal, agenda, phone_reminders as phone


async def test():
    routes = {"alex": "mobile_app_example"}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "recipients.json"
        assert not personal.read_routes(path)
        path.write_text(json.dumps(routes))
        assert personal.read_routes(path) == routes
        path.write_text(
            json.dumps(
                {"alex": {"service": routes["alex"], "aliases": ["lex", "coach"]}}
            )
        )
        named = personal.read_routes(path)
        assert list(named) == ["alex"]
        for alias in ("Alex", "Lex", "Coach"):
            msg, prompt = personal.parse(
                f"Tell {alias} to call Coach", dt.utcnow(), named
            )
            assert prompt and msg["who"] == "alex" and msg["title"] == "call coach"
            pending, _ = personal.parse(
                "remind me to practice tomorrow", dt.utcnow(), named
            )
            msg, _ = personal.parse(alias, dt.utcnow(), named, pending)
            assert msg["who"] == "alex"
            assert personal.parse(f"call {alias}", dt.utcnow(), named) is None
        path.write_text(
            json.dumps(
                {
                    "alex": {"service": routes["alex"], "aliases": ["sam"]},
                    "sam": "mobile_app_other",
                }
            )
        )
        try:
            personal.read_routes(path)
        except ValueError:
            pass
        else:
            raise AssertionError("Aliased a different recipient")
        path.write_text('{"alex":"arbitrary_service"}')
        try:
            personal.read_routes(path)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid service accepted")

    sent = []
    events = []

    async def invoke(domain, service, args, **kwargs):
        if service == "get_events":
            return {"calendar.alex": {"events": events}}
        sent.append((domain, service, args))

    h = NS(
        data={},
        states=NS(get=lambda _: True),
        services=NS(has_service=lambda *_: True, async_call=invoke),
        is_stopping=False,
        bus=Mock(),
        config_entries=NS(async_entry_for_domain_unique_id=lambda *_: None),
    )
    entry = NS(async_on_unload=Mock(), runtime_data=NS(mac="fake"))
    req = NS(context=NS(user_id=None))
    now = dt.utcnow()

    def parse(text, prev=None):
        return personal.parse(text, now, routes, prev)

    assert parse("tell me the time") is None
    assert not parse("remind someone else to leave")
    assert not parse("don't remind alex to call")
    stores = {}

    def store(hass, v, key, **kwargs):
        return stores.setdefault(
            key, NS(async_load=AsyncMock(return_value={}), async_save=AsyncMock())
        )

    with (
        patch("homeassistant.helpers.storage.Store", side_effect=store),
        patch("homeassistant.helpers.event.async_track_time_interval") as tick,
        patch.object(personal, "local_calendar", return_value=True),
        patch(
            "homeassistant.components.homeassistant.async_should_expose",
            return_value=True,
        ) as exposed,
    ):
        await personal.setup(h, entry, routes)
        poll = tick.call_args.args[1]
        box = h.data[phone.KEY]
        for phrase, level in [
            ("tell alex to bring bread and milk", "time-sensitive"),
            ("send alex a normal reminder to call", "active"),
            ("urgently remind alex to call", "critical"),
        ]:
            d, q = parse(phrase)
            assert d["immediate"] and q and not parse("no", d)[0]
            confirmed, prompt = parse("yes", d)
            assert not prompt
            await agenda.save(h, req, "conversation", confirmed)
            domain, service, args = sent[-1]
            assert (domain, service) == ("notify", routes["alex"])
            assert args["data"]["push"]["interruption-level"] == level
        await box.action(NS(data={"action": args["data"]["actions"][1]["action"]}))
        with patch.object(phone.time, "time", return_value=now.timestamp() + 910):
            await box.tick()
        assert len(sent) == 4 and sent[-1][2]["data"]["push"]["sound"]["volume"] == 0.6
        await box.action(
            NS(data={"action": sent[-1][2]["data"]["actions"][0]["action"]})
        )
        exposed.return_value = False
        await agenda.save(h, req, "conversation", confirmed)
        assert len(sent) == 4
        exposed.return_value = True
        d, q = parse("remind alex in 15 minutes to call")
        await agenda.save(h, req, "conversation", parse("yes", d)[0])
        assert sent[-1][1] == "create_event"
        events.append(
            {"summary": sent[-1][2]["summary"], "start": d["start"].isoformat()}
        )
        await poll(d["start"])
        await poll(d["start"])
        assert len(sent) == 6 and sent[-1][1] == routes["alex"]
        stores["cactus_needle.phone_reminders"].async_load.return_value = box.rows
        changed = await phone.setup(h, entry, {"alex": "mobile_app_replacement"})
        assert not changed.rows
    print(
        "Opt-in routing, consent, priorities, retry, reassignment and calendar dispatch passed"
    )


asyncio.run(test())
