"""Bind a single encrypted ESPHome pairing to its pinned worker."""

import asyncio
from pathlib import Path
import re

import asyncssh
import voluptuous as vol

from homeassistant import config_entries

from .const import DOMAIN
from .pop import Pop


class CactusConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _finish(self, mac):
        await self.async_set_unique_id(mac)
        self._abort_if_unique_id_configured()
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        return self.async_create_entry(title="Cactus Needle", data={"mac": mac})

    async def async_step_import(self, user_input):
        """Legacy installation may start before ESPHome discovery."""
        mac = (user_input or {}).get("mac")
        if not mac:
            path = Path(self.hass.config.path(".pop_voice", "mac"))
            try:
                mac = (await self.hass.async_add_executor_job(path.read_text)).strip()
            except (OSError, UnicodeError):
                return self.async_abort(reason="missing_mac")
        if not isinstance(mac, str) or not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", mac):
            return self.async_abort(reason="missing_mac")
        return await self._finish(mac.lower())

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        paired = {
            entry.unique_id: f"{entry.title} ({entry.unique_id[-5:]})"
            for entry in self.hass.config_entries.async_entries("esphome")
            if entry.unique_id and not entry.disabled_by
            and entry.data.get("noise_psk") and entry.data.get("host")
        }
        if not paired:
            return self.async_abort(reason="no_devices")
        errors = {}
        if user_input:
            mac = user_input.get("mac")
            if mac not in paired:
                errors["base"] = "device_changed"
            else:
                probe = Pop(self.hass, mac)
                try:
                    async with asyncio.timeout(15):
                        await probe.action("status", "all")
                except FileNotFoundError:
                    errors["base"] = "missing_worker"
                except (asyncssh.Error, OSError, ValueError, RuntimeError, EOFError):
                    errors["base"] = "cannot_connect"
                else:
                    return await self._finish(mac)
                finally:
                    probe.close()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required("mac"): vol.In(paired)}),
            errors=errors,
        )
