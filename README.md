# WiFi Password Predictor — Personal Edition

A sophisticated, fast wordlist generator that builds highly targeted password candidates
from a target person's known personal details.

---

## Features

| Feature | Details |
|---|---|
| **Personal Profile Builder** | Interactive form covering 25+ personal fields |
| **Smart Combinations** | Name + DOB, Name + Mobile, Favorites + Year, etc. |
| **Leet-speak** | Automatic `a→@  e→3  i→1  o→0  s→$` substitutions |
| **Casing variants** | lower / UPPER / Title / CamelCase |
| **Phone slices** | Last 4, last 6, last 8 digits of every number |
| **Date expansion** | DD, MM, YYYY, DDMM, MMYYYY, DDMMYYYY, reversed, etc. |
| **Suffix / Prefix append** | 123, @, !, #, 786, 007, years, symbols |
| **Separator combos** | `_`  `.`  `-`  `@`  (no separator) |
| **Parallel processing** | Multi-process generation using all CPU cores |
| **Buffered I/O** | Chunked 1 MB-buffered write — handles millions of lines |
| **Profile save/load** | Persist profiles to JSON for re-use |
| **Rich terminal UI** | Progress bars, tables, coloured panels |

---

## Installation

```bash
pip install -r requirements.txt
```

---

## Usage

### Interactive mode (recommended)
```bash
python main.py
```

### Load a saved profile
```bash
python main.py --load profile.json
```

### Custom output file and length filter
```bash
python main.py --output custom_list.txt --min-len 6 --max-len 16
```

### Control worker count
```bash
python main.py --workers 4
```

---

## Personal Profile Fields

```
Identity          : First name, Last name, Nickname, Social handle
Dates             : Date of birth, Anniversary
Contact           : Primary mobile, Alternate mobiles
Relationships     : Partner, Father, Mother, Children, Pets
Favourites        : Colour, Food, Sport, Team, Movie, Song, Artist, Place, Animal, Lucky number
Places            : School, College, Hometown, Current city
Vehicle           : Registration number, Model
Custom keywords   : Any freeform words
```

---

## Output

The generated wordlist is saved to `wordlist.txt` (or your chosen path).
Each line contains one candidate password.  The list is:

- Deduplicated
- Sorted by length then alphabetically
- Filtered to the specified min / max length range

---

## Project Structure

```
wifi-password-prediction/
├── main.py          ← CLI entry point + interactive profile builder
├── profile.py       ← PersonProfile dataclass + JSON persistence
├── generator.py     ← All combination / mutation logic
├── engine.py        ← Parallel processing + file I/O + progress reporting
└── requirements.txt
```

---

> **Disclaimer:** This tool is intended for educational purposes and authorised
> penetration testing only.  Do not use it against networks you do not own or
> have explicit permission to test.
