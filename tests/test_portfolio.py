# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Portfolio prioritization (Section 11.5) and access reference model (Section 12.1)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from seamwise.access import (
    Actor,
    HybridSignOff,
    PlatformRole,
    Privilege,
    Signature,
    SignaturePolicy,
    allowed,
    check_segregation,
    deidentify,
    privileges_from_pack,
)
from seamwise.cli import main
from seamwise.errors import OverrideNotAuthorized, ValidationError
from seamwise.portfolio import (
    Item,
    Policy,
    export,
    next_to_enter,
    priority_class,
    rank,
    reorder,
    running_case_portfolio,
)
from seamwise.security.governance import Grant, Profile, Registry


def item(rec: str, band: int, tier: int, **kw: object) -> Item:
    base: dict[str, object] = {
        "record": rec,
        "title": rec,
        "stage": 3,
        "effective_band": band,
        "criticality_floor": False,
        "actual_tier": tier,
        "hours_since_review": 0.0,
        "hybrid_link": False,
        "reversibility_band": 1,
        "reach_band": 1,
        "opened": "2026-01-01",
    }
    base.update(kw)
    return Item(**base)  # type: ignore[arg-type]


# ----------------------------------------------------------------------------- classes
@pytest.mark.parametrize(
    ("band", "tier", "floor", "cls"),
    [
        (5, 5, False, 1),
        (4, 4, True, 1),
        (4, 4, False, 2),
        (4, 1, False, 2),  # under-reaction never lifts into P1
        (3, 3, False, 3),
        (3, 2, False, 2),
        (2, 2, False, 4),
        (2, 1, False, 3),
        (1, 1, False, 4),
    ],
)
def test_priority_class(band: int, tier: int, floor: bool, cls: int) -> None:
    assert priority_class(item("X", band, tier, criticality_floor=floor)) == cls


def test_floor_implies_band_4() -> None:
    with pytest.raises(ValidationError):
        item("X", 3, 3, criticality_floor=True)


def test_over_reaction_is_not_a_gap() -> None:
    assert item("X", 2, 5).gap == 0


# ----------------------------------------------------------------------------- order of keys
def test_each_key_breaks_ties_in_order() -> None:
    cases = [
        ("floor", item("P", 5, 5), item("Q", 5, 5, criticality_floor=True), "Q"),
        ("band", item("P", 4, 4), item("Q", 5, 5), "Q"),
        ("gap", item("P", 4, 4), item("Q", 4, 3), "Q"),
        ("overdue", item("P", 4, 4, hours_since_review=10), item("Q", 4, 4, hours_since_review=100), "Q"),
        ("hybrid", item("P", 4, 4), item("Q", 4, 4, hybrid_link=True), "Q"),
        ("reversibility", item("P", 4, 4, reach_band=4), item("Q", 4, 4, reversibility_band=2), "Q"),
        ("opened", item("P", 4, 4, opened="2026-02-01"), item("Q", 4, 4, opened="2026-01-01"), "Q"),
    ]
    for _, p, q, first in cases:
        assert rank([p, q])[0].item.record == first


def test_floor_band4_ranks_above_band5_without_floor() -> None:
    r = rank([item("B5", 5, 5), item("FL", 4, 4, criticality_floor=True)])
    assert [x.item.record for x in r] == ["FL", "B5"]
    assert r[0].decided_by == "criticality floor"


def test_no_key_trades_off_against_an_earlier_one() -> None:
    # a large gap never outranks a higher band inside the same class
    r = rank([item("B4", 4, 4), item("B3", 3, 1)])
    assert [x.item.record for x in r] == ["B4", "B3"]
    assert {x.priority_class for x in r} == {2}


def test_strategic_tag_only_when_enabled() -> None:
    a, b = item("A", 3, 3), item("B", 3, 3, strategic_tag=5, opened="2026-03-01")
    assert rank([a, b])[0].item.record == "A"
    assert rank([a, b], Policy(use_strategic_tag=True))[0].item.record == "B"


def test_policy_cannot_change_cadence_of_bands_3_to_5() -> None:
    with pytest.raises(ValidationError):
        Policy(cadence_hours={5: 48.0, 4: 84.0, 3: 168.0, 2: None, 1: None})
    Policy(cadence_hours={5: 24.0, 4: 84.0, 3: 168.0, 2: 336.0, 1: None})


def test_unique_ids() -> None:
    with pytest.raises(ValidationError):
        rank([item("A", 3, 3), item("A", 2, 2)])


# ----------------------------------------------------------------------------- running case
def test_running_case_order_and_reasons() -> None:
    r = rank(running_case_portfolio("en"))
    assert [(x.item.record, x.priority_class) for x in r] == [("C", 1), ("B", 2), ("A", 2), ("D", 3)]
    assert [x.decided_by for x in r] == ["priority class", "response gap", "priority class", ""]
    c = r[0]
    assert (c.item.required_tier, c.item.actual_tier, c.gap) == (5, 2, 3)  # stated in Section 4.2
    es = rank(running_case_portfolio("es"), lang="es")
    assert es[1].decided_by == "brecha de respuesta"


# ----------------------------------------------------------------------------- WIP and reorder
def test_p1_enters_even_when_wip_is_full() -> None:
    r = rank([item("X", 5, 5, stage=2), item("Y", 3, 3, stage=2)])
    assert next_to_enter(r, {"a", "b", "c"}, Policy(wip_limit=3)) == "X"
    r2 = rank([item("Y", 3, 3, stage=2)])
    assert next_to_enter(r2, {"a", "b", "c"}, Policy(wip_limit=3)) is None
    assert next_to_enter(r2, {"a"}, Policy(wip_limit=3)) == "Y"


def test_reorder_rules() -> None:
    r = rank([item("P2", 4, 4), item("P3a", 3, 3), item("P3b", 3, 3, opened="2026-02-01")])
    new, log = reorder(r, "P3b", 2, "ana", "contract deadline")
    assert [x.item.record for x in new] == ["P2", "P3b", "P3a"] and not log.crosses_class
    with pytest.raises(OverrideNotAuthorized):
        reorder(r, "P3b", 1, "ana", "client asked")
    with pytest.raises(OverrideNotAuthorized):
        reorder(r, "P3b", 1, "ana", "client asked", sponsor="ana")
    _, log = reorder(r, "P3b", 1, "ana", "client asked", sponsor="luis")
    assert log.crosses_class and log.approved_by == "luis"
    with pytest.raises(ValidationError):
        reorder(r, "P3b", 1, "ana", " ")


def test_floor_case_cannot_go_below_non_floor() -> None:
    r = rank([item("F", 4, 4, criticality_floor=True), item("N", 5, 5)])
    with pytest.raises(OverrideNotAuthorized):
        reorder(r, "F", 2, "ana", "x", sponsor="luis")


def test_export_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    r = rank(running_case_portfolio("en"))
    rows = json.loads(export(r, "json"))
    assert rows[0]["class"] == "P1 · Immediate" and rows[0]["gap"] == 3
    assert export(r, "csv").splitlines()[0].startswith("position,class,record")
    assert main(["portfolio", "--format", "table"]) == 0
    assert capsys.readouterr().out.splitlines()[0].startswith("1  P1")


# ----------------------------------------------------------------------------- access model
def test_privileges_follow_the_sop_raci() -> None:
    priv = privileges_from_pack()
    assert Privilege.SIGN in priv[("SOP-03", "reviewer")]
    assert Privilege.EDIT not in priv[("SOP-03", "reviewer")]
    assert Privilege.EDIT in priv[("SOP-01", "analyst")]
    assert priv[("SOP-02", "sponsor")] == frozenset({Privilege.READ_SUMMARY})


def test_tenant_and_platform_roles() -> None:
    t = frozenset({"rail"})
    assert allowed(Actor("a", "rail", "analyst"), "SOP-01", Privilege.EDIT, t)
    assert not allowed(Actor("a", "port", "analyst"), "SOP-01", Privilege.EDIT, t)
    assert not allowed(Actor("x", "rail", PlatformRole.ADMINISTRATOR.value), "SOP-01", Privilege.READ_SUMMARY, t)
    assert allowed(Actor("x", "any", PlatformRole.EXTERNAL_AUDITOR.value), "SOP-01", Privilege.READ_SUMMARY, t)
    assert not allowed(Actor("x", "any", PlatformRole.EXTERNAL_AUDITOR.value), "SOP-01", Privilege.EDIT, t)
    assert not allowed(Actor("x", "rail", PlatformRole.RESEARCHER.value), "SOP-01", Privilege.READ_SUMMARY, t)


def test_segregation_of_duties() -> None:
    with pytest.raises(OverrideNotAuthorized):
        check_segregation("ana", "ana")
    with pytest.raises(OverrideNotAuthorized):
        check_segregation("ana", "luis", intake_author="eva", reviewer="eva")
    check_segregation("ana", "luis", intake_author="eva", reviewer="rui")


T0 = datetime(2026, 11, 9, tzinfo=timezone.utc)
T0_END = T0 + timedelta(days=90)


def _grant(user: str, tenant: str, profile: Profile) -> Grant:
    return Grant(user, tenant, profile, frozenset({"*"}), "platform", "legal-rep", T0, T0_END, True, "cert")


def _signing_registry() -> Registry:
    """Sponsors of their own tenant and nobody else's. `d` holds a grant in `gov` but is not a sponsor
    there, so a joint signature from them is refused while a designated one, delegated by the sponsor
    `director`, is accepted. Built directly rather than through `bootstrap`, whose dual-control rules
    are not what these tests are about."""
    return Registry(
        grants=[
            _grant("s1", "rail", Profile.SPONSOR),
            _grant("s2", "maint", Profile.SPONSOR),
            _grant("director", "gov", Profile.SPONSOR),
            _grant("d", "gov", Profile.UNIT_OWNER),
        ]
    )


def test_cross_tenant_hybrid_sign_off() -> None:
    reg = _signing_registry()
    joint = HybridSignOff(SignaturePolicy.JOINT, "1", frozenset({"rail", "maint"}))
    ok = [Signature("s1", "rail", True), Signature("s2", "maint", True)]
    joint.validate("ana", ok, reg, T0)
    with pytest.raises(OverrideNotAuthorized):
        joint.validate("ana", ok[:1], reg, T0)
    with pytest.raises(OverrideNotAuthorized):
        joint.validate("ana", [ok[0], replace(ok[1], reauthenticated=False)], reg, T0)
    with pytest.raises(OverrideNotAuthorized):
        joint.validate("s1", ok, reg, T0)
    des = HybridSignOff(SignaturePolicy.DESIGNATED, "1", frozenset({"gov"}))
    with pytest.raises(OverrideNotAuthorized):
        des.validate("ana", [Signature("d", "gov", True)], reg, T0)
    des.validate("ana", [Signature("d", "gov", True, designee_of="director")], reg, T0)


def test_a_signature_cannot_claim_a_tenant_it_has_no_grant_in() -> None:
    """The tenant on a signature is a claim. Taken at face value, one organization could approve on
    behalf of another — which is the only thing this cross-tenant sign-off exists to prevent."""
    reg = _signing_registry()
    joint = HybridSignOff(SignaturePolicy.JOINT, "1", frozenset({"rail", "maint"}))

    # s1 is a sponsor of rail and signs for maint as well: both tenants "covered", one organization
    impostor = [Signature("s1", "rail", True), Signature("s1", "maint", True)]
    with pytest.raises(OverrideNotAuthorized, match="no active grant in maint"):
        joint.validate("ana", impostor, reg, T0)

    # granted in the tenant, but not as a sponsor: the joint policy says one sponsor per organization
    with pytest.raises(OverrideNotAuthorized, match="needs a sponsor"):
        HybridSignOff(SignaturePolicy.JOINT, "1", frozenset({"gov"})).validate(
            "ana", [Signature("d", "gov", True)], reg, T0
        )

    # a designee cannot invent their delegator either
    with pytest.raises(OverrideNotAuthorized, match="cannot delegate"):
        HybridSignOff(SignaturePolicy.DESIGNATED, "1", frozenset({"gov"})).validate(
            "ana", [Signature("d", "gov", True, designee_of="nobody")], reg, T0
        )


def test_deidentified_export_suppresses_small_groups() -> None:
    recs = [{"archetype": "high_change", "effective_band": 4, "owner": "x"}] * 5 + [
        {"archetype": "stable", "effective_band": 2}
    ] * 2
    out = deidentify(recs, ("archetype", "effective_band"))
    assert out == [{"archetype": "high_change", "effective_band": 4, "count": 5}]
    with pytest.raises(ValidationError):
        deidentify(recs, ("owner",))
