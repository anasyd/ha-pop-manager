"""Confirmed, single-week meal plans on the Cooking List."""
import calendar
import re
from datetime import timedelta

DAYS = [d.lower() for d in calendar.day_name]
DAY = re.compile(r"\b("+"|".join(DAYS)+r")\b")
START = re.compile(r"^(?:please |can you |could you )?(?:create|make|set up|add|plan) (?:a |the |my |our )?(?:cooking|meal|dinner) (?:schedule|plan)\b")

LIST_ADD=re.compile(r"^(?:please |can you |could you )?(?:add|put|schedule|plan) (.+?) (?:to|on|in|for|onto|into) (?:(?:the|my|our) )?(?:cooking|meal) list(?: (?:for )?((?:this|next) week))?(?: please)?$")

def route(q):
    if START.match(q):return q
    m=LIST_ADD.fullmatch(q)
    if not m or not DAY.search(m[1]):return None
    return "create cooking schedule "+m[1]+(" "+m[2] if m[2] else "")

def parse(q):
    body=START.sub("",q,count=1).strip(" ,:")
    week=re.search(r"\b(?:for )?(this|next) week\b",body)
    if week:body=(body[:week.start()]+body[week.end():]).strip(" ,:")
    days=list(DAY.finditer(body))
    if not days:return None
    if body[:days[0].start()].strip() not in ("","on","for"):
        # Dish-first clauses end at weekday boundaries, preserving "fish and chips".
        meals={}
        pos=0
        for day in days:
            food=body[pos:day.start()].strip(" ,:;.-")
            food=re.sub(r"^(?:and then|and|then) ","",food)
            food=re.sub(r" (?:on|for)$","",food).strip(" ,.")
            index=DAYS.index(day[1])
            if not food or len(food)>100 or index in meals:return None
            meals[index]=food
            pos=day.end()
        if body[pos:].strip(" ,:;.-"):return None
        return dict(meals=meals,week=week[1] if week else None)
    meals={}
    for i,day in enumerate(days):
        food=body[day.end():days[i+1].start() if i+1<len(days) else None].strip(" ,:;.-")
        food=re.sub(r" (?:and|then|and on|on)$","",food).strip(" ,.")
        index=DAYS.index(day[1])
        if not food or len(food)>100 or index in meals:return None
        meals[index]=food
    return dict(meals=meals,week=week[1] if week else None)

async def provision(hass):
    """Provision once, respecting later deletion or visibility changes."""
    from homeassistant.helpers.storage import Store
    from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
    from homeassistant.helpers import entity_registry as er
    store=Store(hass,1,"cactus_needle.cooking")
    if await store.async_load():
        return
    if any(s.name.casefold() in ("cooking","cooking list") for s in hass.states.async_all("todo")):
        return
    flow=await hass.config_entries.flow.async_init("local_todo",context={"source":"user"},
        data={"todo_list_name":"Cooking List"})
    if flow["type"]!="create_entry":
        return
    entities=er.async_entries_for_config_entry(er.async_get(hass),flow["result"].entry_id)
    for entity in entities:
        if entity.domain=="todo":
            async_expose_entity(hass,"conversation",entity.entity_id,True)
            await store.async_save({"entity_id":entity.entity_id})
            break

async def handle(hass,request,assistant,q,prior):
    from homeassistant.util import dt
    from homeassistant.components.homeassistant import async_should_expose
    from homeassistant.auth.permissions.const import POLICY_CONTROL
    targets=[s for s in hass.states.async_all("todo") if s.name.casefold() in ("cooking","cooking list")
             and async_should_expose(hass,assistant,s.entity_id)]
    if len(targets)!=1 or targets[0].state in ("unknown","unavailable"):
        return "I need one available Cooking List shared with Assist.",None
    entity=targets[0].entity_id
    ctx=request.context
    if ctx.user_id:
        user=await hass.auth.async_get_user(ctx.user_id)
        if not user or not user.is_active or not user.permissions.check_entity(entity,POLICY_CONTROL):
            return "You cannot change the Cooking List.",None
    if q in ("no","cancel","stop","never mind"):return "No meals added.",None
    data=prior or parse(q)
    if not data:return "Please say each weekday once, followed by its dish.",None
    today=dt.now().date()
    if prior and not data["week"]:
        m=re.fullmatch(r"(?:for )?(this|next)(?: week)?(?: please)?",q)
        if m:data["week"]=m[1]
    if not data["week"]:return "Which week for the cooking schedule, this week or next week?",data
    if not data.get("dates"):
        monday=today-timedelta(days=today.weekday())+timedelta(weeks=int(data["week"]=="next"))
        rows=[(monday+timedelta(days=i),food) for i,food in sorted(data["meals"].items())]
        if rows[0][0]<today:
            data["week"]=None
            return "Some days have passed. Say next week or cancel.",data
        data["dates"]=rows
        readback=", ".join(f"{day:%A}, {food}" for day,food in rows)
        return f"Week of {monday:%d %B}. {readback}. Add these to the Cooking List?",data
    if q not in ("yes","yes please","confirm","go ahead","save it","add them"):
        return "No meals added.",None
    rows=data["dates"]
    if rows[0][0]<today:return "The first date has passed. No meals added.",None
    async def call(service,values,response=False):
        return await hass.services.async_call("todo",service,dict(entity_id=entity,**values),
            context=ctx,blocking=True,return_response=response)
    added=0
    try:
        items=(await call("get_items",{},True))[entity]["items"]
        existing={(str(e.get("due",""))[:10],e["summary"].casefold()) for e in items}
        for day,food in rows:
            title=food[0].upper()+food[1:]
            if (day.isoformat(),title.casefold()) in existing:continue
            await call("add_item",dict(item=title,due_date=day.isoformat()))
            added+=1
    except Exception:
        return f"I could verify {added} additions. Check the Cooking List before retrying.",None
    return f"Added {added} meals to the Cooking List."+(" Skipped existing entries." if added<len(rows) else ""),None
