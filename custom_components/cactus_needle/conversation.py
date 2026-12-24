from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Literal

import aiohttp
from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MATCH_ALL
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import intent
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .matching import fused_title, question, Choice, answer, device_request, library_match, media_choice, rank_music, title
from .rooms import route
from . import lists, agenda
from .seek import parse_seek, seek_ma
from .brightness import parse_brightness, change_brightness, brightness_amount, parse_color, change_color
from .exposed import operate, resolve
from .voice_requests import reminder_when
from .voice_basics import parse_basic, pop_clock, TimerQuestion, timer_answer
from .const import DOMAIN
from .pop import Pop
from .tools import ALLOWED as _ALLOWED, TOOLS as _TOOLS, music_results, parse_surah_request, shopping_add, unclear_list_item

# Transport controls require an explicit instruction. A model guess alone
# must never advance a queue or interrupt playback.
_CONTROLS = {
    "media_stop": (r"stop(?: (?:the )?(?:music|song|track|playback|audio|it|surah|recitation|quran))?", "Stopped."),
    "media_pause": (r"pause(?: (?:the )?(?:music|song|track|playback|audio|it|surah|recitation|quran))?", "Paused."),
    "media_play": (r"(?:resume|continue)(?: (?:the )?(?:music|song|track|playback|audio|it|surah|recitation|quran))?", "Resuming."),
    "media_next_track": (r"(?:next|skip)(?: (?:this |the )?(?:track|song|one|surah|recitation))?", "Next track."),
    "media_previous_track": (r"(?:previous|prev|go back)(?: (?:the )?(?:track|song|surah|recitation))?", "Previous track."),
    "volume_up": (r"(?:(?:increase|raise|turn up) (?:the )?volume|(?:turn )?(?:the )?volume up|louder)", "Volume up."),
    "volume_down": (r"(?:(?:decrease|lower|reduce|turn down) (?:the )?volume|(?:turn )?(?:the )?volume down|quieter)", "Volume down."),
}


_QUEUE_ACTIONS = {
    "media_play": "resume", "media_pause": "pause", "media_stop": "stop",
    "media_next_track": "next", "media_previous_track": "previous",
}


async def _playback(hass, assistant, context, service, reply, *, satellite_id=None, seek=None):
    """A claimed queue, including a rejected request, must never fall through to MA."""
    player = _find_exposed(hass, assistant, "media_player", "Echo Pop", platform="music_assistant")
    action = "seek" if seek else _QUEUE_ACTIONS.get(service)
    initial = hass.states.get(player) if seek and player else None
    engine = getattr(hass.data.get("quran_library"), "engine", None)
    transport = getattr(engine, "transport_for_output", None)
    if action and transport:
        direct = _find_exposed(hass, assistant, "media_player", "Echo Pop", platform="esphome")
        for output in dict.fromkeys((player, direct)):
            if output:
                speech = await transport(output, action, context, satellite_id=satellite_id, **(seek or {}))
                if speech is not None:
                    return speech
    if not player:
        return "I couldn’t find the Echo Pop player."
    if seek:
        if hass.states.get(player) is not initial:
            return "Playback changed. Please try again."
        return await seek_ma(hass, player, context, seek)
    await hass.services.async_call(
        "media_player", service, {"entity_id": player}, context=context, blocking=True
    )
    return reply


def playback_control(text):
    phrase = " ".join(text.casefold().split()).strip(" .,!?")
    phrase = phrase.removeprefix("please ").removesuffix(" please")
    for service, (pattern, reply) in _CONTROLS.items():
        if re.fullmatch(pattern, phrase):
            return service, reply
    return None


_LOGGER = logging.getLogger(__name__)
async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    from . import reminder_edit
    from homeassistant.helpers.start import async_at_start
    from . import meals
    if entry.source == "import":
        async_at_start(hass,meals.provision)
    reminder_edit.register(hass,entry)
    async_add_entities([CactusConversation(hass, entry)])


class CactusConversation(conversation.ConversationEntity):
    _attr_name = "Cactus Needle"
    _attr_has_entity_name = True
    _attr_supported_features = conversation.ConversationEntityFeature.CONTROL

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass, self.entry = hass, entry
        self.endpoint = entry.runtime_data
        self._attr_unique_id = entry.entry_id
        self._lock = asyncio.Lock()
        self._timer_questions = {}

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        return MATCH_ALL

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        conversation.async_set_agent(self.hass, self.entry, self)

    async def async_will_remove_from_hass(self) -> None:
        conversation.async_unset_agent(self.hass, self.entry)
        await super().async_will_remove_from_hass()

    async def _async_handle_message(self, user_input, chat_log):
        from .manager import KEY
        manager = self.hass.data.get(KEY)
        review = manager and manager.owns(user_input)
        result = await self._route_message(user_input, chat_log, manager if review else None)
        if review and manager.tracking:
            speech = result.response.speech.get("plain", {}).get("speech", "")
            manager.record(user_input.text, speech, result.continue_conversation)
        return result

    async def _route_message(self, user_input, chat_log, manager):
        async with self._lock:
            try:
                key = (chat_log.conversation_id, user_input.device_id, user_input.context.user_id)
                now = time.monotonic()
                self._timer_questions = {
                    k: v for k, v in self._timer_questions.items() if v[0] > now
                }
                pending = self._timer_questions.pop(key, None)
                extensions=self.hass.data.get("cactus_needle.extensions",{})
                if not pending or pending[2] in ("weekly_event","extension_schedule"):
                    from . import weekly
                    from homeassistant.util import dt
                    handler = pending[2] if pending else None
                    prior = pending[3] if pending else None
                    try:
                        reply=None
                        if handler != "extension_schedule":
                            reply=await weekly.handle(self.hass,user_input,user_input.as_llm_context(DOMAIN).assistant,user_input.text,dt.now(),prior)
                        kind="weekly_event"
                        if reply is None and handler!="weekly_event" and extensions.get("schedule"):
                            kind="extension_schedule"
                            reply=await extensions["schedule"](self.hass,user_input,user_input.text,prior)
                    except ValueError:
                        return _response(user_input,"Please check the day, times and details. Nothing changed.")
                    if reply:
                        speech,follow=reply
                        if follow:
                            self._timer_questions[key]=(now+75,[],kind,follow)
                            return _response(user_input,speech,chat_log.conversation_id)
                        return _response(user_input,speech)
                    if pending:
                        return _response(user_input,"Cancelled.")
                if pending and pending[2] in ("binding", "routine"):
                    from .manager import normal
                    from .voice_actions import execute
                    heard, spec, label = pending[3]
                    if (not manager or
                            normal(user_input.text) not in {"yes","yes please","confirm","go ahead"}):
                        return _response(user_input, "Cancelled.")
                    try:
                        if pending[2] == "routine":
                            from .voice_actions import routine
                            current = routine(self.hass, heard)
                            if heard in manager.rules or heard in manager.bindings:
                                return _response(user_input, "Cancelled.")
                        else:
                            current = manager.bindings.get(heard)
                        if current != spec:
                            return _response(user_input, "Cancelled.")
                        return _response(user_input,await execute(self.hass,user_input,spec,label))
                    except ValueError as exc:
                        return _response(user_input,str(exc))
                if pending and pending[2]=="correction":
                    from .manager import normal
                    from dataclasses import replace
                    heard, target = pending[3]
                    if (not manager or manager.rules.get(heard)!=target or
                            normal(user_input.text) not in {"yes", "yes please", "confirm", "go ahead"}):
                        return _response(user_input, "Cancelled.")
                    user_input = replace(user_input, text=target)
                    pending = None
                elif manager and not pending:
                    from .manager import normal
                    heard = normal(user_input.text)
                    if spec := manager.bindings.get(heard):
                        from .voice_actions import prepare
                        try:
                            label, _, _, _ = await prepare(self.hass,user_input,spec)
                        except ValueError as exc:
                            return _response(user_input,str(exc))
                        self._timer_questions[key]=(now+30, [], "binding", (heard,spec,label))
                        return _response(user_input,f"Should I {label}?",chat_log.conversation_id)
                    if target := manager.rules.get(heard):
                        self._timer_questions[key]=(now+30, [], "correction", (heard,target))
                        return _response(user_input, f"Did you mean {target}?", chat_log.conversation_id)
                if manager and not pending:
                    from .manager import normal
                    from .voice_actions import prepare, routine
                    phrase = normal(user_input.text)
                    try:
                        if action := routine(self.hass, phrase):
                            label, _, _, _ = await prepare(self.hass, user_input, action)
                            self._timer_questions[key] = (now + 30, [], "routine", (phrase, action, label))
                            return _response(user_input, f"Should I {label}?", chat_log.conversation_id)
                    except ValueError as exc:
                        return _response(user_input, str(exc))
                retrying = bool(pending and pending[2] == "repeat")
                if retrying:
                    pending = None
                assistant = user_input.as_llm_context(DOMAIN).assistant

                def respond(result):
                    if isinstance(result, Choice):
                        self._timer_questions[key] = (time.monotonic()+60, result.items, result.kind, result.items[0] if result.kind == "reciter" else {})
                        return _response(user_input, result.prompt, chat_log.conversation_id)
                    return _response(user_input, result)

                phrase = " ".join(user_input.text.casefold().replace("’", "'").split()).strip(" .!?")
                if not pending and extensions.get("answer"):
                    answer=extensions["answer"](phrase)
                    if answer:
                        return respond(answer)
                box=self.hass.data.get("cactus_needle.phone_outbox")
                if box and manager and (not pending or pending[2]=="personal"):
                    from . import personal
                    from homeassistant.util import dt
                    personal_pending=pending and pending[2]=="personal"
                    try:
                        result=personal.parse(phrase,dt.now(),box.phones,pending[3] if personal_pending else None)
                    except ValueError:
                        return respond("Please repeat the reminder with a valid day and time.")
                    if result:
                        details,prompt=result
                        if "local" in details:
                            basic=parse_basic("remind me "+details["local"])
                            if not basic or basic[0]!="reminder_set":
                                return respond("Please repeat the reminder with the time and task.")
                            return respond(await pop_clock(self.hass,basic[0],basic[1],user_input.context))
                        if not prompt:
                            return respond(await agenda.save(self.hass,user_input,assistant,details))
                        if details:
                            self._timer_questions[key]=(now+60, [], "personal", details)
                            return _response(user_input,prompt,chat_log.conversation_id)
                        return respond(prompt)
                from . import spoken_weather, reminder_edit, calendar_move
                from . import meals
                planning = pending and pending[2]=="meal_plan"
                schedule = meals.route(phrase)
                if planning or schedule:
                    speech, plan = await meals.handle(self.hass,user_input,assistant,schedule or phrase,pending[3] if planning and not schedule else None)
                    if plan:
                        self._timer_questions[key]=(now+60, [], "meal_plan",plan)
                        return _response(user_input,speech,chat_log.conversation_id)
                    return respond(speech)
                moving = pending and pending[2]=="calendar_move"
                if moving or re.match(r"^(?:(?:please|can you|could you) )?(?:moved?|reschedule|change|shift) ", phrase):
                    result = await calendar_move.handle(self.hass,user_input,assistant,phrase,pending[3] if moving else None)
                    if result:
                        speech, details = result
                        if details:
                            self._timer_questions[key]=(now+60, [], "calendar_move",details)
                            return _response(user_input,speech,chat_log.conversation_id)
                        return respond(speech)
                if change := reminder_edit.parse(phrase):
                    return respond(await reminder_edit.move(self.hass,user_input.context,change))
                if query := spoken_weather.request(phrase):
                    return respond(await dispatch(self.hass, "get_weather", query, user_input.context, assistant))
                if phrase in {"it is the volume", "it's the volume", "the volume", "volume"}:
                    self._timer_questions[key] = (now + 30, [], "volume_choice", {})
                    return _response(user_input, "Lower or raise the volume, or what percentage?", chat_log.conversation_id)
                volume_reply = None
                if pending and pending[2] == "volume_choice":
                    pending = None
                    if phrase in {"cancel", "no", "never mind", "nevermind", "stop"}:
                        return respond("Volume unchanged.")
                    direction = re.fullmatch(r"(lower|decrease|reduce|down|up|raise|increase)(?: it)?(?: please)?", phrase)
                    if direction:
                        service = "volume_up" if direction[1] in {"up", "raise", "increase"} else "volume_down"
                        return respond(await _playback(self.hass, assistant, user_input.context, service, _CONTROLS[service][1]))
                    value = re.sub(r"^(?:volume |set it |set the volume )?(?:to )?", "", phrase)
                    amount = brightness_amount(value) if "brightness" not in value else None
                    if amount is not None:
                        volume_reply = ("volume_set", {"percent":amount}) if 0 <= amount <= 100 else ("volume_invalid", {})
                    elif phrase in {"yes", "please", "sure", "okay"}:
                        return respond("Volume unchanged.")

                if pending and pending[2] in ("reciter", "confirm_list"):
                    reply = user_input.text.strip(" .!?").casefold()
                    saved = pending[3]
                    if reply in {"no", "cancel", "stop", "never mind", "nevermind"}:
                        return respond("Okay, cancelled.")
                    if pending[2] == "confirm_list":
                        if reply in {"yes", "yes please", "shopping", "shopping list", "the shopping list"}:
                            return respond(await dispatch(self.hass, "shopping_list", saved, user_input.context, assistant))
                    elif not re.match(r"^(?:play|recite|turn|add|set|put|what|dim|start|pause|stop)\b", reply):
                        name = re.sub(r"^(?:by |from )", "", reply)
                        if not name:
                            return respond("Playback unchanged.")
                        result = await dispatch(self.hass, "play_quran_surah", {**saved, "reciter": name}, user_input.context, assistant)
                        if isinstance(result, Choice) and result.kind == "reciter":
                            return respond("I couldn’t identify that reciter. Playback unchanged.")
                        return respond(result)
                    pending = None

                from homeassistant.util import dt
                meeting = pending and pending[2] == "family_event"
                if meeting and phrase in ("no", "cancel", "stop", "never mind", "nevermind"):
                    return respond("No event added.")
                if meeting and pending[3].get("start"):
                    if phrase not in {"yes", "confirm", "yes please", "go ahead", "save it"}:
                        return respond("No event added. Please give the corrected details.")
                    return respond(await agenda.save(self.hass,user_input,assistant,pending[3]))
                try:
                    proposal = agenda.named_event(self.hass,user_input.text,dt.now(),pending[3] if meeting else None)
                except ValueError:
                    return respond("Please repeat the event with a valid day, time and duration.")
                if proposal:
                    event,prompt=proposal
                    self._timer_questions[key]=(now+60, [], "family_event",event)
                    return _response(user_input,prompt,chat_log.conversation_id)
                if short := re.fullmatch(r"ad{1,2} (.{1,90})",phrase):
                    item=short[1]
                    if not re.search(r"\b(?:to|on|list|timer|calendar|alarm|minutes?|hours?|reminder|note|event|tasks?|playlist|seconds?)\b",item):
                        self._timer_questions[key]=(now+45, [], "confirm_list", {"action":"add","item": item})
                        return _response(user_input, f"I heard {item}. Add that to shopping? Say yes or repeat the full command.",chat_log.conversation_id)
                list_reply = await lists.handle(self.hass, user_input, assistant)
                if list_reply is not None:
                    return respond(list_reply)
                if item := unclear_list_item(user_input.text):
                    self._timer_questions[key] = (now + 45, [], "confirm_list", {"action":"add", "item":item})
                    return _response(user_input, f"Add {item} to the shopping list?", chat_log.conversation_id)

                room_reply = await route(self.hass, user_input)
                if room_reply is not None:
                    return respond(room_reply)
                if brightness := parse_brightness(user_input.text):
                    changed = await change_brightness(self.hass, assistant, user_input.context, brightness)
                    if isinstance(changed, tuple):
                        eid, label, percent = changed
                        self._timer_questions[key] = (time.monotonic()+30, [], "confirm_brightness",
                                                      {"entity_id":eid, "percent":percent})
                        return _response(user_input, f"I can't read the brightness. Set {label} to {percent} percent?", chat_log.conversation_id)
                    return respond(changed)
                if pending and pending[2]=="confirm_light_colour":
                    if phrase in {"yes","yes please","correct","do it"}:
                        return respond(await change_color(self.hass,assistant,user_input.context,pending[3]))
                    if phrase in {"no","cancel","stop"}:
                        return respond("Lights unchanged.")
                if color := parse_color(user_input.text):
                    return respond(await change_color(self.hass, assistant, user_input.context, color))
                # With an unclear verb, ask before acting on a light and colour.
                if guess := re.fullmatch(r"[a-z']+ ((?:the )?(?:lights?|bulbs?) to ([a-z ]+))",phrase):
                    from homeassistant.util.color import color_name_to_rgb
                    try:
                        color_name_to_rgb(guess[2].replace(" ",""))
                    except ValueError:
                        pass
                    else:
                        self._timer_questions[key]=(now+30, [], "confirm_light_colour",("",guess[2]))
                        return _response(user_input,f"Change the light to {guess[2]}?",chat_log.conversation_id)
                if pending and pending[2] == "confirm_brightness":
                    reply = user_input.text.strip(" .!?").casefold()
                    saved = pending[3]
                    amount = brightness_amount(reply)
                    if amount is not None or reply in {"yes", "yes please", "correct", "do it"}:
                        level = amount if amount is not None else saved["percent"]
                        return respond(await change_brightness(
                            self.hass, assistant, user_input.context, ("", True, level, False),
                            confirmed_id=saved["entity_id"],
                        ))
                    pending = None
                    if not parse_brightness(user_input.text):
                        return respond("Okay, I left the light unchanged.")

                if pending and pending[2] == "confirm_surah":
                    if user_input.text.strip(" .!?").casefold() in {"yes", "yes please", "correct", "yes play it"}:
                        return respond(await dispatch(
                            self.hass, "play_quran_surah", pending[3], user_input.context, assistant,
                        ))
                    pending = None
                    if not re.match(r"(?i)^\s*(?:play|recite|listen to|put on) ",user_input.text):
                        return respond("Okay, I left playback unchanged.")

                if pending and pending[2] in ("music","device"):
                    selected = answer(user_input.text, pending[1])
                    if selected:
                        if pending[2]=="music":
                            return respond(await play(self.hass,assistant,user_input.context,selected))
                        return respond(await operate(self.hass,assistant,user_input.context,selected))
                    pending = None
                    if not device_request(user_input.text) and not re.match(r"(?i)^\s*(?:play|recite) ",user_input.text):
                        return respond("I left things as they were.")
                basic = volume_reply or parse_basic(user_input.text)
                if pending and not basic:
                    _, choices, action, data = pending
                    if action == "alarm_period":
                        if phrase in {"cancel", "stop", "no", "never mind", "nevermind"}:
                            return respond("No alarm set.")
                        period = agenda.period_answer(phrase)
                        if not period:
                            self._timer_questions[key] = (now + 45, [], action, data)
                            return _response(user_input, f"I didn’t catch that. For {data['time']}, please say AM or PM.", chat_log.conversation_id)
                        basic = "alarm_set", {**data, "time": f"{data['time']} {period}"}
                    elif action == "ask_reminder":
                        if phrase in {"cancel", "stop", "no", "never mind", "nevermind"}:
                            return respond("No reminder set.")
                        if phrase in {"today", "tomorrow"}:
                            self._timer_questions[key] = (now + 60, [], action, {**data, "days": phrase})
                            return _response(user_input, f"What time {phrase}?", chat_log.conversation_id)
                        when = reminder_when(user_input.text, data.get("days"))
                        if not when:
                            return _response(user_input, "No reminder set. Please include a time.")
                        basic = "reminder_set", {**data, **when}
                    elif action == "ask_timer_name":
                        label = user_input.text.strip(" .!?").lower()
                        label = re.sub(r"^(?:call it|name it|called|named) ", "", label)
                        if label in {"no", "cancel", "never mind", "stop", "nevermind"} or not re.fullmatch(r"[\w][\w '’-]{0,63}", label):
                            return _response(user_input, "No timer set.")
                        self._timer_questions[key] = (now + 60, [], "confirm_timer", {**data, "label": label})
                        return _response(user_input, f"Set a {label} timer for {data['duration']}?", chat_log.conversation_id)
                    elif action == "confirm_timer":
                        if user_input.text.strip(" .!?").casefold() not in {"yes", "yes please", "correct"}:
                            return _response(user_input, "No timer set.")
                        basic = "timer_start", data
                    else:
                        selected = timer_answer(user_input.text, choices)
                        if not selected or not selected.get("id"):
                            return _response(user_input, "I left all the timers running.")
                        basic = action, {**data, "selected_id": selected["id"]}
                if basic:
                    action, data = basic
                    if action == "clarify" and data.get("time"):
                        self._timer_questions[key] = (now + 45, [], "alarm_period", data)
                        return _response(user_input, f"Set an alarm for {data['time']} AM or PM?", chat_log.conversation_id)
                    if action == "ask_timer_name":
                        self._timer_questions[key] = (now + 60, [], action, data)
                        return _response(user_input, f"What should I call the timer for {data['duration']}?", chat_log.conversation_id)
                    if action in ("ask_reminder", "confirm_timer"):
                        self._timer_questions[key] = (now + 60, [], action, data)
                        if action == "ask_reminder":
                            prompt = f"What time {data['days']}?" if data.get("days") else "When should I remind you?"
                        else:
                            prompt = f"Set a {data.get('label', '')} timer for {data['duration']}?".replace("  ", " ")
                        return _response(user_input, prompt, chat_log.conversation_id)
                    if action == "volume_set":
                        player = _find_exposed(self.hass, user_input.as_llm_context(DOMAIN).assistant,
                                               "media_player", "Echo Pop", platform="music_assistant")
                        if not player:
                            return _response(user_input, "I couldn’t find the Echo Pop player.")
                        percent = data["percent"]
                        await self.hass.services.async_call(
                            "media_player", "volume_set", {"entity_id": player, "volume_level": percent / 100},
                            context=user_input.context, blocking=True,
                        )
                        return _response(user_input, f"Volume set to {percent} percent.")
                    if action == "shopping":
                        speech = await dispatch(
                            self.hass, "shopping_list", {"action": "show"},
                            user_input.context, user_input.as_llm_context(DOMAIN).assistant,
                        )
                    else:
                        speech = await pop_clock(self.hass, action, data, user_input.context)
                    if isinstance(speech, TimerQuestion):
                        self._timer_questions[key] = (time.monotonic() + 60, speech.choices, action, data)
                        return _response(user_input, speech.speech, chat_log.conversation_id)
                    return _response(user_input, speech)
                if seek := parse_seek(user_input.text):
                    return respond(await _playback(
                        self.hass, assistant, user_input.context, "media_seek", "",
                        satellite_id=getattr(user_input, "satellite_id", None), seek=seek,
                    ))
                if control := playback_control(user_input.text):
                    return respond(await _playback(
                        self.hass, assistant, user_input.context, *control,
                        satellite_id=getattr(user_input, "satellite_id", None),
                    ))
                if command := device_request(user_input.text):
                    return respond(await resolve(self.hass,assistant,user_input.context,*command))
                if re.search(r"(?i)\b(?:lights?|bulbs?|lites?)\b", user_input.text) and re.match(
                    r"(?i)^\s*(?:please )?(?:change|make|turn|set|dim|brighten|them|lower|raise|switch)\b", user_input.text
                ):
                    return respond("Please say the light name and a color or brightness percentage.")
                if len(user_input.text.split()) < 2 and user_input.text.casefold().strip(" .!?") != "weather":
                    phrase = user_input.text.strip(" .!?").casefold()
                    if phrase in {"stop", "cancel", "no", "nevermind", "enough"}:
                        return respond("Okay.")
                    # An incomplete verb is never authorization to start playback.
                    if query := fused_title(phrase):
                        entries = self.hass.config_entries.async_entries("music_assistant")
                        if entries:
                            try:
                                async with asyncio.timeout(3):
                                    pick = await library_match(self.hass, entries[0].entry_id, user_input.context, query)
                                if pick:
                                    return respond(pick if isinstance(pick, Choice) else question("music", [pick]))
                            except Exception:
                                _LOGGER.warning("Could not check a merged title", exc_info=True)
                    if retrying:
                        return respond("Sorry, I still couldn’t understand.")
                    self._timer_questions[key] = (time.monotonic()+30, [], "repeat", {})
                    return _response(user_input, "I didn’t catch that. Could you repeat the command?", chat_log.conversation_id)
                if item := shopping_add(user_input.text):
                    speech = await dispatch(
                        self.hass, "shopping_list", {"action": "add", "item": item},
                        user_input.context, user_input.as_llm_context(DOMAIN).assistant,
                    )
                    return _response(user_input, speech)
                surah = parse_surah_request(user_input.text)
                direct = re.fullmatch(r"(?i)\s*(?:please\s+)?(?:plays?|recite|listen to|put on)[ ,]+(.+?)\s*[.!?]*", user_input.text)
                if surah or direct:
                    speech = await dispatch(
                        self.hass, "play_quran_surah" if surah else "play_music",
                        surah or {"query":direct[1]}, user_input.context,
                        user_input.as_llm_context(DOMAIN).assistant,
                        self.endpoint,
                    )
                    return respond(speech)
                library = self.hass.data.get("quran_library")
                if library and not retrying:
                    hint = await chapter_hint(library, user_input.text)
                    if hint:
                        self._timer_questions[key] = (time.monotonic()+30, [], "confirm_surah", {"surah":str(hint["n"])})
                        return _response(user_input, f"Did you mean Surah {hint['name']}?", chat_log.conversation_id)
                result = await self.endpoint.infer(user_input.text)
                calls = result.get("function_calls", [])
                if result.get("type") != "call" or not calls:
                    return _response(user_input, "I can’t do that with the actions available.")
                if any(c.get("name") in {"skip_song", "previous_song", "pause_music"} for c in calls):
                    if retrying:
                        return respond("Sorry, I still couldn't understand.")
                    self._timer_questions[key] = (time.monotonic()+30, [], "repeat", {})
                    return _response(user_input, "I didn't catch that. Could you repeat the command?", chat_log.conversation_id)
                speeches = []
                for call in calls[:4]:
                    name, args = call.get("name"), call.get("arguments", {})
                    if name not in _ALLOWED or not isinstance(args, dict):
                        return _response(user_input, "I couldn’t safely match that request to an available action.")
                    speech = await dispatch(
                        self.hass, name, args, user_input.context,
                        user_input.as_llm_context(DOMAIN).assistant,
                        self.endpoint,
                    )
                    if isinstance(speech,Choice):
                        return respond(speech)
                    speeches.append(speech)
                return _response(user_input, " ".join(speeches))
            except Exception:
                _LOGGER.exception("Needle request failed")
                return _response(user_input, "Sorry, I couldn’t complete that request.")

async def chapter_hint(library, text):
    """Suggest a chapter for a damaged play phrase. Never start playback here."""
    words = re.findall(r"[^\W_]+", text.casefold())
    if not 2 <= len(words) <= 9 or words[0] not in {"place", "pleased", "pleasure", "pley", "lay", "le", "plays", "pla"}:
        return None
    if any(word in {"no", "stop", "cancel", "pause", "skip", "next", "previous", "resume", "not"} for word in words):
        return None
    try:
        from custom_components.quran_library.listening import chapter_key, chapter_score
        async with asyncio.timeout(6):
            chapters = (await library.catalog())["chapters"]
    except (ImportError, AttributeError, ValueError, TimeoutError, aiohttp.ClientError):
        return None
    endings = [chapter_key(" ".join(words[-n:])) for n in range(1,min(len(words),4))]
    endings = [q for q in endings if 4 <= len(q) <= 24 and q.isalpha()]
    if not endings:
        return None
    ranks = sorted(((max(chapter_score(q, ch) for q in endings), ch) for ch in chapters),
                   key=lambda item: item[0], reverse=True)
    if ranks and ranks[0][0] >= .90 and (len(ranks)==1 or ranks[0][0]-ranks[1][0] >= .09):
        return ranks[0][1]
    return None


async def play(hass,assistant,context,result):
    entity_id = _find_exposed(hass,assistant,"media_player","Echo Pop",platform="music_assistant")
    if not entity_id:
        return "I can’t find an exposed Echo Pop player."
    await hass.services.async_call(
        "music_assistant","play_media",
        {"entity_id":entity_id,"media_id":[result["uri"]],"media_type":result["media_type"]},
        context=context,blocking=True)
    return "Playing " + title(result) + "." if "سورة" in result.get("name","") else "Playing now."


async def dispatch(
    hass: HomeAssistant, name: str, args: dict, context: Context,
    assistant: str | None, worker: Pop | None = None,
) -> str | Choice:
    if name in {"play_music", "play_quran_surah"}:
        entity_id = _find_exposed(hass, assistant, "media_player", "Echo Pop", platform="music_assistant")
        stream_player = entity_id or _find_exposed(hass, assistant, "media_player", "Echo Pop", platform="esphome")
        if not stream_player:
            return "I can’t find an exposed Echo Pop player in Home Assistant."
        if name == "play_quran_surah":
            surah = (args.get("surah") or "").strip()
            if not surah:
                return "Which surah would you like to hear?"
            query = f"{surah} {(args.get('reciter') or '').strip()}".strip()
        else:
            query = (args.get("query") or "").strip()
        if not query:
            return "What would you like me to play?"
        voice = getattr(hass.data.get("quran_library"), "voice", None)
        request = args if name == "play_quran_surah" else parse_surah_request(f"play {query}")
        # A bare title may be a chapter. Never fuzzy-match ordinary music.
        if voice and (request or (not query.isdigit() and len(query.split()) <= 4)):
            try:
                result = await voice(
                    request["surah"] if request else query,
                    request.get("reciter") if request else None,
                    stream_player, context, explicit=bool(request),
                )
            except (aiohttp.ClientError, asyncio.TimeoutError):
                if request:
                    return "I couldn’t reach Quran Library. Please try again."
            else:
                if request and getattr(result, "needs_reciter", False):
                    return Choice("reciter", [{"surah": request["surah"]}], "Which reciter? You can say just the surname.")
                if result:
                    return result
        if not entity_id:
            return "I need an exposed Echo Pop player in Music Assistant for that request."
        entries = hass.config_entries.async_entries("music_assistant")
        if not entries:
            return "Music Assistant is not connected in Home Assistant."
        # The agent may put the category in the title. Recover the
        # same canonical name used by the direct voice path.
        requested = parse_surah_request(f"play {query}")
        if requested and not requested.get("reciter"):
            query = requested["surah"]
        terms = [query]
        if query.casefold() == "al mulk":
            terms.extend(["Al-Mulk", "Mulk"])
        for term in terms:
            search = await hass.services.async_call(
                "music_assistant", "search",
                {"config_entry_id": entries[0].entry_id, "name": term, "limit": 5},
                context=context, blocking=True, return_response=True,
            )
            candidates = music_results(search)[:8]
            if candidates:
                break
        if not candidates:
            result = await library_match(hass,entries[0].entry_id,context,query)
            if not result:
                return f"I couldn’t find {query} in Music Assistant."
            if isinstance(result,Choice):
                return result
        elif len(candidates)==1:
            result=candidates[0]
        else:
            ranked=rank_music(query,candidates)
            if ranked and ranked[0][0]==1:
                best=media_choice(ranked)
                if isinstance(best,Choice):
                    return best
                return await play(hass,assistant,context,best)
            chooser = [{
                "id": item["uri"], "name": str(item.get("name", "")),
                "media_type": str(item.get("media_type", "")),
                "artist": str(item.get("artist", item.get("artists", ""))),
            } for item in candidates]
            # The second model call only chooses among Music Assistant's
            # returned IDs; it cannot invent a URL or dispatch an action.
            if not worker:
                return "I found several matches but can’t safely choose between them yet."
            selected = await worker.select(query, chooser)
            result = next((item for item in candidates if item["uri"] == selected.get("candidate_id")), None)
            if not result:
                return f"I found several matches for {query}, but couldn’t confidently choose one."
        return await play(hass,assistant,context,result)
    if name == "control_device":
        # No device actuation on a language model guess alone.
        return "Please say turn on or turn off, followed by the room and device."
    if name == "get_weather":
        location = str(args.get("location", "home")).strip()
        period = str(args.get("period", "current")).casefold()
        # Needle sometimes folds a time phrase into the location field (for
        # example location="tomorrow", period="tomorrow"). Keep that from
        # turning a home forecast into a false “no weather entity” response.
        if location.casefold() in {"home", "today", "tomorrow", "now", "current"}:
            if location.casefold() in {"today", "tomorrow"}:
                period = location.casefold()
            location = "home"
        if period not in {"current", "today", "tomorrow"}:
            period = "current"
        entity_id = _find_exposed(hass, assistant, "weather", location)
        if not entity_id and location.casefold() in {"", "home", "here", "local"}:
            from homeassistant.components.homeassistant import async_should_expose
            candidates = [state.entity_id for state in hass.states.async_all("weather")
                          if state.state not in ("unknown", "unavailable")
                          and async_should_expose(hass, assistant, state.entity_id)]
            if len(candidates) == 1:
                entity_id = candidates[0]
        if not entity_id:
            return "I can’t find an exposed weather entity."
        from . import spoken_weather
        return await spoken_weather.report(hass, entity_id, period, args, context)
    if name in {"shopping_list", "add_note", "set_reminder"}:
        list_name = "Shopping List" if name == "shopping_list" else "Notes"
        entity_id = _find_exposed(hass, assistant, "todo", list_name)
        if not entity_id:
            return f"Please expose a to-do list named {list_name} to Assist first."
        if name == "shopping_list" and args.get("action") not in ("add", "remove", "show"):
            return "Would you like to add, remove, or list shopping items?"
        if name == "shopping_list" and args["action"] == "show":
            result = await hass.services.async_call("todo", "get_items", {"entity_id":entity_id}, context=context, blocking=True, return_response=True)
            items = [i for i in _todo_items(result, entity_id) if i.get("status") != "completed"]
            return "The shopping list is empty." if not items else "Shopping list: " + ", ".join(i.get("summary", "") for i in items[:10])
        if name == "shopping_list" and args["action"] == "remove":
            requested = (args.get("item") or "").strip().casefold()
            result = await hass.services.async_call("todo", "get_items", {"entity_id":entity_id}, context=context, blocking=True, return_response=True)
            exact = [entry for entry in _todo_items(result, entity_id) if str(entry.get("summary", "")).strip().casefold() == requested]
            if len(exact) != 1:
                return "I couldn’t find one exact matching shopping-list item to remove."
            await hass.services.async_call("todo", "remove_item", {"entity_id":entity_id,"item":[exact[0].get("uid") or exact[0]["summary"]]}, context=context, blocking=True)
            return f"Removed {exact[0]['summary']} from the shopping list."
        item = args.get("item") if name == "shopping_list" else args.get("text", args.get("task", ""))
        if not isinstance(item, str) or not item.strip():
            return "What would you like me to add?"
        if name == "shopping_list":
            return await lists.add_items(hass, context, entity_id, list_name, item)
        if name == "set_reminder": item = f"Reminder note: {item} ({args.get('when','')})"
        await hass.services.async_call("todo", "add_item", {"entity_id":entity_id,"item":item}, context=context, blocking=True)
        if name == "set_reminder":
            return f"Saved a reminder note for {item} in Notes. This does not schedule an alert."
        return f"Added {item} to {list_name}."
    return "I can’t do that with the actions available."


def _find_exposed(hass, assistant, domain, name, area="", platform=None):
    from homeassistant.components.homeassistant import async_should_expose
    from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
    areas = ar.async_get(hass)
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    matches = []
    for state in hass.states.async_all(domain):
        if not async_should_expose(hass, assistant, state.entity_id):
            continue
        entry = entities.async_get(state.entity_id)
        if platform and (entry is None or entry.platform != platform):
            continue
        device = devices.async_get(entry.device_id) if entry and entry.device_id else None
        labels = [state.name or "", state.entity_id]
        if entry and isinstance(entry.name, str) and entry.name:
            labels.append(entry.name)
        if device and device.name:
            labels.append(device.name)
        wanted = name.casefold().strip()
        name_match = any(wanted in label.casefold() for label in labels)
        area_id = entry.area_id if entry and entry.area_id else (device.area_id if device else None)
        area_entry = areas.async_get_area(area_id) if area_id else None
        area_match = not area or bool(area_entry and area.casefold() in area_entry.name.casefold())
        if name_match and area_match:
            matches.append(state.entity_id)
    return matches[0] if len(matches) == 1 else None


def _response(user_input, speech, follow_up_id=None):
    from homeassistant.helpers import intent
    response = intent.IntentResponse(language=user_input.language)
    response.async_set_speech(speech)
    return conversation.ConversationResult(
        response=response, conversation_id=follow_up_id or user_input.conversation_id,
        continue_conversation=bool(follow_up_id),
    )


def _todo_items(response, entity_id):
    """Accept HA's per-entity response shape and a direct single-entity shape."""
    if not isinstance(response, dict):
        return []
    data = response.get(entity_id, response)
    return data.get("items", []) if isinstance(data, dict) else []
