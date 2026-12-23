"""Rank catalog results and exposed room controls without executing guesses."""

from dataclasses import dataclass
from difflib import SequenceMatcher
import re
import unicodedata


def words(text):
    s = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(
        re.findall(r"[^\W_]+", "".join(c for c in s if not unicodedata.combining(c)))
    )


def sound(s):
    s = s.replace("ph", "f").replace("kh", "k").replace("ck", "k")
    s = re.sub("[qc]", "k", s).replace("z", "s")
    return re.sub(r"(.)\1+", r"\1", s.rstrip("h"))


def similarity(a, b):
    if not a or not b:
        return 0
    if a == b:
        return 1
    a, b = a.replace(" ", ""), b.replace(" ", "")
    if min(len(a), len(b)) < 4 or max(len(a), len(b)) > 120:
        return 0

    def ratio(x, y):
        return SequenceMatcher(None, x, y).ratio()

    x, y = sound(a), sound(b)

    def consonants(t):
        return re.sub("[aeiou]", "", t)

    return min(
        0.98,
        max(
            0.94 * ratio(a, b),
            0.8 * ratio(x, y) + 0.2 * ratio(consonants(x), consonants(y)),
        ),
    )


def title(item):
    name = item.get("name") or ""
    short = re.sub(r"^\s*\d{1,4}\s*[-.:]\s*", "", name)
    short = re.split(r"\s+[\[(]|\s+(?:سورة|سوره)\s", short)[0]
    return short.strip() or name


def rank_music(query, items):
    q = words(query)
    ranked = {}
    for item in items:
        if not item.get("uri") or not item.get("media_type") or not item.get("name"):
            continue
        names = {words(item["name"]), words(title(item))}
        score = max(
            max(
                similarity(q, n),
                similarity(q.removeprefix("al "), n.removeprefix("al ")),
            )
            for n in names
        )
        if score >= 0.68 and score > ranked.get(item["uri"], (0,))[0]:
            ranked[item["uri"]] = (score, item)
    return sorted(ranked.values(), key=lambda x: x[0], reverse=True)


@dataclass
class Choice:
    kind: str
    items: list
    prompt: str


def question(kind, items):
    items = items[:4]
    if len(items) == 1:
        prompt = "Did you mean " + items[0]["label"] + "?"
    else:
        prompt = (
            "Which one? "
            + ". ".join(f"{i}, {r['label']}" for i, r in enumerate(items, 1))
            + "?"
        )
    return Choice(kind, items, prompt)


def answer(text, choices):
    q = words(text).removeprefix("the ").removesuffix(" please")
    if q in {"yes", "yeah", "correct", "do it"}:
        return choices[0] if len(choices) == 1 else None
    if q in {"no", "cancel", "stop", "never mind", "none", ""}:
        return None
    for i, (num, ord_) in enumerate(
        zip("one two three four".split(), "first second third fourth".split())
    ):
        if q.removeprefix("number ").removesuffix(" one") in (
            str(i + 1),
            num,
            ord_,
        ) and i < len(choices):
            return choices[i]
    found = [r for r in choices if q in r.get("aliases", ()) or q == words(r["label"])]
    return found[0] if len(found) == 1 else None


def device_request(text):
    s = words(text).removeprefix("please ").removesuffix(" please")
    match = re.fullmatch(
        r"(open|opened|close|closed|shut|turn on|turn off|switch on|switch off|switch|turn|toggle) (?:the )?(.+)",
        s,
    )
    if not match:
        return None
    verb, target = match.groups()
    if verb in ("turn", "switch"):
        target, _, verb = target.rpartition(" ")
        if verb not in ("on", "off") or not target:
            return None
    action = (
        "toggle"
        if verb == "toggle"
        else ("on" if verb in ("open", "opened") or verb.endswith("on") else "off")
    )
    return (action, target) if target else None


def rank_devices(target, devices):
    if set(target.split()) & {
        "all",
        "every",
        "everything",
        "and",
        "except",
        "not",
        "or",
        "then",
    }:
        return []
    found = []
    for row in devices:
        names = row["aliases"]
        area = row["area"]
        room_only = target == area and bool(area)
        if room_only:
            score = 0.8
        elif target in names:
            score = 1
        else:
            if area and target.startswith(area + " "):
                tail = target[len(area) + 1 :]
                if (
                    tail in ("light", "fan", "switch", "blind", "curtain", "shade")
                    and tail != row["noun"]
                ):
                    continue
            score = max((similarity(target, n) for n in names), default=0)
        if score >= 0.73:
            found.append((score, row))
    return sorted(found, key=lambda pair: pair[0], reverse=True)


def media_choice(ranked):
    if not ranked:
        return None
    top = ranked[0][0]
    choices = []
    for score, item in ranked:
        if score < top - 0.10:
            break
        name = title(item)
        aliases = {words(name), words(name).removeprefix("al ")}
        if len(ranked) > 1 and ranked[1][0] >= top - 0.10:
            artists = item.get("artists") or []
            if artists and isinstance(artists[0], dict):
                name += " by " + artists[0].get("name", "").split(" - ")[0]
        choices.append(dict(item, label="play " + name, aliases=aliases))
    if len(choices) == 1 and top >= 0.94:
        return choices[0]
    return question("music", choices)


async def library_match(hass, entry_id, context, query):
    items = []
    for kind in ("track", "playlist", "album", "artist", "radio"):
        for offset in range(0, 5000, 500):
            result = await hass.services.async_call(
                "music_assistant",
                "get_library",
                {
                    "config_entry_id": entry_id,
                    "media_type": kind,
                    "limit": 500,
                    "offset": offset,
                },
                blocking=True,
                return_response=True,
                context=context,
            )
            page = result.get("items", [])
            items.extend(page)
            if len(page) < 500:
                break
    ranked = await hass.async_add_executor_job(rank_music, query, items)
    return media_choice(ranked)


def fused_title(phrase):
    """A clipped or joined play prefix is a hint for confirmation only."""
    match = re.fullmatch(r"(?:play|pley|pla|lay|la)([a-z]{5,48})", phrase.casefold())
    return match[1] if match else None
