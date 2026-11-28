# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""v1.2.0 shared learning repositories (framework 12.6, SOP-15): data-use agreements by scope, hold-out kept at
home, pseudonyms, k-anonymity and free-text rules outside the institution, ledger, withdrawal, federated
evaluation where no participant may be worse off."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from seamwise.ai import repository as R
from seamwise.ai.harness import Harness
from seamwise.ai.learning import SimulatedModel, build_learning_set, demo_history
from seamwise.audit import AuditLog
from seamwise.audit import verify as verify_log
from seamwise.cli import main as cli
from seamwise.errors import AccessDenied, ValidationError
from seamwise.security.governance import Grant, Profile, Registry

T0 = datetime.now(timezone.utc) - timedelta(minutes=1)
H0 = Harness("seamwise-ai-harness", "1.0.0")


@pytest.fixture
def reg():
    r = Registry()
    for t in ("A", "B"):
        for u, p in ((f"off-{t}", Profile.GOVERNANCE_OFFICER), (f"spo-{t}", Profile.SPONSOR)):
            r.bootstrap(Grant(u, t, p, frozenset({"*"}), "platform", "legal", T0, T0 + timedelta(days=90), True, "x"))
    return r


def _dua(t, scope, repo="R1", **kw):
    base = dict(  # noqa: C408 - mirrors the dataclass fields
        contributor=t,
        repository=repo,
        scope=scope,
        purposes=frozenset({"ai_learning"}),
        jurisdiction="US",
        residency_regions=frozenset({"US"}),
        approved_by_officer=f"off-{t}",
        approved_by_sponsor=f"spo-{t}",
        valid_until=T0 + timedelta(days=30),
    )
    base.update(kw)
    return R.DataUseAgreement(**base)


@pytest.fixture
def sets():
    h = demo_history()
    return {"A": build_learning_set(h[:15] + h[30:]), "B": build_learning_set(h[15:30])}


def test_holdout_stays_home_and_records_are_pseudonymized(reg, sets):
    repo = R.Repository("R1", R.Scope.INSTITUTION, "Institution", "US", reg, "salt")
    con = repo.contribute(_dua("A", R.Scope.INSTITUTION), sets["A"])
    hold = {c.record for c in sets["A"].holdout}
    assert len(con.items) == len(sets["A"].dev) and con.suppressed == 0
    assert not {c.record for c in con.items} & (hold | {c.record for c in sets["A"].dev})
    assert all("summary" in c.case for c in con.items)  # within the institution, internal text may be pooled


def test_outside_the_institution_k_anonymity_and_structured_only(reg, sets):
    repo = R.Repository("R1", R.Scope.CONSORTIUM, "Consortium", "US", reg, "salt")
    con = repo.contribute(_dua("A", R.Scope.CONSORTIUM), sets["A"])
    groups = {c.group for c in con.items}
    assert con.suppressed > 0 and all(sum(x.group == g for x in con.items) >= R.MIN_CELL for g in groups)
    assert all(set(c.case) <= set(R.STRUCTURED) for c in con.items)  # free text not reviewed: it stays home


def test_steward_repository_needs_licence_and_transfer_basis(reg, sets):
    repo = R.Repository("R1", R.Scope.STEWARD, "Software owner", "EU", reg, "salt")
    with pytest.raises(ValidationError):  # no licence
        repo.contribute(_dua("A", R.Scope.STEWARD, residency_regions=frozenset({"EU"})), sets["A"])
    with pytest.raises(ValidationError):  # storage outside the jurisdiction without a transfer basis
        repo.contribute(_dua("A", R.Scope.STEWARD, residency_regions=frozenset({"EU"}), licence_ref="DL-1"), sets["A"])
    with pytest.raises(ValidationError):  # region not allowed by the agreement
        repo.contribute(_dua("A", R.Scope.STEWARD, licence_ref="DL-1", transfer_basis="SCC"), sets["A"])
    ok = _dua("A", R.Scope.STEWARD, residency_regions=frozenset({"EU"}), licence_ref="DL-1", transfer_basis="SCC")
    assert repo.contribute(ok, sets["A"]).items


def test_agreement_needs_both_signatories_purpose_and_validity(reg, sets):
    repo = R.Repository("R1", R.Scope.CONSORTIUM, "C", "US", reg, "salt")
    with pytest.raises(AccessDenied):
        repo.contribute(_dua("A", R.Scope.CONSORTIUM, approved_by_sponsor="off-A"), sets["A"])
    with pytest.raises(ValidationError):
        repo.contribute(_dua("A", R.Scope.CONSORTIUM, purposes=frozenset({"marketing"})), sets["A"])
    with pytest.raises(ValidationError):
        repo.contribute(_dua("A", R.Scope.CONSORTIUM, valid_until=T0), sets["A"])
    with pytest.raises(ValidationError):
        repo.contribute(_dua("A", R.Scope.INSTITUTION), sets["A"])  # agreement for another scope


def test_ledger_statement_and_withdrawal(reg, sets, tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl")
    repo = R.Repository("R1", R.Scope.INSTITUTION, "I", "US", reg, "salt", audit_log=log)
    repo.contribute(_dua("A", R.Scope.INSTITUTION), sets["A"])
    repo.contribute(_dua("B", R.Scope.INSTITUTION), sets["B"])
    repo.record_use("h1")
    st = repo.statement("A")
    assert st["contributions"][0]["used_in_harnesses"] == ["h1"]
    with pytest.raises(AccessDenied):
        repo.withdraw("A", "off-B")
    assert repo.withdraw("A", "spo-A") == ["h1"] and "h1" in repo.flagged
    assert repo.statement("A")["contributions"] == [] and repo.pool()
    events = [json.loads(x)["event"] for x in log.path.read_text().splitlines()]
    assert events == ["repository_contribution", "repository_contribution", "repository_withdrawal"]
    assert verify_log(log.path)[0]


def test_pooled_set_keeps_local_holdout(reg, sets):
    repo = R.Repository("R1", R.Scope.INSTITUTION, "I", "US", reg, "salt")
    repo.contribute(_dua("B", R.Scope.INSTITUTION), sets["B"])
    pooled = R.pooled_learning_set(repo, sets["A"])
    assert pooled.holdout == sets["A"].holdout and len(pooled.dev) == len(sets["A"].dev) + len(sets["B"].dev)


def test_federated_evaluation_no_participant_worse_off(sets):
    model = SimulatedModel()
    parts = [R.Participant(t, ls, H0) for t, ls in sets.items()]
    good = Harness(H0.harness_id, "x", H0.system_prompt + " Name only dependencies that appear in the case data.")
    fed = R.federated_evaluate(good, model, parts)
    assert fed["adopt"] and not fed["worse_off"] and "summary" not in json.dumps(fed)
    bad = Harness(H0.harness_id, "y", system_prompt="Answer in JSON.")  # follows injected instructions
    assert not R.federated_evaluate(bad, model, parts)["adopt"]
    with pytest.raises(ValidationError):
        R.federated_evaluate(good, model, [])


def test_repository_demo_and_cli(capsys):
    out = R.demo()
    assert out["federated"]["adopt"] and out["repository"]["suppressed"] > 0
    assert cli(["ai", "repository-demo"]) == 0
    assert json.loads(capsys.readouterr().out)["repository"]["scope"] == "consortium"
