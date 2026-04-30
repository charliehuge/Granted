"""
Granted — AI-powered grant discovery and application drafting for nonprofits.

Usage:
    python main.py discover profiles/my_org.yaml    # Find grants, populate ledger
    python main.py draft    profiles/my_org.yaml    # Draft applications for new grants
    python main.py status   profiles/my_org.yaml    # Show ledger summary
    python main.py --help
"""
import logging
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from granted.agent import GrantAgent, load_profile
from granted.config import Config
from granted.ledger import Ledger, org_slug
from granted.models import GrantStatus

app = typer.Typer(
    help="AI-powered grant discovery and application drafting for nonprofits.",
    add_completion=False,
)
console = Console()

STATUS_STYLE = {
    GrantStatus.new:       ("●", "cyan"),
    GrantStatus.drafting:  ("◌", "yellow"),
    GrantStatus.drafted:   ("✓", "green"),
    GrantStatus.submitted: ("★", "bright_green"),
    GrantStatus.rejected:  ("✗", "red"),
    GrantStatus.skipped:   ("–", "dim"),
}


def _setup_logging(verbose: bool):
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")


def _load_all(profile_path: Path):
    """Load profile + config + ledger, printing friendly errors on failure."""
    if not profile_path.exists():
        console.print(f"[red]Profile not found:[/red] {profile_path}")
        console.print("Copy [bold]profiles/template.yaml[/bold] to get started.")
        raise typer.Exit(1)

    try:
        profile, profile_yaml = load_profile(str(profile_path))
    except Exception as e:
        console.print(f"[red]Failed to load profile:[/red] {e}")
        raise typer.Exit(1)

    try:
        config = Config()
    except ValueError as e:
        console.print(f"[red]Configuration error:[/red] {e}")
        raise typer.Exit(1)

    ledger = Ledger.for_profile(profile.name)
    return profile, profile_yaml, config, ledger


def _print_header(profile_name: str, mission: str, mode: str):
    console.print(
        Panel(
            f"[bold]{profile_name}[/bold]\n"
            f"[dim]{mission[:120]}{'...' if len(mission) > 120 else ''}[/dim]",
            title=f"[green]Granted — {mode}[/green]",
            border_style="green",
        )
    )


@app.command()
def discover(
    profile: Path = typer.Argument(..., help="Path to your nonprofit profile YAML file."),
    seeds: Path = typer.Option(None, help="Path to a pre-seed YAML file (default: seeds/<OrgSlug>.yaml)."),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable debug logging."),
):
    """Search the web for grants that match your nonprofit's profile.

    Discovered grants are saved to the grant ledger (ledger/<OrgSlug>.json).
    Run 'draft' next to generate applications for new grants.
    """
    _setup_logging(verbose)
    nonprofit, profile_yaml, config, ledger = _load_all(profile)
    _print_header(nonprofit.name, nonprofit.mission, "Grant Discovery")

    # Load pre-seed file (default path: seeds/<OrgSlug>.yaml)
    seed_path = seeds or Path("seeds") / f"{org_slug(nonprofit.name)}.yaml"
    if seed_path.exists():
        added = ledger.load_preseed(seed_path)
        ledger.save()
        console.print(f"[dim]Pre-seed:[/dim] loaded {added} new grant(s) from {seed_path}")
    else:
        console.print(f"[dim]No pre-seed file found at {seed_path} — skipping.[/dim]")

    existing_count = len(ledger.all_entries())
    console.print(f"[dim]Ledger:[/dim] {existing_count} existing grant(s)\n")

    with GrantAgent(config, nonprofit, profile_yaml) as agent:
        new_count = agent.discover(ledger)

    console.print(
        f"\n[green]Discovery complete.[/green] "
        f"Added [bold]{new_count}[/bold] new grant(s) to the ledger."
    )
    total = len(ledger.all_entries())
    console.print(f"Ledger total: {total} grant(s)\n")
    console.print(
        f"Next steps:\n"
        f"  [bold]python main.py status {profile}[/bold]   — review the full list\n"
        f"  [bold]python main.py draft  {profile}[/bold]   — draft applications for new grants"
    )


@app.command()
def draft(
    profile: Path = typer.Argument(..., help="Path to your nonprofit profile YAML file."),
    output_dir: Path = typer.Option(Path("outputs"), help="Directory to save application drafts."),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable debug logging."),
):
    """Draft grant applications for all 'new' grants in the ledger.

    Fetches each grant page, detects the application format (structured Q&A or
    narrative), writes a tailored draft, and saves it as a Markdown file.

    Run 'discover' first to populate the ledger.
    """
    _setup_logging(verbose)
    nonprofit, profile_yaml, config, ledger = _load_all(profile)
    _print_header(nonprofit.name, nonprofit.mission, "Application Drafting")
    config.output_dir = str(output_dir)

    new_grants = ledger.entries_by_status(GrantStatus.new)
    if not new_grants:
        console.print("[yellow]No new grants in the ledger to draft.[/yellow]")
        console.print(
            f"Run [bold]python main.py discover {profile}[/bold] first, "
            f"or check the ledger with [bold]python main.py status {profile}[/bold]."
        )
        raise typer.Exit(0)

    console.print(f"Drafting applications for [bold]{len(new_grants)}[/bold] grant(s)...\n")

    with GrantAgent(config, nonprofit, profile_yaml) as agent:
        saved = agent.draft(ledger)

    if saved:
        console.print(f"\n[green]Drafted {len(saved)} application(s):[/green]")
        for d in saved:
            console.print(f"  • {d.grant_title}  ({d.funder})")
        console.print(f"\nFiles saved to [bold]{output_dir}/[/bold]")
        console.print("\nNext: open each Markdown file, review the draft, then copy into your submission portal.")
    else:
        console.print("\n[yellow]No drafts were saved.[/yellow]")


@app.command()
def status(
    profile: Path = typer.Argument(..., help="Path to your nonprofit profile YAML file."),
):
    """Show the grant ledger — all discovered grants and their current status."""
    if not profile.exists():
        console.print(f"[red]Profile not found:[/red] {profile}")
        raise typer.Exit(1)

    try:
        nonprofit, _ = load_profile(str(profile))
    except Exception as e:
        console.print(f"[red]Failed to load profile:[/red] {e}")
        raise typer.Exit(1)

    ledger = Ledger.for_profile(nonprofit.name)
    all_entries = ledger.all_entries()

    if not all_entries:
        console.print(f"[yellow]No grants in the ledger for {nonprofit.name}.[/yellow]")
        console.print(f"Run [bold]python main.py discover {profile}[/bold] to get started.")
        raise typer.Exit(0)

    console.print(f"\n[bold]Grant Ledger — {nonprofit.name}[/bold]\n")

    # Group by status in a logical order
    order = [
        GrantStatus.new,
        GrantStatus.drafting,
        GrantStatus.drafted,
        GrantStatus.submitted,
        GrantStatus.rejected,
        GrantStatus.skipped,
    ]

    table = Table(box=box.SIMPLE, show_header=True, header_style="bold")
    table.add_column("Status", width=10)
    table.add_column("Grant", min_width=40)
    table.add_column("Funder", min_width=25)
    table.add_column("Deadline", width=12)
    table.add_column("Fit", width=5)

    for status_val in order:
        entries = ledger.entries_by_status(status_val)
        if not entries:
            continue
        icon, style = STATUS_STYLE[status_val]
        for e in entries:
            table.add_row(
                f"[{style}]{icon} {status_val.value}[/{style}]",
                e.title or e.url,
                e.funder or "—",
                e.deadline or "—",
                str(e.fit_score) if e.fit_score else "—",
            )

    console.print(table)

    counts = {}
    for e in all_entries:
        counts[e.status] = counts.get(e.status, 0) + 1
    summary = "  ".join(
        f"[{STATUS_STYLE[s][1]}]{STATUS_STYLE[s][0]} {v} {s.value}[/{STATUS_STYLE[s][1]}]"
        for s, v in counts.items()
    )
    console.print(summary + "\n")


if __name__ == "__main__":
    app()
