"""Small, task-specific tool vocabulary presented to Needle."""

import re

TOOLS = [
    {"name":"control_device","description":"Turn a named exposed Home Assistant device in a room on, off, or toggle it.","parameters":{"type":"object","properties":{"room":{"type":"string"},"device":{"type":"string"},"action":{"type":"string","enum":["on","off","toggle"]}},"required":["room","device","action"]}},
    {"name":"pause_music","description":"Pause music currently playing on the Echo Pop.","parameters":{"type":"object","properties":{},"required":[]}},
    {"name":"play_music","description":"Search Music Assistant and play a named song, artist, station, album, or playlist on the Echo Pop.","parameters":{"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}},
    {"name":"play_quran_surah","description":"Search Music Assistant for and play a Quran recitation of the named surah on the Echo Pop. Use this for Quran or surah requests, not general music.","parameters":{"type":"object","properties":{"surah":{"type":"string"},"reciter":{"type":"string"}},"required":["surah"]}},
    {"name":"skip_song","description":"Skip forward to the next song on the Echo Pop.","parameters":{"type":"object","properties":{},"required":[]}},
    {"name":"previous_song","description":"Go back to the previous song on the Echo Pop.","parameters":{"type":"object","properties":{},"required":[]}},
    {"name":"get_weather","description":"Get current weather or today or tomorrow's forecast for home or a named place that has a Home Assistant weather entity.","parameters":{"type":"object","properties":{"location":{"type":"string"},"period":{"type":"string","enum":["current","today","tomorrow"]}},"required":["location","period"]}},
    {"name":"shopping_list","description":"Add, remove, or show items on the exposed shopping list.","parameters":{"type":"object","properties":{"action":{"type":"string","enum":["add","remove","show"]},"item":{"type":"string"}},"required":["action","item"]}},
    {"name":"add_note","description":"Save a note in the exposed Notes to-do list.","parameters":{"type":"object","properties":{"text":{"type":"string"}},"required":["text"]}},
    {"name":"set_reminder","description":"Save a reminder task and the date or time the user said in the exposed Notes to-do list.","parameters":{"type":"object","properties":{"task":{"type":"string"},"when":{"type":"string"}},"required":["task","when"]}},
]
ALLOWED = frozenset(tool["name"] for tool in TOOLS)


def choose_music_result(response):
    """Prefer a matching track, then radio, playlist, album, or artist."""
    results = music_results(response)
    return results[0] if results else None


def music_results(response):
    """Flatten playable Music Assistant search results without inventing IDs."""
    if not isinstance(response, dict):
        return []
    results, seen = [], set()
    for key in ("tracks", "radio", "playlists", "albums", "artists"):
        for item in response.get(key, []):
            if not isinstance(item, dict) or not item.get("uri") or not item.get("media_type"):
                continue
            if item["uri"] in seen:
                continue
            seen.add(item["uri"])
            results.append(item)
    return results


def shopping_add(text):
    """Keep the user's item verbatim, including words outside the model vocabulary."""
    match = re.fullmatch(
        r"\s*(?:please\s+)?(?:add|put)\s+(.+?)\s+(?:to|on|onto)\s+"
        r"(?:(?:my|the|our)\s+)?(?:shopping|grocery)\s+list(?:\s+please)?[.!?]*\s*",
        text, re.I,
    )
    if match:
        item = match[1].strip()
        if item and not re.search(r"\b(?:and then|shopping list|then play)\b", item, re.I):
            return item
    return None


def parse_surah_request(text):
    """Recognize direct play/recite requests for an explicitly named Surah."""
    # Assist transcripts can collapse “play Surah Mulk” into one token. This
    # is an exact transcript alias, rather than a broad fuzzy match that could
    # turn unrelated speech into a playback command.
    text = re.sub(r"^(\s*(?:please\s+)?)plays\b", r"\1play", text, flags=re.I)
    # Only repair clipped play verbs immediately before a chapter marker.
    text = re.sub(r"^\s*(?:le|lay|pley|plea)[ ,]+(?=sura(?:h|t)?\s+)", "play ", text, flags=re.I)
    compact = re.sub(r"[^a-z0-9]", "", text.casefold())
    if compact in {
        "blesuramulk", "blesuramulik", "lesuramulka",
        "playsuramulk", "playsurahmulk", "playsurabulq", "surahmulk",
        "surabulq",
    }:
        return {"surah": "Al Mulk", "reciter": None}
    # Tiny ASR models commonly merge “play Surah” into a single word. Keep
    # this exact, conservative repair ahead of the parser so a misheard verb
    # does not turn into a bogus Music Assistant search query.
    text = re.sub(r"^\s*pleasura\b", "play surah", text, count=1, flags=re.IGNORECASE)
    text = re.sub(
        r"^\s*(?:play\s+)?sir\s+(?:al\s*)?m[ou]l[ck]\b",
        "play surah al Mulk", text, count=1, flags=re.IGNORECASE,
    )
    text = re.sub(r"^\s*pleasure\s+(?=(?:al[- ]*)?mulk\b)", "play surah ", text, flags=re.I)
    short_surah = re.fullmatch(
        r"\s*(?:please\s+)?(?:play|recite|listen\s+to|put\s+on|start)\s+(?:the\s+)?(?:(?:surah|sura|surat)\s+)?(?:al[-\s]*)?(mulk|yusuf)\s*[.!?]*\s*",
        text, flags=re.IGNORECASE,
    )
    if short_surah:
        name = {"mulk": "Al Mulk", "yusuf": "Yusuf"}[short_surah.group(1).casefold()]
        return {"surah": name, "reciter": None}
    match = re.search(
        r"\b(?:play|recite|listen\s+to|put\s+on|start)\b.*?\b(?:surah|surat|sura)\s+(.+?)\s*$",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    name = match.group(1).strip(" .,!?")
    reciter = None
    reciter_match = re.match(r"(.+?)\s+(?:by|from)\s+(.+)$", name, flags=re.IGNORECASE)
    if reciter_match:
        name, reciter = reciter_match.group(1).strip(), reciter_match.group(2).strip()
    # Only repair the ambiguous sounds after an explicit surah request.
    if re.fullmatch(r"(?:al[-\s]*)?[mw][iuo]l[kqc]", name, re.I):
        name = "Al Mulk"
    return {"surah": name, "reciter": reciter} if name else None


def unclear_list_item(text):
    """Ask before writing if the destination list was misheard."""
    match = re.fullmatch(
        r"\s*(?:please\s+)?(?:add|put)\s+(.+?)\s+(?:to|on|onto)\s+"
        r"(?:(?:my|the|our)\s+)?([\w-]+)\s+list(?:\s+please)?[.!?]*\s*",
        text, re.I,
    )
    if match and match[2].casefold() not in {"notes", "note", "shopping", "grocery"}:
        return shopping_add("add " + match[1] + " to shopping list")
