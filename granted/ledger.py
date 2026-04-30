"""
Grant ledger — per-org JSON file that tracks every discovered grant and its status.

The ledger lives at ledger/<OrgSlug>.json and is gitignored. It persists between
runs so the agent doesn't rediscover or re-draft grants it's already seen.
"""
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

import yaml

from .models import GrantStatus, LedgerEntry


def org_slug(name: str) -> str:
    """Convert an org name to a safe filename slug."""
    return re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_")


class Ledger:
    def __init__(self, path: Path):
        self.path = path
        self._entries: dict[str, LedgerEntry] = {}
        self._load()

    def _load(self):
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self._entries = {k: LedgerEntry(**v) for k, v in data.items()}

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
        entry.discovered_at = datetime.now().isoformat()
        self._entries[entry.grant_id] = entry
        return True

    def get(self, grant_id: str) -> Optional[LedgerEntry]:
        return self._entries.get(grant_id)

    def update(self, grant_id: str, **kwargs):
        """Update fields on an existing entry."""
        if grant_id in self._entries:
            entry = self._entries[grant_id]
            for k, v in kwargs.items():
                setattr(entry, k, v)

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
        data = yaml.safe_load(seed_path.read_text(encoding="utf-8")) or {}
        added = 0
        for item in data.get("grants", []):
            url = item.get("url", "").rstrip("/")
            if not url:
                continue
            status_raw = item.get("status", "new")
            try:
                status = GrantStatus(status_raw)
            except ValueError:
                status = GrantStatus.new
            entry = LedgerEntry(
                grant_id=url,
                url=url,
                title=item.get("title"),
                funder=item.get("funder"),
                deadline=item.get("deadline"),
                status=status,
                notes=item.get("notes"),
            )
            if self.add(entry):
                added += 1
        return added

    @classmethod
    def for_profile(cls, profile_name: str, ledger_dir: Path = Path("ledger")) -> "Ledger":
        """Load (or create) the ledger for a given org."""
        slug = org_slug(profile_name)
        path = ledger_dir / f"{slug}.json"
        return cls(path)
