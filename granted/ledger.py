"""
Grant ledger — per-org JSON file that tracks every discovered grant and its status.

The ledger lives at ledger/<OrgSlug>.json and is gitignored. It persists between
runs so the agent doesn't rediscover or re-draft grants it's already seen.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import yaml
from pydantic import ValidationError

from .models import GrantStatus, LedgerEntry


class LedgerError(Exception):
    """Raised when a ledger file cannot be read or contains invalid data."""


def org_slug(name: str) -> str:
    """Convert an org name to a safe filename slug."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_")
    if not slug:
        # A fully non-Latin name (e.g. 紅十字會) would otherwise collapse to ""
        # and every such org would share ledger/.json — fall back to a stable,
        # deterministic hash of the name instead.
        return "org_" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]
    return slug


def normalize_grant_url(url: str) -> str:
    """Normalize a grant URL for use as a grant_id — this defines the ledger's dedup identity."""
    return url.rstrip("/")


class Ledger:
    def __init__(self, path: Path):
        self.path = path
        self._entries: dict[str, LedgerEntry] = {}
        self._load()

    def _load(self):
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise LedgerError(
                f"Ledger file {self.path} is not valid JSON "
                f"(line {e.lineno}, column {e.colno}: {e.msg}). "
                f"Fix or delete the file and re-run discovery."
            ) from e
        if not isinstance(data, dict):
            raise LedgerError(
                f"Ledger file {self.path} must contain a JSON object mapping grant IDs to entries, "
                f"got {type(data).__name__}."
            )
        try:
            self._entries = {k: LedgerEntry(**v) for k, v in data.items()}
        except (ValidationError, TypeError) as e:
            raise LedgerError(
                f"Ledger file {self.path} contains an invalid entry: {e}. "
                f"Fix or delete the file and re-run discovery."
            ) from e

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(
                {k: v.model_dump() for k, v in self._entries.items()},
                indent=2,
                default=str,
            ),
            encoding="utf-8",
        )

    def add(self, entry: LedgerEntry) -> bool:
        """Add a new entry. Returns True if added, False if already exists."""
        if entry.grant_id in self._entries:
            return False
        if entry.discovered_at is None:
            entry.discovered_at = datetime.now().isoformat()
        self._entries[entry.grant_id] = entry
        return True

    def get(self, grant_id: str) -> LedgerEntry | None:
        return self._entries.get(grant_id)

    def update(self, grant_id: str, **kwargs):
        """Update fields on an existing entry.

        Raises KeyError if the grant_id is unknown, ValueError if a value
        fails the LedgerEntry field validation.
        """
        if grant_id not in self._entries:
            raise KeyError(
                f"Grant {grant_id!r} is not in the ledger {self.path}. "
                f"Check the grant_id against the 'list' output."
            )
        entry = self._entries[grant_id]
        for k, v in kwargs.items():
            try:
                setattr(entry, k, v)
            except ValidationError as e:
                errors = e.errors()
                detail = errors[0]["msg"] if errors else str(e)
                raise ValueError(f"invalid value for {k}: {detail}") from e

    def entries_by_status(self, *statuses: GrantStatus) -> list[LedgerEntry]:
        return [e for e in self._entries.values() if e.status in statuses]

    def all_entries(self) -> list[LedgerEntry]:
        return list(self._entries.values())

    def load_preseed(self, seed_path: Path):
        """Load pre-seeded grants from a YAML file into the ledger.

        Pre-seeded grants are grants you already know about (from word of mouth,
        past applications, etc.) that you want the agent to draft for — without
        waiting for the discovery sweep to find them.

        The seed file format is defined in seeds/example.yaml.
        """
        if not seed_path.exists():
            return 0
        try:
            data = yaml.safe_load(seed_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            raise LedgerError(f"Seed file {seed_path} is not valid YAML: {e}") from e
        if not isinstance(data, dict):
            raise LedgerError(
                f"Seed file {seed_path} must be a YAML mapping with a 'grants' list, "
                f"got {type(data).__name__}."
            )
        grants = data.get("grants") or []
        if not isinstance(grants, list):
            raise LedgerError(
                f"Seed file {seed_path}: 'grants' must be a list, "
                f"got {type(grants).__name__}."
            )
        added = 0
        for index, item in enumerate(grants, start=1):
            if not isinstance(item, dict):
                raise LedgerError(
                    f"Seed file {seed_path}: grant #{index} must be a mapping, "
                    f"got {type(item).__name__}."
                )
            url = normalize_grant_url(item.get("url") or "")
            if not url:
                continue
            status_raw = item.get("status", "new")
            try:
                status = GrantStatus(status_raw)
            except ValueError:
                status = GrantStatus.new
            try:
                entry = LedgerEntry(
                    grant_id=url,
                    url=url,
                    title=item.get("title"),
                    funder=item.get("funder"),
                    deadline=item.get("deadline"),
                    status=status,
                    notes=item.get("notes"),
                )
            except ValidationError as e:
                raise LedgerError(
                    f"Seed file {seed_path}: grant #{index} ({url}) is invalid: {e}"
                ) from e
            if self.add(entry):
                added += 1
        return added

    @classmethod
    def for_profile(cls, profile_name: str, ledger_dir: Path = Path("ledger")) -> Ledger:
        """Load (or create) the ledger for a given org."""
        slug = org_slug(profile_name)
        path = ledger_dir / f"{slug}.json"
        return cls(path)
