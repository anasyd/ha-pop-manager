from datetime import datetime
from zoneinfo import ZoneInfo
import sys

sys.path.insert(0, "custom_components/cactus_needle")
from agenda import parse

now = datetime(2026, 12, 24, 10, tzinfo=ZoneInfo("Europe/London"))
base = "add an event on Friday saying team practice"
prior, q = parse(base, now)
assert q == "What time?"
for phrase, h, m, d in [
    ("5-6 pm", 17, 0, 60),
    ("5–6 p.m.", 17, 0, 60),
    ("5 to 6:30 PM", 17, 0, 90),
    ("from five pm to six thirty pm", 17, 0, 90),
    ("between five and six in the evening", 17, 0, 60),
    ("half past five until seven", 17, 30, 90),
    ("5-6", 17, 0, 60),
    ("11 to 1 PM", 11, 0, 120),
    ("17:00 to 18:30", 17, 0, 90),
    ("11 pm to midnight", 23, 0, 60),
    ("5 pm for 90 minutes", 17, 0, 90),
]:
    for text, pending in [(base + " " + phrase, None), (phrase, prior)]:
        data, q = parse(text, now, pending)
        if q == "AM or PM?":
            data, q = parse("p.m.", now, data)
        assert data["title"] == "team practice" and (
            data["start"].hour,
            data["start"].minute,
            data["minutes"],
        ) == (h, m, d), (phrase, data, q)
        assert q.endswith("Family calendar?")
for phrase in [
    "5 to 5 pm",
    "5 to 6:89 pm",
    "25 to 26",
    "5 pm to 6 pm for 30 minutes",
    "7 pm to 6 pm",
]:
    try:
        parse(base + " " + phrase, now)
    except ValueError:
        continue
    raise AssertionError(phrase)
assert parse("set timer for 5 minutes", now) is None
print("Range tests passed")

# Household plans keep the location, even when "at" also introduces a time.
from types import SimpleNamespace
from agenda import named_event

stub = SimpleNamespace(data={})
for phrase in (
    "We have a dinner at the club on Fridat 5pm",
    "Add dinner at the club on Friday at 5 pm",
    "On Friday we've got dinner at the club at 5 pm",
):
    event, confirmation = named_event(stub, phrase, now)
    assert event["title"] == "dinner at the club"
    assert event["start"].isoformat() == "2026-12-25T17:00:00+00:00"
    assert "Family calendar?" in confirmation
for phrase in ("We have no dinner on Friday", "Do we have dinner on Friday?", "We have a table at the club"):
    assert not named_event(stub, phrase, now)
