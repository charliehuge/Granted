"""
Tests for NonprofitProfile — the seam between profile data and its representations.
"""
import pytest
import yaml
from pydantic import ValidationError

from granted.models import NonprofitProfile

EXAMPLE_PROFILE = "profiles/example.yaml"


# ---------------------------------------------------------------------------
# from_yaml_file
# ---------------------------------------------------------------------------

def test_from_yaml_file_loads_name():
    profile = NonprofitProfile.from_yaml_file(EXAMPLE_PROFILE)
    assert profile.name == "Riverside Youth Empowerment Coalition"


def test_from_yaml_file_source_yaml_is_original_file_content():
    profile = NonprofitProfile.from_yaml_file(EXAMPLE_PROFILE)
    with open(EXAMPLE_PROFILE, encoding="utf-8") as f:
        raw = f.read()
    assert profile.source_yaml == raw


def test_from_yaml_file_source_yaml_is_not_reserialized():
    # Re-serialized YAML loses comments and may reorder keys.
    # Verifies we're preserving the original bytes, not dumping the parsed dict.
    profile = NonprofitProfile.from_yaml_file(EXAMPLE_PROFILE)
    reserialized = yaml.dump(profile.model_dump(), allow_unicode=True, default_flow_style=False)
    assert profile.source_yaml != reserialized


def test_from_yaml_file_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        NonprofitProfile.from_yaml_file("profiles/does_not_exist.yaml")


def test_from_yaml_file_invalid_yaml_raises():
    import os
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False, encoding="utf-8") as f:
        f.write("name: [\nbad yaml")
        tmp = f.name
    try:
        with pytest.raises(yaml.YAMLError):
            NonprofitProfile.from_yaml_file(tmp)
    finally:
        os.unlink(tmp)


def test_from_yaml_file_missing_required_field_raises():
    import os
    import tempfile
    # 'mission' is required; omitting it should raise a validation error
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False, encoding="utf-8") as f:
        f.write("name: Test Org\nheadquarters_state: NC\nheadquarters_city: Asheville\n")
        tmp = f.name
    try:
        with pytest.raises(ValidationError):
            NonprofitProfile.from_yaml_file(tmp)
    finally:
        os.unlink(tmp)


# ---------------------------------------------------------------------------
# source_yaml — programmatic construction fallback
# ---------------------------------------------------------------------------

def _minimal_profile(**kwargs) -> NonprofitProfile:
    defaults = dict(
        name="Test Org",
        mission="Help people",
        headquarters_state="NC",
        headquarters_city="Asheville",
    )
    return NonprofitProfile(**{**defaults, **kwargs})


def test_programmatic_source_yaml_is_non_empty():
    profile = _minimal_profile()
    assert profile.source_yaml


def test_programmatic_source_yaml_contains_field_values():
    profile = _minimal_profile(name="Demo Nonprofit", mission="Serve the community")
    assert "Demo Nonprofit" in profile.source_yaml
    assert "Serve the community" in profile.source_yaml


def test_programmatic_source_yaml_is_valid_yaml():
    profile = _minimal_profile()
    parsed = yaml.safe_load(profile.source_yaml)
    assert parsed["name"] == "Test Org"


# ---------------------------------------------------------------------------
# Pydantic validation
# ---------------------------------------------------------------------------

def test_annual_budget_parsed_from_string():
    profile = _minimal_profile(annual_budget="$1,250,000")
    assert profile.annual_budget == 1_250_000.0


def test_program_budget_parsed_from_string():
    program = {"name": "P1", "description": "Desc", "budget": "$50,000"}
    profile = _minimal_profile(programs=[program])
    assert profile.programs[0].budget == 50_000.0
