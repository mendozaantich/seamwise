# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Malformed rule sets and SOP packs, enumerated.

Both files are read from the installation rather than from a third party, which is why this
boundary came late in the second security pass. It is still a boundary: an organization may
calibrate its own rule set (Section 3.3), `--require-canonical` is a CI gate, and both loaders are
public API. Every case below is a way the file can be wrong; each must fail as this project's error
rather than as the parser's, the codec's or the comparison's, and none may be accepted in silence.
"""

from __future__ import annotations

import copy
import json
import math
from importlib import resources
from pathlib import Path

import pytest

from seamwise import ruleset as R
from seamwise import sop as S
from seamwise.errors import RulesetIntegrityError, ValidationError
from seamwise.model import Measure

TYPED = (RulesetIntegrityError, ValidationError)


def good() -> dict:
    raw = resources.files("seamwise.rulesets").joinpath(R.CANONICAL_FILE).read_text(encoding="utf-8")
    data: dict = json.loads(raw)
    return data


def good_pack() -> dict:
    raw = resources.files("seamwise.sops").joinpath(S.PACK_FILE).read_text(encoding="utf-8")
    data: dict = json.loads(raw)
    return data


def _with(**changes: object) -> dict:
    data = good()
    data.update(changes)
    return data


# ---- the file itself ---------------------------------------------------------------------------
def test_file_that_is_not_utf8_is_a_bad_file(tmp_path: Path) -> None:
    p = tmp_path / "rs.json"
    p.write_bytes(b'{"ruleset_id": "\xe9"}')
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_file(p)


def test_integer_literal_above_the_conversion_limit_is_a_bad_file(tmp_path: Path) -> None:
    p = tmp_path / "rs.json"
    p.write_text('{"framework_version": ' + "9" * 4600 + "}", encoding="utf-8")
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_file(p)


def test_path_with_a_nul_byte_is_a_bad_file() -> None:
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_file("rs\x00.json")


# ---- shape of the document and of its sections -------------------------------------------------
@pytest.mark.parametrize("root", [7, 1.5, None, True, [], "x"])
def test_root_that_is_not_an_object(root: object) -> None:
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(root)  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [[], "x", None, 3])
def test_archetype_tables_that_is_not_an_object(value: object) -> None:
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(_with(archetype_tables=value))


@pytest.mark.parametrize("value", [[], None, 3, "x"])
def test_calibration_that_is_not_an_object(value: object) -> None:
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(_with(calibration=value))


def test_calibration_without_its_boundaries() -> None:
    data = good()
    data["calibration"].pop("robust_z_boundaries")
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(data)


@pytest.mark.parametrize("value", [3, None, "12345", [1, 2, 3, 4, 5]])
def test_response_tiers_that_is_not_five_tier_definitions(value: object) -> None:
    # "12345" is the silent acceptance: `sorted("12345") == ["1", "2", "3", "4", "5"]`.
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(_with(response_tiers=value))


# ---- thresholds --------------------------------------------------------------------------------
def _archetype_bounds(bounds: object) -> dict:
    data = good()
    key = R._TABLE_KEYS[Measure.TIME]
    arch = next(iter(data["archetype_tables"][key]))
    data["archetype_tables"][key][arch] = bounds
    return data


def _z(value: object) -> dict:
    data = good()
    data["calibration"]["robust_z_boundaries"] = value
    return data


NON_FINITE: list[object] = [
    [1, float("nan"), 3, 4],
    [1, 2, 3, float("inf")],
    [float("nan")] * 4,
    [float("-inf"), 2, 3, 4],
]


@pytest.mark.parametrize("bounds", NON_FINITE)
def test_non_finite_archetype_bounds(bounds: object) -> None:
    # Every comparison against NaN is False, so the ordering check could not see these.
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(_archetype_bounds(bounds))


@pytest.mark.parametrize("value", NON_FINITE)
def test_non_finite_calibration_boundaries(value: object) -> None:
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(_z(value))


@pytest.mark.parametrize(
    "value",
    ["abcd", 4, [False, True, 2, 3], ["a", "b", "c", "d"], [1, 2, 3, "4"], [1, None, 3, 4], [1, 2, 3]],
)
def test_calibration_boundaries_that_are_not_four_numbers(value: object) -> None:
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(_z(value))


def test_canonical_bounds_are_all_finite() -> None:
    rs = R.canonical()
    for key in R._TABLE_KEYS.values():
        for bounds in rs.data["archetype_tables"][key].values():
            assert all(math.isfinite(b) for b in bounds)


# ---- hashing the document ----------------------------------------------------------------------
def test_lone_surrogate_in_a_value() -> None:
    data = good()
    data["ruleset_id"] = json.loads('"\\ud800"')
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(data)


def test_lone_surrogate_in_a_key() -> None:
    data = good()
    data[json.loads('"\\ud800"')] = 1
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(data)


def test_value_that_does_not_serialize() -> None:
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(_with(reach={1, 2}))


def _nested(depth: int) -> object:
    value: object = []
    for _ in range(depth):
        value = [value]
    return value


def test_deep_nesting_inside_a_section_that_is_not_inspected() -> None:
    # Built without the parser on purpose: this case is about hashing and freezing an
    # already-parsed structure, which recurses through Python frames on every version.
    data = good()
    data["reach"] = _nested(2000)
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_mapping(data)


def test_deep_nesting_in_a_file_is_a_bad_file_on_every_version(tmp_path: Path) -> None:
    # Where the recursion happens depends on the runtime: CPython 3.12 and later parse 3000
    # levels and fail later, while 3.10 and 3.11 raise inside the parser at about 1000. The
    # caller is owed the same answer either way.
    p = tmp_path / "rs.json"
    p.write_text("[" * 2000 + "]" * 2000, encoding="utf-8")
    with pytest.raises(RulesetIntegrityError):
        R.Ruleset.from_file(p)


def test_lone_surrogate_in_a_sop_pack() -> None:
    pack = good_pack()
    pack["sops"][0]["scope"] = json.loads('{"en": "\\ud800", "es": "x"}')
    with pytest.raises(RulesetIntegrityError):
        S.load_pack(pack)


# ---- SOP pack shape and cross-references -------------------------------------------------------
@pytest.mark.parametrize("value", [["R"], "R", None])
def test_raci_that_is_not_an_object(value: object) -> None:
    pack = good_pack()
    pack["sops"][0]["raci"] = value
    with pytest.raises(RulesetIntegrityError):
        S.load_pack(pack)


def test_step_prose_referring_to_a_sop_the_pack_does_not_define() -> None:
    pack = good_pack()
    pack["sops"][0]["steps"][0]["text"]["en"] = "when sized, continue with SOP-99"
    with pytest.raises(RulesetIntegrityError):
        S.load_pack(pack)


def test_the_shipped_pack_resolves_every_reference_it_makes() -> None:
    pack = S.canonical_pack()
    ids = {s["id"] for s in pack.sops}
    refs = {
        ref
        for s in pack.sops
        for st in s["steps"]
        for field in ("text", "decision")
        for prose in (st.get(field) or {}).values()
        for ref in S._SOP_REF.findall(prose)
    }
    assert refs and refs <= ids


# ---- public accessors --------------------------------------------------------------------------
def test_section_with_an_unknown_name() -> None:
    with pytest.raises(ValidationError):
        R.canonical().section("nope")


def test_boundaries_with_arguments_outside_the_enums() -> None:
    with pytest.raises(ValidationError):
        R.canonical().boundaries("time", None)  # type: ignore[arg-type]


@pytest.mark.parametrize("sop_id", [None, 1, ["SOP-01"]])
def test_sop_id_that_is_not_a_string(sop_id: object) -> None:
    pack = S.canonical_pack()
    with pytest.raises(ValidationError):
        pack.get(sop_id)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        S.render_markdown(pack, sop_id)  # type: ignore[arg-type]


def test_role_that_does_not_exist() -> None:
    with pytest.raises(ValidationError):
        S.canonical_pack().role("nobody", "en")


# ---- the canonical pair still loads ------------------------------------------------------------
def test_canonical_ruleset_and_pack_are_unaffected() -> None:
    assert R.canonical().canonical is True
    assert S.canonical_pack().canonical is True
    assert copy.deepcopy(good()) == good()
