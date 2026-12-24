import asyncio, tempfile
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from homeassistant.core import HomeAssistant
from homeassistant.components.local_calendar.calendar import (
    LocalCalendarEntity,
    Calendar,
)
from homeassistant.util import dt
from custom_components.cactus_needle import weekly as w, conversation as c


async def test():
    with tempfile.TemporaryDirectory() as tmp:
        h = HomeAssistant(tmp)
        zone = ZoneInfo("Europe/London")
        dt.set_default_time_zone(zone)
        now = datetime(2026, 12, 24, 12, tzinfo=zone)
        calendars = {}
        for who in ("family", "alex", "robin"):
            cal = LocalCalendarEntity(AsyncMock(), Calendar(), who, who)
            cal.hass = h
            cal.async_update_ha_state = AsyncMock()
            calendars["calendar." + who] = cal
        h.data[w.DATA_COMPONENT] = NS(get_entity=calendars.get)
        h.data["cactus_needle.family"] = NS(
            revision=2,
            aliases={"casey": "alex", "robin": "robin", "dad": "robin"},
            members={
                k: dict(name=k.title(), calendar="calendar." + k)
                for k in ("alex", "robin")
            },
        )
        self = NS(hass=h, _timer_questions={}, _lock=asyncio.Lock())

        async def ask(*phrases):
            for text in phrases:
                msg = NS(
                    text=text,
                    device_id="test",
                    context=NS(user_id=None),
                    conversation_id="test",
                    language="en",
                    as_llm_context=lambda d: NS(assistant="conversation"),
                )
                result = await c.CactusConversation._route_message(self, msg, msg, None)
                reply = result.response.speech["plain"]["speech"]
                print(text, reply, flush=True)
            return reply

        async def rows(k):
            return await calendars["calendar." + k].async_get_events(
                h, now, now + timedelta(days=28)
            )

        with (
            patch.object(w, "async_should_expose", return_value=True),
            patch.object(w.personal, "local_calendar", return_value=True),
            patch.object(dt, "now", return_value=now),
        ):
            await ask("Robin has badminton every week", "Wednesday", "7 to 9 pm", "yes")
            assert len(await rows("robin")) == 4
            await ask("Casey has football every Saturday", "5", "pm", "yes")
            es = await rows("alex")
            assert all(e.as_dict().get("recurrence_id") for e in es)
            assert len(es) == 4 and len({e.uid for e in es}) == 1
            await ask("move Casey’s football this Saturday to 6 pm", "yes")
            assert [e.start.hour for e in await rows("alex")] == [18, 17, 17, 17]
            await ask("cancel Casey’s football on 2 January", "yes")
            assert [e.start.day for e in await rows("alex")] == [26, 9, 16]
            await ask("Sam has tennis every Monday and Wednesday from 4 to 6 pm", "yes")
            assert len(await rows("family")) == 8
            await ask("cancel Sam tennis on Monday", "no")
            assert len(await rows("family")) == 8
            await ask("cancel Sam tennis on Monday", "yes")
            assert len(await rows("family")) == 7
            await ask("add yoga every Thursday at 4 pm", "yes")
            assert len(await rows("family")) == 11
            await ask("add yoga every Thursday at 4 pm", "yes")
            assert len(await rows("family")) == 11
            await ask("Move yoga this Thursday to Friday at 4 pm", "no")
            assert len(await rows("family")) == 11
            await ask("cancel yoga on Thursday")
            with patch.object(w, "async_should_expose", return_value=False):
                assert "access" in await ask("yes")
            assert len(await rows("family")) == 11
            print("Weekly tests passed")


asyncio.run(test())
