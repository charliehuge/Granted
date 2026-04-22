"""
Granted — AI-powered grant search and application agent.

Usage:
    python main.py search profiles/my_org.yaml       # Search for matching grants
    python main.py draft profiles/my_org.yaml        # Search and draft applications
    python main.py --help
"""
import logging
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel

from granted.agent import GrantAgent, load_profile
from granted.config import Config

app = typer.Typer(
    help="AI-powered grant search and application agent for nonprofits.",
    add_completion=False,
)
console = Console()


def _setup_logging(verbose: bool):
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")


@app.command()
def search(
    profile: Path = typer.Argument(..., help="Path to your nonprofit profile YAML file."),
    output_dir: Path = typer.Option(Path("outputs"), help="Directory to save results."),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable debug logging."),
):
    """Search for grants that match your nonprofit's profile."""
    _setup_logging(verbose)
    _run(profile, output_dir, draft=False)


@app.command()
def draft(
    profile: Path = typer.Argument(..., help="Path to your nonprofit profile YAML file."),
    output_dir: Path = typer.Option(Path("outputs"), help="Directory to save application drafts."),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable debug logging."),
):
    """Search for grants and draft applications for the best matches."""
    _setup_logging(verbose)
    _run(profile, output_dir, draft=True)


def _run(profile_path: Path, output_dir: Path, draft: bool):
    if not profile_path.exists():
        console.print(f"[red]Profile file not found: {profile_path}[/red]")
        console.print("Copy [bold]profiles/template.yaml[/bold] to get started.")
        raise typer.Exit(1)

    try:
        nonprofit, profile_yaml = load_profile(str(profile_path))
    except Exception as e:
        console.print(f"[red]Failed to load profile:[/red] {e}")
        raise typer.Exit(1)

    try:
        config = Config()
    except ValueError as e:
        console.print(f"[red]Configuration error:[/red] {e}")
        raise typer.Exit(1)

    config.output_dir = str(output_dir)

    console.print(
        Panel(
            f"[bold]{nonprofit.name}[/bold]\n"
            f"[dim]{nonprofit.mission[:120]}{'...' if len(nonprofit.mission) > 120 else ''}[/dim]",
            title="[green]Granted — Grant Search Agent[/green]",
            border_style="green",
        )
    )

    mode = "Search + Draft Applications" if draft else "Search Only"
    console.print(f"Mode: [bold]{mode}[/bold]")
    console.print(f"Output: [bold]{output_dir}/[/bold]\n")

    with GrantAgent(config) as agent:
        saved = agent.run(nonprofit, profile_yaml, draft=draft)

    if saved:
        console.print(f"\n[green]Saved {len(saved)} application draft(s) to {output_dir}/[/green]")
        for d in saved:
            console.print(f"  • {d.grant_title} ({d.funder})")
    elif draft:
        console.print("\n[yellow]No application drafts were saved.[/yellow]")


if __name__ == "__main__":
    app()
