"""
Tests for the stdlib YAML-subset loader/dumper.

Two layers: unit tests for each supported construct (and a clear error for
each unsupported one), plus end-to-end loads of the repo's real data files —
profiles/example.yaml, profiles/template.yaml, and seeds/example.yaml are the
contract this parser exists to serve.
"""
from pathlib import Path

import pytest

from granted.miniyaml import MiniYamlError, dump, load

REPO = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Scalars
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("key: hello", "hello"),
        ("key: hello world", "hello world"),
        ("key: 42", 42),
        ("key: -7", -7),
        ("key: 3.5", 3.5),
        ("key: true", True),
        ("key: false", False),
        ("key: null", None),
        ("key: ~", None),
        ("key:", None),
        ('key: "42"', "42"),
        ('key: "true"', "true"),
        ("key: '42'", "42"),
        ("key: 2026-07-15", "2026-07-15"),      # dates stay strings
        ("key: yes", "yes"),                     # YAML 1.2: not a boolean
        ("key: no", "no"),
        ("key: 1_000", "1_000"),                 # YAML has no underscore ints
        ("key: nan", "nan"),                     # not resolved to float("nan")
        ("key: 02139", "02139"),                 # leading-zero zip codes stay strings
        ("key: -042", "-042"),
        ("key: 0", 0),
        ("key: 0.5", 0.5),
        ("key: ?maybe", "?maybe"),               # only '? ' is reserved
        ("key: https://example.org/#anchor", "https://example.org/#anchor"),
        ("key: value: with colon", "value: with colon"),
    ],
)
def test_scalar_resolution(text, expected):
    assert load(text) == {"key": expected}


def test_quoted_string_escapes():
    assert load(r'key: "a\nb\tc \"q\" \\ \u00e9"') == {"key": 'a\nb\tc "q" \\ é'}


def test_single_quote_escaping():
    assert load("key: 'it''s fine'") == {"key": "it's fine"}


def test_unknown_double_quote_escape_errors():
    with pytest.raises(MiniYamlError, match="escape"):
        load(r'key: "\q"')


def test_unterminated_quote_errors_with_line_number():
    with pytest.raises(MiniYamlError, match="line 2"):
        load('a: ok\nb: "unterminated')


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------

def test_full_line_and_inline_comments():
    text = (
        "# leading comment\n"
        "a: 1   # trailing comment\n"
        "  # indented comment\n"
        'b: "kept # not a comment"\n'
        "c: path#fragment\n"
    )
    assert load(text) == {"a": 1, "b": "kept # not a comment", "c": "path#fragment"}


def test_apostrophe_in_plain_scalar_does_not_swallow_comment():
    # A mid-word quote is literal prose, not the start of a quoted span; the
    # trailing comment must still be stripped.
    assert load("notes: it's a strong fit # verify eligibility first") == {
        "notes": "it's a strong fit"
    }
    assert load("notes: rock 'n' roll # c") == {"notes": "rock 'n' roll"}
    assert load("notes: rock 'n roll # c") == {"notes": "rock 'n roll"}


# ---------------------------------------------------------------------------
# Mappings and sequences
# ---------------------------------------------------------------------------

def test_nested_mapping():
    assert load("outer:\n  inner: 1\n  other: 2\nafter: 3") == {
        "outer": {"inner": 1, "other": 2},
        "after": 3,
    }


def test_sequence_of_scalars():
    assert load("items:\n  - a\n  - b\n") == {"items": ["a", "b"]}


def test_sequence_at_same_indent_as_key():
    assert load("items:\n- a\n- b\nafter: 1") == {"items": ["a", "b"], "after": 1}


def test_sequence_of_mappings_inline_first_key():
    text = (
        "programs:\n"
        "  - name: One\n"
        "    budget: 10\n"
        "  - name: Two\n"
        "    outcomes:\n"
        "      - x\n"
        "      - y\n"
    )
    assert load(text) == {
        "programs": [
            {"name": "One", "budget": 10},
            {"name": "Two", "outcomes": ["x", "y"]},
        ]
    }


def test_bare_dash_item_with_nested_block():
    assert load("items:\n  -\n    name: One\n") == {"items": [{"name": "One"}]}


def test_quoted_keys():
    assert load('"a key": 1\n\'other\': 2') == {"a key": 1, "other": 2}


def test_duplicate_key_errors():
    with pytest.raises(MiniYamlError, match="duplicate key"):
        load("a: 1\na: 2")


def test_unexpected_indent_errors():
    with pytest.raises(MiniYamlError, match="indent"):
        load("a: 1\n    b: 2")


def test_top_level_sequence():
    assert load("- a\n- b\n") == ["a", "b"]


def test_empty_document_is_none():
    assert load("") is None
    assert load("# only comments\n") is None


def test_leading_document_marker_is_allowed():
    assert load("---\na: 1\n") == {"a": 1}
    assert load("--- # a comment\na: 1\n") == {"a": 1}


# ---------------------------------------------------------------------------
# Block scalars
# ---------------------------------------------------------------------------

def test_literal_block_scalar_clip():
    assert load("key: |\n  line one\n  line two\n") == {"key": "line one\nline two\n"}


def test_literal_block_scalar_keeps_internal_blank_lines():
    text = "key: |\n  para one\n\n  para two\nafter: 1"
    assert load(text) == {"key": "para one\n\npara two\n", "after": 1}


def test_literal_block_scalar_strip_and_keep_chomping():
    assert load("key: |-\n  text\n") == {"key": "text"}
    assert load("key: |+\n  text\n\n\nafter: 1") == {"key": "text\n\n\n", "after": 1}


def test_blank_only_keep_chomped_block():
    assert load("key: |+\n\n\nafter: 1") == {"key": "\n\n", "after": 1}


def test_clip_block_scalar_at_eof_without_trailing_newline():
    # The source has no final line break, so clip has nothing to preserve.
    assert load("key: |\n  text") == {"key": "text"}
    assert load("key: |\n  text\n") == {"key": "text\n"}


def test_tab_inside_block_scalar_content_is_preserved():
    assert load("key: |\n  line one\n  \tindented with tab\n") == {
        "key": "line one\n\tindented with tab\n"
    }


def test_whitespace_only_line_inside_literal_block_keeps_spaces():
    assert load("key: |\n  a\n    \n  b\n") == {"key": "a\n  \nb\n"}


def test_literal_block_scalar_preserves_deeper_indentation():
    text = "key: |\n  def f():\n      return 1\n"
    assert load(text) == {"key": "def f():\n    return 1\n"}


def test_folded_block_scalar():
    assert load("key: >\n  folded into\n  one line\n") == {"key": "folded into one line\n"}


def test_folded_block_scalar_blank_line_becomes_newline():
    assert load("key: >\n  para one\n\n  para two\n") == {"key": "para one\npara two\n"}


def test_folded_block_scalar_more_indented_lines_kept_literal():
    text = "key: >\n  intro\n    indented\n  outro\n"
    assert load(text) == {"key": "intro\n  indented\noutro\n"}


def test_block_scalar_in_sequence_item():
    text = "items:\n  - |\n    body text\n  - plain\n"
    assert load(text) == {"items": ["body text\n", "plain"]}


def test_block_scalar_explicit_indent_indicator_unsupported():
    with pytest.raises(MiniYamlError, match="block scalar"):
        load("key: |2\n    text\n")


# ---------------------------------------------------------------------------
# Flow collections
# ---------------------------------------------------------------------------

def test_empty_flow_collections():
    assert load("a: []\nb: {}") == {"a": [], "b": {}}


def test_flow_sequence_and_mapping():
    assert load('a: [1, two, "three"]\nb: {x: 1, y: ok}') == {
        "a": [1, "two", "three"],
        "b": {"x": 1, "y": "ok"},
    }


def test_nested_flow():
    assert load("a: {inner: [1, 2]}") == {"a": {"inner": [1, 2]}}


def test_unterminated_flow_errors():
    with pytest.raises(MiniYamlError, match="flow"):
        load("grants: [unclosed")


def test_multiline_flow_unsupported():
    with pytest.raises(MiniYamlError):
        load("name: [\nbad yaml")


# ---------------------------------------------------------------------------
# Unsupported constructs fail loudly
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("text", "match"),
    [
        ("a: &anchor 1", "anchor"),
        ("a: *alias", "anchor"),
        ("a: !!str 1", "tag"),
        ("a: 1\n---\nb: 2", "multiple YAML documents"),
        ("\ta: 1", "tab"),
        ("a:\n\t- x", "tab"),
        ("items:\n  - - nested\n", "inline nested sequences"),
    ],
)
def test_unsupported_constructs_error(text, match):
    with pytest.raises(MiniYamlError, match=match):
        load(text)


def test_errors_carry_line_numbers():
    with pytest.raises(MiniYamlError, match="line 3"):
        load("a: 1\nb: 2\nc: &nope 3")


# ---------------------------------------------------------------------------
# Real data files — the contract this parser exists to serve
# ---------------------------------------------------------------------------

def test_loads_example_profile():
    data = load((REPO / "profiles" / "example.yaml").read_text(encoding="utf-8"))
    assert data["name"] == "Riverside Youth Empowerment Coalition"
    assert data["ein"] == "47-1234567"
    assert data["annual_budget"] == 750000
    assert data["mission"].startswith("The Riverside Youth Empowerment Coalition")
    assert data["mission"].endswith("future.\n")
    assert len(data["focus_areas"]) == 7
    assert len(data["programs"]) == 3
    assert data["programs"][0]["name"] == "STEM Academy"
    assert data["programs"][0]["budget"] == 300000
    assert len(data["programs"][0]["outcomes"]) == 4
    answer = data["previous_answers"][0]["answer"]
    assert "\n\n" in answer  # paragraph breaks inside block scalars survive
    assert data["previous_answers"][0]["tags"][0] == "need"


def test_loads_template_profile():
    data = load((REPO / "profiles" / "template.yaml").read_text(encoding="utf-8"))
    assert data["name"] == "Your Organization Name"
    assert data["annual_budget"] == 500000  # inline comment stripped
    assert data["service_areas"] == ["Los Angeles, CA", "Long Beach, CA"]
    assert data["programs"][0]["name"] == "After-School Tutoring"
    assert len(data["previous_answers"]) == 6


def test_loads_example_seeds():
    data = load((REPO / "seeds" / "example.yaml").read_text(encoding="utf-8"))
    grants = data["grants"]
    assert len(grants) == 3
    assert grants[0]["url"] == "https://www.somearts.org/grants/community-arts"
    assert grants[2]["status"] == "submitted"


# ---------------------------------------------------------------------------
# Dumper
# ---------------------------------------------------------------------------

def test_dump_round_trips_example_profile():
    from granted.models import NonprofitProfile

    profile = NonprofitProfile.from_yaml_file(str(REPO / "profiles" / "example.yaml"))
    data = profile.to_dict()
    assert load(dump(data)) == data


def test_dump_quotes_ambiguous_strings():
    data = {"a": "42", "b": "true", "c": "null", "d": "- leading dash", "e": "x: y"}
    assert load(dump(data)) == data


def test_dump_multiline_strings_as_block_scalars():
    data = {"text": "para one\n\npara two\n"}
    out = dump(data)
    assert "|" in out
    assert load(out) == data


def test_dump_handles_awkward_strings_via_quoting():
    data = {"a": "trailing blank\n\n", "b": " leading space", "c": "line\n  \nweird blank"}
    assert load(dump(data)) == data


def test_dump_strings_with_unusual_line_breaks_round_trip():
    # splitlines() splits on more than \n; these must be quoted, never emitted raw.
    data = {"a": "x\ry", "b": "x\x85y", "c": "para\u2028sep", "d": "mixed\rin\nlines\n"}
    assert load(dump(data)) == data


def test_dump_non_finite_float_errors():
    with pytest.raises(MiniYamlError, match="non-finite"):
        dump({"a": float("inf")})
    with pytest.raises(MiniYamlError, match="non-finite"):
        dump({"a": float("nan")})


def test_dump_scalars_and_empties():
    data = {"i": 3, "f": 2.5, "t": True, "n": None, "empty_list": [], "empty_map": {}}
    assert load(dump(data)) == data


def test_dump_nested_structures():
    data = {
        "programs": [
            {"name": "One", "outcomes": ["a", "b"], "budget": 10.0},
            {"name": "Two", "description": "multi\nline\n"},
        ],
        "tags": ["x", "y"],
    }
    assert load(dump(data)) == data
