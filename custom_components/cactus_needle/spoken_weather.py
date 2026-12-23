"""Home weather requests and spoken daily forecasts."""
from datetime import datetime, timedelta
import re

def request(q):
    q = q.replace("’", "'").strip(" .?!")
    match = re.fullmatch(r"(?:(?:tell me|show me|give me|how(?:'s| is)|what(?:'s| is)|whats) )?(?:the )?(?:(today|tomorrow)(?:'s|s)? )?(?:weather(?: forecast)?|forecast)(?: like)?(?: (?:at home|here))?(?: (?:for )?(today|tomorrow|now|right now|(?:the )?(?:next )?(?:3|three) days))?(?: please)?", q)
    if match:
        when = match[2] or match[1] or "current"
        return {"period": "today" if "days" in when else when, "days":3 if "days" in when else 1}
    rain = re.fullmatch(r"(is it raining|is it going to rain|will it rain|will there be rain|is rain expected|any rain|what(?:'s| is) the chance of rain)(?: (today|tomorrow|now|right now))?", q)
    if rain:
        current = rain[1]=="is it raining" or rain[2] in ("now","right now")
        return {"period":"current" if current and rain[2]!="tomorrow" else rain[2] or "today","rain":True}
    return None

def describe(row,unit,rain,live=False):
    condition = row.get("condition") or ""
    parts=[]
    wet = condition in ("rainy","pouring","lightning-rainy")
    if rain and wet:
        parts.append("it's raining" if live else "rain is forecast")
    elif rain and live and condition in ("sunny","clear-night","cloudy","partlycloudy","windy","fog"):
        parts.append("no rain reported right now")
    elif condition and condition not in ("unknown","unavailable"):
        parts.append({"partlycloudy":"partly cloudy","clear-night":"clear skies","lightning-rainy":"thunderstorms with rain"}.get(condition,condition))
    if rain and not live:
        if row.get("precipitation_probability") is not None:
            parts.append(f"{row['precipitation_probability']} percent chance of precipitation")
        elif not wet:
            parts.append("rain chances are unavailable")
    scale={"°C":"Celsius","°F":"Fahrenheit","C":"Celsius","F":"Fahrenheit"}.get(unit)
    if not rain and scale:
        for key,label in [("temperature","" if live else "high of "),("templow","low of ")]:
            if row.get(key) is not None:
                parts.append(f"{label}{row[key]} degrees {scale}")
    return ", ".join(parts) or "weather data unavailable"

async def report(hass,entity_id,period,args,context):
    from homeassistant.util import dt
    state=hass.states.get(entity_id)
    if not state or state.state in ("unknown","unavailable"):
        return "Current weather data is unavailable."
    unit=state.attributes.get("temperature_unit") or hass.config.units.temperature_unit
    rain=args.get("rain",False)
    if period=="current":
        return "Right now, "+describe({**state.attributes,"condition":state.state},unit,rain,True)+"."
    try:
        result=await hass.services.async_call("weather","get_forecasts",{"entity_id":entity_id,"type":"daily"},context=context,blocking=True,return_response=True)
    except (ValueError, TimeoutError):
        return "The daily forecast is unavailable."
    today=dt.now().date()
    rows={}
    for row in ((result or {}).get(entity_id) or {}).get("forecast") or []:
        try:
            stamp=datetime.fromisoformat(row["datetime"].replace("Z","+00:00"))
        except (ValueError,TypeError,KeyError,AttributeError):
            continue
        rows[(dt.as_local(stamp) if stamp.tzinfo else stamp).date()]=row
    lines=[]
    for i in range(3 if args.get("days")==3 else 1):
        day=today+timedelta(days=i+int(period=="tomorrow"))
        label="Today" if day==today else "Tomorrow" if day==today+timedelta(days=1) else day.strftime("%A")
        lines.append(label+", "+(describe(rows[day],unit,rain) if day in rows else "forecast unavailable")+".")
    return " ".join(lines)
