"""
generator.py — Smart password combination engine.

Generates candidate passwords from personal profile tokens using:
  • Single tokens (original + cased variants)
  • Leet-speak substitutions
  • Reversed tokens
  • Pairwise & triple combos
  • Common suffix / prefix appends  (numbers, symbols, years)
  • DOB and phone-derived tokens
  • Separator-joined combos  (., _, -, @)
  • Pattern templates  (Name + DOB, Name + Mobile, etc.)
  • SSID-aware combos  (WiFi network name + personal tokens)
  • Priority scoring   (every candidate ranked by real-world likelihood)
  • Entropy filter     (low-entropy junk automatically discarded)

Returns:
    tuple[dict[str, int], dict[str, int]]
        candidates  – { password: best_score }
        contrib     – { pattern_label: candidate_count }
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Generator, List, Set, Tuple

from profile import PersonProfile

# ── Score tiers (higher = more likely to be the real password) ────────────────
S_CRITICAL = 100  # Name+BirthYear, Name+ExactDOB, Name+PhoneLast4
S_HIGH      =  80  # FirstLast, Name+Suffix@, VehicleNum, SSID+Name
S_MEDIUM    =  60  # Pet/Nickname+Date, Fav+Year, Leet(name), SSID+Year
S_LOW       =  40  # Generic pairwise combos, year sweeps
S_BASE      =  20  # Raw single tokens, reversed words, generic suffixes

# ── Pattern labels (shown in stats table) ─────────────────────────────────────
P_NAME_DOB       = "Name + DOB"
P_NAME_PHONE     = "Name + Phone"
P_NAME_YEAR      = "Name + Year"
P_FIRST_LAST     = "First + Last"
P_NAME_SUFFIX    = "Name + Suffix"
P_VEHICLE        = "Vehicle plate"
P_SSID_COMBO     = "SSID combo"
P_PET_DATE       = "Pet / Nickname + Date"
P_FAV_YEAR       = "Favourite + Year"
P_LEET           = "Leet-speak"
P_PAIRWISE       = "Pairwise combos"
P_PHONE_SLICE    = "Phone slices"
P_RAW            = "Raw tokens"
P_REVERSED       = "Reversed tokens"
P_SUFFIX_GENERIC = "Generic suffix"
P_COMMON         = "Common passwords"

# ── Shared constants ──────────────────────────────────────────────────────────
COMMON_SUFFIXES: List[str] = [
    "1", "12", "123", "1234", "12345", "123456",
    "0", "00", "000", "007",
    "786", "786786",
    "!", "@", "#", "$", "!@#",
    "1!", "1@", "1#",
    "@123", "#123", "@1234",
    "111", "222", "333", "444", "555", "666", "777", "888", "999",
    "1111", "2222", "9999",
]

COMMON_PREFIXES: List[str] = [
    "1", "0", "123", "@", "#", "!", "my", "the",
]

SEPARATORS: List[str] = ["", "_", ".", "-", "@"]

LEET_MAP: dict[str, str] = {
    "a": "@", "e": "3", "i": "1", "o": "0",
    "s": "$", "t": "7", "l": "1", "b": "8",
}

_MIN_LEN = 4
_MAX_LEN = 24


# ── Public API ────────────────────────────────────────────────────────────────

def generate(profile: PersonProfile) -> tuple[dict[str, int], dict[str, int]]:
    """
    Master generator.

    Returns
    -------
    candidates : dict[str, int]
        Every valid candidate mapped to its highest score.
    contrib : dict[str, int]
        Count of candidates per pattern label (for the stats table).
    """
    candidates: dict[str, int] = {}
    contrib:    dict[str, int] = {}

    def add(pw: str, score: int, pattern: str = P_RAW) -> None:
        if not pw:
            return
        if not (_MIN_LEN <= len(pw) <= _MAX_LEN):
            return
        if not _entropy_ok(pw):
            return
        # Keep the highest score if already seen
        if candidates.get(pw, -1) < score:
            candidates[pw] = score
        contrib[pattern] = contrib.get(pattern, 0) + 1

    word_tokens  = profile.tokens()
    date_tokens  = profile.date_tokens()
    phone_tokens = profile.phone_tokens()
    all_tokens   = list(dict.fromkeys(word_tokens + date_tokens + phone_tokens))

    # Pull individual parts used in high-value templates
    fn   = profile.first_name.strip()
    ln   = profile.last_name.strip()
    nn   = profile.nickname.strip()
    mob  = re.sub(r"\D", "", profile.mobile)
    ssid = profile.ssid.strip()

    dob_digits = re.sub(r"\D", "", profile.dob)
    if len(dob_digits) >= 8:
        dd, mm, yyyy = dob_digits[:2], dob_digits[2:4], dob_digits[4:8]
        yy = yyyy[2:]
    elif len(dob_digits) == 6:
        dd, mm = dob_digits[:2], dob_digits[2:4]
        yy = dob_digits[4:]
        yyyy = ("19" if int(yy) > 25 else "20") + yy
    else:
        dd = mm = yyyy = yy = ""

    birth_year = yyyy  # used for critical-score patterns

    # ── 1. Raw tokens with casing variants (BASE) ─────────────────────────────
    for t in all_tokens:
        for v in _case_variants(t):
            add(v, S_BASE, P_RAW)

    # ── 2. Leet-speak of word tokens (MEDIUM for names, BASE otherwise) ───────
    name_set = {x.lower() for x in [fn, ln, nn, profile.partner_name.strip()] if x}
    for t in word_tokens:
        leet = _leet(t)
        score = S_MEDIUM if t.lower() in name_set else S_BASE
        for v in _case_variants(leet):
            add(v, score, P_LEET)

    # ── 3. Reversed tokens (BASE) ─────────────────────────────────────────────
    for t in word_tokens:
        for v in _case_variants(t[::-1]):
            add(v, S_BASE, P_REVERSED)

    # ── 4. Generic suffix / prefix appends (BASE → S_HIGH for special) ────────
    for t in word_tokens:
        for v in _case_variants(t):
            for suf in COMMON_SUFFIXES:
                add(v + suf, S_BASE, P_SUFFIX_GENERIC)
            for pre in COMMON_PREFIXES:
                add(pre + v, S_BASE, P_SUFFIX_GENERIC)

    # ── 5. Year appends (LOW, CRITICAL if birth year) ──────────────────────────
    years = _extract_years(profile)
    for t in word_tokens:
        for v in _case_variants(t):
            for yr in years:
                score = S_CRITICAL if yr == birth_year else S_LOW
                add(v + yr,      score, P_NAME_YEAR)
                add(v + yr[-2:], score, P_NAME_YEAR)
                add(yr + v,      score, P_NAME_YEAR)

    # ── 6. Pairwise combos: word × word (LOW), word × date, word × phone ──────
    for pair in _pairs(word_tokens, word_tokens):
        for sep in SEPARATORS:
            combo = sep.join(pair)
            for v in _case_variants(combo):
                add(v, S_LOW, P_PAIRWISE)

    for w in word_tokens:
        for d in date_tokens:
            for sep in ("", "_", "."):
                for v in _case_variants(sep.join([w, d])):
                    add(v, S_LOW, P_PAIRWISE)

    for w in word_tokens:
        for p in phone_tokens:
            for v in _case_variants(w + p):
                add(v, S_LOW, P_PHONE_SLICE)
            for v in _case_variants(p + w):
                add(v, S_LOW, P_PHONE_SLICE)

    # ── 7. Name + DOB combos (CRITICAL) ──────────────────────────────────────
    name_parts = [x for x in [fn, ln, nn] if x]
    for n in name_parts:
        for d in date_tokens:
            for sep in ("", "_", "."):
                for v in _case_variants(sep.join([n, d])):
                    add(v, S_CRITICAL, P_NAME_DOB)
        for p in phone_tokens:
            score = S_CRITICAL if (mob and p in mob) else S_LOW
            for v in _case_variants(n + p):
                add(v, score, P_NAME_PHONE)
            for v in _case_variants(p + n):
                add(v, score, P_NAME_PHONE)

    # ── 8. Pet / nickname + date (MEDIUM) ─────────────────────────────────────
    pet_nick_parts = [x.strip() for x in profile.pet_names + [nn] if x.strip()]
    for pn in pet_nick_parts:
        for d in date_tokens:
            for sep in ("", "_"):
                for v in _case_variants(sep.join([pn, d])):
                    add(v, S_MEDIUM, P_PET_DATE)
        if yyyy:
            for v in _case_variants(pn + yyyy):
                add(v, S_MEDIUM, P_PET_DATE)

    # ── 9. Favourite + year (MEDIUM) ──────────────────────────────────────────
    fav_tokens = [
        profile.fav_color, profile.fav_sport, profile.fav_team,
        profile.fav_movie, profile.fav_artist, profile.fav_place,
    ]
    fav_tokens = [x.strip() for x in fav_tokens if x.strip()]
    for fv in fav_tokens:
        for yr in [birth_year, yyyy[-2:] if yyyy else "", "123", "786"]:
            if yr:
                for v in _case_variants(fv + yr):
                    add(v, S_MEDIUM, P_FAV_YEAR)

    # ── 10. First + Last combos (HIGH) ────────────────────────────────────────
    if fn and ln:
        for sep in ("", "_", ".", "-"):
            for v in _case_variants(sep.join([fn, ln])):
                add(v, S_HIGH, P_FIRST_LAST)
        for v in _case_variants(fn[0] + ln):
            add(v, S_HIGH, P_FIRST_LAST)
        for v in _case_variants(fn + ln[0]):
            add(v, S_HIGH, P_FIRST_LAST)
        if yyyy:
            for v in _case_variants(fn + ln + yyyy):
                add(v, S_HIGH, P_FIRST_LAST)
            for v in _case_variants(fn[0].upper() + ln.lower() + yyyy):
                add(v, S_HIGH, P_FIRST_LAST)
        if dd and mm:
            for v in _case_variants(fn[0] + ln + dd + mm):
                add(v, S_HIGH, P_FIRST_LAST)

    # ── 11. Name + special suffixes (HIGH) ────────────────────────────────────
    for n in name_parts:
        for v in _case_variants(n):
            add(v + "@" + yyyy,        S_HIGH, P_NAME_SUFFIX) if yyyy else None
            add(v + "_" + yyyy,        S_HIGH, P_NAME_SUFFIX) if yyyy else None
            add(v.lower() + "@" + dd + mm, S_HIGH, P_NAME_SUFFIX) if dd and mm else None
            add(v + mob[-4:],          S_HIGH, P_NAME_SUFFIX) if mob else None
            add(v + "786",             S_HIGH, P_NAME_SUFFIX)
            add(v + "786786",          S_HIGH, P_NAME_SUFFIX)
            add(v + "@123",            S_HIGH, P_NAME_SUFFIX)
            add(v + "#123",            S_HIGH, P_NAME_SUFFIX)

    # ── 12. Vehicle plate (HIGH) ──────────────────────────────────────────────
    if profile.vehicle_number:
        vnum = re.sub(r"\s", "", profile.vehicle_number)
        for v in _case_variants(vnum):
            add(v,        S_HIGH, P_VEHICLE)
            add(v + "1",  S_HIGH, P_VEHICLE)
            add(v + "786", S_HIGH, P_VEHICLE)
        if fn:
            add(fn + vnum.upper(), S_HIGH, P_VEHICLE)

    # ── 13. SSID-aware combos (HIGH for exact SSID patterns) ──────────────────
    if ssid:
        ssid_variants = _case_variants(ssid)
        for sv in ssid_variants:
            # SSID alone with common suffixes
            for suf in ["123", "1234", "786", "@123", "!", "@", "1"]:
                add(sv + suf, S_HIGH, P_SSID_COMBO)
            # SSID + name
            for n in name_parts:
                for sep in ("", "_"):
                    for v in _case_variants(sep.join([sv, n])):
                        add(v, S_HIGH, P_SSID_COMBO)
                    for v in _case_variants(sep.join([n, sv])):
                        add(v, S_HIGH, P_SSID_COMBO)
            # SSID + year
            for yr in [birth_year, yyyy[-2:] if yyyy else ""]:
                if yr:
                    add(sv + yr,  S_MEDIUM, P_SSID_COMBO)
                    add(yr + sv,  S_MEDIUM, P_SSID_COMBO)
            # SSID + phone slices
            if mob:
                add(sv + mob[-4:], S_MEDIUM, P_SSID_COMBO)
                add(sv + mob[-6:], S_MEDIUM, P_SSID_COMBO)
            # SSID + DOB
            if dd and mm and yyyy:
                add(sv + dd + mm,      S_MEDIUM, P_SSID_COMBO)
                add(sv + dd + mm + yy, S_MEDIUM, P_SSID_COMBO)

    # ── 14. High-confidence pattern templates ─────────────────────────────────
    _critical_templates(fn, ln, nn, mob, dd, mm, yyyy, yy,
                        profile.vehicle_number, add)

    return candidates, contrib


# ── High-confidence hard-coded templates ─────────────────────────────────────

def _critical_templates(fn, ln, nn, mob, dd, mm, yyyy, yy, vehicle, add):
    """Explicitly enumerated highest-probability patterns."""
    for name in [x for x in [fn, nn] if x]:
        if dd and mm and yyyy:
            for v in _case_variants(name + dd + mm + yyyy):
                add(v, S_CRITICAL, P_NAME_DOB)
            for v in _case_variants(name + dd + mm + yy):
                add(v, S_CRITICAL, P_NAME_DOB)
        if dd and mm:
            for v in _case_variants(name + dd + mm):
                add(v, S_CRITICAL, P_NAME_DOB)
        if yyyy:
            for v in _case_variants(name + yyyy):
                add(v, S_CRITICAL, P_NAME_YEAR)
        if yy:
            for v in _case_variants(name + yy):
                add(v, S_CRITICAL, P_NAME_YEAR)
        if mob:
            for v in _case_variants(name + mob[-4:]):
                add(v, S_CRITICAL, P_NAME_PHONE)
            for v in _case_variants(name + mob[-6:]):
                add(v, S_HIGH,     P_NAME_PHONE)
        # Symbol suffixes on full Name+DOB
        if dd and mm and yyyy:
            base = name + dd + mm + yyyy
            add(base + "!",   S_CRITICAL, P_NAME_DOB)
            add(base + "@",   S_CRITICAL, P_NAME_DOB)
            add(base + "#",   S_CRITICAL, P_NAME_DOB)
            add(base + "123", S_CRITICAL, P_NAME_DOB)

    if mob:
        add(mob[-4:],  S_BASE,     P_PHONE_SLICE)
        add(mob[-6:],  S_BASE,     P_PHONE_SLICE)
        add(mob[-8:],  S_BASE,     P_PHONE_SLICE)
        add(mob,       S_LOW,      P_PHONE_SLICE)

    if vehicle:
        import re as _re
        vn = _re.sub(r"\s", "", vehicle)
        add(vn,             S_HIGH, P_VEHICLE)
        add(vn.upper(),     S_HIGH, P_VEHICLE)
        add(vn.upper() + "1", S_HIGH, P_VEHICLE)


# ── Helpers ─────────────────────────────────────────────────────────────────

def _entropy_ok(pw: str) -> bool:
    """
    Return False if the candidate is obvious low-effort junk.
    Uses Shannon entropy: anything < 0.6 bits/char is discarded.
    This catches 'aaaa', '1111', '!!!!', etc. while keeping '1234', 'pass1'.
    """
    if not pw:
        return False
    counts = Counter(pw.lower())
    n = len(pw)
    h = -sum((c / n) * math.log2(c / n) for c in counts.values())
    return h >= 0.6


def _case_variants(token: str) -> List[str]:
    if not token:
        return []
    variants = [
        token,
        token.lower(),
        token.upper(),
        token.capitalize(),
        token.title(),
    ]
    if len(token) > 1:
        variants.append(token[0].lower() + token[1:].capitalize())
    return list(dict.fromkeys(v for v in variants if v))


def _leet(token: str) -> str:
    return "".join(LEET_MAP.get(c.lower(), c) for c in token)


def _pairs(a: List[str], b: List[str]) -> Generator[tuple, None, None]:
    seen_pairs: Set[tuple] = set()
    for x in a:
        for y in b:
            if x == y:
                continue
            key = (x.lower(), y.lower())
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            yield (x, y)


def _extract_years(profile: PersonProfile) -> List[str]:
    years: List[str] = []
    for raw in [profile.dob, profile.anniversary]:
        digits = re.sub(r"\D", "", raw)
        if len(digits) >= 8:
            years.append(digits[4:8])
        elif len(digits) == 6:
            yy = digits[4:]
            years.append(("19" if int(yy) > 25 else "20") + yy)
    for yr in range(1970, 2012):
        years.append(str(yr))
    return list(dict.fromkeys(years))

