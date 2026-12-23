"""Offline flow contracts. Fake only the HA flow framework and network worker."""
import asyncio
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
import sys
import unittest


class Flow:
    def __init_subclass__(cls, domain):
        assert domain == "cactus_needle"

    def _async_current_entries(self):
        return []

    def _abort_if_unique_id_configured(self):
        pass

    async def async_set_unique_id(self, mac):
        self.uid = mac

    def response(self, **kwargs):
        return kwargs

    async_show_form = async_abort = async_create_entry = response


def flow_module():
    spec = spec_from_file_location("test_component.config_flow",
        Path(__file__).parent / "custom_components/cactus_needle/config_flow.py")
    module = module_from_spec(spec)
    with patch.dict(sys.modules, {
        "homeassistant": NS(config_entries=NS(ConfigFlow=Flow)),
        "voluptuous": NS(Schema=dict, Required=str, In=dict),
        "asyncssh": NS(Error=ConnectionError),
        "test_component.pop": NS(Pop=Mock()),
        "test_component.const": NS(DOMAIN="cactus_needle"),
    }):
        spec.loader.exec_module(module)
    return module


class TestManagerFlow(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.module = flow_module()
        self.flow = self.module.CactusConfigFlow()
        self.mac = "02:00:00:00:00:01"
        self.worker = self.module.Pop.return_value
        self.worker.action = AsyncMock(return_value={"models": {}})
        pair = NS(title="Kitchen", unique_id=self.mac, disabled_by=None,
                  data={"host":"example.local", "noise_psk":"example"})
        insecure = NS(title="Other", unique_id="02:00:00:00:00:02",
                      disabled_by=None, data={"host":"other.local"})
        self.flow.hass = NS(config_entries=NS(async_entries=lambda d:[pair,insecure]),
                            async_add_executor_job=asyncio.to_thread)

    async def test_form(self):
        form = await self.flow.async_step_user()
        self.assertEqual(list(form["data_schema"]["mac"]), [self.mac])
        result = await self.flow.async_step_user({"mac":"other"})
        self.assertEqual(result["errors"]["base"], "device_changed")
        self.module.Pop.assert_not_called()

    async def test_user(self):
        result = await self.flow.async_step_user({"mac":self.mac})
        self.assertEqual(result["data"], {"mac":self.mac})
        self.assertEqual(self.flow.uid,self.mac)
        self.worker.action.assert_awaited_once_with("status","all")
        self.worker.close.assert_called_once()

    async def test_unreachable(self):
        for exc, label in [(FileNotFoundError,"missing_worker"), (TimeoutError,"cannot_connect")]:
            self.worker.action.side_effect = exc
            result = await self.flow.async_step_user({"mac":self.mac})
            self.assertEqual(result["errors"]["base"],label)
        self.assertEqual(self.worker.close.call_count,2)

    async def test_import(self):
        with TemporaryDirectory() as directory:
            self.flow.hass.config = NS(path=lambda *args: str(Path(directory)/args[-1]))
            result = await self.flow.async_step_import({})
            self.assertEqual(result["reason"],"missing_mac")
            (Path(directory)/"mac").write_text(self.mac+"\n")
            result = await self.flow.async_step_import({})
            self.assertEqual(result["data"],{"mac":self.mac})
            self.module.Pop.assert_not_called()

    async def test_single(self):
        self.flow._async_current_entries = lambda:[object()]
        result = await self.flow.async_step_user()
        self.assertEqual(result["reason"],"single_instance_allowed")


if __name__ == "__main__":
    unittest.main()
