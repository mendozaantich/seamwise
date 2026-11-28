# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared learning repositories and federated evaluation (framework v1.7, Section 12.6; SOP-15).

The history of one organization is small; pooled histories make the AI's learning cycle (`learning`) more
realistic. Three scopes are supported, each with its own conditions:

* ``institution``: departments of one institution. Internal data may be pooled (Table 12.5).
* ``consortium``: the common repository between organizations (12.1). Shareable data only.
* ``steward``: a repository kept by the owner of the software or code, only under a written data-use agreement
  and licence that names the purposes, the jurisdiction whose data-protection law applies, the residency region
  and the legal basis for any transfer. Shareable data only.

Rules common to every scope: a contribution needs a data-use agreement approved by the contributor's governance
officer and sponsor; restricted data never leaves; only the development set is contributed (each organization's
hold-out set stays at home); record identifiers are pseudonymized with a repository salt; groups with fewer cases
than the minimum (k-anonymity, Sweeney, 2002) are suppressed outside the institution, and free text travels
outside it only if the data steward reviewed and de-identified it; every contribution is
digested in a ledger the contributor can read; withdrawal is always possible, deletes the items and flags every
harness learned with them for re-evaluation.

Federated evaluation keeps the decision local: a common candidate harness is scored by each participant on its
own hold-out set and only metrics travel. It is adopted only if no participant is worse off and at least one is
better."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from ..audit import AuditLog
from ..errors import AccessDenied, ValidationError
from ..security.governance import Profile, Registry
from .harness import Harness
from .learning import HistoryCase, LearningSet, compare_runs, score
from .provider import ModelProvider

MIN_CELL = 5  # smallest group (quasi-identifier) that may leave the institution, as in the 12.1 export
STRUCTURED = ("zones", "dependencies_mapped")  # what travels outside the institution unless free text was reviewed
PURPOSES = frozenset({"ai_learning", "evaluation", "lessons", "research"})


class Scope(str, Enum):
    INSTITUTION = "institution"
    CONSORTIUM = "consortium"
    STEWARD = "steward"


@dataclass(frozen=True)
class DataUseAgreement:
    """What a contributor allows a repository to do with its data."""

    contributor: str  # tenant
    repository: str
    scope: Scope
    purposes: frozenset[str]
    jurisdiction: str  # country whose data-protection law governs the contribution (host country)
    residency_regions: frozenset[str]  # where the repository may store the data
    approved_by_officer: str
    approved_by_sponsor: str
    valid_until: datetime
    licence_ref: str = ""  # data licence / contract reference; required for the steward scope
    transfer_basis: str = ""  # legal basis for transfers out of the jurisdiction, if any
    free_text_reviewed: bool = False  # the data steward reviewed and de-identified the free text

    def validate(self, registry: Registry, region: str, at: datetime | None = None) -> None:
        t = at or datetime.now(timezone.utc)
        if t >= self.valid_until:
            raise ValidationError("the data-use agreement has expired")
        if not self.purposes or not self.purposes <= PURPOSES:
            raise ValidationError(f"purposes must be a non-empty subset of {', '.join(sorted(PURPOSES))}")
        if not self.jurisdiction.strip():
            raise ValidationError("the agreement names the jurisdiction whose data-protection law applies")
        if region not in self.residency_regions:
            raise ValidationError(f"the repository stores data in {region}, which the agreement does not allow")
        if self.scope is Scope.STEWARD and not self.licence_ref.strip():
            raise ValidationError("a repository kept by the software owner needs a written data licence")
        if self.scope is not Scope.INSTITUTION and region != self.jurisdiction and not self.transfer_basis.strip():
            raise ValidationError("storing data outside the jurisdiction needs a stated transfer basis")
        if self.approved_by_officer not in registry.holders(self.contributor, Profile.GOVERNANCE_OFFICER, t):
            raise AccessDenied("the contributor's governance officer must approve the agreement")
        if self.approved_by_sponsor not in registry.holders(self.contributor, Profile.SPONSOR, t):
            raise AccessDenied("the contributor's sponsor must approve the agreement")
        if self.approved_by_officer == self.approved_by_sponsor:
            raise AccessDenied("the agreement needs two different signatories")


@dataclass(frozen=True)
class Contribution:
    contribution_id: str  # digest of the items
    contributor: str
    items: tuple[HistoryCase, ...]
    suppressed: int
    purposes: frozenset[str]


@dataclass
class Repository:
    repository_id: str
    scope: Scope
    owner: str  # institution, consortium or software owner
    region: str
    registry: Registry
    salt: str
    contributions: dict[str, Contribution] = field(default_factory=dict)
    used_in: dict[str, set[str]] = field(default_factory=dict)  # contribution -> harness digests learned with it
    flagged: set[str] = field(default_factory=set)  # harness digests to re-evaluate after a withdrawal
    audit_log: AuditLog | None = None

    def _pseudonym(self, contributor: str, record: str) -> str:
        return hashlib.sha256(f"{self.salt}|{contributor}|{record}".encode()).hexdigest()[:16]

    def contribute(
        self, agreement: DataUseAgreement, learning_set: LearningSet, at: datetime | None = None
    ) -> Contribution:
        if agreement.repository != self.repository_id or agreement.scope is not self.scope:
            raise ValidationError("the agreement is for another repository or scope")
        agreement.validate(self.registry, self.region, at)
        items = list(learning_set.dev)  # the hold-out set never leaves the organization
        suppressed = 0
        outside = self.scope is not Scope.INSTITUTION
        if outside:
            cells = Counter(c.group for c in items)
            keep = [c for c in items if cells[c.group] >= MIN_CELL]
            suppressed = len(items) - len(keep)
            items = keep
        if not items:
            raise ValidationError(f"nothing left to contribute: every group has fewer than {MIN_CELL} cases")
        pseudo = tuple(
            HistoryCase(
                self._pseudonym(agreement.contributor, c.record),
                dict(c.case)
                if not outside or agreement.free_text_reviewed
                else {k: v for k, v in c.case.items() if k in STRUCTURED},
                c.root_cause,
                c.dependencies,
                c.realized_band,
                c.group,
            )
            for c in items
        )
        body = json.dumps(
            [[c.record, dict(c.case), c.root_cause] for c in pseudo], sort_keys=True, ensure_ascii=False
        ).encode("utf-8")
        cid = hashlib.sha256(body).hexdigest()
        if cid in self.contributions:
            raise ValidationError("this contribution is already in the repository")
        con = Contribution(cid, agreement.contributor, pseudo, suppressed, agreement.purposes)
        self.contributions[cid] = con
        self._log(
            "repository_contribution",
            agreement.contributor,
            contribution=cid,
            items=len(pseudo),
            suppressed=suppressed,
            jurisdiction=agreement.jurisdiction,
        )
        return con

    def pool(self, purpose: str = "ai_learning") -> list[HistoryCase]:
        return [c for con in self.contributions.values() if purpose in con.purposes for c in con.items]

    def record_use(self, harness_sha256: str, purpose: str = "ai_learning") -> None:
        for cid, con in self.contributions.items():
            if purpose in con.purposes:
                self.used_in.setdefault(cid, set()).add(harness_sha256)

    def withdraw(self, contributor: str, by: str, at: datetime | None = None) -> list[str]:
        """Delete everything a contributor gave; return the harness digests that must be re-evaluated."""
        t = at or datetime.now(timezone.utc)
        allowed = self.registry.holders(contributor, Profile.GOVERNANCE_OFFICER, t) | self.registry.holders(
            contributor, Profile.SPONSOR, t
        )
        if by not in allowed:
            raise AccessDenied("withdrawal is requested by the contributor's governance officer or sponsor")
        gone = [cid for cid, con in self.contributions.items() if con.contributor == contributor]
        affected: set[str] = set()
        for cid in gone:
            del self.contributions[cid]
            affected |= self.used_in.pop(cid, set())
        self.flagged |= affected
        self._log(
            "repository_withdrawal",
            by,
            contributor=contributor,
            contributions=len(gone),
            harnesses_to_reevaluate=sorted(affected),
        )
        return sorted(affected)

    def statement(self, contributor: str) -> dict[str, Any]:
        """What the contributor gave and where it was used: the contributor's view of the ledger."""
        mine = [con for con in self.contributions.values() if con.contributor == contributor]
        return {
            "repository": self.repository_id,
            "scope": self.scope.value,
            "owner": self.owner,
            "region": self.region,
            "contributions": [
                {
                    "contribution": con.contribution_id,
                    "items": len(con.items),
                    "suppressed": con.suppressed,
                    "purposes": sorted(con.purposes),
                    "used_in_harnesses": sorted(self.used_in.get(con.contribution_id, set())),
                }
                for con in mine
            ],
        }

    def _log(self, event: str, by: str, **detail: Any) -> None:
        if self.audit_log is not None:
            self.audit_log.append(event, sop="SOP-15", actor=by, detail={"repository": self.repository_id, **detail})


# ------------------------------------------------------------------------------------ federated evaluation
@dataclass(frozen=True)
class Participant:
    tenant: str
    local: LearningSet  # its own data; only metrics leave
    champion: Harness  # the harness it runs today


def federated_evaluate(
    candidate: Harness, provider: ModelProvider, participants: Sequence[Participant]
) -> dict[str, Any]:
    """Each participant scores the candidate and its own champion on its own hold-out set. Adopted only if no
    participant is worse off on any accompanying variable and at least one is better."""
    if not participants:
        raise ValidationError("federated evaluation needs at least one participant")
    results: dict[str, Any] = {}
    for p in participants:
        cur = score(p.champion, provider, p.local.holdout, p.local.dev)
        cand = score(candidate, provider, p.local.holdout, p.local.dev)
        keep = ("cases", *[k for k in cand if k not in ("harness_sha256", "harness_version", "model_id")])
        results[p.tenant] = {
            "decision": compare_runs(cand, cur),
            "candidate": {k: cand[k] for k in keep},
            "champion": {k: cur[k] for k in keep},
        }
    worse = sorted(t for t, r in results.items() if r["decision"]["worse"])
    better = sorted(t for t, r in results.items() if r["decision"]["better"])
    return {
        "candidate_sha256": candidate.sha256,
        "participants": results,
        "worse_off": worse,
        "better_off": better,
        "adopt": not worse and bool(better),
        "note": "only metrics left each participant; no case data was exchanged",
    }


def pooled_learning_set(repo: Repository, local: LearningSet, purpose: str = "ai_learning") -> LearningSet:
    """Development data = the organization's own development set plus the repository pool; hold-out stays local."""
    own = {c.record for c in local.dev}
    extra = tuple(c for c in repo.pool(purpose) if c.record not in own)
    return LearningSet(local.dev + extra, local.holdout, dict(local.excluded))


# ------------------------------------------------------------------------------------- demonstration
def demo() -> dict[str, Any]:
    """Two synthetic organizations pool into a consortium repository; the common candidate is evaluated on
    each one's hold-out set. Illustrative only."""
    from datetime import timedelta

    from ..security.governance import Grant
    from .learning import SimulatedModel, build_learning_set, demo_history, learning_cycle

    t0 = datetime.now(timezone.utc) - timedelta(minutes=1)
    reg = Registry()
    for tenant in ("ORG-A", "ORG-B"):
        for user, prof in ((f"officer-{tenant}", Profile.GOVERNANCE_OFFICER), (f"sponsor-{tenant}", Profile.SPONSOR)):
            reg.bootstrap(
                Grant(
                    user, tenant, prof, frozenset({"*"}), "platform", "legal", t0, t0 + timedelta(days=90), True, "ref"
                )
            )
    hist = demo_history()
    sets = {
        "ORG-A": build_learning_set(hist[:15] + hist[30:]),
        "ORG-B": build_learning_set(hist[15:30]),
    }
    repo = Repository("consortium-1", Scope.CONSORTIUM, "Consortium", "US", reg, salt="demo-salt")
    for tenant, ls in sets.items():
        repo.contribute(
            DataUseAgreement(
                tenant,
                "consortium-1",
                Scope.CONSORTIUM,
                frozenset({"ai_learning"}),
                "US",
                frozenset({"US"}),
                f"officer-{tenant}",
                f"sponsor-{tenant}",
                t0 + timedelta(days=365),
                free_text_reviewed=True,
            ),
            ls,
        )
    champion = Harness("seamwise-ai-harness", "1.0.0")
    model = SimulatedModel()
    pooled = pooled_learning_set(repo, sets["ORG-A"])
    rep = learning_cycle(pooled, champion, model)
    repo.record_use(rep.candidate.sha256)
    fed = federated_evaluate(rep.candidate, model, [Participant(t, ls, champion) for t, ls in sets.items()])
    return {
        "repository": {
            "scope": repo.scope.value,
            "items": len(repo.pool()),
            "suppressed": sum(c.suppressed for c in repo.contributions.values()),
        },
        "statement_org_a": repo.statement("ORG-A"),
        "candidate": rep.candidate.version,
        "federated": {"adopt": fed["adopt"], "worse_off": fed["worse_off"], "better_off": fed["better_off"]},
    }


def history_from(cases: Iterable[Mapping[str, Any]]) -> list[HistoryCase]:
    """Load history cases from JSON objects (record, case, root_cause, dependencies, realized_band, group)."""
    out = []
    for c in cases:
        out.append(
            HistoryCase(
                str(c["record"]),
                dict(c["case"]),
                str(c["root_cause"]),
                frozenset(c.get("dependencies", [])),
                int(c["realized_band"]),
                str(c["group"]),
                decided_with_ai=bool(c.get("decided_with_ai", False)),
            )
        )
    return out
