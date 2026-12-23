"""Move a unique, non-recurring Family event with explicit confirmation."""
from datetime import datetime, timedelta, time, timezone
import calendar
import re
from .agenda import DAY, date_value

FAMILY="calendar.family"
WEEK=list(calendar.day_name)
WEEKDAY="|".join(WEEK).lower()

def resolve(text,today,source=False):
    text=text.strip().lower()
    m=re.fullmatch(rf"(?:(this|next) )?({WEEKDAY})(?: (this|next) week)?",text)
    if m:
        week=m[1] or m[3]
        if not week and not source:return None
        if week:return today+timedelta(days=WEEK.index(m[2].title())-today.weekday()+7*(week=="next"))
    if not DAY.fullmatch(text):raise ValueError
    return date_value(text,today)

def parse(text,today):
    m=re.fullmatch(r"(?:please |can you |could you )?(?:moved?|reschedule|change|shift) (?:my |the )?(.+?) to (.+)",text)
    if not m or re.search(r"\b(reminder|alarm|timer|light|lights|volume|temperature)\b",m[1]):return
    left=m[1].replace("'s "," ")
    day=DAY.search(left)
    if not day:return
    title=re.sub(r"\b(?:from|on|my|the)\b"," ",left[:day.start()]+" "+left[day.end():])
    title=" ".join(title.split())
    if not title:return
    source=resolve(day[0],today,True)
    target=resolve(m[2],today)
    return dict(title=title,day=source,target=target,weekday=m[2].title())

def match(rows,data):
    candidates=[e for e in rows if e.start_datetime_local.date()==data["day"] and
        re.search(r"(?<!\w)"+re.escape(data["title"])+r"(?!\w)",e.summary.casefold())]
    return candidates

async def handle(hass,request,assistant,q,prior):
    from homeassistant.util import dt
    from homeassistant.components.calendar.const import DATA_COMPONENT
    from homeassistant.components.homeassistant import async_should_expose
    from homeassistant.auth.permissions.const import POLICY_CONTROL
    now=dt.now()
    today=now.date()
    try:
        data=prior or parse(q,today)
        if not data:return None
        if prior and q in ("stop","cancel","no","never mind"):return "Calendar unchanged.",None
        if prior and not data["target"]:
            if q in ("this week","next week"):q=data["weekday"].lower()+" "+q
            data["target"]=resolve(q,today)
    except ValueError:
        return ("Please give the full date. Calendar unchanged.",None) if prior else None
    if not async_should_expose(hass,assistant,FAMILY):return "Share the Family calendar with Assist first.",None
    if request.context.user_id:
        user=await hass.auth.async_get_user(request.context.user_id)
        if not user or not user.is_active or not user.permissions.check_entity(FAMILY,POLICY_CONTROL):
            return "You cannot edit the Family calendar.",None
    entity=hass.data[DATA_COMPONENT].get_entity(FAMILY)
    if not entity:return "Family calendar unavailable.",None
    start=datetime.combine(data["day"],time.min,now.tzinfo)
    rows=await entity.async_get_events(hass,start,start+timedelta(days=1))
    found=match(rows,data)
    if not found:return f"I couldn't find that event on {start:%A %d %B}.",None
    if len(found)>1:return "Several events match. Please repeat with the full event name or use the calendar.",None
    event=found[0]
    if not event.uid or event.rrule or event.recurrence_id:return "Please edit this series in Home Assistant Calendar.",None
    identity=(event.uid,event.summary,event.start,event.end,event.location,event.description)
    if identity!=data.setdefault("identity",identity):return "That event changed. Please check the calendar.",None
    if not data["target"]:
        day=data["weekday"]
        a=resolve("this "+day,today)
        b=a+timedelta(days=7)
        if a<today:a,b=b,b+timedelta(days=7)
        return f"Which {day}? {a:%d %B} or {b:%d %B}? Say the date or the week.",data
    change=data["target"]-data["day"]
    begin=event.start_datetime_local+change
    if begin<=now:return "That time has passed. Please choose a future date.",None
    if not change.days:return "It's already on that date.",None
    if begin.astimezone(timezone.utc).astimezone(now.tzinfo)!=begin:
        return "That time doesn't exist on this date.",None
    when=begin.strftime("%A %d %B"+("" if event.all_day else " at %H:%M"))
    if not data.get("confirm"):
        data["confirm"]=True
        return f"Move {event.summary} to {when}?",data
    if q not in ("yes","yes please","confirm","go ahead","move it"):return "Calendar unchanged.",None
    event_data=dict(summary=event.summary,dtstart=event.start+change if event.all_day else begin,
                    dtend=event.end+change if event.all_day else event.end_datetime_local+change)
    for field in ("location","description"):
        if getattr(event,field) is not None:event_data[field]=getattr(event,field)
    await entity.async_update_event(event.uid,event_data)
    return f"Moved {event.summary} to {when}.",None
