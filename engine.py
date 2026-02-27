"""
engine.py — Fast processing engine.

Handles:
  • Parallel generation using ProcessPoolExecutor  (CPU-bound work)
  • Deduplication with max-score merge
  • Buffered batch file I/O
  • Common-password overlay  (top 250 passwords injected at high score)
  • Sort by likelihood score  (most probable candidates written first)
  • Progress tracking via rich.progress
  • Statistics + pattern contribution reporting
"""

from __future__ import annotations

import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Callable, List, Optional

from rich.console import Console
from rich.progress import (
    Progress, SpinnerColumn, BarColumn,
    TextColumn, TimeElapsedColumn, MofNCompleteColumn,
)
from rich.table import Table
from rich import box

from profile import PersonProfile
from generator import generate, P_COMMON, S_HIGH

console = Console()

# ── Common passwords to always include ───────────────────────────────────────
# Built dynamically: ~70 root words x numeric/symbol/leet/prefix combos ~ 20k


def _build_common_passwords() -> List[str]:  # noqa: C901
    """Expand ~70 curated roots with suffix/prefix/case/leet combos -> ~20k unique
    passwords.  Runs once at import time."""

    # ~70 high-value root words
    _ROOTS: List[str] = [
        # Universal / admin
        "password", "admin", "root", "user", "guest", "login",
        "master", "welcome", "pass", "test", "secret", "letmein",
        "default", "secure", "changeme",
        # English words commonly used as passwords
        "dragon", "monkey", "shadow", "sunshine", "princess",
        "iloveyou", "happy", "lucky", "love", "king", "hero", "star",
        # Indian male names
        "rahul", "rohit", "amit", "vijay", "deepak", "arjun",
        "akash", "nikhil", "aditya", "vishal", "ravi", "ankit",
        "sachin", "sanjay", "pradeep",
        # Indian female names
        "priya", "pooja", "neha", "kavya", "divya", "sneha",
        "ananya", "sunita",
        # Indian surnames
        "patel", "sharma", "kumar", "singh", "gupta",
        # Indian gods / religion
        "krishna", "ganesh", "shiva", "hanuman", "durga",
        # Indian cities
        "mumbai", "delhi", "bangalore",
        # Sports / IPL
        "kohli", "dhoni", "cricket",
        # Tech brands / social
        "samsung", "iphone", "android", "facebook", "instagram",
        # Wi-Fi / ISP
        "wifi", "internet", "airtel", "jio", "broadband",
    ]

    # Numeric suffixes
    _NUM: List[str] = [
        "1", "12", "123", "1234", "12345", "123456",
        "0", "00", "0000", "007", "786",
        "321", "4321", "2024", "2025", "2023", "9999", "1111",
    ]
    # Symbol / mixed suffixes
    _SYM: List[str] = [
        "@1", "@12", "@123", "@1234", "@12345",
        "@786", "@2024", "@2025",
        "!123", "!1234", "#123", "$123",
    ]
    # Word-style infix appended to root
    _INFIX: List[str] = [
        "_123", ".123", "!@#", "wifi", "home",
        "_786", "_2024", "_2025",
    ]
    _LEET = str.maketrans("aeios", "43105")

    seen: set[str] = set()
    out:  List[str] = []

    def _add(p: str) -> None:
        if p not in seen and 4 <= len(p) <= 32:
            seen.add(p)
            out.append(p)

    # Hardcoded specials (keyboard walks, digit runs, cultural, etc.)
    _ALWAYS = [
        # keyboard walks
        "qwerty", "qwertyuiop", "qwerty123", "qwerty1", "qwerty12",
        "qweasd", "qweasdzxc", "qazwsx", "1qaz2wsx", "1qaz@WSX",
        "zxcvbnm", "zxcvbn", "asdfgh", "asdfghjkl",
        "asdf123", "asdf1234", "asdfasdf", "mnbvcxz",
        "1q2w3e4r", "1q2w3e4r5t", "1q2w3e", "q1w2e3r4",
        "zaq12wsx", "qwe123", "asd123", "zxc123",
        "1234qwer", "qwer1234", "qwer@1234",
        "q1w2e3", "1a2b3c4d", "a1b2c3d4",
        "1234abcd", "abcd1234", "abcde12345", "qwqwqw", "123qwe",
        # pure digit sequences
        "0000", "1111", "2222", "3333", "4444", "5555",
        "6666", "7777", "8888", "9999",
        "00000", "11111", "22222", "99999",
        "000000", "111111", "222222", "666666", "777777", "888888", "999999",
        "0000000", "1111111", "9999999",
        "00000000", "11111111", "22222222", "33333333",
        "44444444", "55555555", "66666666", "77777777",
        "88888888", "99999999", "66666888",
        "0000000000", "1111111111", "9999999999",
        "8888888888", "7777777777",
        "123456", "1234567", "12345678", "123456789", "1234567890",
        "12345", "1234", "123", "12321", "123321", "123123",
        "112233", "123654", "321321", "456456", "789789",
        "147258", "147258369", "159357", "258369",
        "9876543210", "987654321", "654321", "4321",
        "1234512345", "12344321", "11223344", "121212",
        "2580", "2468", "1357", "0987654321",
        "qqww1122", "123123123", "111222333", "000111", "555666",
        # years standalone
        "2019", "2020", "2021", "2022", "2023", "2024", "2025",
        # leet / symbol specials
        "p@ssw0rd", "p@ssword", "pa$$word", "pa$$w0rd",
        "P@ssw0rd", "P@ssword1", "P@ssword123", "Pa$$word",
        "Pass@1234", "Pass@123", "pass@123", "pass@1234",
        "@dmin", "@dmin123", "@dmin1234",
        "r00t", "t00r", "r00tme",
        # admin/login patterns
        "abc@123", "abc@1234", "Abc@123", "ABC@123",
        "Admin@123", "Admin@1234", "Admin@12345", "admin@123",
        "admin@1234", "admin123", "admin1234", "admin@123456",
        "Admin123", "ADMIN123",
        "Test@123", "test@123", "test@1234", "User@123", "user@123",
        "login@123", "Login@123", "Welcome@1", "Welcome123",
        "welcome1", "welcome@123",
        "1qaz@WSX", "@WSX1qaz",
        "Hello@123", "hello@123", "Hello123",
        "root@123", "superuser",
        # Indian cultural
        "786", "786786", "786123", "786@786",
        "jaihind", "vandemataramm", "bleedblue",
        "harekrishna", "bajrangbali", "satnamwaheguru",
        "allahuakbar", "bismillah", "inshallah", "mashallah",
        "ikonkar123", "ganpati123", "shivshakti", "durgamata",
        "allah786", "Allah@786", "allah123", "jesus@123", "christ123",
        "waheguru1", "waheguru123",
        "mahadev", "mahadev123", "Mahadev@123", "bholenath", "bholenath123",
        "hanuman123", "Hanuman@123", "krishna786", "krishna1234",
        "ram123", "Ram@123", "ramji", "sitaram",
        # IPL / Cricket
        "csk", "csk123", "csk2024", "rcb", "rcb123", "rcb2024",
        "mi2024", "ipl2024", "kkr123", "srh123", "dc123", "rr123",
        "rohitsharma", "rohit45", "kohli18", "dhoni7", "msd7",
        "sachin45", "tendulkar", "tendulkar10", "bumrah93",
        "msd@123", "virat@123", "mumbaiindians", "ipl",
        "srk123", "shahrukh123", "salmankhan", "amitabh123",
        # ISP / router defaults
        "jio@4g", "airtel1234", "jio1234", "jio@123",
        "tp-link", "tp-link123", "dlink", "dlink123",
        "netgear", "netgear123", "linksys", "cisco", "cisco123",
        "@cisco", "tplink",
        # WiFi themed
        "wifipassword", "wifi@home", "abc@wifi", "homewifi",
        "mywifi123", "wifihere", "wifi@2024",
        "connect@123", "network@123", "broadband@123", "internet@123",
        "wifi123", "wifi@123", "wifi1234", "Wifi@123",
        # Social / apps
        "fb123", "fb@123", "insta@123", "insta123",
        "whatsapp@123", "gmail@123", "google123",
        "netflix", "netflix123", "hotstar", "hotstar123",
        "amazon123", "flipkart", "flipkart123",
        "zomato", "swiggy", "ola123", "uber123",
        "youtube123", "twitter123", "linkedin", "snapchat",
        "whatsapp", "whatsapp123",
        # Devices
        "samsung@123", "oneplus", "oneplus123", "poco123", "mi123",
        "asus123", "dell123", "hp123", "lenovo123",
        "windows10", "windows123", "android@123", "iphone@123",
        "redmi", "redmi123", "realme", "realme123",
        "oppo123", "vivo123",
        # English misc
        "iloveyou1", "iloveyou123", "trustno1",
        "hell0", "helloworld", "million2", "omgpop", "aaron431",
        "mypass@123", "family@123", "love@123", "happy123",
        "lucky7", "lucky@123", "king@123", "boss", "boss@123",
        "success123", "money123", "power123", "god123", "dream123",
        "tiger123", "rock@123", "secret@123", "personal123",
        "home@123", "changeit", "newpassword", "temp123",
        "oldpassword", "default123", "test1234",
        # City / festival
        "newdelhi123", "bengaluru123",
        "namaste", "namaste123", "Namaste@123",
        "diwali123", "holi123", "eid123", "christmas123",
        "airtel@123", "Airtel@123", "bsnl", "bsnl123",
        "vodafone", "vodafone123", "vi123",
        "india", "india123", "india@123", "India@123",
        "bharat", "bharat123", "Bharat@123",
        "pakistan", "pakistan123",
    ]

    for p in _ALWAYS:
        _add(p)

    # Combinatorial expansion
    for root in _ROOTS:
        lo   = root.lower()
        cap  = lo.capitalize()
        up   = lo.upper()
        leet = lo.translate(_LEET)

        variants: List[str] = [lo, cap, up]
        if leet != lo:
            variants.append(leet)
            variants.append(leet.capitalize())

        for v in variants:
            _add(v)
            for n in _NUM:
                _add(v + n)          # root+number
                _add(n + v)          # number+root
            for s in _SYM:
                _add(v + s)
            for ix in _INFIX:
                _add(v + ix)
            # extra combos
            _add(v + "!!")
            _add(v + "**")
            _add(v + "_india")
            _add(v + "@2026")
            _add(v + "2026")

    return out


# ── Common passwords to always include ───────────────────────────────────────
COMMON_PASSWORDS: List[str] = _build_common_passwords()

# ── Score assigned to common-password overlay entries ─────────────────────────
_COMMON_SCORE = S_HIGH - 5   # just below HIGH so personal patterns rank higher


# ─────────────────────────────────────────────────────────────────────────────

def _worker(profile_dict: dict) -> tuple[dict[str, int], dict[str, int]]:
    """Picklable worker — reconstructs PersonProfile, runs generator."""
    from profile import PersonProfile
    from generator import generate
    p = PersonProfile(**profile_dict)
    return generate(p)


def run(
    profile: PersonProfile,
    output_file: str = "wordlist.txt",
    max_workers: int | None = None,
    min_len: int = 4,
    max_len: int = 20,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> dict:
    """
    Generate, score, deduplicate, filter and write the wordlist.
    Candidates are written in descending score order (most likely first).

    Returns a stats dict with keys:
        total_generated, total_after_filter, output_file,
        elapsed, min_len, max_len, pattern_contrib
    """
    if max_workers is None:
        max_workers = max(1, (os.cpu_count() or 2) - 1)

    t_start = time.perf_counter()
    profile_dict = {k: v for k, v in profile.__dict__.items()}

    # ── Phase 1: parallel generation ──────────────────────────────────────────
    console.print("\n[bold cyan]Phase 1 — Generating candidates…[/bold cyan]")
    all_candidates: dict[str, int] = {}   # password → best score
    all_contrib:    dict[str, int] = {}   # pattern  → count

    num_tasks = max_workers
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(), MofNCompleteColumn(), TimeElapsedColumn(),
        console=console, transient=True,
    ) as progress:
        task = progress.add_task("[green]Workers", total=num_tasks)
        with ProcessPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(_worker, profile_dict): True
                       for _ in range(num_tasks)}
            for fut in as_completed(futures):
                cands, contrib = fut.result()
                for pw, score in cands.items():
                    if all_candidates.get(pw, -1) < score:
                        all_candidates[pw] = score
                for pat, cnt in contrib.items():
                    all_contrib[pat] = all_contrib.get(pat, 0) + cnt
                progress.advance(task)

    total_generated = len(all_candidates)

    # ── Phase 2: common-password overlay ──────────────────────────────────────
    console.print("[bold cyan]Phase 2 — Merging common passwords…[/bold cyan]")
    for pw in COMMON_PASSWORDS:
        pw = pw.strip()
        if not pw:
            continue
        if all_candidates.get(pw, -1) < _COMMON_SCORE:
            all_candidates[pw] = _COMMON_SCORE
        all_contrib[P_COMMON] = all_contrib.get(P_COMMON, 0) + 1

    # ── Phase 3: filter + sort by score descending ────────────────────────────
    console.print("[bold cyan]Phase 3 — Filtering & ranking…[/bold cyan]")
    filtered = [
        (pw, score) for pw, score in all_candidates.items()
        if min_len <= len(pw) <= max_len
    ]
    # Primary: score descending (most likely first).
    # Secondary: length ascending for same-score ties.
    filtered.sort(key=lambda x: (-x[1], len(x[0]), x[0].lower()))
    total_filtered = len(filtered)

    # ── Phase 4: write to file (buffered) ─────────────────────────────────────
    console.print("[bold cyan]Phase 4 — Writing wordlist…[/bold cyan]")
    CHUNK = 50_000
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(), MofNCompleteColumn(), TimeElapsedColumn(),
        console=console, transient=True,
    ) as progress:
        task = progress.add_task("[green]Writing", total=total_filtered)
        with open(output_file, "w", encoding="utf-8", buffering=1 << 20) as f:
            for i in range(0, total_filtered, CHUNK):
                chunk = filtered[i : i + CHUNK]
                f.write("\n".join(pw for pw, _ in chunk) + "\n")
                progress.advance(task, len(chunk))

    elapsed = time.perf_counter() - t_start

    return {
        "total_generated":   total_generated,
        "total_after_filter": total_filtered,
        "output_file":       os.path.abspath(output_file),
        "elapsed":           round(elapsed, 2),
        "min_len":           min_len,
        "max_len":           max_len,
        "pattern_contrib":   all_contrib,
    }


def print_stats(stats: dict) -> None:
    """Pretty-print generation statistics + pattern contribution breakdown."""
    # ── Main stats table ──────────────────────────────────────────────────────
    summary = Table(
        title="[bold green]Generation Complete[/bold green]",
        box=box.ROUNDED, show_header=False, padding=(0, 2),
    )
    summary.add_column("Key",   style="bold cyan",   no_wrap=True)
    summary.add_column("Value", style="bright_white")
    summary.add_row("Candidates generated",  f"{stats['total_generated']:,}")
    summary.add_row("After length filter",   f"{stats['total_after_filter']:,}")
    summary.add_row("Length range",
                    f"{stats['min_len']} – {stats['max_len']} chars")
    summary.add_row("Output file",           stats["output_file"])
    summary.add_row("Time elapsed",          f"{stats['elapsed']} s")
    console.print(summary)

    # ── Pattern contribution breakdown ────────────────────────────────────────
    contrib: dict[str, int] = stats.get("pattern_contrib", {})
    if not contrib:
        return

    ptable = Table(
        title="[bold cyan]Pattern Contribution Breakdown[/bold cyan]",
        box=box.SIMPLE_HEAVY, padding=(0, 2),
        header_style="bold white",
    )
    ptable.add_column("Pattern",    style="cyan",         no_wrap=True, width=26)
    ptable.add_column("Candidates", style="bright_white", justify="right")
    ptable.add_column("Bar",        style="green",        no_wrap=True)

    sorted_contrib = sorted(contrib.items(), key=lambda x: -x[1])
    max_cnt = max(cnt for _, cnt in sorted_contrib) if sorted_contrib else 1

    for pat, cnt in sorted_contrib:
        bar_len = max(1, round(cnt / max_cnt * 30))
        ptable.add_row(pat, f"{cnt:,}", "█" * bar_len)

    console.print(ptable)

