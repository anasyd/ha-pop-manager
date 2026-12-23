"""Reschedule a single Pop reminder without editing unrelated alarms."""
import asyncio
import re
from datetime import datetime, timedelta

def parse(q):
    m=re.fullmatch(r"(?:(?:can|could) you |please )?(?:moved?|reschedule|change) (?:(?:my|the) )?(?:(today|tomorrow)(?:'s|s)? )?(?:(.+?) )?reminder(?: (?:to|for) (.+?))?(?: from (today|tomorrow))? to (today|tomorrow)(?: please)?",q)
    if not m or (m[2] and m[3]) or (m[1] and m[4]):return None
    return dict(source=m[4] or m[1],label=m[2] or m[3],destination=m[5])

async def edit(hass,context,now,request):
    async def call(action,data=None,response=True):
        return await hass.services.async_call("esphome","echo_pop_"+action,data or {},context=context,blocking=True,return_response=response)
    async def rows():
        return (await call("alarms_list"))["alarms"]
    def date(word):
        return (now.date()+timedelta(days=int(word=="tomorrow"))).isoformat()
    def day(a):
        return datetime.fromisoformat(a["next"].replace("Z","+00:00")).astimezone(now.tzinfo).date().isoformat()
    before=await rows()
    matches=[a for a in before if a.get("reminder") and a.get("on") and a.get("next") and a.get("id")]
    if "id" in request:
        matches=[a for a in matches if a["id"]==request["id"] and a["next"]==request.get("expected")]
    else:
        if request.get("source"):matches=[a for a in matches if day(a)==date(request["source"])]
        if request.get("label"):matches=[a for a in matches if a["label"].casefold()==request["label"].casefold()]
    if not matches:return "No matching reminder. Refresh the calendar and check its date."
    if len(matches)>1:return "Which reminder? Say move, its name, reminder to today or tomorrow."
    old=matches[0]
    if not old.get("date") and old.get("days")!="once":return "Open the Pop setup page to edit a repeating reminder."
    target=request.get("date") or date(request["destination"])
    clock=request.get("time",old["time"])
    title=request.get("title",old["label"]).strip()
    if not title:return "Enter a reminder name."
    stamp=datetime.strptime(target+" "+clock,"%Y-%m-%d %H:%M")
    if stamp<=now.replace(tzinfo=None):return "That time has passed. Pick a later time in the calendar."
    def same(a):
        return a.get("reminder") and a.get("on") and a.get("next") and day(a)==target and a["time"]==clock and a["label"]==title
    if any(same(a) for a in before):return "That reminder is already scheduled."
    if not hass.services.has_service("esphome","echo_pop_alarm_delete_id"):return "The Pop cannot remove the old reminder."
    created=await call("reminder_set",dict(time=clock,days=target,label=title,ring_on=",".join(old.get("ring_on") or [])))
    new_id=(created or {}).get("id")
    after=await rows()
    if not new_id or any(a["id"]==new_id for a in before) or not any(a["id"]==new_id and same(a) for a in after):
        return "Could not verify the replacement. Check the calendar before trying again."
    if old not in after:return "The original changed. Check both reminders in the calendar."
    await call("alarm_delete_id",{"id":old["id"]},False)
    final=await rows()
    if any(a["id"]==old["id"] for a in final) or not any(a["id"]==new_id and same(a) for a in final):
        return "Check the calendar. The move could not be verified."
    return f"Moved {title} to {stamp.strftime('%A %d %B')} at {clock}."

async def move(hass,context,data):
    from homeassistant.util import dt
    async with hass.data.setdefault("cactus_needle_reminder_lock",asyncio.Lock()):
        return await edit(hass,context,dt.now(),data)

def register(hass,entry):
    from homeassistant.core import SupportsResponse
    async def handle(call):
        data={k:call.data[k] for k in ("id","expected","date","time","title")}
        return {"message":await move(hass,call.context,data)}
    hass.services.async_register("cactus_needle","edit_reminder",handle,supports_response=SupportsResponse.ONLY)
    entry.async_on_unload(lambda:hass.services.async_remove("cactus_needle","edit_reminder"))
