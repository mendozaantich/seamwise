# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Versioned, integrity-checked rule sets.

Every numeric default of the framework lives in a JSON rule set, not in code. The canonical rule
set shipped with the package is pinned by its SHA-256 digest: if the file is altered, loading it as
canonical fails. Organizations may calibrate their own rule set (Section 3.3), but every result
records which rule set produced it and whether it is the author's canonical one, so a modified rule
set can never be passed off as the original.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .errors import RulesetIntegrityError, ValidationError
from .model import Archetype, Measure

# The id and file name date from the project's first name and are pinned by SHA-256: renaming them
# would change the digest, break `--require-canonical` and diverge from the registered deposit.
CANONICAL_FILE = "wpc-ruleset-1.1.json"
CANONICAL_SHA256 = "ac29ea872de332f82e47971343dd8c12337f94b8a21d8f57af153d475804fadb"

_TABLE_KEYS = {Measure.TIME: "time_hours", Measure.COST: "cost_pct", Measure.IMPACT: "impact_pct"}
_REQUIRED = (
    "ruleset_id",
    "framework_version",
    "boundary_convention",
    "archetype_tables",
    "reach",
    "calibration",
    "escalation",
    "convergence",
    "criticality",
    "collision",
    "deep_trigger",
    "congruence",
    "trigger_rule",
    "rhythm",
    "response_tiers",
)


def canonical_json(data: Any) -> bytes:
    """Deterministic serialization used for every digest in the package."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(data: Any) -> str:
    return hashlib.sha256(canonical_json(data)).hexdigest()


def checked_digest(data: Any, what: str = "rule set") -> str:
    """`digest` at a trust boundary: a document that cannot be hashed is the document's fault.

    `json.loads` accepts a lone surrogate escape, and the Python string it produces cannot be
    encoded as UTF-8, so hashing a document that holds one raised `UnicodeEncodeError` — the
    fourth site of that class after `save_history` (3 December) and `ai/assist.py` (4 December).
    Deep nesting raises `RecursionError` here and not in the parser, because the accelerated
    parser does not recurse through Python frames: what recurses is everything that walks the
    structure afterwards, this hash among them.
    """
    try:
        return digest(data)
    except RecursionError as exc:
        raise RulesetIntegrityError(f"{what} is nested too deeply to hash") from exc
    except (TypeError, ValueError) as exc:
        raise RulesetIntegrityError(f"{what} cannot be serialized for hashing: {exc}") from exc


def _freeze(obj: Any) -> Any:
    if isinstance(obj, dict):
        return MappingProxyType({k: _freeze(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(_freeze(v) for v in obj)
    return obj


@dataclass(frozen=True)
class Ruleset:
    ruleset_id: str
    sha256: str
    canonical: bool
    data: Mapping[str, Any]

    # ---- accessors -------------------------------------------------------------------------
    def boundaries(self, measure: Measure, archetype: Archetype) -> tuple[float, ...]:
        try:
            table: tuple[float, ...] = self.data["archetype_tables"][_TABLE_KEYS[measure]][archetype.value]
        except (AttributeError, KeyError, TypeError) as exc:
            raise ValidationError(f"no boundary table for measure {measure!r} and archetype {archetype!r}") from exc
        return table

    def section(self, name: str) -> Mapping[str, Any]:
        try:
            section: Mapping[str, Any] = self.data[name]
        except (KeyError, TypeError) as exc:
            raise ValidationError(
                f"unknown rule set section {name!r}; this rule set defines {', '.join(sorted(self.data))}"
            ) from exc
        return section

    # ---- construction ----------------------------------------------------------------------
    @classmethod
    def from_mapping(cls, data: Mapping[str, Any], *, expect_canonical: bool = False) -> Ruleset:
        _validate(data)
        sha = checked_digest(data)
        canonical = sha == CANONICAL_SHA256
        if expect_canonical and not canonical:
            raise RulesetIntegrityError(
                f"canonical rule set digest mismatch: expected {CANONICAL_SHA256}, got {sha}. "
                "The file has been modified; load it as a custom rule set instead."
            )
        rid = str(data["ruleset_id"])
        if not canonical and rid == "wpc-1.1":
            rid = "wpc-1.1+modified"  # a modified copy may not present itself as canonical
        try:
            frozen = _freeze(dict(data))
        except RecursionError as exc:  # `_freeze` walks the parsed structure, so it recurses
            raise RulesetIntegrityError("rule set is nested too deeply to freeze") from exc
        return cls(rid, sha, canonical, frozen)

    @classmethod
    def from_file(cls, path: str | Path) -> Ruleset:
        # `ValueError` rather than `json.JSONDecodeError`: a file that is not UTF-8 raises
        # `UnicodeDecodeError`, an integer literal above CPython's 4300-digit conversion limit
        # raises a bare `ValueError`, and a path containing a NUL byte raises one too. All three
        # are ways a file can be wrong, and all three escaped as the decoder's or the OS's error.
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RulesetIntegrityError(f"cannot read rule set {path}: {exc}") from exc
        except RecursionError as exc:
            # Version-dependent: CPython 3.12 and later parse 3000 levels without recursing
            # through Python frames, 3.10 and 3.11 raise here at about 1000. CI runs all four,
            # so where the recursion happens is not something a caller can be asked to know.
            raise RulesetIntegrityError(f"rule set {path} is nested too deeply to read") from exc
        return cls.from_mapping(data)


def _bounds(value: Any, where: str, *, non_negative: bool = False) -> None:
    """Four real, finite, strictly increasing numbers.

    Finiteness is checked before the ordering, because a non-finite value defeats the ordering
    check itself: every comparison against NaN is False, so `a >= b` never fires and a table
    holding NaN passes as "strictly increasing". Downstream, `band_from_boundaries` bisects that
    table, which is no longer sorted, and returns a band nobody can account for.
    """
    if not isinstance(value, (list, tuple)):
        raise RulesetIntegrityError(f"{where} must be a list of 4 numbers, got {type(value).__name__}")
    if len(value) != 4:
        raise RulesetIntegrityError(f"{where}: need 4 bounds, got {len(value)}")
    for b in value:
        # `isinstance(True, int)` is True, so booleans are excluded by name.
        if isinstance(b, bool) or not isinstance(b, (int, float)):
            raise RulesetIntegrityError(f"{where}: {b!r} is not a number")
        if isinstance(b, float) and not math.isfinite(b):
            raise RulesetIntegrityError(f"{where}: {b!r} is not finite")
        if non_negative and b < 0:
            raise RulesetIntegrityError(f"{where}: bounds must be non-negative, got {b!r}")
    if any(a >= b for a, b in itertools.pairwise(value)):
        raise RulesetIntegrityError(f"{where}: bounds must be strictly increasing")


def _object(value: Any, where: str) -> Mapping[str, Any]:
    """A section that is not an object is not a section: say so instead of indexing it."""
    if not isinstance(value, Mapping):
        raise RulesetIntegrityError(f"{where} must be an object, got {type(value).__name__}")
    return value


def _validate(data: Mapping[str, Any]) -> None:
    _object(data, "rule set")
    missing = [k for k in _REQUIRED if k not in data]
    if missing:
        raise RulesetIntegrityError(f"rule set missing sections: {missing}")
    if data["boundary_convention"] != "lower-inclusive":
        raise RulesetIntegrityError("only the lower-inclusive boundary convention (v1.1) is supported")
    tables = _object(data["archetype_tables"], "archetype_tables")
    for key in _TABLE_KEYS.values():
        table = _object(tables.get(key, {}), f"archetype_tables.{key}")
        for arch in Archetype:
            _bounds(table.get(arch.value), f"{key}.{arch.value}", non_negative=True)
    calibration = _object(data["calibration"], "calibration")
    if "robust_z_boundaries" not in calibration:
        raise RulesetIntegrityError("calibration.robust_z_boundaries is missing")
    # The same check as the archetype tables, which it did not share: this one tested only the
    # length and the ordering, so four characters, four booleans or four alphabetically ordered
    # strings passed, and a NaN or an Infinity passed as well.
    _bounds(calibration["robust_z_boundaries"], "calibration.robust_z_boundaries")
    # An object, not just something `sorted` happens to order: `sorted("12345")` is
    # `["1", "2", "3", "4", "5"]`, so the string "12345" passed this check and was stored as a
    # rule set whose five response tiers are five characters.
    tiers = _object(data["response_tiers"], "response_tiers")
    if sorted(tiers) != ["1", "2", "3", "4", "5"]:
        raise RulesetIntegrityError("response_tiers must define tiers 1-5")


@lru_cache(maxsize=1)
def canonical() -> Ruleset:
    """The author's canonical rule set, verified against its pinned digest on every process start."""
    # A corrupted packaged file is reported as an integrity failure like a digest mismatch is:
    # unguarded, the two halves of the same question answered with different kinds of error.
    try:
        raw = resources.files("seamwise.rulesets").joinpath(CANONICAL_FILE).read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError, RecursionError) as exc:
        raise RulesetIntegrityError(f"the packaged canonical rule set cannot be read: {exc}") from exc
    return Ruleset.from_mapping(data, expect_canonical=True)
