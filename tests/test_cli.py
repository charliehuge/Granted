"""
End-to-end tests for granted/cli.py, invoked the way the skills invoke it:
as a script (python3 .../granted/cli.py ...) with the org's data directory
as the working directory.

All tests run in tmp_path; the repo's ledger/, outputs/, and seeds/ are
never touched.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

CLI = Path(__file__).resolve().parent.parent / "granted" / "cli.py"

PROFILE = "profiles/test_org.yaml"

PROFILE_YAML = """\
name: "Test Org"
mission: "Testing the helper CLI"
headquarters_state: "NC"
headquarters_city: "Asheville"
"""


def run_cli(cwd, *args):
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def org_dir(tmp_path):
    (tmp_path / "profiles").mkdir()
    (tmp_path / PROFILE).write_text(PROFILE_YAML, encoding="utf-8")
    return tmp_path


def _add_grant(org_dir, url="https://a.org/grants/arts"):
    result = run_cli(
        org_dir, "add", "--profile", PROFILE,
        "--url", url, "--title", "Arts Grant", "--funder", "A Funder", "--fit", "7",
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["grant_id"]


# ---------------------------------------------------------------------------
# grant-id normalization — update and save-draft accept a trailing slash
# ---------------------------------------------------------------------------

def test_update_accepts_grant_id_with_trailing_slash(org_dir):
    grant_id = _add_grant(org_dir, url="https://a.org/grants/arts")
    result = run_cli(
        org_dir, "update", "--profile", PROFILE,
        "--grant-id", "https://a.org/grants/arts/", "--status", "skipped",
    )
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout)
    assert out["result"] == "updated"
    assert out["grant_id"] == grant_id  # normalized, no trailing slash


def test_save_draft_accepts_grant_id_with_trailing_slash(org_dir):
    _add_grant(org_dir, url="https://a.org/grants/arts")
    result = run_cli(
        org_dir, "save-draft", "--profile", PROFILE,
        "--grant-id", "https://a.org/grants/arts/",
        "--title", "Arts Grant", "--funder", "A Funder",
        "--sections", '{"Summary": "Text."}',
    )
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout)
    assert out["result"] == "saved"
    assert (org_dir / out["draft_path"]).is_file()


# ---------------------------------------------------------------------------
# save-draft — terminal statuses are never silently demoted
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("status", ["submitted", "rejected", "skipped"])
def test_save_draft_refuses_terminal_status(org_dir, status):
    grant_id = _add_grant(org_dir)
    upd = run_cli(
        org_dir, "update", "--profile", PROFILE, "--grant-id", grant_id, "--status", status
    )
    assert upd.returncode == 0, upd.stderr

    result = run_cli(
        org_dir, "save-draft", "--profile", PROFILE,
        "--grant-id", grant_id,
        "--title", "Arts Grant", "--funder", "A Funder",
        "--sections", '{"Summary": "Text."}',
    )
    assert result.returncode == 1
    assert status in result.stderr
    assert "--status new" in result.stderr

    # The ledger record survives untouched.
    listing = run_cli(org_dir, "list", "--profile", PROFILE, "--status", status)
    entries = json.loads(listing.stdout)
    assert [e["grant_id"] for e in entries] == [grant_id]


def test_save_draft_allows_redrafting_drafted_grant(org_dir):
    grant_id = _add_grant(org_dir)
    first = run_cli(
        org_dir, "save-draft", "--profile", PROFILE,
        "--grant-id", grant_id,
        "--title", "Arts Grant", "--funder", "A Funder",
        "--sections", '{"Summary": "Take one."}',
    )
    assert first.returncode == 0, first.stderr
    second = run_cli(
        org_dir, "save-draft", "--profile", PROFILE,
        "--grant-id", grant_id,
        "--title", "Arts Grant", "--funder", "A Funder",
        "--sections", '{"Summary": "Take two."}',
    )
    assert second.returncode == 0, second.stderr


# ---------------------------------------------------------------------------
# seed — explicit vs default seed path behavior
# ---------------------------------------------------------------------------

def test_seed_explicit_missing_path_fails(org_dir):
    result = run_cli(org_dir, "seed", "--profile", PROFILE, "--seeds", "seeds/typo.yaml")
    assert result.returncode == 1
    assert "seed file not found" in result.stderr
    assert "seeds/typo.yaml" in result.stderr


def test_seed_default_missing_path_reports_no_seed_file(org_dir):
    result = run_cli(org_dir, "seed", "--profile", PROFILE)
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout)
    assert out["result"] == "no_seed_file"
    assert out["added"] == 0


def test_seed_malformed_seed_file_fails_with_path(org_dir):
    seed = org_dir / "bad_seed.yaml"
    seed.write_text("grants: not-a-list\n", encoding="utf-8")
    result = run_cli(org_dir, "seed", "--profile", PROFILE, "--seeds", "bad_seed.yaml")
    assert result.returncode == 1
    assert "bad_seed.yaml" in result.stderr
