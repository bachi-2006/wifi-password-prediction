"""
main.py — Entry point for the WiFi Password Predictor.

Usage:
    python main.py                    # interactive profile builder + generate
    python main.py --load profile.json # load saved profile + generate
    python main.py --help
"""

from __future__ import annotations

import argparse
import os
import sys

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm, IntPrompt
from rich.table import Table
from rich.text import Text
from rich import box

from profile import PersonProfile
from engine import run, print_stats

console = Console()

BANNER = r"""
 ██╗    ██╗██╗███████╗██╗    ██████╗  █████╗ ███████╗███████╗
 ██║    ██║██║██╔════╝██║    ██╔══██╗██╔══██╗██╔════╝██╔════╝
 ██║ █╗ ██║██║█████╗  ██║    ██████╔╝███████║███████╗███████╗
 ██║███╗██║██║██╔══╝  ██║    ██╔═══╝ ██╔══██║╚════██║╚════██║
 ╚███╔███╔╝██║██║     ██║    ██║     ██║  ██║███████║███████║
  ╚══╝╚══╝ ╚═╝╚═╝     ╚═╝    ╚═╝     ╚═╝  ╚═╝╚══════╝╚══════╝
          P R E D I C T O R  ×  P E R S O N A L  E D I T I O N
"""


# ── Field definitions for the interactive form ───────────────────────────────

# All scalar profile fields with their display labels (for the edit loop)
ALL_SCALAR_FIELDS: list[tuple[str, str]] = [
    ("first_name",      "First name"),
    ("last_name",       "Last name"),
    ("nickname",        "Nickname / alias"),
    ("username",        "Social-media handle / username"),
    ("ssid",            "WiFi network name (SSID)"),
    ("dob",             "Date of birth  (DD/MM/YYYY)"),
    ("anniversary",     "Anniversary    (DD/MM/YYYY)"),
    ("mobile",          "Primary mobile number"),
    ("partner_name",    "Partner / spouse name"),
    ("father_name",     "Father's name"),
    ("mother_name",     "Mother's name"),
    ("fav_color",       "Favourite colour"),
    ("fav_food",        "Favourite food"),
    ("fav_sport",       "Favourite sport"),
    ("fav_team",        "Favourite team / club"),
    ("fav_movie",       "Favourite movie"),
    ("fav_song",        "Favourite song"),
    ("fav_artist",      "Favourite artist / band"),
    ("fav_place",       "Favourite place / city"),
    ("fav_animal",      "Favourite animal"),
    ("fav_number",      "Lucky / favourite number"),
    ("school",          "School name"),
    ("college",         "College / university"),
    ("hometown",        "Hometown"),
    ("current_city",    "Current city"),
    ("vehicle_number",  "Vehicle registration number"),
    ("vehicle_model",   "Vehicle model / name"),
]

PROFILE_SECTIONS = [
    {
        "title": "Identity",
        "color": "bold cyan",
        "fields": [
            ("first_name",   "First name"),
            ("last_name",    "Last name"),
            ("nickname",     "Nickname / alias"),
            ("username",     "Social-media handle / username"),
            ("ssid",         "WiFi network name (SSID)"),
        ],
    },
    {
        "title": "Important Dates",
        "color": "bold yellow",
        "fields": [
            ("dob",          "Date of birth  (DD/MM/YYYY)"),
            ("anniversary",  "Anniversary    (DD/MM/YYYY)"),
        ],
    },
    {
        "title": "Contact Numbers",
        "color": "bold green",
        "fields": [
            ("mobile",       "Primary mobile number"),
            # alt numbers handled separately
        ],
    },
    {
        "title": "Relationships",
        "color": "bold magenta",
        "fields": [
            ("partner_name", "Partner / spouse name"),
            ("father_name",  "Father's name"),
            ("mother_name",  "Mother's name"),
        ],
    },
    {
        "title": "Favourites",
        "color": "bold blue",
        "fields": [
            ("fav_color",    "Favourite colour"),
            ("fav_food",     "Favourite food"),
            ("fav_sport",    "Favourite sport"),
            ("fav_team",     "Favourite team / club"),
            ("fav_movie",    "Favourite movie"),
            ("fav_song",     "Favourite song"),
            ("fav_artist",   "Favourite artist / band"),
            ("fav_place",    "Favourite place / city"),
            ("fav_animal",   "Favourite animal"),
            ("fav_number",   "Lucky / favourite number"),
        ],
    },
    {
        "title": "Places & Institutions",
        "color": "bold red",
        "fields": [
            ("school",       "School name"),
            ("college",      "College / university"),
            ("hometown",     "Hometown"),
            ("current_city", "Current city"),
        ],
    },
    {
        "title": "Vehicle",
        "color": "bold white",
        "fields": [
            ("vehicle_number", "Vehicle registration number"),
            ("vehicle_model",  "Vehicle model / name"),
        ],
    },
]


# ── Interactive form ──────────────────────────────────────────────────────────

def collect_profile() -> PersonProfile:
    profile = PersonProfile()

    console.print(
        Panel(Text(BANNER, style="bold green", justify="center"),
              border_style="dim green",
              padding=(0, 2)),
    )
    console.print(
        Panel(
            "[italic]Fill in as many or as few details as you know.\n"
            "Press [bold]Enter[/bold] to skip any field.[/italic]",
            title="[bold]Personal Profile Builder[/bold]",
            border_style="cyan",
        )
    )

    for section in PROFILE_SECTIONS:
        console.rule(f"[{section['color']}]  {section['title']}  ")
        for attr, label in section["fields"]:
            val = Prompt.ask(f"  [dim]{label}[/dim]", default="").strip()
            if val:
                setattr(profile, attr, val)

    # ── List fields ──────────────────────────────────────────────────────────
    console.rule("[bold magenta]  Children / Siblings  ")
    child_raw = Prompt.ask(
        "  [dim]Children / sibling names (comma-separated)[/dim]",
        default=""
    ).strip()
    if child_raw:
        profile.child_names = [x.strip() for x in child_raw.split(",") if x.strip()]

    console.rule("[bold magenta]  Pets  ")
    pets_raw = Prompt.ask(
        "  [dim]Pet name(s) (comma-separated)[/dim]",
        default=""
    ).strip()
    if pets_raw:
        profile.pet_names = [x.strip() for x in pets_raw.split(",") if x.strip()]

    console.rule("[bold cyan]  Alternate Phone Numbers  ")
    alt_raw = Prompt.ask(
        "  [dim]Other phone numbers (comma-separated)[/dim]",
        default=""
    ).strip()
    if alt_raw:
        profile.mobile_alt = [x.strip() for x in alt_raw.split(",") if x.strip()]

    console.rule("[bold yellow]  Custom Keywords  ")
    kw_raw = Prompt.ask(
        "  [dim]Any extra keywords (comma-separated)[/dim]",
        default=""
    ).strip()
    if kw_raw:
        profile.custom_keywords = [x.strip() for x in kw_raw.split(",") if x.strip()]

    return profile


def show_profile_summary(profile: PersonProfile) -> None:
    """Display a neat summary table of the entered profile."""
    table = Table(
        title="[bold cyan]Profile Summary[/bold cyan]",
        box=box.DOUBLE_EDGE,
        show_header=True,
        header_style="bold white",
        padding=(0, 2),
    )
    table.add_column("Field",  style="cyan",         no_wrap=True, width=28)
    table.add_column("Value",  style="bright_white")

    def row(label, val):
        if val:
            table.add_row(label, str(val))

    row("First name",      profile.first_name)
    row("Last name",       profile.last_name)
    row("Nickname",        profile.nickname)
    row("Username",        profile.username)
    row("SSID (WiFi name)",profile.ssid)
    row("Date of birth",   profile.dob)
    row("Anniversary",     profile.anniversary)
    row("Mobile",          profile.mobile)
    row("Alt mobiles",     ", ".join(profile.mobile_alt) if profile.mobile_alt else "")
    row("Partner",         profile.partner_name)
    row("Father",          profile.father_name)
    row("Mother",          profile.mother_name)
    row("Children",        ", ".join(profile.child_names) if profile.child_names else "")
    row("Pets",            ", ".join(profile.pet_names) if profile.pet_names else "")
    row("Fav colour",      profile.fav_color)
    row("Fav food",        profile.fav_food)
    row("Fav sport",       profile.fav_sport)
    row("Fav team",        profile.fav_team)
    row("Fav movie",       profile.fav_movie)
    row("Fav song",        profile.fav_song)
    row("Fav artist",      profile.fav_artist)
    row("Fav place",       profile.fav_place)
    row("Fav animal",      profile.fav_animal)
    row("Lucky number",    profile.fav_number)
    row("School",          profile.school)
    row("College",         profile.college)
    row("Hometown",        profile.hometown)
    row("Current city",    profile.current_city)
    row("SSID (WiFi name)",  profile.ssid)
    row("Vehicle number",    profile.vehicle_number)
    row("Vehicle model",     profile.vehicle_model)
    row("Custom keywords",   ", ".join(profile.custom_keywords) if profile.custom_keywords else "")

    console.print(table)


# ── Interactive profile editor ─────────────────────────────────────────────────────

LIST_FIELDS = {"mobile_alt", "child_names", "pet_names", "custom_keywords"}
FIELD_NAMES = {attr for attr, _ in ALL_SCALAR_FIELDS} | LIST_FIELDS


def edit_profile(profile: PersonProfile) -> PersonProfile:
    """
    Interactively let the user re-edit any field without restarting.
    Shows a field index table, prompts for field name, updates value, refreshes summary.
    """
    while True:
        # Show editable field index
        idx_table = Table(
            title="[bold yellow]Editable Fields[/bold yellow]",
            box=box.SIMPLE, padding=(0, 1),
            header_style="bold white", show_lines=False,
        )
        idx_table.add_column("#",      style="dim",          width=4,  justify="right")
        idx_table.add_column("Field",  style="cyan",          width=20, no_wrap=True)
        idx_table.add_column("Current value", style="bright_white")

        all_fields_display = ALL_SCALAR_FIELDS + [
            ("mobile_alt",     "Alternate mobiles"),
            ("child_names",    "Children / siblings"),
            ("pet_names",      "Pet names"),
            ("custom_keywords","Custom keywords"),
        ]
        for i, (attr, label) in enumerate(all_fields_display, 1):
            val = getattr(profile, attr, "")
            if isinstance(val, list):
                display = ", ".join(val) if val else ""
            else:
                display = str(val) if val else ""
            idx_table.add_row(str(i), attr, display[:60] or "[dim](empty)[/dim]")
        console.print(idx_table)

        choice = Prompt.ask(
            "\n[bold]Enter field name[/bold] (e.g. [cyan]first_name[/cyan]) "
            "or field number to edit, or [bold green]done[/bold green] to continue",
            default="done",
        ).strip()

        if choice.lower() in ("done", "", "q", "exit", "continue"):
            break

        # Resolve number to field name
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(all_fields_display):
                attr = all_fields_display[idx][0]
            else:
                console.print("[red]Number out of range.[/red]")
                continue
        else:
            attr = choice.lower().replace(" ", "_")

        if not hasattr(profile, attr):
            console.print(f"[red]Unknown field: [bold]{attr}[/bold][/red]")
            continue

        current = getattr(profile, attr)
        if isinstance(current, list):
            current_str = ", ".join(current)
            new_val = Prompt.ask(
                f"  [cyan]{attr}[/cyan] [dim](comma-separated)[/dim]",
                default=current_str,
            ).strip()
            setattr(profile, attr, [x.strip() for x in new_val.split(",") if x.strip()])
        else:
            new_val = Prompt.ask(
                f"  [cyan]{attr}[/cyan]",
                default=str(current),
            ).strip()
            setattr(profile, attr, new_val)

        console.print()
        show_profile_summary(profile)

    return profile


# ── Main ──────────────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="WiFi Password Predictor — Personal Edition",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--load", metavar="FILE",
        help="Load an existing profile JSON instead of entering details interactively.",
    )
    parser.add_argument(
        "--output", metavar="FILE", default="wordlist.txt",
        help="Output wordlist file path  (default: wordlist.txt)",
    )
    parser.add_argument(
        "--min-len", type=int, default=4,
        help="Minimum password length to include  (default: 4)",
    )
    parser.add_argument(
        "--max-len", type=int, default=20,
        help="Maximum password length to include  (default: 20)",
    )
    parser.add_argument(
        "--workers", type=int, default=None,
        help="Number of parallel worker processes  (default: CPU count − 1)",
    )
    parser.add_argument(
        "--ssid", metavar="NAME", default=None,
        help="WiFi network name (SSID) — overrides profile value if set.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    # ── Load or collect profile ──────────────────────────────────────────────
    if args.load:
        if not os.path.exists(args.load):
            console.print(f"[bold red]Error:[/bold red] File not found: {args.load}")
            sys.exit(1)
        profile = PersonProfile.load(args.load)
        console.print(f"[green]✔ Loaded profile from[/green] {args.load}")
    else:
        profile = collect_profile()

    # Apply CLI overrides
    if args.ssid:
        profile.ssid = args.ssid.strip()

    # ── Summary + interactive edit ──────────────────────────────────────────────
    console.print()
    show_profile_summary(profile)
    console.print()
    console.print(
        Panel(
            "[bold yellow]Want to fix anything before generating?[/bold yellow]\n"
            "Type a field name or its number to edit it, or [bold green]done[/bold green] to continue.",
            border_style="yellow", padding=(0, 2),
        )
    )
    profile = edit_profile(profile)
    console.print()

    save_path = Prompt.ask(
        "[dim]Save profile to JSON? (enter path or leave blank to skip)[/dim]",
        default=""
    ).strip()
    if save_path:
        profile.save(save_path)
        console.print(f"[green]✔ Profile saved →[/green] {save_path}")

    # ── Confirm generation ───────────────────────────────────────────────────
    console.print()
    if not Confirm.ask(
        f"[bold]Generate wordlist now?[/bold]  "
        f"[dim](output → {args.output})[/dim]",
        default=True,
    ):
        console.print("[yellow]Aborted.[/yellow]")
        sys.exit(0)

    # ── Run ──────────────────────────────────────────────────────────────────
    console.print()
    stats = run(
        profile,
        output_file=args.output,
        max_workers=args.workers,
        min_len=args.min_len,
        max_len=args.max_len,
    )
    console.print()
    print_stats(stats)
    console.print()
    console.print("[bold green]Done![/bold green]  "
                  f"Wordlist saved to [cyan]{stats['output_file']}[/cyan]")


if __name__ == "__main__":
    main()
