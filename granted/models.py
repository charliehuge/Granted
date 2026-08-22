"""
Data models for Granted — validated with the standard library only.

The invariants the rest of the codebase (and the skills) rely on:
- NonprofitProfile rejects unknown keys, so profile typos fail loudly instead
  of being silently dropped.
- LedgerEntry validates on attribute assignment, and validates *before*
  assigning, so a failed update can never leave a bad value behind.
- fit_score is bounded 1-10.
"""
from __future__ import annotations

import logging
from enum import Enum

from . import miniyaml

logger = logging.getLogger(__name__)


class ValidationError(ValueError):
    """Raised when model data fails validation."""


def _parse_currency(v) -> float | None:
    """Accept '$1,234.56', '1234.56', or None.

    Unparseable values ("TBD", "50k", "unknown") are treated as unknown and
    return None rather than failing the whole profile load.
    """
    if v is None:
        return None
    if isinstance(v, bool):
        logger.warning("Could not parse %r as a dollar amount; treating as unknown", v)
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.replace("$", "").replace(",", "").strip())
        except ValueError:
            logger.warning("Could not parse %r as a dollar amount; treating as unknown", v)
            return None
    logger.warning("Could not parse %r as a dollar amount; treating as unknown", v)
    return None


# ---------------------------------------------------------------------------
# Field validators — each takes (field name, value), returns the normalized
# value, and raises ValidationError (naming the field) on bad input.
# ---------------------------------------------------------------------------

def _req_str(name: str, value):
    if not isinstance(value, str):
        raise ValidationError(f"{name}: expected a string, got {type(value).__name__}")
    return value


def _opt_str(name: str, value):
    if value is None:
        return None
    return _req_str(name, value)


def _opt_int(name: str, value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValidationError(f"{name}: expected an integer, got a boolean")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            pass
    raise ValidationError(f"{name}: expected an integer, got {value!r}")


def _opt_float(name: str, value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValidationError(f"{name}: expected a number, got a boolean")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            pass
    raise ValidationError(f"{name}: expected a number, got {value!r}")


def _currency(name: str, value):
    return _parse_currency(value)


def _str_list(name: str, value):
    if not isinstance(value, list):
        raise ValidationError(f"{name}: expected a list of strings, got {type(value).__name__}")
    for idx, item in enumerate(value):
        if not isinstance(item, str):
            raise ValidationError(
                f"{name}[{idx}]: expected a string, got {type(item).__name__}"
            )
    return list(value)


def _str_dict(name: str, value):
    if not isinstance(value, dict):
        raise ValidationError(f"{name}: expected a mapping, got {type(value).__name__}")
    for k, v in value.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise ValidationError(f"{name}: keys and values must all be strings")
    return dict(value)


def _fit_score(name: str, value):
    value = _opt_int(name, value)
    if value is not None and not 1 <= value <= 10:
        raise ValidationError(f"{name}: must be between 1 and 10, got {value}")
    return value


# ---------------------------------------------------------------------------
# Model base
# ---------------------------------------------------------------------------

_REQUIRED = object()


def _none():
    return None


class _Model:
    """Keyword-constructed model with per-field validators.

    Subclasses declare `_fields`: {name: (validator, default)} where default is
    _REQUIRED or a zero-argument factory. Unknown constructor keywords are
    ignored unless `_forbid_unknown_keys` is set; assignments are validated
    when `_validate_assignment` is set.
    """

    _fields: dict = {}
    _forbid_unknown_keys = False
    _validate_assignment = False
    _unknown_key_hint = ""

    def __init__(self, **data):
        fields = self._fields
        if self._forbid_unknown_keys:
            unknown = sorted(k for k in data if k not in fields)
            if unknown:
                hint = f" {self._unknown_key_hint}" if self._unknown_key_hint else ""
                raise ValidationError(
                    f"{type(self).__name__}: unknown field(s) "
                    f"{', '.join(repr(k) for k in unknown)}.{hint}"
                )
        missing = [k for k, (_, default) in fields.items()
                   if default is _REQUIRED and k not in data]
        if missing:
            raise ValidationError(
                f"{type(self).__name__}: missing required field(s): {', '.join(missing)}"
            )
        for name, (validator, default) in fields.items():
            value = data[name] if name in data else default()
            object.__setattr__(self, name, validator(name, value))

    def __setattr__(self, name, value):
        if name.startswith("_") or not self._validate_assignment:
            object.__setattr__(self, name, value)
            return
        spec = self._fields.get(name)
        if spec is None:
            raise ValidationError(f"{type(self).__name__} has no field {name!r}")
        object.__setattr__(self, name, spec[0](name, value))

    def __repr__(self):
        fields = ", ".join(f"{k}={getattr(self, k)!r}" for k in self._fields)
        return f"{type(self).__name__}({fields})"

    @classmethod
    def from_dict(cls, data):
        """Build from a mapping, ignoring unknown keys (tolerant loader for stored data)."""
        if not isinstance(data, dict):
            raise ValidationError(
                f"{cls.__name__}: expected a mapping, got {type(data).__name__}"
            )
        return cls(**{k: v for k, v in data.items() if isinstance(k, str) and k in cls._fields})

    def to_dict(self) -> dict:
        return {name: _plain(getattr(self, name)) for name in self._fields}


def _plain(value):
    if isinstance(value, _Model):
        return value.to_dict()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def _model_list(name: str, value, model_cls):
    if not isinstance(value, list):
        raise ValidationError(f"{name}: expected a list, got {type(value).__name__}")
    out = []
    for idx, item in enumerate(value):
        if isinstance(item, model_cls):
            out.append(item)
        elif isinstance(item, dict):
            try:
                out.append(model_cls.from_dict(item))
            except ValidationError as e:
                raise ValidationError(f"{name}[{idx}]: {e}") from e
        else:
            raise ValidationError(
                f"{name}[{idx}]: expected a mapping, got {type(item).__name__}"
            )
    return out


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class Program(_Model):
    _fields = {
        "name": (_req_str, _REQUIRED),
        "description": (_req_str, _REQUIRED),
        "budget": (_currency, _none),
        "target_population": (_opt_str, _none),
        "outcomes": (_str_list, list),
    }


class PreviousAnswer(_Model):
    """A reusable answer from a past grant application.

    Tags help the agent find the right answer for each question.
    Common tags: mission, need, outcomes, evaluation, sustainability, budget, staff.
    """

    _fields = {
        "question": (_req_str, _REQUIRED),
        "answer": (_req_str, _REQUIRED),
        "tags": (_str_list, list),
    }


def _program_list(name: str, value):
    return _model_list(name, value, Program)


def _previous_answer_list(name: str, value):
    return _model_list(name, value, PreviousAnswer)


class NonprofitProfile(_Model):
    """Complete profile of a nonprofit organization used for grant matching and drafting."""

    # Reject unknown keys so profile typos (e.g. "websit:") fail loudly instead
    # of being silently dropped.
    _forbid_unknown_keys = True
    _unknown_key_hint = "Valid fields are documented in profiles/template.yaml."

    _fields = {
        # Basic info
        "name": (_req_str, _REQUIRED),
        "ein": (_opt_str, _none),
        "website": (_opt_str, _none),
        "mission": (_req_str, _REQUIRED),
        "vision": (_opt_str, _none),
        "founded_year": (_opt_int, _none),
        # Classification
        "org_type": (_req_str, lambda: "501c3"),
        "focus_areas": (_str_list, list),
        # Geographic
        "headquarters_state": (_req_str, _REQUIRED),
        "headquarters_city": (_req_str, _REQUIRED),
        "service_areas": (_str_list, list),
        # Financial
        "annual_budget": (_currency, _none),
        "current_fiscal_year": (_opt_int, _none),
        # Programs
        "programs": (_program_list, list),
        # Staff
        "executive_director": (_opt_str, _none),
        "staff_count": (_opt_int, _none),
        "volunteer_count": (_opt_int, _none),
        # Impact
        "people_served_annually": (_opt_int, _none),
        "key_statistics": (_str_list, list),
        # History and context
        "history": (_opt_str, _none),
        "partnerships": (_str_list, list),
        "awards_recognition": (_str_list, list),
        # Content library: previous answers to grant questions, reusable across applications
        "previous_answers": (_previous_answer_list, list),
    }

    def __init__(self, **data):
        object.__setattr__(self, "_source_yaml", "")
        super().__init__(**data)

    @classmethod
    def from_yaml_file(cls, path: str) -> NonprofitProfile:
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        data = miniyaml.load(raw)
        if not isinstance(data, dict):
            raise ValidationError(
                f"profile {path} must be a YAML mapping of profile fields, "
                f"got {type(data).__name__}"
            )
        obj = cls(**data)
        obj._source_yaml = raw
        return obj

    @property
    def source_yaml(self) -> str:
        if self._source_yaml:
            return self._source_yaml
        return miniyaml.dump(self.to_dict())


class GrantStatus(str, Enum):
    new = "new"           # discovered, not yet drafted
    drafting = "drafting" # legacy — kept so existing ledgers load; never set by the current flow
    drafted = "drafted"   # draft saved, awaiting human review
    submitted = "submitted"  # human has submitted the application
    rejected = "rejected" # not a fit, or deadline passed — skip on future runs
    skipped = "skipped"   # manually excluded by user


def _status(name: str, value):
    if isinstance(value, GrantStatus):
        return value
    if isinstance(value, str):
        try:
            return GrantStatus(value)
        except ValueError:
            pass
    valid = ", ".join(s.value for s in GrantStatus)
    raise ValidationError(f"{name}: {value!r} is not one of: {valid}")


class LedgerEntry(_Model):
    """A grant opportunity tracked in the org's grant ledger."""

    # Validate on field assignment so Ledger.update can't write values that
    # would fail validation on the next load.
    _validate_assignment = True

    _fields = {
        "grant_id": (_req_str, _REQUIRED),     # normalized URL used as stable ID
        "url": (_req_str, _REQUIRED),
        "title": (_opt_str, _none),
        "funder": (_opt_str, _none),
        "deadline": (_opt_str, _none),
        "amount_min": (_opt_float, _none),
        "amount_max": (_opt_float, _none),
        "description": (_opt_str, _none),
        "focus_areas": (_str_list, list),
        "status": (_status, lambda: GrantStatus.new),
        "fit_score": (_fit_score, _none),      # agent-assigned, 1-10
        "draft_path": (_opt_str, _none),       # path to saved Markdown draft
        "notes": (_opt_str, _none),
        "discovered_at": (_opt_str, _none),
        "drafted_at": (_opt_str, _none),
    }


class ApplicationDraft(_Model):
    """A drafted grant application."""

    _fields = {
        "grant_id": (_req_str, _REQUIRED),
        "grant_title": (_req_str, _REQUIRED),
        "funder": (_req_str, _REQUIRED),
        "nonprofit_name": (_req_str, _REQUIRED),
        "deadline": (_opt_str, _none),
        "amount_requested": (_opt_float, _none),
        "sections": (_str_dict, dict),
        "notes": (_opt_str, _none),
    }
