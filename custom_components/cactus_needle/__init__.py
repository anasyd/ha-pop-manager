"""Manage an enrolled TECHO5 speaker and its Assist voice engines."""
from pathlib import Path
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.helpers import config_validation as cv
from .const import DOMAIN
from .pop import Pop
from . import manager

CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)


async def async_setup_entry(hass, entry):
    entry.runtime_data = Pop(hass, entry.data.get("mac") or entry.unique_id)
    hints = Path(hass.config.path(".pop_voice", "vocabulary.txt"))
    try:
        hass.data["pop_manager_vocab"] = (await hass.async_add_executor_job(hints.read_text)).strip()
    except FileNotFoundError:
        hass.data["pop_manager_vocab"] = ""
    hass.data["pop_manager_action"] = entry.runtime_data.action
    entry.async_on_unload(lambda: hass.data.pop("pop_manager_action", None))
    from . import personal
    from homeassistant.helpers.start import async_at_started
    try:
        routes = await hass.async_add_executor_job(personal.read_routes, hints.with_name("recipients.json"))
    except (OSError,ValueError):
        import logging
        logging.getLogger(__name__).warning("Cannot load recipients.json. Phone reminders disabled.")
        routes=personal.PhoneRoutes()
    from . import family
    async def ready(instance):
        await family.setup(instance,entry,routes)
    entry.async_on_unload(async_at_started(hass,ready))
    await manager.async_setup(hass,entry)
    entry.async_on_unload(hass.bus.async_listen_once(
        EVENT_HOMEASSISTANT_STOP, lambda _: entry.runtime_data.close()))
    await hass.config_entries.async_forward_entry_setups(entry, ["conversation","stt"])
    return True


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, ["conversation","stt"]):
        entry.runtime_data.close()
        return True
    return False
