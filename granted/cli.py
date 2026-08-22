"""
Granted helper CLI — the deterministic surface the Claude Code skills call for
all ledger mutations and draft writing.

Claude Code does the reasoning (searching, scoring, drafting); this CLI does
the bookkeeping, so the ledger JSON is never hand-edited. All data paths
(profiles/, ledger/, outputs/, seeds/) resolve against the current working
directory — the per-org data lives with the org, not with the plugin.

Usage (from a skill):
    python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py <subcommand> --profile profiles/my_org.yaml ...

Subcommands:
    add         Add a discovered grant to the ledger (deduped by URL).
    update      Update the status/notes of an existing ledger entry.
    list        Print ledger entries as JSON (optionally filtered by status).
    status      Print a grouped, human-readable ledger summary.
    save-draft  Write an application draft to outputs/ and mark it drafted.
    seed        Import pre-seeded grants from a seeds/ YAML file.
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import NoReturn

if __package__ in (None, ""):
    # Running as a script (python3 /path/to/granted/cli.py): make the package importable.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from granted.drafts import write_draft_markdown
from granted.ledger import Ledger, LedgerError, normalize_grant_url, org_slug
from granted.models import (
    ApplicationDraft,
    GrantStatus,
    LedgerEntry,
    NonprofitProfile,
    ValidationError,
)


def _fail(message: str) -> NoReturn:
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def _load_profile(path_str: str) -> NonprofitProfile:
    path = Path(path_str)
    if not path.exists():
        _fail(
            f"profile not found: {path} "
            f"(copy profiles/template.yaml to get started, or run /granted:create-profile)"
        )
    try:
        return NonprofitProfile.from_yaml_file(str(path))
    except Exception as e:
        _fail(f"failed to load profile {path}: {e}")


def _load_ledger(profile: NonprofitProfile) -> Ledger:
    try:
        return Ledger.for_profile(profile.name)
    except LedgerError as e:
        _fail(str(e))


def _print_json(obj) -> None:
    print(json.dumps(obj, indent=2, default=str))


# ---------------------------------------------------------------------------
# Subcommand handlers
# ---------------------------------------------------------------------------

def cmd_add(args) -> None:
    profile = _load_profile(args.profile)
    ledger = _load_ledger(profile)
    grant_id = normalize_grant_url(args.url)
    try:
        entry = LedgerEntry(
            grant_id=grant_id,
            url=grant_id,
            title=args.title,
            funder=args.funder,
            deadline=args.deadline,
            amount_min=args.amount_min,
            amount_max=args.amount_max,
            description=args.description,
            focus_areas=args.focus_area or [],
            fit_score=args.fit,
            notes=args.notes,
        )
    except ValidationError as e:
        _fail(f"invalid grant entry: {e}")
    added = ledger.add(entry)
    if added:
        ledger.save()
    _print_json({"result": "added" if added else "already_exists", "grant_id": grant_id})


def cmd_update(args) -> None:
    profile = _load_profile(args.profile)
    ledger = _load_ledger(profile)
    grant_id = normalize_grant_url(args.grant_id)
    fields = {"status": GrantStatus(args.status)}
    if args.notes is not None:
        fields["notes"] = args.notes
    try:
        ledger.update(grant_id, **fields)
    except (KeyError, ValueError) as e:
        _fail(str(e.args[0]) if e.args else str(e))
    ledger.save()
    _print_json({"result": "updated", "grant_id": grant_id, "status": args.status})


def cmd_list(args) -> None:
    profile = _load_profile(args.profile)
    ledger = _load_ledger(profile)
    if args.status:
        entries = ledger.entries_by_status(GrantStatus(args.status))
    else:
        entries = ledger.all_entries()
    _print_json([e.to_dict() for e in entries])


def cmd_status(args) -> None:
    profile = _load_profile(args.profile)
    ledger = _load_ledger(profile)
    entries = ledger.all_entries()
    print(f"# Grant Ledger — {profile.name}\n")
    if not entries:
        print("The ledger is empty. Run grant discovery to populate it.")
        return
    # Group once, in GrantStatus declaration order — a new enum member can
    # never be silently omitted from the summary.
    groups = {s: ledger.entries_by_status(s) for s in GrantStatus}
    for status, group in groups.items():
        if not group:
            continue
        print(f"## {status.value} ({len(group)})\n")
        for e in group:
            fit = f" · fit {e.fit_score}/10" if e.fit_score else ""
            deadline = f" · deadline {e.deadline}" if e.deadline else ""
            funder = f" — {e.funder}" if e.funder else ""
            print(f"- {e.title or e.url}{funder}{fit}{deadline}")
            print(f"  {e.url}")
            if e.draft_path:
                print(f"  draft: {e.draft_path}")
        print()
    counts = ", ".join(f"{len(group)} {s.value}" for s, group in groups.items() if group)
    print(f"Total: {len(entries)} grant(s) ({counts})")


def _read_sections(raw: str) -> dict:
    """Read the sections JSON: '@path/to/file.json', '-' for stdin, or inline JSON."""
    if raw == "-":
        text = sys.stdin.read()
        source = "stdin"
    elif raw.startswith("@"):
        path = Path(raw[1:])
        if not path.exists():
            _fail(f"sections file not found: {path}")
        text = path.read_text(encoding="utf-8")
        source = str(path)
    else:
        text = raw
        source = "inline value"
    try:
        sections = json.loads(text)
    except json.JSONDecodeError as e:
        _fail(f"sections ({source}) is not valid JSON: {e}")
    if not isinstance(sections, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in sections.items()
    ):
        _fail(f"sections ({source}) must be a JSON object mapping section names to text")
    if not sections:
        _fail(f"sections ({source}) is empty — a draft needs at least one section")
    return sections


def cmd_save_draft(args) -> None:
    profile = _load_profile(args.profile)
    ledger = _load_ledger(profile)
    grant_id = normalize_grant_url(args.grant_id)
    entry = ledger.get(grant_id)
    if entry is None:
        _fail(
            f"grant {grant_id!r} is not in the ledger for {profile.name}. "
            f"Check the grant_id against the 'list' output."
        )
    if entry.status in (GrantStatus.submitted, GrantStatus.rejected, GrantStatus.skipped):
        _fail(
            f"grant {grant_id!r} has status {entry.status.value!r} — refusing to overwrite "
            f"that record with a new draft. Run 'update --grant-id {grant_id} --status new' "
            f"first to re-draft it."
        )
    sections = _read_sections(args.sections)
    draft = ApplicationDraft(
        grant_id=grant_id,
        grant_title=args.title,
        funder=args.funder,
        nonprofit_name=profile.name,
        deadline=args.deadline or entry.deadline,
        amount_requested=args.amount,
        sections=sections,
        notes=args.notes,
    )
    output_dir = Path("outputs")
    filename = write_draft_markdown(draft, output_dir)
    draft_path = str(output_dir / filename)
    ledger.update(
        grant_id,
        status=GrantStatus.drafted,
        draft_path=draft_path,
        drafted_at=datetime.now().isoformat(),
    )
    ledger.save()
    _print_json({"result": "saved", "grant_id": grant_id, "draft_path": draft_path})


def cmd_seed(args) -> None:
    profile = _load_profile(args.profile)
    ledger = _load_ledger(profile)
    if args.seeds:
        seed_path = Path(args.seeds)
        if not seed_path.exists():
            # An explicitly requested seed file that doesn't exist is an error,
            # not a silent no-op — it's almost certainly a typo.
            _fail(f"seed file not found: {seed_path}")
    else:
        seed_path = Path("seeds") / f"{org_slug(profile.name)}.yaml"
        if not seed_path.exists():
            # The default per-org seed file is optional; report its absence
            # distinguishably from a real (possibly zero-add) load.
            _print_json({"result": "no_seed_file", "added": 0, "seed_file": str(seed_path)})
            return
    try:
        added = ledger.load_preseed(seed_path)
    except LedgerError as e:
        _fail(str(e))
    if added:
        ledger.save()
    _print_json({"result": "seeded", "added": added, "seed_file": str(seed_path)})


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="granted",
        description="Deterministic ledger/draft helper for the Granted Claude Code plugin.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    statuses = [s.value for s in GrantStatus]

    p_add = sub.add_parser("add", help="Add a discovered grant to the ledger.")
    p_add.add_argument("--profile", required=True, help="Path to the nonprofit profile YAML.")
    p_add.add_argument("--url", required=True, help="Grant page URL (normalized as the grant ID).")
    p_add.add_argument("--title", required=True, help="Grant name/title.")
    p_add.add_argument("--funder", required=True, help="Granting organization.")
    p_add.add_argument("--fit", required=True, type=int, help="Fit score 1-10.")
    p_add.add_argument("--deadline", help="Application deadline, if known.")
    p_add.add_argument("--amount-min", type=float, help="Minimum award amount in dollars.")
    p_add.add_argument("--amount-max", type=float, help="Maximum award amount in dollars.")
    p_add.add_argument("--description", help="Brief description of the grant.")
    p_add.add_argument("--notes", help="Fit rationale, eligibility questions, suggested ask.")
    p_add.add_argument(
        "--focus-area", action="append", default=[],
        help="Focus area/category (repeat for multiple).",
    )
    p_add.set_defaults(func=cmd_add)

    p_update = sub.add_parser("update", help="Update the status of a ledger entry.")
    p_update.add_argument("--profile", required=True, help="Path to the nonprofit profile YAML.")
    p_update.add_argument("--grant-id", required=True, help="Grant ID (normalized URL).")
    p_update.add_argument("--status", required=True, choices=statuses, help="New status.")
    p_update.add_argument("--notes", help="Replace the entry's notes.")
    p_update.set_defaults(func=cmd_update)

    p_list = sub.add_parser("list", help="Print ledger entries as JSON.")
    p_list.add_argument("--profile", required=True, help="Path to the nonprofit profile YAML.")
    p_list.add_argument("--status", choices=statuses, help="Only entries with this status.")
    p_list.set_defaults(func=cmd_list)

    p_status = sub.add_parser("status", help="Print a grouped, human-readable ledger summary.")
    p_status.add_argument("--profile", required=True, help="Path to the nonprofit profile YAML.")
    p_status.set_defaults(func=cmd_status)

    p_save = sub.add_parser(
        "save-draft", help="Write an application draft to outputs/ and mark the grant drafted."
    )
    p_save.add_argument("--profile", required=True, help="Path to the nonprofit profile YAML.")
    p_save.add_argument("--grant-id", required=True, help="Grant ID (normalized URL).")
    p_save.add_argument("--title", required=True, help="Grant title.")
    p_save.add_argument("--funder", required=True, help="Granting organization.")
    p_save.add_argument(
        "--sections", required=True,
        help="Draft sections as JSON: '@file.json' to read a file, '-' for stdin, or inline JSON. "
             "Keys are section names (or the funder's exact questions), values are the drafted "
             "text.",
    )
    p_save.add_argument("--deadline", help="Deadline (defaults to the ledger entry's).")
    p_save.add_argument("--amount", type=float, help="Amount requested in dollars.")
    p_save.add_argument("--notes", help="Agent notes: review flags, assumptions, uncertainties.")
    p_save.set_defaults(func=cmd_save_draft)

    p_seed = sub.add_parser("seed", help="Import pre-seeded grants from a seeds/ YAML file.")
    p_seed.add_argument("--profile", required=True, help="Path to the nonprofit profile YAML.")
    p_seed.add_argument(
        "--seeds", help="Seed YAML path (default: seeds/<OrgSlug>.yaml, skipped if missing)."
    )
    p_seed.set_defaults(func=cmd_seed)

    return parser


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
