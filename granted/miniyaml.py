"""
Minimal YAML subset loader/dumper — standard library only.

Granted's data files (nonprofit profiles, seed lists) use a small, predictable
slice of YAML: block mappings and sequences, plain/quoted scalars, literal and
folded block scalars, comments, and one-line flow collections. This module
parses exactly that slice so the helper CLI needs no third-party packages.

Strict on purpose: anything outside the subset (anchors, aliases, tags,
multi-line flow collections, multiple documents, tab indentation) raises
MiniYamlError with a line number, so a hand-edited file fails loudly instead
of being silently misread.
"""
from __future__ import annotations

import json
import math

__all__ = ["MiniYamlError", "load", "dump"]


class MiniYamlError(ValueError):
    """Raised when text is malformed or falls outside the supported YAML subset."""


# ---------------------------------------------------------------------------
# Scalars
# ---------------------------------------------------------------------------

_BOOLS = {"true": True, "True": True, "TRUE": True, "false": False, "False": False,
          "FALSE": False}
_NULLS = {"null", "Null", "NULL", "~"}
_NON_NUMBERS = {"nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"}

_ESCAPES = {
    "\\": "\\", '"': '"', "/": "/", "n": "\n", "t": "\t", "r": "\r",
    "0": "\0", "b": "\b", "f": "\f", "a": "\a", " ": " ",
}


def _resolve_scalar(text: str):
    """Resolve a plain (unquoted) scalar to None/bool/int/float, or keep it a string."""
    if text in _NULLS:
        return None
    if text in _BOOLS:
        return _BOOLS[text]
    # Python's int()/float() accept forms YAML doesn't (underscores, spaces),
    # so only attempt numeric resolution on clean candidates. Leading-zero
    # digit strings ("02139" — zip codes, YAML 1.1 octal territory) stay
    # strings rather than resolving to a mangled decimal int.
    if not any(ch in text for ch in " _") and text.lower() not in _NON_NUMBERS:
        body = text[1:] if text[0] in "+-" else text
        if not (len(body) > 1 and body[0] == "0" and body.isdigit()):
            try:
                return int(text)
            except ValueError:
                pass
            try:
                return float(text)
            except ValueError:
                pass
    return text


def _parse_quoted(s: str, pos: int, lineno: int) -> tuple[str, int]:
    """Parse a quoted string starting at s[pos]. Returns (value, index past the close quote)."""
    quote = s[pos]
    i = pos + 1
    out: list[str] = []
    if quote == "'":
        while i < len(s):
            c = s[i]
            if c == "'":
                if i + 1 < len(s) and s[i + 1] == "'":
                    out.append("'")
                    i += 2
                    continue
                return "".join(out), i + 1
            out.append(c)
            i += 1
        raise MiniYamlError(
            f"line {lineno}: unterminated single-quoted string (quotes must close on the same line)"
        )
    while i < len(s):
        c = s[i]
        if c == '"':
            return "".join(out), i + 1
        if c == "\\":
            if i + 1 >= len(s):
                raise MiniYamlError(f"line {lineno}: unterminated escape at end of line")
            esc = s[i + 1]
            if esc == "u":
                hexs = s[i + 2:i + 6]
                if len(hexs) != 4 or any(h not in "0123456789abcdefABCDEF" for h in hexs):
                    raise MiniYamlError(f"line {lineno}: invalid \\u escape (need 4 hex digits)")
                out.append(chr(int(hexs, 16)))
                i += 6
                continue
            mapped = _ESCAPES.get(esc)
            if mapped is None:
                raise MiniYamlError(
                    f"line {lineno}: unsupported escape sequence \\{esc} in double-quoted string"
                )
            out.append(mapped)
            i += 2
            continue
        out.append(c)
        i += 1
    raise MiniYamlError(
        f"line {lineno}: unterminated double-quoted string (quotes must close on the same line)"
    )


def _strip_comment(s: str) -> str:
    """Remove a trailing ' # ...' comment, respecting quoted spans."""
    quote = None
    i = 0
    while i < len(s):
        c = s[i]
        if quote:
            if quote == '"' and c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'" and _quote_opens_span(s, i):
            quote = c
        elif c == "#" and (i == 0 or s[i - 1] in " \t"):
            return s[:i].rstrip()
        i += 1
    return s.rstrip()


def _quote_opens_span(s: str, i: int) -> bool:
    """True if the quote at s[i] starts a quoted scalar.

    A quoted scalar can only begin at the start of a value: the line start,
    directly after a flow separator, or after a separator plus spaces. A quote
    anywhere else (an apostrophe in prose, "rock 'n' roll") is literal text in
    a plain scalar and must not swallow a following ' # ...' comment.
    """
    j = i - 1
    if j < 0:
        return True
    if s[j] in "[{,":
        return True
    if s[j] not in " \t":
        return False
    while j >= 0 and s[j] in " \t":
        j -= 1
    return j < 0 or s[j] in ":,-[{"


def _fold(lines: list[str]) -> tuple[str, int]:
    """Fold lines per YAML folded-scalar rules. Returns (text, trailing_blank_count)."""
    out = ""
    started = False
    pending_blanks = 0
    prev_indented = False
    for ln in lines:
        if not ln.strip():
            pending_blanks += 1
            continue
        indented = ln[0] in (" ", "\t")
        if not started:
            out = ln
            started = True
        else:
            if prev_indented or indented:
                sep = "\n" * (pending_blanks + 1)
            elif pending_blanks:
                sep = "\n" * pending_blanks
            else:
                sep = " "
            out += sep + ln
        prev_indented = indented
        pending_blanks = 0
    return out, pending_blanks


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

class _Parser:
    def __init__(self, text: str):
        if text.startswith("\ufeff"):
            text = text[1:]
        self.lines = text.splitlines()
        self.pos = 0
        # Clip-chomped block scalars keep a trailing newline only if the
        # source actually ends one; splitlines() alone can't tell.
        self.ends_with_newline = text.endswith("\n")

    def error(self, lineno: int, msg: str) -> MiniYamlError:
        return MiniYamlError(f"line {lineno}: {msg}")

    def peek(self):
        """Next significant line as (index, indent, content), or None at end of input."""
        i = self.pos
        while i < len(self.lines):
            raw = self.lines[i]
            if not raw.strip() or raw.lstrip().startswith("#"):
                i += 1
                continue
            lead = len(raw) - len(raw.lstrip(" \t"))
            if "\t" in raw[:lead]:
                raise self.error(i + 1, "tab characters are not allowed in indentation; use spaces")
            return i, lead, raw.strip()
        return None

    # -- documents ----------------------------------------------------------

    def parse(self):
        first = self.peek()
        if first is None:
            return None
        i, _, content = first
        if _strip_comment(content) == "---":
            self.pos = i + 1
            first = self.peek()
            if first is None:
                return None
        value = self.parse_node()
        trailing = self.peek()
        if trailing is not None:
            ti, _, tcontent = trailing
            if _strip_comment(tcontent) in ("---", "..."):
                raise self.error(ti + 1, "multiple YAML documents are not supported")
            raise self.error(ti + 1, f"unexpected content after the document: {tcontent!r}")
        return value

    # -- block structure ----------------------------------------------------

    def parse_node(self):
        """Parse the block node beginning at the next significant line."""
        i, indent, content = self.peek()
        if content == "-" or content.startswith("- "):
            return self.parse_sequence(indent)
        content_nc = _strip_comment(content)
        if _split_key(content_nc, i + 1) is not None:
            return self.parse_mapping(indent)
        self.pos = i + 1
        if content_nc[:1] in ("|", ">"):
            return self._parse_block_scalar(content_nc, indent, i + 1)
        return self._parse_inline_value(content_nc, i + 1)

    def parse_mapping(self, indent: int) -> dict:
        result: dict = {}
        while True:
            nxt = self.peek()
            if nxt is None:
                return result
            i, actual, content = nxt
            if actual < indent:
                return result
            if actual > indent:
                raise self.error(i + 1, f"unexpected indent (expected {indent} spaces)")
            content_nc = _strip_comment(content)
            if content_nc in ("---", "..."):
                raise self.error(i + 1, "multiple YAML documents are not supported")
            split = _split_key(content_nc, i + 1)
            if split is None:
                raise self.error(i + 1, f"expected a 'key: value' mapping entry, got {content!r}")
            key, rest = split
            if not key:
                raise self.error(i + 1, "empty mapping key")
            if key[:1] in ("&", "*", "!"):
                raise self.error(i + 1, "anchors, aliases, and tags (&, *, !) are not supported")
            if key in result:
                raise self.error(i + 1, f"duplicate key {key!r}")
            self.pos = i + 1
            if rest == "":
                result[key] = self._parse_child(indent, allow_same_indent_seq=True)
            elif rest[0] in ("|", ">"):
                result[key] = self._parse_block_scalar(rest, actual, i + 1)
            else:
                result[key] = self._parse_inline_value(rest, i + 1)

    def parse_sequence(self, indent: int) -> list:
        result: list = []
        while True:
            nxt = self.peek()
            if nxt is None:
                return result
            i, actual, content = nxt
            if actual < indent:
                return result
            if actual > indent:
                raise self.error(i + 1, f"unexpected indent (expected {indent} spaces)")
            if not (content == "-" or content.startswith("- ")):
                return result
            if content == "-":
                self.pos = i + 1
                result.append(self._parse_child(indent, allow_same_indent_seq=False))
                continue
            raw = self.lines[i]
            j = raw.index("-", actual) + 1
            while j < len(raw) and raw[j] == " ":
                j += 1
            rest_nc = _strip_comment(raw[j:].strip())
            if rest_nc == "-" or rest_nc.startswith("- "):
                raise self.error(
                    i + 1,
                    "inline nested sequences ('- - x') are not supported; "
                    "put the nested list on its own indented lines",
                )
            if _split_key(rest_nc, i + 1) is not None:
                # A mapping that starts on the dash line. Blank out the dash and
                # re-parse from the first key's column, so the remaining keys of
                # the item (on the following, deeper-indented lines) line up.
                self.lines[i] = " " * j + raw[j:]
                result.append(self.parse_mapping(j))
                continue
            self.pos = i + 1
            if rest_nc == "":
                result.append(None)
            elif rest_nc[0] in ("|", ">"):
                result.append(self._parse_block_scalar(rest_nc, actual, i + 1))
            else:
                result.append(self._parse_inline_value(rest_nc, i + 1))

    def _parse_child(self, parent_indent: int, allow_same_indent_seq: bool):
        """Parse the value that follows a 'key:' line (or a bare '-'), if any."""
        nxt = self.peek()
        if nxt is None:
            return None
        _, actual, content = nxt
        if actual > parent_indent:
            return self.parse_node()
        # YAML allows a sequence under a mapping key at the key's own indent.
        if (
            allow_same_indent_seq
            and actual == parent_indent
            and (content == "-" or content.startswith("- "))
        ):
            return self.parse_sequence(actual)
        return None

    # -- scalar / flow values -----------------------------------------------

    def _parse_block_scalar(self, header: str, key_indent: int, lineno: int) -> str:
        style = header[0]
        rest = header[1:]
        chomp = ""
        if rest[:1] in ("+", "-"):
            chomp = rest[0]
            rest = rest[1:]
        if rest.strip():
            raise self.error(
                lineno,
                f"unsupported block scalar header {header!r} "
                "(explicit indentation indicators are not supported)",
            )
        i = self.pos
        block: list[str] = []
        block_indent = None
        while i < len(self.lines):
            raw = self.lines[i]
            if not raw.strip():
                block.append(raw)
                i += 1
                continue
            # Only spaces count as indentation here — a tab after the block's
            # indentation is scalar content (pasted code, say), not an error.
            lead = len(raw) - len(raw.lstrip(" "))
            if lead <= key_indent:
                break
            if block_indent is None:
                block_indent = lead
            elif lead < block_indent:
                break
            block.append(raw)
            i += 1
        self.pos = i
        if block_indent is None:
            content_lines = ["" for _ in block]
        else:
            content_lines = [ln[block_indent:] for ln in block]
        # Trailing whitespace-only lines are empty lines for chomping purposes.
        j = len(content_lines)
        while j > 0 and not content_lines[j - 1].strip():
            content_lines[j - 1] = ""
            j -= 1
        if style == ">":
            text, trailing = _fold(content_lines)
            body = text + "\n" * trailing
        else:
            body = "\n".join(content_lines)
        # A scalar that runs to the end of a file with no final newline has no
        # trailing line break for clip/keep chomping to preserve.
        at_eof_without_break = self.pos >= len(self.lines) and not self.ends_with_newline
        if chomp == "-":
            return body.rstrip("\n")
        if chomp == "+":
            if not content_lines:
                return ""
            return body if at_eof_without_break else body + "\n"
        clipped = body.rstrip("\n")
        if not clipped:
            return ""
        return clipped if at_eof_without_break else clipped + "\n"

    def _parse_inline_value(self, s: str, lineno: int):
        """Parse a single-line value (already comment-stripped)."""
        if s == "":
            return None
        c = s[0]
        if c in ("'", '"'):
            value, end = _parse_quoted(s, 0, lineno)
            if s[end:].strip():
                raise self.error(
                    lineno, f"unexpected text after quoted value: {s[end:].strip()!r}"
                )
            return value
        if c in ("[", "{"):
            value, end = self._flow_value(s, 0, lineno)
            if s[end:].strip():
                raise self.error(lineno, f"unexpected text after {s[:end]!r}")
            return value
        if c in ("&", "*"):
            raise self.error(
                lineno, "anchors and aliases (&, *) are not supported; write the value out directly"
            )
        if c == "!":
            raise self.error(lineno, "YAML tags (!) are not supported")
        if c == "?" and (len(s) == 1 or s[1] == " "):
            raise self.error(lineno, "complex mapping keys ('? ') are not supported")
        if c == "%":
            raise self.error(lineno, "YAML directives (%) are not supported")
        return _resolve_scalar(s)

    def _flow_value(self, s: str, pos: int, lineno: int):
        pos = _skip_spaces(s, pos)
        if pos >= len(s):
            raise self._unterminated_flow(lineno)
        c = s[pos]
        if c == "[":
            return self._flow_seq(s, pos, lineno)
        if c == "{":
            return self._flow_map(s, pos, lineno)
        if c in ("'", '"'):
            return _parse_quoted(s, pos, lineno)
        if c in ("&", "*", "!"):
            raise self.error(lineno, "anchors, aliases, and tags are not supported")
        end = pos
        while end < len(s) and s[end] not in ",]}":
            end += 1
        text = s[pos:end].strip()
        if not text:
            raise self.error(lineno, "empty entry in flow collection")
        return _resolve_scalar(text), end

    def _flow_seq(self, s: str, pos: int, lineno: int):
        pos = _skip_spaces(s, pos + 1)
        result: list = []
        if pos < len(s) and s[pos] == "]":
            return result, pos + 1
        while True:
            value, pos = self._flow_value(s, pos, lineno)
            result.append(value)
            pos = _skip_spaces(s, pos)
            if pos >= len(s):
                raise self._unterminated_flow(lineno)
            if s[pos] == "]":
                return result, pos + 1
            if s[pos] != ",":
                raise self.error(lineno, f"unexpected {s[pos]!r} in flow sequence")
            pos = _skip_spaces(s, pos + 1)

    def _flow_map(self, s: str, pos: int, lineno: int):
        pos = _skip_spaces(s, pos + 1)
        result: dict = {}
        if pos < len(s) and s[pos] == "}":
            return result, pos + 1
        while True:
            pos = _skip_spaces(s, pos)
            if pos >= len(s):
                raise self._unterminated_flow(lineno)
            if s[pos] in ("'", '"'):
                key, pos = _parse_quoted(s, pos, lineno)
            else:
                end = pos
                while end < len(s) and s[end] not in ":,}":
                    end += 1
                key = s[pos:end].strip()
                pos = end
            pos = _skip_spaces(s, pos)
            if pos >= len(s) or s[pos] != ":":
                raise self.error(lineno, "expected ':' after key in flow mapping")
            value, pos = self._flow_value(s, pos + 1, lineno)
            if key in result:
                raise self.error(lineno, f"duplicate key {key!r} in flow mapping")
            result[key] = value
            pos = _skip_spaces(s, pos)
            if pos >= len(s):
                raise self._unterminated_flow(lineno)
            if s[pos] == "}":
                return result, pos + 1
            if s[pos] != ",":
                raise self.error(lineno, f"unexpected {s[pos]!r} in flow mapping")
            pos += 1

    def _unterminated_flow(self, lineno: int) -> MiniYamlError:
        return self.error(
            lineno,
            "unterminated flow collection — [...] and {...} must close on the same line",
        )


def _skip_spaces(s: str, pos: int) -> int:
    while pos < len(s) and s[pos] == " ":
        pos += 1
    return pos


def _split_key(content: str, lineno: int):
    """Split a comment-stripped line into (key, rest) if it is a mapping entry, else None."""
    if not content:
        return None
    if content[0] in ("'", '"'):
        try:
            key, end = _parse_quoted(content, 0, lineno)
        except MiniYamlError:
            return None
        rest = content[end:].lstrip()
        if rest == ":":
            return key, ""
        if rest.startswith(": "):
            return key, rest[2:].strip()
        return None
    for idx, c in enumerate(content):
        if c == ":" and (idx + 1 == len(content) or content[idx + 1] == " "):
            return content[:idx].strip(), content[idx + 1:].strip()
        if c in "#{}[]\"'":
            # A plain key can't contain these; the line is a scalar (or invalid).
            return None
    return None


def load(text: str):
    """Parse a single YAML document from the supported subset.

    Raises MiniYamlError (with a line number) on malformed input or on YAML
    constructs outside the subset.
    """
    if not isinstance(text, str):
        raise MiniYamlError(f"expected YAML text as a string, got {type(text).__name__}")
    return _Parser(text).parse()


# ---------------------------------------------------------------------------
# Dumper
# ---------------------------------------------------------------------------

def dump(obj) -> str:
    """Serialize a mapping of plain values to deterministic YAML that load() round-trips."""
    if not isinstance(obj, dict):
        raise MiniYamlError(f"dump() supports a mapping at the top level, got {type(obj).__name__}")
    if not obj:
        return "{}\n"
    lines: list[str] = []
    _emit_mapping(obj, 0, lines)
    return "\n".join(lines) + "\n"


def _emit_mapping(d: dict, indent: int, lines: list[str]) -> None:
    pad = " " * indent
    for key, value in d.items():
        key_text = _key_text(key)
        if isinstance(value, dict):
            if value:
                lines.append(f"{pad}{key_text}:")
                _emit_mapping(value, indent + 2, lines)
            else:
                lines.append(f"{pad}{key_text}: {{}}")
        elif isinstance(value, list):
            if value:
                lines.append(f"{pad}{key_text}:")
                _emit_sequence(value, indent + 2, lines)
            else:
                lines.append(f"{pad}{key_text}: []")
        elif _block_style_ok(value):
            _emit_block(f"{pad}{key_text}:", value, indent, lines)
        else:
            lines.append(f"{pad}{key_text}: {_scalar_text(value)}")


def _emit_sequence(items: list, indent: int, lines: list[str]) -> None:
    pad = " " * indent
    for item in items:
        if isinstance(item, dict) and item:
            sub: list[str] = []
            _emit_mapping(item, indent + 2, sub)
            # Hoist the first line of the item onto the dash line.
            lines.append(pad + "- " + sub[0][indent + 2:])
            lines.extend(sub[1:])
        elif isinstance(item, dict):
            lines.append(pad + "- {}")
        elif isinstance(item, list):
            if item:
                lines.append(pad + "-")
                _emit_sequence(item, indent + 2, lines)
            else:
                lines.append(pad + "- []")
        elif _block_style_ok(item):
            _emit_block(pad + "-", item, indent, lines)
        else:
            lines.append(pad + "- " + _scalar_text(item))


def _emit_block(prefix: str, value: str, indent: int, lines: list[str]) -> None:
    if value.endswith("\n"):
        header = "|"
        body = value[:-1].split("\n")
    else:
        header = "|-"
        body = value.split("\n")
    lines.append(f"{prefix} {header}")
    pad = " " * (indent + 2)
    for ln in body:
        lines.append(pad + ln if ln else "")


def _block_style_ok(value) -> bool:
    """True if the value round-trips as a literal block scalar."""
    if not isinstance(value, str) or "\n" not in value:
        return False
    if any(ch in value for ch in _NON_NL_BREAKS):
        return False
    if value.endswith("\n\n"):  # trailing blank lines need keep-chomping; quote instead
        return False
    body = value[:-1] if value.endswith("\n") else value
    line_list = body.split("\n")
    first = line_list[0]
    if not first or first[0] in (" ", "\t"):
        return False
    # A whitespace-only trailing line would be clipped on load; quote instead.
    return all(ln == "" or ln.strip() for ln in line_list)


def _key_text(key) -> str:
    if isinstance(key, str) and _plain_safe(key):
        return key
    if isinstance(key, str):
        return json.dumps(key, ensure_ascii=False)
    raise MiniYamlError(f"mapping keys must be strings, got {type(key).__name__}")


# Line breaks other than \n: splitlines() splits on all of these, so an
# emitted line must never contain one. json.dumps escapes the control-range
# ones unconditionally; the Unicode ones only under ensure_ascii.
_NON_NL_BREAKS = "\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"
_UNICODE_BREAKS = "\x85\u2028\u2029"


def _scalar_text(value) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, float) and not math.isfinite(value):
        raise MiniYamlError("cannot dump non-finite float values (inf/nan)")
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        if _plain_safe(value):
            return value
        if any(ch in value for ch in _UNICODE_BREAKS):
            return json.dumps(value)  # ensure_ascii escapes \x85, \u2028, \u2029
        return json.dumps(value, ensure_ascii=False)
    raise MiniYamlError(f"cannot dump value of type {type(value).__name__}")


def _plain_safe(s: str) -> bool:
    """True if s can be emitted unquoted and load back as the identical string."""
    if not s or s != s.strip():
        return False
    if any(ch in s for ch in "\n\t" + _NON_NL_BREAKS):
        return False
    if s[0] in "-?:,[]{}#&*!|>'\"%@`":
        return False
    if ": " in s or s.endswith(":") or " #" in s:
        return False
    return _resolve_scalar(s) is s
