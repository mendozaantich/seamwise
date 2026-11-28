# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Who may switch AI assistance on, for what, and for how long."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any

from ..errors import AccessDenied, ValidationError
from ..security.governance import Profile, Registry


class AiState(str, Enum):
    OFF = "off"  # default: human control only
    SHADOW = "shadow"  # AI runs in parallel, hidden from the case team; for comparison
    ASSISTED = "assisted"  # the analyst sees the proposal and decides


# Stages where the AI may propose (framework v1.7, Section 12.3). It never decides at any of them.
AI_STAGES = ("intake", "wave_map", "gate", "sizing", "response", "lesson")
MAX_DAYS = 90
ALLOWED_CLASSES = ("internal", "shareable")  # restricted data never reaches a model


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class AiPolicy:
    tenant: str
    state: AiState = AiState.OFF
    stages: frozenset[str] = frozenset()
    enabled_by: str = ""  # governance and security officer
    approved_by: str = ""  # sponsor (second signature)
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    harness_sha256: str = ""  # the approved harness the runs must use
    data_classes: tuple[str, ...] = ALLOWED_CLASSES
    pii_masking: bool = True
    may_decide: bool = False  # fixed: not configurable

    def to_dict(self) -> dict[str, Any]:
        return {
            "tenant": self.tenant,
            "state": self.state.value,
            "stages": sorted(self.stages),
            "enabled_by": self.enabled_by,
            "approved_by": self.approved_by,
            "valid_from": self.valid_from.isoformat() if self.valid_from else None,
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
            "harness_sha256": self.harness_sha256,
            "data_classes": list(self.data_classes),
            "pii_masking": self.pii_masking,
            "may_decide": self.may_decide,
        }


@dataclass
class AiControl:
    """Per-tenant AI policies. Every change is appended to the audit log when one is given."""

    governance: Registry
    audit_log: Any = None  # seamwise.audit.AuditLog
    policies: dict[str, AiPolicy] = field(default_factory=dict)

    def policy(self, tenant: str) -> AiPolicy:
        return self.policies.get(tenant, AiPolicy(tenant))

    def _log(self, event: str, policy: AiPolicy, actor: str) -> None:
        if self.audit_log is not None:
            self.audit_log.append(event, actor=actor, detail=policy.to_dict())

    def enable(self, p: AiPolicy, at: datetime | None = None) -> AiPolicy:
        t = at or _now()
        if p.state is AiState.OFF:
            raise ValidationError("use disable() to switch AI off")
        if p.may_decide or not p.pii_masking:
            raise ValidationError("AI never decides and personal data is always masked")
        if set(p.data_classes) - set(ALLOWED_CLASSES):
            raise ValidationError("restricted data never reaches a model")
        if not p.stages or not p.stages <= set(AI_STAGES):
            raise ValidationError(f"stages must be a non-empty subset of {', '.join(AI_STAGES)}")
        if p.valid_from is None or p.valid_until is None or not p.valid_from <= t < p.valid_until:
            raise ValidationError("AI is enabled for a current, bounded period")
        if p.valid_until - p.valid_from > timedelta(days=MAX_DAYS):
            raise ValidationError(f"AI is enabled for at most {MAX_DAYS} days at a time")
        if len(p.harness_sha256) != 64:
            raise ValidationError("name the approved harness (its SHA-256)")
        if p.enabled_by not in self.governance.holders(p.tenant, Profile.GOVERNANCE_OFFICER, t):
            raise AccessDenied("only the tenant's governance and security officer may enable AI")
        if p.approved_by not in self.governance.holders(p.tenant, Profile.SPONSOR, t):
            raise AccessDenied("enabling AI needs the sponsor's approval")
        if p.enabled_by == p.approved_by:
            raise AccessDenied("the officer who enables AI cannot approve it")
        self.policies[p.tenant] = p
        self._log("ai_enabled", p, p.enabled_by)
        return p

    def disable(self, tenant: str, by: str, at: datetime | None = None) -> AiPolicy:
        """Kill switch: one signature, the governance officer's or the sponsor's, effective at once."""
        t = at or _now()
        allowed = self.governance.holders(tenant, Profile.GOVERNANCE_OFFICER, t) | self.governance.holders(
            tenant, Profile.SPONSOR, t
        )
        if by not in allowed:
            raise AccessDenied("only the governance officer or the sponsor may switch AI off")
        p = AiPolicy(tenant)
        self.policies[tenant] = p
        self._log("ai_disabled", replace(p, enabled_by=by), by)
        return p

    def state_for(self, tenant: str, stage: str, at: datetime | None = None) -> AiState:
        """Effective state at a stage: OFF unless enabled, current and covering that stage."""
        p = self.policy(tenant)
        t = at or _now()
        if p.state is AiState.OFF or stage not in p.stages:
            return AiState.OFF
        if p.valid_from is None or p.valid_until is None or not p.valid_from <= t < p.valid_until:
            return AiState.OFF  # expiry reverts to human control by itself
        return p.state
