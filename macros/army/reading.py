"""What the text on the screen says in Build an Army!: prompts, the troops' labels and
the game's messages. Pure: it gets text boxes and the size of the frame, nothing else.

The misreadings allowed for here were all seen in the recording (docs/PLATOONER.md).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from functools import lru_cache

from ..ocr import TextBox

TROOPS = {"medevac": "Medevac", "titan": "Titan", "atlas": "Atlas Walker"}

# where the troops' labels can be (normalised): not the paid buttons at the right, the
# game's own buttons at the left, or anything below the character
LABEL_ZONE = (0.13, 0.036, 0.80, 0.62)
# the players on the boards behind the stands are written half as big (this Mac: names 0.018-0.035 of the
# height, the boards 0.007-0.016)
NAME_H, LINE_H = 0.0165, 0.015
NAME_W = 0.26                       # wider than any name: the game's own line across the middle, badly read (0.32)
_NOT_A_LABEL = re.compile(r"p[uüú]r.{0,2}[hn].?[aseo]{1,2}d|p[uüú]rch|rolled|troop|added|index|your ?arm|offline|march|speed|storm|auto|luck|"
                          r"^\W*(fight|rebirth|teleport|upgrades|build)\W*$|pack|bundle|robux|off(er|line)|sale|"
                          r"^\W*n?ew\W{0,2}\w{0,3}[pdn]|b?ilities|\ban ?arm", re.I)       # (the "New Update!" sign, "Abilities")
_BOARD = re.compile(r"^\W*t\S?p\b|spent|distance|pl[ao]yed", re.I)       # the boards' titles, alone or run into a label
_PRICE = re.compile(r"^(?:\W*\w?\s?(?=[$§]))?[\-\s]*[$S5§][\s]?\d[\d.,]*\s?[A-Za-z]{0,3}[\s\-]*$")
_PRICE_AS_WORD = re.compile(r"^\W*(?:[A-Z]\s)?[$S5§][\dSIOGZAB.]{1,5}[KMBT]\W*$")       # "$15M" read "SISM", "$20T" read "O SZOT"
_ODDS = re.compile(r"\b[oO0]?[1IlT]\s?[il1]n\s?:?\d|^\W*1 ?in\b|^\W*[1IlTJ]\s?[il1][nh]\s+[GSOB\d][GSOB\d.]*\s?[KMBT]?\W*$", re.I)
# "1 in ..." and the price of the wanted troops, which say who it is when the name itself is covered (live, 2026-12-31),
# and what a version multiplies them by (the same for every troop seen)
_FACTS = {"medevac": (68.8e3, 15e6), "titan": (60e6, 3e12), "atlas": (51.1e6, 4e12)}
_TIMES = {"": (1, 1), "Gold": (8, 3), "Rainbow": (50, 10), "Inverted": (500, 50)}
_RARITY = ("common", "uncommon", "rare", "epic", "legendary", "mythic", "mythical", "godly", "secret", "divine",
           "exotic", "ancient", "celestial", "supreme", "limited", "event")


VARIANTS = ("Gold", "Golden", "Rainbow", "Frozen", "Inverted", "Shiny", "Diamond", "Omega", "Galaxy")


def variant_of(word: str) -> str:
    """The known version a word means, misread letters allowed, or ""."""
    w = word.lower()
    best = min(VARIANTS, key=lambda v: distance(w, v.lower()))
    return best if distance(w, best.lower()) <= (1 if len(best) < 6 else 2) else ""


def distance(a: str, b: str, limit: int = 3) -> int:
    """Letters to change, add or drop to get from a to b (more than ``limit``: limit + 1)."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
        if min(row) > limit:
            return limit + 1
    return min(row[-1], limit + 1)


@dataclass(frozen=True)
class Name:
    troop: str           # medevac | titan | atlas
    variant: str         # Gold, Rainbow, ... ("" when none of the known ones is in front)
    x: float             # centre of the name itself, normalised
    y: float
    stand: int | None = None    # -1 left, 0 middle, 1 right, as seen from Roll
    named: bool = False         # ...but some name can be read over that price
    guess: bool = False         # by its price alone: the name that shows on the way there decides


def _words(text: str):
    return [(m.group(), m.start(), m.end()) for m in re.finditer(r"[^\W\d_]+", text)]


def _is_troop(words, i: int):
    """The troop whose name starts at word i: (troop, words it takes, letters of a word
    glued in front of it), or None."""
    w = words[i][0].lower()
    if i + 1 < len(words):
        a, b = distance(w, "atlas", 2), distance(words[i + 1][0].lower(), "walker", 2)
        if a <= 2 and b <= 2 and a + b <= 3:
            return "atlas", 2, 0
    for troop in ("titan", "medevac"):
        if distance(w, troop, 1) <= 1:
            return troop, 1, 0
    if len(w) >= 10 and distance(w, "atlaswalker", 3) <= 3:
        return "atlas", 1, 0
    # the space before the name was lost ("GoldTitan"): a capital inside the word
    raw = words[i][0]
    for cut in (m.start() for m in re.finditer(r"(?<=[a-z])[A-Z]", raw)):
        rest = [(raw[cut:], 0, 0)] + list(words[i + 1:i + 2])
        got = _is_troop(rest, 0) if cut >= 3 else None
        if got:
            return got[0], got[1], cut
    # ...or none ("Goldtitan")
    for troop in ("titan", "medevac"):
        if w.endswith(troop) and len(w) >= len(troop) + 3:
            return troop, 1, len(w) - len(troop)
    return None


def _apart(text: str) -> str:
    """A wanted name with the next label glued on ("TitanRecruit"), set apart."""
    text = re.sub(r"([Mm]edeva[Cc])(?=[a-z]{0,4}y[eoa]d\b)", r"\1 ", text)           # ("MedevaCroyed": the board behind it)
    return re.sub(r"([Tt]itan|[Mm]edevac|[Ww]alker)(?=[A-Z])", r"\1 ", text)


def wanted_in(box: TextBox, W: float = 1.0, H: float = 1.0) -> list[Name]:
    """The wanted troops named in one line of text. Lines run together ("Orbital Mech Atlas
    Walker"), so the place is that of the name's own part of the line."""
    text = _apart(box.text)
    if _NOT_A_LABEL.search(text) and not re.search(r"storm|speed|march", text, re.I) or box.y1 - box.y0 < NAME_H * H:
        return []
    words, out, i, free = _words(text), [], 0, 0
    while i < len(words):
        got = _is_troop(words, i)
        if got is None:
            i += 1
            continue
        troop, n, cut = got
        start, end = words[i][1] + cut, words[i + n - 1][2]
        if not re.match(r"\s*!", text[end:]):                      # "Purchased Titan!" with its start unread
            front = [w for w, a, _b in words[free:i] if len(w) >= 3]
            if cut:
                front.append(words[i][0][:cut])
            version = variant_of(front[-1]) if front else ""
            if version:                                            # a label is centred with its version
                start = words[i][1] if cut else words[i - 1][1]
            mid = (start + end) / 2 / max(1, len(text))
            out.append(Name(troop, version, (box.x0 + mid * box.w) / W, box.cy / H))
        i += n
        free = i
    return out


# letters of other alphabets that look the same (read live: "$1.2\u0e3f", "TinG\u043eM\u043e")
_ALIKE = str.maketrans("\u043e\u041e\u041c\u043c\u0412\u0432\u0411\u0422\u0442\u0165\u041a\u0415\u0435\u0430\u0410\u0441\u0421\u0440\u0420\u041d\u0445\u0425\u0417\u0437\u0e3f",
                       "oOMMBBBTTTKEeaAcCpPHxX33B")
_ONES = str.maketrans("\u00ef\u00ee\u0129\u00ec\u0457\u0131", "111111")          # ("$\u0129.2B" is $1.2B)
_WHOLE_PRICE = re.compile(r"^[^\d$\u00a7]{0,4}[$\u00a7]?\s?([$\u00a7]\s?\d[\d.,:'\-]*\s?(?:Qa|Qi|S[xp]|[KMBT])?)"
                          r"(?:\W*|\W*\w?\W*(?:T\w{1,4}\W*)?P?l[aoe]?y\w*\W*)$")


def tidy(text: str) -> str:
    """A line with such letters put right, and a price without what ran into it ("$1.5B:Ployad", a board's title behind it)."""
    text = text.translate(_ALIKE)
    text = re.sub(r"(?<=[$\u00a7])\s?[Il|](?=\W?\s?[\dSTMBK])", "1", text)      # (live: "$IT", a Leviathan's $1T, six tilts in 100 rolls)
    m = _WHOLE_PRICE.match(text.translate(_ONES))
    return re.sub(r"(?<=\d)[:,'\-](?=\d)", ".", m[1]).replace("\u00a7", "$") if m else text


def _amount(text: str) -> float | None:
    """The number at the end of "- 1 in 60M -" or "$3T", misread digits allowed ("Tin GOM")."""
    m = re.search(r"([\dGSOIlZA][\dGSOoIlZA.]*)\s?(?:(K|M|B|T|Qa)[oO0]?)?\W*$", text.strip())        # ("45.1Mo": the dash after it)
    if not m:
        return None
    try:
        n = float(m[1].translate(str.maketrans("GSOoIlZA", "65001124")))
    except ValueError:
        return None
    return n * {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12, "Qa": 1e15}.get(m[2], 1)


_CASH = re.compile(r"^\W*(\d{1,3}(?:[.,]\d{1,2})?)\s?(K|M|B|T|Qa|Qi|Sx|Sp|Oc|No|Dc)\W*$")
_STEPS = ("K", "M", "B", "T", "Qa", "Qi", "Sx", "Sp", "Oc", "No", "Dc")
# Enough for any wanted troop: the dearest costs $200T. More than that, so that a lost dot ("2.89T" read "289T") can't pass.
CASH_NEEDED = 1e15


def cash(text: str) -> float | None:
    """The player's money ("289Sx"). None unless the number and its letters are both read whole."""
    text = re.sub(r"(?<=\d)\s?[5Ss$]\s?([xX\u00d7]|[pP])(?=\W*$)", lambda m: "Sp" if m[1] in "pP" else "Sx", text.strip().translate(_ALIKE))
    m = _CASH.match(text)                                # (live: "76.55x" is $76.5Sx. Nothing else ends in x or p)
    return float(m[1].replace(",", ".")) * 1000.0 ** (_STEPS.index(m[2]) + 1) if m else None


def little_cash(text: str) -> bool:
    """An amount read whole that may not buy a wanted troop."""
    c = cash(text)
    return c is not None and c < CASH_NEEDED


def _facts(odds: str, price: str) -> tuple:
    return (_amount(re.sub(r"^.*?[il1][nh](?![a-z])", "", odds, count=1, flags=re.I)), _amount(_bare(price)))


def _bare(price: str) -> str:
    return re.sub(r"^(?:\W*\w?\s?(?=[$§])|\W*[A-Z]\s(?=S))?[\-\s]*[$S5§]", "", price, count=1)


def by_price(price: str) -> tuple | None:
    """(troop, version) of the wanted troop with this price, its odds unread: likely, not certain."""
    p = _amount(_bare(price))
    return next(((troop, version) for troop, (_o, p1) in _FACTS.items() for version, (_ox, px) in _TIMES.items()
                 if p and abs(p / (p1 * px) - 1) < 0.012), None)


_TAKEN_FOR = {"4": "69", "3": "589", "5": "3689", "6": "4589", "8": "3569", "9": "34568", "1": "7", "7": "1", "0": "", "2": ""}


def price_of_other(price: str) -> bool:
    """A whole price that no wanted troop has in any version, nor one that is a digit or two misread away from it
    (live, "$6T" was an Atlas Walker's $4T). Count on it when it was read twice."""
    m = re.match(r"^[$]\s?(\d+(?:\.\d+)?)\s?([KMBT])$", price)
    if not m:
        return False
    for _o, p1 in _FACTS.values():
        for _ox, px in _TIMES.values():
            unit = "T" if p1 * px >= 1e12 else "M"
            own = f"{p1 * px / (1e12 if unit == 'T' else 1e6):g}"
            # (the letter can be misread too, B for M or T: "$3B")
            if (m[2] == unit or m[2] == "B") and len(own) == len(m[1]) and all(a == b or b in _TAKEN_FOR.get(a, "") for a, b in zip(own, m[1])):
                return False
    return True


def by_odds(odds: str) -> tuple | None:
    """(troop, version) of the wanted troop with these odds. Alone they don't prove it: its name has to be there too."""
    o = _facts(odds, "")[0]
    return next(((troop, version) for troop, (o1, _p) in _FACTS.items() for version, (ox, _px) in _TIMES.items()
                 if o and abs(o / (o1 * ox) - 1) < 0.012), None)


def other_odds(odds: str, guess: Name) -> bool:
    """Odds far from the guessed troop's own: another troop with the same price (live: a Gold Leviathan costs $3T too)."""
    o = _facts(odds, "")[0]
    if not o or guess.troop not in _FACTS or not re.search(r"\d\s?[KMBT][oO0]?\W*$", odds.strip()):
        return False
    own = _FACTS[guess.troop][0] * _TIMES.get(guess.variant, (1, 1))[0]
    times = o / own
    return times > 2.5 and abs(times / 10 - 1) > 0.05    # (smaller may be a digit lost, 8.8K for 68.8K; ten times a dot, 688K)


def misread_odds(odds: str, guess: Name) -> bool:
    """The guessed troop's own odds with a digit misread ("1 in 50M" for a Titan's 60M)."""
    m = re.search(r"([\dGSOoIlZA.]+)\s?([KMB])[oO0]?\W*$", odds.strip())
    own = _FACTS[guess.troop][0] * _TIMES.get(guess.variant, (1, 1))[0]
    unit, size = next((u, s) for u, s in (("B", 1e9), ("M", 1e6), ("K", 1e3)) if own >= s)
    said, real = (m[1].translate(str.maketrans("GSOoIlZA", "65001124")) if m else ""), f"{own / size:.3g}"
    return bool(m) and m[2] == unit and len(said) == len(real) and all(a == b or b in _TAKEN_FOR.get(a, "") for a, b in zip(real, said))


def not_wanted(odds: str, price: str) -> bool:
    """Some other troop's odds and price, whoever it is: both read, and neither is near any of a wanted one's.
    (One misread digit in one of them is not enough to rule a wanted troop out.)"""
    o, p = _facts(odds, price)
    if p and p < 100:                                    # its letter was not read ("$4" of "$4T"): no whole price is that small
        return False
    near = 0.012 if re.match(r"^[$]\d+(\.\d+)?[KMBT]$", price) else 0.05       # (a price read cleanly: odds of 570K are not 550K)
    return bool(o and p) and not any(abs(o / (o1 * ox) - 1) < near or abs(p / (p1 * px) - 1) < 0.05
                                     for o1, p1 in _FACTS.values() for ox, px in _TIMES.values())


def other_price(price: str) -> bool:
    """A price in thousands or billions: no wanted troop has one in any version (they cost millions or trillions)."""
    if _amount(_bare(price)) in (3e9, 4e9, 9e9, 12e9):   # ("$3T" with its letter misread)
        return False
    return bool(re.match(r"^\s?[\dSIOGZA][\dSIOGZA.,]*\s?[KB][\s\-]*$", _bare(price)))


def by_facts(odds: str, price: str) -> tuple | None:
    """(troop, version) of the wanted troop with these odds and this price. Both must fit."""
    o, p = _facts(odds, price)
    for troop, (o1, p1) in _FACTS.items():
        for version, (ox, px) in _TIMES.items():
            if o and p and abs(o / (o1 * ox) - 1) < 0.012 and abs(p / (p1 * px) - 1) < 0.012:
                return troop, version
    return None


def cut_off(name: str) -> bool:
    """A name of which only a part shows ("Gold uu", "Atlas'", "Gold Tit"): it could be a wanted one."""
    words = [w.lower() for w, _a, _b in _words(name)]
    if words and variant_of(words[0]):                   # (a version alone: the name after it is hidden)
        words = words[1:]
    rest = "".join(words)
    return len(rest) < 4 or any(rest in t.lower().replace(" ", "") and distance(rest, t.lower().replace(" ", "")) > 1
                                for t in TROOPS.values())


# every troop seen so far, without its version: a name that is none of these may be a wanted one badly read, and is
# looked at again. One the game adds later costs that second look, nothing else.
_SEEN = ("titan", "medevac", "atlaswalker", "dawnstar", "bulwark", "general", "leviathan", "teslatank", "railgunner", "stealthbomber",
         "orbitaluplink", "sovereign", "skyfortress", "gunner", "phantomtank", "flametank", "orbitalmech", "behemoth", "warden",
         "scrapper", "siegemortar", "warmech", "deathmachine", "seraph", "fighterjet", "juggernaut", "heavytank", "battletank",
         "rifleman", "breacher", "armoredcar", "commando", "recruit", "missilecarrier", "armoredtrain", "railguntank",
         "attackhelicopter", "fieldmedic", "heavy", "jettrooper", "exotrooper", "shieldbearer", "frosthowitzer", "heavygunship", "paratrooper", "hovercraft",
         "kestrel", "nightwatch", "lighttank", "halftrack", "sapper", "pyro", "skyguard", "officer", "patrolbuggy", "trooper",
         "sphowitzer", "rocketeer", "droneoperator", "flashtrooper", "arctrooper", "scout", "rockettruck", "flamethrower",
         "combatengineer")


def _find(t: str, s: str, limit: int) -> tuple | None:
    """The best place of t in s, at most ``limit`` letters wrong: (start, end). One pass over s, not one per place."""
    row = [(i, 0) for i in range(len(t) + 1)]            # (letters wrong, where in s it began)
    best = None
    for j, c in enumerate(s, 1):
        prev, row[0] = row[0], (0, j)
        for i, d in enumerate(t, 1):
            prev, row[i] = row[i], min((prev[0] + (c != d), prev[1]), (row[i][0] + 1, row[i][1]), (row[i - 1][0] + 1, row[i - 1][1]))
        if row[-1][0] <= limit and (best is None or row[-1][0] < best[0]):
            best = (row[-1][0], row[-1][1], j)
    return best and best[1:]


@lru_cache(maxsize=2000)                                 # (the same lines come up look after look)
def troops_in(text: str) -> int:
    """How many troops this line certainly names: two when labels have run together. None in a message ("... Seraph!")."""
    if _NOT_A_LABEL.search(text) or text.rstrip().endswith("!"):
        return 0
    s, n = "".join(w.lower() for w, _a, _b in _words(text)), 0
    for t in sorted(_SEEN, key=len, reverse=True):       # (Railgunner before Gunner)
        while len(s) >= len(t) - 2 and (at := _find(t, s, len(t) // 6)):
            s, n = s[:at[0]] + "|" + s[at[1]:], n + 1
    return n


def one_troop(text: str) -> bool:
    """One troop we know, not wanted, and hardly a letter more: not "Atlas Wallorbital Mech", two labels run together."""
    if troops_in(text) != 1 or _hints(text):
        return False
    words = [w.lower() for w, _a, _b in _words(text)]
    if len(words) > 1 and variant_of(words[0]):
        words = words[1:]
    s = "".join(words)
    t = next(t for t in sorted(_SEEN, key=len, reverse=True) if len(s) >= len(t) - 2 and _find(t, s, len(t) // 6))
    return len(s) - len(t) <= 4


def _hints(text: str) -> bool:
    """A wanted name's letters are in there, even if nothing tells it apart from its neighbours ("titanrecruit")."""
    letters = "".join(w.lower() for w, _a, _b in _words(text))
    return any(t in letters for t in ("titan", "medevac", "atlaswalker"))


def _run_in(text: str) -> list[str]:
    """Wanted troops whose letters are in a line, one misread, run into another name ("Medevatleavy Gunship")."""
    letters = "".join(w.lower() for w, _a, _b in _words(text))
    return [k for k, t in (("titan", "titan"), ("medevac", "medevac"), ("atlas", "atlaswalker")) if _find(t, letters, len(t) // 6)]


def _kind(text: str) -> str | None:
    """price | odds | rarity | name | None (nothing of a label)."""
    t = text.strip()
    if _PRICE.match(t) or _PRICE_AS_WORD.match(t):
        return "price"
    if _ODDS.search(t):
        return "odds"
    if _NOT_A_LABEL.search(t) or _BOARD.search(t) or _ROLL.match(t) or _BUY.match(t):
        return None
    letters = re.sub(r"[^a-z]", "", t.lower())
    if any(distance(letters, r, 1) <= 1 for r in _RARITY):
        return "rarity"
    # (no troop has a digit in its name: that is a price or a board's title run together)
    return "name" if len(letters) >= 4 and len(letters) >= 0.6 * len(t.replace(" ", "")) and not re.search(r"[\d$§]", t) else None


@dataclass
class Column:
    """One troop on its stand: the lines over it."""
    x: float
    y: float
    kinds: set = field(default_factory=set)
    names: list = field(default_factory=list)
    xs: list = field(default_factory=list)       # where each of the names is
    odds: list = field(default_factory=list)     # (text, x, y)
    price: list = field(default_factory=list)

    @property
    def whole(self) -> bool:
        return "name" in self.kinds and bool(self.kinds & {"price", "odds", "rarity"})


def columns(boxes: list[TextBox], W: float = 1.0, H: float = 1.0) -> list[Column]:
    """The labels in view, left to right."""
    x0, y0, x1, y1 = LABEL_ZONE
    cols: list[Column] = []
    for b in sorted(boxes, key=lambda b: b.cx):
        x, y = b.cx / W, b.cy / H
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            continue
        kind = _kind(b.text)
        if kind is None or b.y1 - b.y0 < (NAME_H if kind == "name" else LINE_H) * H or b.x1 - b.x0 > NAME_W * W:
            continue
        near = [c for c in cols if abs(c.x - x) < 0.045 and abs(c.y - y) < 0.09]
        c = min(near, key=lambda c: abs(c.x - x)) if near else None
        if c is None:
            c = Column(x, y)
            cols.append(c)
        c.kinds.add(kind)
        if kind in ("odds", "price"):
            getattr(c, kind).append((b.text, x, y))
        if kind == "name":
            c.names.append(b.text.strip())
            c.xs.append(x)
    return cols


def stand_names(boxes: list[TextBox], W: float = 1.0, H: float = 1.0) -> list[str]:
    """The names over the stands, left to right, by the size of their letters."""
    got = [b for b in boxes if 0.28 < b.cx / W < 0.76 and LABEL_ZONE[1] < b.cy / H < 0.50 and NAME_H < (b.y1 - b.y0) / H < 0.045
           and _kind(b.text) == "name"]
    return [b.text.strip() for b in sorted(got, key=lambda b: b.cx)]


def same_roll(a: list[str], b: list[str]) -> bool:
    """Are these the same troops, a few letters misread or a name missing?"""
    few, many = sorted((a, b), key=len)
    return sum(any(distance(x.lower(), y.lower()) <= max(2, len(x) // 3) for y in many) for x in few) * 2 >= max(1, len(few))


# The end of "Top Time Played", the board behind the right stand: "MedevaC/ayed". (Live: it counted as another troop's name
# next to the Medevac's, and its "Buy!" as that one's.)
_PLAYED = re.compile(r"[a-z]{0,4}y[eoa]d$")


def _beside(box: TextBox) -> list[float]:
    """Where the rest of a line is that has a wanted name in it ("Tesla Tank Titan"): x of each piece."""
    text = _apart(box.text)
    words, i, pieces, piece = _words(text), 0, [], []
    while i < len(words):
        got = _is_troop(words, i)
        if got:
            if got[2]:                                   # ("SniperTitan": what is glued in front of it)
                w, a, _b = words[i]
                piece.append((w[:got[2]], a, a + got[2]))
            if piece and variant_of(piece[-1][0]):       # (its version)
                piece.pop()
            pieces, piece, i = pieces + [piece], [], i + got[1]
        else:
            piece.append(words[i])
            i += 1
    n = max(1, len(text))
    return [box.x0 + (p[0][1] + p[-1][2]) / 2 / n * (box.x1 - box.x0) for p in pieces + [piece]
            if p and sum(len(w) for w, _a, _b in p) >= 4 and not _PLAYED.match("".join(w.lower() for w, _a, _b in p))]


def _rarity_in(text: str) -> bool:
    """A rarity run into the board behind it ("Mythicance", "TeMythiSice"), with no troop's name in the line."""
    letters = "".join(w.lower() for w, _a, _b in _words(text))
    return (len(letters) <= 14 and not troops_in(text) and not _hints(text)
            and any(_find(r, letters, len(r) // 6) for r in _RARITY if len(r) >= 6))


def rivals(boxes: list[TextBox], W: float = 1.0, H: float = 1.0) -> list[tuple]:
    """Where any other troop's name could be, however badly it was read: for whose "Buy!" it is, a doubtful
    name counts. (``columns`` leaves those out, since there they must not count as read.) As (x, y, clear, known):
    ``clear`` when it reads like a name, and not like a badly read line of some label, ``known`` when it is one."""
    x0, y0, x1, y1 = LABEL_ZONE
    zone = [b for b in boxes if x0 <= b.cx / W <= x1 and y0 <= b.cy / H <= y1 and b.y1 - b.y0 >= 0.0145 * H]
    of_a_label = [b for b in zone if _kind(b.text) == "price" or _ODDS.search(b.text) or _kind(b.text) == "rarity" or _rarity_in(b.text)]
    out = []
    for b in zone:
        t = b.text.strip()
        if b in of_a_label or _NOT_A_LABEL.search(t) or _ROLL.match(t) or _BUY.match(t):
            continue
        if wanted_in(b, W, H):
            out += [(x / W, b.cy / H, True, True) for x in _beside(b)]
            continue
        if b.x1 - b.x0 > NAME_W * W:                     # (after the wanted ones: three names can run into one line)
            continue
        left = re.sub(r"^\W*t\S?p\b|\bspent\b|\bdistance\b|\S*\s?pl[ao]yed|\bt[il1]me\b", " ", t, flags=re.I)
        if sum(len(w) for w, _a, _b in _words(left)) < 4:
            continue
        whole = left == t and b.y1 - b.y0 >= NAME_H * H and not re.search(r"\d", t)
        if whole or any(abs(o.cx - b.cx) < 0.045 * W and abs(o.cy - b.cy) < 0.09 * H for o in of_a_label):
            out.append((b.cx / W, b.cy / H, whole, troops_in(t) > 0))
    return out


@dataclass
class Look:
    """Everything one frame says."""
    roll: tuple | None = None       # (x, y) of the "Roll!" prompt
    buy: tuple | None = None        # (x, y) of the "Buy!" prompt
    button: tuple | None = None     # (x, y) of the words "Roll Troops" on the button
    board: tuple | None = None      # (x, y) of the "Top Distance" board, behind the middle stand
    slope: float | None = None      # the left board this much lower than the right one: 0 is seen straight on
    board_side: float | None = None  # about where the middle one is, from an outer one
    board_y: float | None = None   # height alone is enough to tilt when only one outer board shows
    wanted: list = field(default_factory=list)       # [Name]: wanted troops in view
    sure: set = field(default_factory=set)           # indexes into it: read with their price, odds or rarity
    columns: list = field(default_factory=list)
    rivals: list = field(default_factory=list)       # (x, y, clear, known) of whatever could be another troop's name
    known: int = 0                  # troops named in all the lines of names, also three run into one line
    likely: list = field(default_factory=list)       # [Name]: by their price alone, the rest covered
    settled: list = field(default_factory=list)      # x of each stand of which it is certain who is on it, or that nobody wanted is
    unclear: bool = False           # a wanted name is in there that was not told apart from its neighbours
    bought: dict = field(default_factory=dict)       # troop -> version, from a "Purchased ...!" message
    told: float | None = None       # height of the "You rolled a ...!" message, which covers a tall troop's name
    skip_no: tuple | None = None    # (x, y) of "No" in the game's "Skip troop?" window
    event: tuple | None = None      # (right end, height) of the title of the game's event window
    hud: bool = False               # the game's own screen shows
    marks: int = 0                  # how many of its own words are where they belong
    alert: str = ""                 # a kick, a warning, an "are you there"
    frame: object = None            # the capture.Frame it was read from, and when that was taken
    t: float = 0.0


_BOUGHT = re.compile(r"[pf][uüú]r\S{0,2}[hn]\S{0,2}[aseo]{1,2}d", re.I)
_ROLL = re.compile(r"^\W*(?:[eEＥ]\s)?\W*r[ou0][l1i|!]{1,3}[i1l!|]?\W*$", re.I)
_BUY = re.compile(r"^\W*(?:[e9]\W*)?(?:[bd8]uy|doy)[ad]?\W*$", re.I)     # (read live: Buya, Duy!, Buyd, EBuy!, 9 Doy.)
# ...and where: a window that talks about the game (a chat, a guide) is not the game
_HUD = ((r"\bfight\b", (.35, .0, .65, .2)), (r"auto:? ?o(ff|n)", (.55, .0, .8, .2)), (r"your ?army", (.3, .05, .7, .3)),
        (r"roll ?troops|^troops$", (.0, .0, 1., 1.)), (r"^rebirth$", (.0, .3, .2, .8)), (r"^teleport$", (.0, .3, .2, .8)),
        (r"^upgrades$", (.0, .3, .2, .8)), (r"build ?\(b\)|^build$", (.35, .8, .65, 1.)), (r"auto ?roll", (.3, .3, .7, .8)))
SURE_MARKS = 4                      # this many: certainly the game (nothing else is ever written down or saved)
# In the middle of the screen only: the chat is at the top left.
_ALERT = re.compile(r"disconnect|error code|you (have been|were|are being) kick|are you (still )?(there|here|playing)|captcha", re.I)
# ...these only in a sentence: a player on the boards behind the stands may be called "afk"
_ALERT_IN_WORDS = re.compile(r"kicked|\bafk\b|\bbanned\b|suspicious|cheat|exploit|auto.?click|\bmacro|verify you|warning", re.I)

_KICKED = re.compile(r"^\W*(kicked|warning|banned)\W*$", re.I)


# A Robux purchase window. The game's own "Purchased Titan!" must not look like one.
PURCHASE = (r"buy robux|robux and item|payment method|will be charged|terms of use|buy item|confirm purchase|"
            r"complete your purchase|\bpurchase\b(?!d)")


def _side(b: TextBox, others, W, H, word: str) -> bool:
    """Is ``word`` on the same line right beside b? ("Auto" Roll, Roll "Troops")"""
    return any(o is not b and abs(o.cy - b.cy) < 0.018 * H and min(abs(o.x0 - b.x1), abs(b.x0 - o.x1)) < 0.03 * W
               and re.search(word, o.text, re.I) for o in others)


def skip_window(said) -> tuple | None:
    """"Skip troop? Are you sure to skip this ...?" with Roll and No: the place of its No."""
    said = [(t, x, y) for t, x, y in said if 0.27 < x < 0.73 and 0.25 < y < 0.80]
    if any(re.search(r"robux|r\$|premium", t) for t, _x, _y in said):
        return None
    title = [y for t, _x, y in said if re.search(r"skip troop", t)]
    asks = [y for t, _x, y in said if re.search(r"sure to skip", t)]
    if not title or not asks or not title[0] < asks[0]:
        return None
    rolls = [(x, y) for t, x, y in said if re.fullmatch(r"\W*roll\W*", t) and y > asks[0]]
    return next(((x, y) for t, x, y in said if re.fullmatch(r"\W*no\W*", t) and y > asks[0]
                 and any(0.08 < x - rx < 0.30 and abs(y - ry) < 0.03 for rx, ry in rolls)), None)


def event_window(boxes, W, H) -> tuple | None:
    """The game's own "Christmas Event" window, which opens by itself when an event starts: (right end, height) of its
    title. Only with its PLAY button and the unit to earn, and nothing of Robux anywhere near."""
    said = [(b.text.strip().lower(), b) for b in boxes if 0.28 < b.cx / W < 0.75 and 0.20 < b.cy / H < 0.80]
    if any(re.search(r"robux|r\$|purchase|\bbuy\b", t) for t, _b in said):
        return None
    title = next((b for t, b in said if re.search(r"\bevent\W*$", t) and b.cy / H < 0.45 and b.y1 - b.y0 > 0.025 * H), None)
    if title is None or not any(re.fullmatch(r"\W*play\W*", t) and b.cy > title.cy for t, b in said):
        return None
    if not any(re.search(r"earn this|\d+ ?/ ?100 ?wins|guaranteed at", t) for t, _b in said):
        return None
    return title.x1 / W, title.cy / H


def read(boxes: list[TextBox], W: float = 1.0, H: float = 1.0) -> Look:
    lk = Look()
    boxes = [b if (t := tidy(b.text)) == b.text else replace(b, text=t) for b in boxes]
    at = lambda b: (b.cx / W, b.cy / H)                                                       # noqa: E731
    for b in boxes:
        x, y = at(b)
        t = b.text.strip()
        middle = 0.25 < x < 0.75
        if middle and 0.30 < y < 0.80:
            if lk.roll is None and _ROLL.match(t) and not _side(b, boxes, W, H, r"auto|àuto|tro+p|roops|r[oe]eps"):
                lk.roll = (x, y)
            elif lk.buy is None and _BUY.match(t):
                lk.buy = (x, y)
        if re.search(r"^\W*(p |r)?r?[aeou0]?[l1i]*\W*tro+p[s5]?\W*$|roll ?tr", t, re.I) and 0.05 < y < 0.95 and lk.button is None:
            lk.button = (x, y)
        if lk.board is None and re.search(r"\bt[oe]p dis", t, re.I):
            lk.board = (x, y)
        said = _BOUGHT.search(t) if y < 0.30 else None
        if said:
            words = _words(t[said.end():])
            for i in range(len(words)):
                got = _is_troop(words, i)
                if got:
                    # (here nothing else stands in front of the name: a version not known yet counts)
                    front = words[i - 1][0] if i else ""
                    lk.bought[got[0]] = variant_of(front) or (front.capitalize() if len(front) >= 4 else "")
                    break
        if middle and 0.25 < y < 0.75 and not lk.alert and (
                _ALERT.search(t) or (len(t.split()) >= 3 and _ALERT_IN_WORDS.search(t))):
            lk.alert = t
    if lk.roll and lk.buy:                 # never both in the game: one is something else
        lk.roll = lk.buy = None
    if not lk.alert:                       # a message over several lines, or one word as a title
        mid = [b for b in boxes if 0.25 < at(b)[0] < 0.75 and 0.25 < at(b)[1] < 0.75]
        whole = " ".join(b.text.strip() for b in sorted(mid, key=lambda b: (round(b.cy / H / 0.012), b.x0)))
        pairs = [f"{a.text.strip()} {b.text.strip()}" for a in mid for b in mid
                 if a is not b and 0 < b.cy - a.cy < 0.06 * H and abs(a.cx - b.cx) < 0.15 * W]
        for t in pairs:
            if len(t.split()) >= 3 and _ALERT_IN_WORDS.search(t) and not any("_" in w for w in t.split()):
                lk.alert = t
                break
    if not lk.alert:
        m = _ALERT.search(whole) or next((m for m in (_KICKED.match(b.text.strip()) for b in mid) if m), None)
        lk.alert = whole[max(0, m.start() - 20):m.end() + 40] if m and m.string is whole else m.group() if m else ""
    lk.marks = sum(any(re.search(p, b.text.strip(), re.I) and x0 <= b.cx / W <= x1 and y0 <= b.cy / H <= y1 for b in boxes)
                   for p, (x0, y0, x1, y1) in _HUD)
    lk.hud = lk.marks >= 2
    lk.told = next((at(b)[1] for b in boxes if re.search(r"\byou roll", b.text, re.I) and at(b)[1] < 0.35), None)
    lk.event = event_window(boxes, W, H)
    lk.skip_no = skip_window([(b.text.strip().lower(), *at(b)) for b in boxes])
    spent = next((at(b) for b in boxes if re.search(r"^\W*t\S?p\s?sp", b.text.strip(), re.I)), None)
    ends = [b for b in boxes if re.search(r"pl[ao]y.d\W*$", b.text.strip(), re.I)]
    played = at(max(ends, key=lambda b: bool(re.search("t[il1]me", b.text, re.I)))) if ends else None
    if lk.board is None and spent and played and spent[0] < played[0]:   # a label hides it: it is midway between the other two
        lk.board = ((spent[0] + played[0]) / 2, (spent[1] + played[1]) / 2 - 0.035)
    if spent and played and spent[0] < played[0]:
        lk.slope = spent[1] - played[1]
    titled = next((at(b) for b in boxes if re.search(r"\bt[oe]p dis", b.text, re.I)), None)
    if lk.slope is None and titled and (spent or played):        # one of them covered: by the middle one, which is taller
        lk.slope = 2 * (spent[1] - titled[1] - 0.035) if spent else 2 * (titled[1] + 0.035 - played[1])
    if lk.board:
        lk.board_y = lk.board[1]
    elif spent or played:
        lk.board_y = (spent or played)[1] - 0.035
        lk.board_side = spent[0] + 0.13 if spent else played[0] - 0.13
    lk.columns, lk.rivals = columns(boxes, W, H), rivals(boxes, W, H)
    x0, y0, x1, y1 = LABEL_ZONE
    for b in boxes:
        if x0 <= b.cx / W <= x1 and y0 <= b.cy / H <= y1:
            if b.y1 - b.y0 >= NAME_H * H:
                n = troops_in(b.text)
                lk.known += n
                if b.x1 - b.x0 < 0.15 * W and one_troop(b.text):
                    lk.settled.append(b.cx / W)
                lk.unclear |= bool(_run_in(b.text)) and not _NOT_A_LABEL.search(b.text) and not wanted_in(b, W, H)
            for n in wanted_in(b, W, H):
                if any(abs(c.x - n.x) < 0.05 and abs(c.y - n.y) < 0.09 and c.whole for c in lk.columns):
                    lk.sure.add(len(lk.wanted))
                lk.wanted.append(n)
    for c in lk.columns:                                 # a name that is covered: by its odds and price
        if any(abs(n.x - c.x) < 0.05 and abs(n.y - c.y) < 0.09 for n in lk.wanted):
            continue
        other = any(one_troop(n) for n in c.names)
        pairs = [(o, ox, oy, p) for o, ox, oy in c.odds for p, px, py in c.price if abs(px - ox) < 0.03 and 0 < py - oy < 0.045]
        who = None if other else next(((w, ox, oy) for o, ox, oy, p in pairs if (w := by_facts(o, p))), None)
        if who is None and not other:                    # its odds, under a line its name has run into
            who = next(((w, ox, oy) for o, ox, oy in c.odds if (w := by_odds(o)) and any(
                w[0] in _run_in(b.text) and b.x0 / W - 0.02 < ox < b.x1 / W + 0.02
                and 0 < oy - b.cy / H < 0.06 for b in boxes)), None)
        if who:
            (troop, version), ox, oy = who
            lk.sure.add(len(lk.wanted))
            lk.wanted.append(Name(troop, version, ox, oy - 0.025))
            c.kinds.add("facts")                         # (not in ``known``: its name may be counted there already)
        elif c.price and (all(not_wanted(o, p) or _facts(o, p)[0] is None and other_price(p) for o, _x, _y, p in pairs)
                          if pairs else not c.odds and all(other_price(p) for p, _x, _y in c.price)):
            c.kinds.add("other")
        elif c.price and not other:                      # (its odds unread, or read a little wrong)
            guess = next((Name(*w, x, y - 0.05, guess=True) for p, x, y in c.price[:1] if (w := by_price(p))), None)
            if guess and all(_facts(o, "")[0] is None or misread_odds(o, guess) for o, _x, _y in c.odds):
                # (is a name there to read, whatever it says? Then it is not covered: live, "Gold LevfathAffas Walker" over $3T)
                px, py = guess.x * W, (guess.y + 0.05) * H
                named = any(b.x0 - 0.01 * W < px < b.x1 + 0.01 * W and 0.03 * H < py - b.cy < 0.085 * H and b.y1 - b.y0 >= NAME_H * H
                            and _kind(b.text) == "name" for b in boxes)
                lk.likely.append(replace(guess, named=named))
        if "other" in c.kinds:
            if not any(abs(c.price[0][1] - x) < 0.065 for x in lk.settled):
                lk.settled.append(c.price[0][1])
    return lk
