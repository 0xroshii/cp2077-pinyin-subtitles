"""How a line is pronounced: characters with several readings, 得 and 地, tone changes, erhua."""
from __future__ import annotations

from readings import fix_readings

TONES = {c: t for t, row in enumerate(("āēīōūǖ", "áéíóúǘ", "ǎěǐǒǔǚ", "àèìòùǜ"), 1) for c in row}
FULL_ER = ("女儿", "孤儿", "婴儿", "胎儿", "幼儿", "少儿", "育儿", "健儿", "男儿")
DE_WORDS = ("难得", "不得", "获得", "取得", "赢得", "所得", "心得", "没得", "夺得", "应得", "求得")
DE2_WORDS = ("得到", "得救", "得了", "得知", "得以", "得分", "得意", "得手", "得逞", "得罪", "得出",
             "得体", "得力", "得当", "得失", "得奖")
# A lone 得 after one of these (or at the start of a clause) is děi, "must"
MUST_AFTER = set("我你您他她它咱们还也就又总都可须定许来去谁")
DEGREE_AFTER = ("很", "太", "真", "更", "这么", "那么", "像", "不", "多", "好", "挺")
PERCEIVE = ("听", "看", "找", "办", "做", "想", "见", "拿")
ORDINAL_BEFORE = set("第十〇零一二三四五六七八九")
ORDINAL_AFTER = set("十〇零二三四五六七八九月号楼")
YI_SPOKEN = set("同任每某这那下上另再哪")


def tone(syllable: str) -> int:
    return next((TONES[c] for c in syllable if c in TONES), 0)


def pronounce(tokens: list[str], syllables: list[str]) -> list[list[str]]:
    """Correct the dictionary readings of the words in a run of pure Hanzi; one list per word."""
    run = "".join(tokens)
    position = 0
    for number, token in enumerate(tokens):
        previous = tokens[number - 1] if number else ""
        following = tokens[number + 1] if number + 1 < len(tokens) else ""
        _fix_particles(token, previous, following, syllables, position)
        position += len(token)
    fix_readings(run, syllables)
    original = list(syllables)
    position = 0
    words = []
    for token in tokens:
        for i, char in enumerate(token):
            if char in "一不":
                _sandhi(run, position + i, token, i, original, syllables)
        word = syllables[position:position + len(token)]
        if len(token) > 1 and token[-1] == "儿" and not token.endswith(FULL_ER):
            word[-1] = "r"
        words.append(word)
        position += len(token)
    return words


def _fix_particles(token, previous, following, syllables, at) -> None:
    if token == "得":
        must = (not previous or previous[-1] in MUST_AFTER) and not following.startswith(DEGREE_AFTER)
        syllables[at] = "děi" if must else "de"
    elif token == "得到" and previous[-1:] in PERCEIVE:
        syllables[at] = "de"  # 听得到, "can hear"
    elif token == "地" and previous and following:
        syllables[at] = "de"
    elif token == "长":
        syllables[at] = "cháng"
    elif token == "教":
        syllables[at] = "jiāo"
    elif len(token) == 2 and token[0] == "得" and token not in DE2_WORDS:
        syllables[at] = "děi"
    elif len(token) >= 2 and "得" in token[1:] and syllables[at + token.index("得", 1)] == "dé":
        place = token.index("得", 1)
        # 停得, 撑得住, 用得上: complement particle after a verb
        if token not in DE_WORDS and len(token) <= 3 and token[0] != "得":
            syllables[at + place] = "de"
    for i, char in enumerate(token):
        if char == "嗯":  # pypinyin gives ń, which is not one of the 25 tone vowels
            syllables[at + i] = "en"


def _sandhi(run, i, token, inside, original, syllables) -> None:
    before = run[i - 1] if i else ""
    after = run[i + 1] if i + 1 < len(run) else ""
    char = run[i]
    if before and before == after and before not in ORDINAL_BEFORE:
        syllables[i] = "yi" if char == "一" else "bu"  # 看一看, 是不是
    elif char == "不":
        if original[i] in ("bù", "bú"):
            syllables[i] = "bú" if after and tone(original[i + 1]) == 4 else "bù"
    elif original[i] in ("yī", "yí", "yì"):
        ends_word = inside == len(token) - 1 and inside > 0 and token[0] not in YI_SPOKEN
        if not after or ends_word or before in ORDINAL_BEFORE or after in ORDINAL_AFTER:
            syllables[i] = "yī"
        else:
            syllables[i] = "yí" if after == "个" or tone(original[i + 1]) == 4 else "yì"
