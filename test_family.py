import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch
from tempfile import TemporaryDirectory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt
from custom_components.cactus_needle import family, personal, lists


async def test(path):
    h = HomeAssistant(path)
    h.services.async_register("notify", "mobile_app_sample", AsyncMock())
    h.services.async_register("notify", "other", AsyncMock())
    h.states.async_set("calendar.personal", "off")
    h.states.async_set("todo.work", "0")
    box = NS(lock=asyncio.Lock(), rows={}, store=AsyncMock())
    with (
        patch.object(
            family.area_registry,
            "async_get",
            return_value=NS(async_list_areas=lambda: []),
        ),
        patch.object(family, "local_calendar", return_value=True),
    ):
        d = family.Family(h)
        await d.load(personal.PhoneRoutes())
        assert list(d.options()["phone"]) == ["mobile_app_sample"]
        m = dict(
            name="Alex Smith",
            aliases=["Alex", "Coach"],
            calendar="calendar.personal",
            todo="todo.work",
            phone="mobile_app_sample",
            priority="active",
            volume=45,
            announce=False,
        )

        async def save(**changes):
            await d.edit(
                dict(
                    action="family_save", revision=d.revision, member={**m, **changes}
                ),
                box,
            )

        await save()
        d = family.Family(h)
        await d.load(personal.PhoneRoutes())
        h.data[family.KEY] = d
        k = next(iter(d.members))
        for n in ["alex", "Alex Smith", "coach"]:
            details, prompt = personal.parse(f"tell {n} to bring milk", dt.now(), d)
            assert details["who"] == k and prompt and details["title"] == "bring milk"
        with (
            patch.object(lists, "async_should_expose", return_value=True),
            patch.object(lists, "add_items", new_callable=AsyncMock) as add,
        ):
            await lists.handle(
                h,
                NS(text="add bread to coach tasks list", context=NS(user_id=None)),
                "conversation",
            )
            assert add.await_args.args[2] == "todo.work"
        for changes in [
            dict(aliases=["Coach"]),
            dict(phone="other"),
            dict(volume=200),
            dict(todo="todo.fake"),
        ]:
            try:
                await save(
                    **(
                        dict(name="Taylor", phone="", todo="", calendar="", aliases=[])
                        | changes
                    )
                )
            except ValueError:
                pass
            else:
                raise AssertionError(changes)
        box.rows = {"queued": dict(who=k, service=m["phone"])}
        await d.edit(
            dict(
                action="family_save",
                revision=2,
                person=k,
                member={**m, "phone": "", "aliases": ["Ace"]},
            ),
            box,
        )
        assert not box.rows and "coach" not in d.aliases
        assert not personal.parse("yes", dt.now(), d, details)[0]
        assert "Which day" in personal.parse("tell Ace to call", dt.now(), d)[1]
        await d.edit(dict(action="family_remove", revision=3, person=k), box)
        await d.load(personal.PhoneRoutes())
        assert not d.members
    print("Family persistence, routing and reassignment passed")


with TemporaryDirectory() as tmp:
    asyncio.run(test(tmp))
