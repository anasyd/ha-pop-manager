"""Run inside a Home Assistant Python environment, without a real speaker."""

from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
from datetime import datetime, timezone
from pathlib import Path
import asyncio
import runpy

# The module has no relative imports so this test can run in isolation.
manager = NS(
    **runpy.run_path(
        str(Path(__file__).parent / "custom_components/cactus_needle/manager.py")
    )
)


async def main():
    hass = NS(data={})
    with patch.dict(manager.Manager.__init__.__globals__, Store=Mock()):
        m = manager.Manager(hass, "unit")
    m.store.async_save = AsyncMock()
    msg = dict(action="save", revision=0, vocabulary="chai\npalak", fallback=True)
    for value in ("Ø" * 4097, "xyz\0abc"):
        try:
            await m.run(dict(msg, vocabulary=value))
        except ValueError:
            pass
        else:
            raise AssertionError("invalid vocabulary")
    assert (await m.run(msg))["fallback"]
    assert hass.data["pop_manager_vocab"] == msg["vocabulary"]
    try:
        await m.run(msg)
    except ValueError:
        pass
    else:
        raise AssertionError("stale update")
    m.store.async_save.assert_awaited_once()
    handler = hass.data["pop_manager_action"] = AsyncMock(
        return_value={"models": {"needle": {"actions": ["restart"]}}}
    )
    for action in ("shell", "rollback"):
        try:
            await m.run(dict(action=action, model="needle"))
        except ValueError:
            pass
        else:
            raise AssertionError("unavailable action")
    await m.run(dict(action="restart", model="needle"))
    assert [c.args for c in handler.await_args_list] == [("status", "all")] * 3 + [
        ("restart", "needle")
    ]
    event = Mock(return_value=Mock())
    with patch.dict(
        manager.Manager.track.__globals__,
        _sensors=lambda h, m: {"sensor.test": "heard"},
        async_track_state_change_event=event,
    ):
        await m.run(dict(action="track", enabled=True))
        for i in range(20):
            event.call_args.args[-1](
                NS(
                    time_fired=datetime.now(timezone.utc),
                    data={
                        "new_state": NS(state=str(i), entity_id="sensor.test"),
                        "old_state": NS(state="prev"),
                    },
                )
            )
        assert len(m.snapshot()["history"]) == 12
        assert not (await m.run(dict(action="track", enabled=False)))["history"]
    print("Pop Manager settings, history and controls passed")


asyncio.run(main())
