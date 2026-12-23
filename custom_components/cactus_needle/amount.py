import re


_SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_LEVELS = {word: i for i, word in enumerate(_SMALL)}
_LEVELS["one hundred"] = 100
for tens, word in enumerate(_TENS, 2):
    _LEVELS[word] = tens * 10
    for unit in range(1, 10):
        _LEVELS[f"{word} {_SMALL[unit]}"] = tens * 10 + unit


def brightness_amount(text):
    amount = re.sub(r"(?:\s*%| percent)$", "", text)
    if re.fullmatch(r"[0-9]{1,3}", amount):
        return int(amount)
    return _LEVELS.get(amount.replace("-", " "))
