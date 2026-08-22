"""
Tests for the grant ledger — add/dedup, updates, filtering, preseeding,
corrupt-file handling, and save/load round-trips.

All tests write into tmp_path; the repo's ledger/ directory is never touched.
"""
import json
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from granted.ledger import Ledger, LedgerError, normalize_grant_url, org_slug
from granted.models import GrantStatus, LedgerEntry


def _entry(url: str, **kwargs) -> LedgerEntry:
    """Build an entry the way granted/cli.py cmd_add does: the caller
    normalizes the URL via normalize_grant_url and uses it as grant_id."""
    grant_id = normalize_grant_url(url)
    return LedgerEntry(grant_id=grant_id, url=grant_id, **kwargs)


# ---------------------------------------------------------------------------
# add — dedup and timestamp stamping
# ---------------------------------------------------------------------------

def test_add_returns_true_then_false_for_trailing_slash_duplicate(tmp_path):
    ledger = Ledger(tmp_path / "ledger.json")
    assert ledger.add(_entry("https://example.org/grants/arts/")) is True
    assert ledger.add(_entry("https://example.org/grants/arts")) is False
    assert len(ledger.all_entries()) == 1


def test_add_stamps_discovered_at(tmp_path):
    ledger = Ledger(tmp_path / "ledger.json")
    entry = _entry("https://example.org/grants/arts")
    assert entry.discovered_at is None
    ledger.add(entry)
    assert entry.discovered_at is not None
    # Must be a parseable ISO timestamp, not arbitrary text.
    datetime.fromisoformat(entry.discovered_at)


# ---------------------------------------------------------------------------
# update
# ---------------------------------------------------------------------------

def test_update_unknown_grant_id_raises_keyerror(tmp_path):
    ledger = Ledger(tmp_path / "ledger.json")
    with pytest.raises(KeyError):
        ledger.update("https://example.org/not-there", status=GrantStatus.drafted)


def test_update_invalid_fit_score_raises_and_ledger_stays_loadable(tmp_path):
    path = tmp_path / "ledger.json"
    ledger = Ledger(path)
    entry = _entry("https://a.org/1", fit_score=7)
    ledger.add(entry)
    ledger.save()

    with pytest.raises(ValueError) as excinfo:
        ledger.update(entry.grant_id, fit_score=99)
    assert "fit_score" in str(excinfo.value)

    # The bad value must not have stuck — even after a save, the ledger
    # file loads cleanly (this used to persist 99 and poison the next load).
    ledger.save()
    reloaded = Ledger(path)
    assert reloaded.get(entry.grant_id).fit_score == 7


@pytest.mark.parametrize("bad_score", [0, -1, 11, 100])
def test_fit_score_out_of_bounds_rejected_at_construction(bad_score):
    with pytest.raises(ValidationError) as excinfo:
        _entry("https://a.org/1", fit_score=bad_score)
    assert "fit_score" in str(excinfo.value)


def test_lookup_with_normalized_trailing_slash_url_finds_entry(tmp_path):
    """update/save-draft-style lookup: the CLI normalizes --grant-id, so a
    pasted URL with a trailing slash resolves to the stored entry."""
    ledger = Ledger(tmp_path / "ledger.json")
    ledger.add(_entry("https://a.org/grants/arts"))

    grant_id = normalize_grant_url("https://a.org/grants/arts/")
    assert ledger.get(grant_id) is not None
    ledger.update(grant_id, status=GrantStatus.skipped)
    assert ledger.get(grant_id).status is GrantStatus.skipped


def test_update_sets_fields_and_stamps_nothing(tmp_path):
    ledger = Ledger(tmp_path / "ledger.json")
    entry = _entry("https://example.org/grants/arts")
    ledger.add(entry)
    discovered_at = entry.discovered_at

    ledger.update(entry.grant_id, status=GrantStatus.drafted, fit_score=8)

    updated = ledger.get(entry.grant_id)
    assert updated.status == GrantStatus.drafted
    assert updated.fit_score == 8
    # update() must not stamp or alter any timestamps
    assert updated.discovered_at == discovered_at
    assert updated.drafted_at is None


# ---------------------------------------------------------------------------
# entries_by_status
# ---------------------------------------------------------------------------

def _ledger_with_three_statuses(tmp_path) -> Ledger:
    ledger = Ledger(tmp_path / "ledger.json")
    ledger.add(_entry("https://a.org/1", status=GrantStatus.new))
    ledger.add(_entry("https://a.org/2", status=GrantStatus.drafted))
    ledger.add(_entry("https://a.org/3", status=GrantStatus.submitted))
    return ledger


def test_entries_by_status_single_status(tmp_path):
    ledger = _ledger_with_three_statuses(tmp_path)
    results = ledger.entries_by_status(GrantStatus.new)
    assert [e.grant_id for e in results] == ["https://a.org/1"]


def test_entries_by_status_multiple_statuses(tmp_path):
    ledger = _ledger_with_three_statuses(tmp_path)
    results = ledger.entries_by_status(GrantStatus.new, GrantStatus.drafted)
    assert {e.grant_id for e in results} == {"https://a.org/1", "https://a.org/2"}


def test_entries_by_status_empty_result(tmp_path):
    ledger = _ledger_with_three_statuses(tmp_path)
    assert ledger.entries_by_status(GrantStatus.rejected) == []


# ---------------------------------------------------------------------------
# load_preseed
# ---------------------------------------------------------------------------

SEED_YAML = """\
grants:
  - url: "https://www.somearts.org/grants/community-arts/"
    title: "Community Arts Grant"
    funder: "Some Arts Foundation"
    deadline: "2026-07-15"
    status: "new"
    notes: "Heard about this at a conference"

  - url: "https://www.pastgrant.org/apply"
    title: "Already Submitted"
    status: "submitted"

  - title: "No URL at all — should be skipped"
    funder: "Nobody"

  - url: ""
    title: "Empty URL — should be skipped"

  - url: "https://www.badstatus.org/grant"
    title: "Invalid status falls back to new"
    status: "definitely-not-a-status"
"""


def _write_seed(tmp_path) -> Path:
    seed_path = tmp_path / "seeds.yaml"
    seed_path.write_text(SEED_YAML, encoding="utf-8")
    return seed_path


def test_load_preseed_missing_file_returns_zero(tmp_path):
    ledger = Ledger(tmp_path / "ledger.json")
    assert ledger.load_preseed(tmp_path / "does_not_exist.yaml") == 0
    assert ledger.all_entries() == []


def test_load_preseed_skips_entries_without_url(tmp_path):
    ledger = Ledger(tmp_path / "ledger.json")
    added = ledger.load_preseed(_write_seed(tmp_path))
    # 5 items in the file; the missing-url and empty-url ones are skipped
    assert added == 3
    assert len(ledger.all_entries()) == 3


def test_load_preseed_normalizes_trailing_slash_and_keeps_fields(tmp_path):
    ledger = Ledger(tmp_path / "ledger.json")
    ledger.load_preseed(_write_seed(tmp_path))
    entry = ledger.get("https://www.somearts.org/grants/community-arts")
    assert entry is not None
    assert entry.url == "https://www.somearts.org/grants/community-arts"
    assert entry.title == "Community Arts Grant"
    assert entry.funder == "Some Arts Foundation"
    assert entry.deadline == "2026-07-15"
    assert entry.notes == "Heard about this at a conference"
    assert ledger.get("https://www.pastgrant.org/apply").status is GrantStatus.submitted


def test_load_preseed_invalid_status_falls_back_to_new(tmp_path):
    ledger = Ledger(tmp_path / "ledger.json")
    ledger.load_preseed(_write_seed(tmp_path))
    assert ledger.get("https://www.badstatus.org/grant").status is GrantStatus.new


def test_load_preseed_dedups_against_existing_entries(tmp_path):
    ledger = Ledger(tmp_path / "ledger.json")
    # Already in the ledger (normalized, no trailing slash)
    ledger.add(_entry("https://www.somearts.org/grants/community-arts"))
    added = ledger.load_preseed(_write_seed(tmp_path))
    assert added == 2
    assert len(ledger.all_entries()) == 3


def test_load_preseed_second_call_is_idempotent(tmp_path):
    ledger = Ledger(tmp_path / "ledger.json")
    seed_path = _write_seed(tmp_path)
    assert ledger.load_preseed(seed_path) == 3
    assert ledger.load_preseed(seed_path) == 0
    assert len(ledger.all_entries()) == 3


# ---------------------------------------------------------------------------
# load_preseed — malformed seed files
# ---------------------------------------------------------------------------

def test_load_preseed_null_grants_key_adds_nothing(tmp_path):
    seed_path = tmp_path / "seeds.yaml"
    seed_path.write_text("grants:\n", encoding="utf-8")
    ledger = Ledger(tmp_path / "ledger.json")
    assert ledger.load_preseed(seed_path) == 0
    assert ledger.all_entries() == []


def test_load_preseed_top_level_list_raises_ledger_error(tmp_path):
    seed_path = tmp_path / "seeds.yaml"
    seed_path.write_text('- url: "https://a.org/1"\n', encoding="utf-8")
    ledger = Ledger(tmp_path / "ledger.json")
    with pytest.raises(LedgerError) as excinfo:
        ledger.load_preseed(seed_path)
    assert str(seed_path) in str(excinfo.value)


def test_load_preseed_grants_not_a_list_raises_ledger_error(tmp_path):
    seed_path = tmp_path / "seeds.yaml"
    seed_path.write_text("grants: not-a-list\n", encoding="utf-8")
    ledger = Ledger(tmp_path / "ledger.json")
    with pytest.raises(LedgerError) as excinfo:
        ledger.load_preseed(seed_path)
    assert str(seed_path) in str(excinfo.value)


def test_load_preseed_invalid_nested_field_raises_ledger_error(tmp_path):
    seed_path = tmp_path / "seeds.yaml"
    seed_path.write_text(
        'grants:\n  - url: "https://a.org/1"\n    notes: {oops: 1}\n', encoding="utf-8"
    )
    ledger = Ledger(tmp_path / "ledger.json")
    with pytest.raises(LedgerError) as excinfo:
        ledger.load_preseed(seed_path)
    assert str(seed_path) in str(excinfo.value)
    assert "https://a.org/1" in str(excinfo.value)


def test_load_preseed_invalid_yaml_raises_ledger_error(tmp_path):
    seed_path = tmp_path / "seeds.yaml"
    seed_path.write_text("grants: [unclosed\n", encoding="utf-8")
    ledger = Ledger(tmp_path / "ledger.json")
    with pytest.raises(LedgerError) as excinfo:
        ledger.load_preseed(seed_path)
    assert str(seed_path) in str(excinfo.value)


# ---------------------------------------------------------------------------
# Corrupt ledger files
# ---------------------------------------------------------------------------

def test_corrupt_json_raises_ledger_error_with_path(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(LedgerError) as excinfo:
        Ledger(path)
    assert str(path) in str(excinfo.value)


def test_json_array_raises_ledger_error_with_path(tmp_path):
    path = tmp_path / "array.json"
    path.write_text('[{"grant_id": "x", "url": "x"}]', encoding="utf-8")
    with pytest.raises(LedgerError) as excinfo:
        Ledger(path)
    assert str(path) in str(excinfo.value)


def test_invalid_entry_raises_ledger_error_with_path(tmp_path):
    path = tmp_path / "invalid_entry.json"
    # Entry is missing the required grant_id field
    path.write_text(json.dumps({"g1": {"url": "https://x.org"}}), encoding="utf-8")
    with pytest.raises(LedgerError) as excinfo:
        Ledger(path)
    assert str(path) in str(excinfo.value)


# ---------------------------------------------------------------------------
# save / reload round-trip
# ---------------------------------------------------------------------------

def test_save_and_reload_round_trip(tmp_path):
    path = tmp_path / "ledger.json"
    ledger = Ledger(path)
    ledger.add(
        _entry(
            "https://a.org/1",
            title="One",
            funder="Funder One",
            status=GrantStatus.drafted,
            fit_score=7,
            amount_min=1000.0,
            amount_max=5000.0,
            focus_areas=["arts", "youth"],
        )
    )
    ledger.add(_entry("https://a.org/2", status=GrantStatus.new))
    ledger.save()

    reloaded = Ledger(path)
    assert len(reloaded.all_entries()) == 2

    e1 = reloaded.get("https://a.org/1")
    assert e1.title == "One"
    assert e1.funder == "Funder One"
    assert isinstance(e1.status, GrantStatus)
    assert e1.status is GrantStatus.drafted
    assert e1.fit_score == 7
    assert e1.amount_min == 1000.0
    assert e1.amount_max == 5000.0
    assert e1.focus_areas == ["arts", "youth"]
    assert e1.discovered_at is not None

    assert reloaded.get("https://a.org/2").status is GrantStatus.new


def test_save_creates_parent_directory(tmp_path):
    path = tmp_path / "nested" / "dir" / "ledger.json"
    ledger = Ledger(path)
    ledger.add(_entry("https://a.org/1"))
    ledger.save()
    assert path.is_file()


# ---------------------------------------------------------------------------
# org_slug
# ---------------------------------------------------------------------------

def test_org_slug_replaces_spaces_and_punctuation():
    expected = "Riverside_Youth_Empowerment_Coalition"
    assert org_slug("Riverside Youth Empowerment Coalition") == expected
    assert org_slug("St. Mary's Food Bank") == "St_Mary_s_Food_Bank"


def test_org_slug_strips_edges():
    assert org_slug("  Org Name!  ") == "Org_Name"


def test_org_slug_non_latin_names_get_distinct_stable_fallbacks():
    slug_a = org_slug("紅十字會")
    slug_b = org_slug("赤十字社")
    assert slug_a and slug_b            # never empty
    assert slug_a != slug_b             # different names never collide
    assert slug_a == org_slug("紅十字會")  # deterministic across calls
    assert slug_a.startswith("org_")


def test_for_profile_uses_slug_in_filename(tmp_path):
    ledger = Ledger.for_profile("My Org, Inc.", ledger_dir=tmp_path)
    assert ledger.path == tmp_path / "My_Org_Inc.json"
