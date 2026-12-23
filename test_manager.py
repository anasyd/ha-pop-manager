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
    await m.run(dict(action="track",enabled=True))
    for i in range(20):
        m.record(f"light {i}","I can’t do that.")
    assert len(m.history)==12
    row=m.history[0]
    assert row["status"]=="Possible failure"
    await m.run(dict(action="teach",row=row["id"],replacement="dim lights",revision=1))
    assert m.rules=={"light 19":"dim lights"}
    await m.run(dict(action="dismiss",row=m.history[0]["id"]))
    assert len(m.history)==10
    await m.run(dict(action="save",revision=2,vocabulary="test",fallback=False))
    assert m.store.async_save.call_args.args[0]["rules"]==m.rules
    await m.run(dict(action="track",enabled=False))
    assert not m.history and m.rules
    await m.run(dict(action="forget",heard="light 19",revision=3))
    assert not m.rules
    print("Pop Manager settings, history and controls passed")


asyncio.run(main())
