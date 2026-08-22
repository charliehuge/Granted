"""
Zero-dependency smoke test for the helper CLI.

Run with a bare interpreter — no pip install, no virtualenv:

    python3 tests/zero_dep_smoke.py

Exercises every CLI subcommand end-to-end the way the skills invoke it
(as a script, from an org data directory). CI runs this on the oldest
supported Python with nothing installed, which proves both release claims:
the CLI works on the Python floor and needs no third-party packages.

Deliberately named without the test_ prefix so pytest doesn't collect it.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CLI = REPO / "granted" / "cli.py"

PROFILE = "profiles/test_org.yaml"

PROFILE_YAML = """\
# Smoke-test org — exercises comments, block scalars, lists, and nesting.
name: "Test Org"
mission: |
  Provide tutoring and mentorship to local students.

  A second paragraph, to prove block scalars keep their blank lines.
headquarters_state: "NC"
headquarters_city: "Asheville"
annual_budget: 250000     # inline comment
focus_areas:
  - education
  - youth development
programs:
  - name: "Tutoring"
    description: |
      One-on-one tutoring for K-12 students.
    budget: 100000
    outcomes:
      - "Served 50 students"
previous_answers:
  - question: "Describe the need."
    answer: |
      Students in our county lack access to academic support.
    tags:
      - need
"""

SEED_YAML = """\
grants:
  - url: "https://seeded.org/grant"
    title: "Seeded Grant"
    status: "new"
"""


def run(cwd, *args, expect=0):
    result = subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    assert result.returncode == expect, (
        f"expected exit {expect} from {args!r}, got {result.returncode}\n"
        f"stdout: {result.stdout}\nstderr: {result.stderr}"
    )
    return result


def main() -> None:
    print(f"python {sys.version.split()[0]} — running CLI smoke with no installed packages")
    with tempfile.TemporaryDirectory() as td:
        org = Path(td)
        (org / "profiles").mkdir()
        (org / PROFILE).write_text(PROFILE_YAML, encoding="utf-8")

        # A misspelled profile key must fail loudly (unknown keys are rejected).
        (org / "profiles" / "typo.yaml").write_text(
            PROFILE_YAML + "websit: https://example.org\n", encoding="utf-8"
        )
        bad = run(org, "list", "--profile", "profiles/typo.yaml", expect=1)
        assert "websit" in bad.stderr, bad.stderr

        # Fresh ledger is empty.
        listing = run(org, "list", "--profile", PROFILE)
        assert json.loads(listing.stdout) == []

        # Default seed file missing is a distinguishable no-op...
        seeded = run(org, "seed", "--profile", PROFILE)
        assert json.loads(seeded.stdout)["result"] == "no_seed_file"

        # ...and a real seed file imports.
        (org / "seeds").mkdir()
        (org / "seeds" / "Test_Org.yaml").write_text(SEED_YAML, encoding="utf-8")
        seeded = run(org, "seed", "--profile", PROFILE)
        assert json.loads(seeded.stdout) == {
            "result": "seeded", "added": 1, "seed_file": "seeds/Test_Org.yaml",
        }

        # add dedups by normalized URL and bounds the fit score.
        added = run(
            org, "add", "--profile", PROFILE,
            "--url", "https://a.org/grants/arts/",
            "--title", "Arts Grant", "--funder", "A Funder", "--fit", "8",
            "--notes", "Strong fit",
        )
        grant_id = json.loads(added.stdout)["grant_id"]
        assert grant_id == "https://a.org/grants/arts"
        dup = run(
            org, "add", "--profile", PROFILE,
            "--url", "https://a.org/grants/arts",
            "--title", "Arts Grant", "--funder", "A Funder", "--fit", "8",
        )
        assert json.loads(dup.stdout)["result"] == "already_exists"
        bad_fit = run(
            org, "add", "--profile", PROFILE,
            "--url", "https://a.org/other",
            "--title", "Other", "--funder", "B", "--fit", "99",
            expect=1,
        )
        assert "fit_score" in bad_fit.stderr

        new = json.loads(run(org, "list", "--profile", PROFILE, "--status", "new").stdout)
        assert {e["grant_id"] for e in new} == {"https://seeded.org/grant", grant_id}

        # update flips status; unknown grant IDs exit non-zero.
        run(
            org, "update", "--profile", PROFILE,
            "--grant-id", "https://seeded.org/grant", "--status", "skipped",
        )
        unknown = run(
            org, "update", "--profile", PROFILE,
            "--grant-id", "https://a.org/never-added", "--status", "skipped",
            expect=1,
        )
        assert "is not in the ledger" in unknown.stderr

        # save-draft writes the Markdown and flips the entry to drafted.
        saved = run(
            org, "save-draft", "--profile", PROFILE,
            "--grant-id", grant_id,
            "--title", "Arts Grant", "--funder", "A Funder",
            "--sections", '{"Statement of Need": "Students need support."}',
            "--notes", "Verify the budget before submitting.",
        )
        draft_path = org / json.loads(saved.stdout)["draft_path"]
        content = draft_path.read_text(encoding="utf-8")
        assert "## Statement of Need" in content
        assert "Students need support." in content
        drafted = json.loads(
            run(org, "list", "--profile", PROFILE, "--status", "drafted").stdout
        )
        assert [e["grant_id"] for e in drafted] == [grant_id]

        # status prints the grouped summary.
        status = run(org, "status", "--profile", PROFILE)
        assert "# Grant Ledger — Test Org" in status.stdout
        assert "drafted (1)" in status.stdout
        assert "skipped (1)" in status.stdout

    print("zero-dep smoke: all checks passed")


if __name__ == "__main__":
    main()
