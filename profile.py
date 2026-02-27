"""
profile.py — Personal profile data model.
Holds all personal details about the target individual.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional
import json, os, re


@dataclass
class PersonProfile:
    # ── Identity ──────────────────────────────────────────────
    first_name:        str = ""
    last_name:         str = ""
    nickname:          str = ""
    username:          str = ""         # e.g. social-media handle
    ssid:              str = ""         # target WiFi network name

    # ── Dates ─────────────────────────────────────────────────
    dob:               str = ""         # DD/MM/YYYY  or  DDMMYYYY
    anniversary:       str = ""         # same format

    # ── Contact ───────────────────────────────────────────────
    mobile:            str = ""         # primary mobile
    mobile_alt:        List[str] = field(default_factory=list)   # extra numbers

    # ── Relationships ─────────────────────────────────────────
    partner_name:      str = ""
    father_name:       str = ""
    mother_name:       str = ""
    child_names:       List[str] = field(default_factory=list)
    pet_names:         List[str] = field(default_factory=list)

    # ── Favorites ─────────────────────────────────────────────
    fav_color:         str = ""
    fav_food:          str = ""
    fav_sport:         str = ""
    fav_team:          str = ""
    fav_movie:         str = ""
    fav_song:          str = ""
    fav_artist:        str = ""
    fav_place:         str = ""
    fav_animal:        str = ""
    fav_number:        str = ""

    # ── Places / Institutions ────────────────────────────────
    school:            str = ""
    college:           str = ""
    hometown:          str = ""
    current_city:      str = ""

    # ── Vehicle / Property ───────────────────────────────────
    vehicle_number:    str = ""
    vehicle_model:     str = ""

    # ── Free-form extras ─────────────────────────────────────
    custom_keywords:   List[str] = field(default_factory=list)

    # ─────────────────────────────────────────────────────────
    def tokens(self) -> List[str]:
        """Return every non-empty single-value string as a clean token."""
        scalars = [
            self.first_name, self.last_name, self.nickname, self.username,
            self.ssid,
            self.partner_name, self.father_name, self.mother_name,
            self.fav_color, self.fav_food, self.fav_sport, self.fav_team,
            self.fav_movie, self.fav_song, self.fav_artist, self.fav_place,
            self.fav_animal, self.fav_number,
            self.school, self.college, self.hometown, self.current_city,
            self.vehicle_number, self.vehicle_model,
        ]
        lists = (
            self.mobile_alt + self.child_names +
            self.pet_names + self.custom_keywords
        )
        raw = [s.strip() for s in (scalars + lists) if s and s.strip()]
        return list(dict.fromkeys(raw))  # deduplicated, order-preserved

    def date_tokens(self) -> List[str]:
        """Expand DOB and anniversary into multiple date-part strings."""
        out: List[str] = []
        for raw in [self.dob, self.anniversary]:
            out.extend(_expand_date(raw))
        return [t for t in out if t]

    def phone_tokens(self) -> List[str]:
        """Produce useful slices of every phone number."""
        numbers = [self.mobile] + self.mobile_alt
        out: List[str] = []
        for n in numbers:
            digits = re.sub(r"\D", "", n)
            if not digits:
                continue
            out.append(digits)          # full
            out.append(digits[-4:])     # last 4
            out.append(digits[-6:])     # last 6
            out.append(digits[-8:])     # last 8
            out.append(digits[:4])      # first 4
        return list(dict.fromkeys(out))

    # ── Persistence ──────────────────────────────────────────
    def save(self, path: str = "profile.json") -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.__dict__, f, indent=2)

    @classmethod
    def load(cls, path: str = "profile.json") -> "PersonProfile":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        p = cls()
        for k, v in data.items():
            if hasattr(p, k):
                setattr(p, k, v)
        return p


# ── Internal helpers ─────────────────────────────────────────

def _expand_date(raw: str) -> List[str]:
    """Given a date string, produce DD, MM, YYYY, DDMM, MMYYYY, etc."""
    if not raw:
        return []
    digits = re.sub(r"\D", "", raw)
    if len(digits) < 6:
        return [raw.strip()]
    # normalise to 8 digits (DDMMYYYY)
    if len(digits) == 6:
        # assume DDMMYY
        dd, mm, yy = digits[:2], digits[2:4], digits[4:]
        yyyy = ("19" if int(yy) > 25 else "20") + yy
    else:
        dd, mm, yyyy = digits[:2], digits[2:4], digits[4:8]

    yy = yyyy[2:]
    return [
        dd, mm, yyyy, yy,
        dd + mm,            # DDMM
        mm + yyyy,          # MMYYYY
        dd + mm + yyyy,     # DDMMYYYY
        dd + mm + yy,       # DDMMYY
        yyyy + mm + dd,     # YYYYMMDD
        mm + dd + yyyy,     # MMDDYYYY  (US style)
        dd + yyyy,          # DDYYYY
    ]
