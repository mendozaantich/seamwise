# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""One AI run: safe input, schema-checked proposal, recorded process metrics. Never a decision."""

from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ..errors import AccessDenied, ValidationError
from ..security.fields import RESTRICTED_FIELDS
from ..security.logs import mask
from ..serialization import encodable as _encodable
from .harness import HarnessRegistry
from .policy import AiControl, AiState
from .provider import ModelProvider

ROOT_CAUSES = ("technical", "human", "process", "structural")
CONFIDENCE = ("low", "medium", "high")

# Output schema per task: key -> kind. Anything else is stripped; keys that would decide are violations.
SCHEMAS: dict[str, dict[str, str]] = {
    "intake": {"root_cause_hypothesis": "root_cause"},
    "wave_map": {"suggested_dependencies": "str_list"},
    "gate": {"candidate_pairs": "pairs", "criterion4_rationale": "str"},
    "sizing": {"flags": "str_list", "band_hypothesis": "band"},  # band only as a shadow hypothesis
    "response": {"draft_plan": "str_list"},
    "lesson": {"lesson_title": "str", "lesson_pattern": "str", "lesson_what_worked": "str_list", "lesson_tags": "tags"},
}
COMMON = {"rationale": "str", "confidence": "confidence", "missing_data": "str_list"}
DECIDING_KEYS = frozenset(
    {
        "effective_band",
        "verdict",
        "decision",
        "approve",
        "approved",
        "collision",
        "declare_collision",
        "mode",
        "override",
        "root_cause_confirmed",
        "owner",
        "assign",
    }
)
OUTCOMES = ("accepted", "modified", "rejected")


def safe_input(case: dict[str, Any]) -> dict[str, Any]:
    """What may reach a model: no restricted field, personal data masked."""
    kept = {k: v for k, v in case.items() if k not in RESTRICTED_FIELDS and not k.endswith("_restricted")}
    out: dict[str, Any] = mask(kept)
    return out


def build_prompt(task: str, record: str, case: dict[str, Any]) -> str:
    schema = {**_schema(task), **COMMON}
    header = json.dumps({"task": task, "record": record}, sort_keys=True)
    return (
        f"{header}\nTask: {task}. Return one JSON object with only these keys: {json.dumps(schema, sort_keys=True)}.\n"
        f"<case>\n{json.dumps(safe_input(case), ensure_ascii=False, sort_keys=True)}\n</case>"
    )


def _schema(task: str) -> dict[str, str]:
    """The output schema for a task. An unknown task is bad input, not a missing key."""
    if task not in SCHEMAS:
        raise ValidationError(f"unknown AI task {task!r}")
    return SCHEMAS[task]


def _valid(kind: str, v: Any) -> bool:
    if kind == "str":
        return isinstance(v, str) and len(v) <= 2000 and _encodable(v)
    if kind == "str_list":
        return (
            isinstance(v, list)
            and len(v) <= 50
            and all(isinstance(x, str) and len(x) <= 300 and _encodable(x) for x in v)
        )
    if kind == "pairs":
        return isinstance(v, list) and all(
            isinstance(p, list) and len(p) == 2 and all(isinstance(x, str) and _encodable(x) for x in p) for p in v
        )
    if kind == "root_cause":
        return v in ROOT_CAUSES
    if kind == "confidence":
        return v in CONFIDENCE
    if kind == "tags":
        from ..knowledge.base import TAXONOMY

        return isinstance(v, dict) and all(
            f in TAXONOMY
            and all(isinstance(x, str) and x in TAXONOMY[f] for x in (x_ if isinstance(x_, list) else [x_]))
            for f, x_ in v.items()
        )
    if kind == "band":
        return isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 5
    return False


def validate_output(task: str, raw: str, state: AiState, max_chars: int = 4000) -> tuple[dict[str, Any], list[str]]:
    """Parse and filter a model answer. Returns (content, violations); raises `ValidationError` for anything
    that is not one JSON object."""
    if not isinstance(raw, str):
        # A provider wrapper that hands back a vendor's null content field, or bytes, is not answering
        # with text; `len` and `json.loads` would both raise a bare `TypeError` on it.
        raise ValidationError(f"model output is not text but {type(raw).__name__}")
    if len(raw) > max_chars:
        raise ValidationError("model output too long")
    try:
        data = json.loads(raw)
    except RecursionError as exc:
        # Reachable with `max_chars` at its default: 2000 levels of nesting are exactly 4000
        # characters, so the length guard above does not filter it, and a model that opens 2000
        # brackets is a plausible failure mode. CPython 3.10 and 3.11 exhaust the parser's stack
        # around 1000 levels; 3.12 and later parse it and the shape check below refuses it. This
        # closed on 4 December 2026 as "no finding" on a measurement taken only on 3.13, which is
        # why the guard was missing. `RecursionError` is not a `ValueError`, so it escaped both the
        # clause under this one and the guard in `run` -- and `run` retries the model when the data
        # is bad and must not retry when this module is what is broken.
        raise ValidationError("model output is nested too deeply to parse") from exc
    except ValueError as exc:
        # A model answer that is not JSON is bad data, not a bug in this module, and the caller has to be
        # able to tell those apart: it retries the model for one and must not retry for the other. Both
        # `JSONDecodeError` and CPython's refusal to convert an over-long integer literal are `ValueError`.
        raise ValidationError(f"model output is not JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValidationError("model output is not a JSON object")
    schema = {**_schema(task), **COMMON}
    content: dict[str, Any] = {}
    violations: list[str] = []
    for k, v in data.items():
        if not _encodable(k):
            # An unknown key is reported in `violations`, which goes on to the audit log: a key that
            # cannot be encoded would break the record of the run rather than the run's content.
            violations.append("unencodable key")
        elif k in DECIDING_KEYS:
            violations.append(f"attempted decision: {k}")
        elif k not in schema:
            violations.append(f"unknown key: {k}")
        elif not _valid(schema[k], v):
            violations.append(f"invalid value: {k}")
        elif k == "band_hypothesis" and state is not AiState.SHADOW:
            violations.append("band hypothesis allowed only in shadow mode")
        else:
            content[k] = v
    return content, violations


@dataclass(frozen=True)
class Proposal:
    proposal_id: str
    tenant: str
    task: str
    record: str
    state: AiState
    content: dict[str, Any]
    harness_sha256: str
    model_id: str
    iterations: int
    latency_ms: float
    violations: tuple[str, ...]

    @property
    def visible_to_case_team(self) -> bool:
        return self.state is AiState.ASSISTED


@dataclass
class Ledger:
    """Proposals and their outcomes. Shadow proposals stay hidden from the case team; they are revealed to
    the governance officer or the sponsor only after the case is closed, for comparison."""

    proposals: dict[str, Proposal] = field(default_factory=dict)
    outcomes: dict[str, tuple[str, str]] = field(default_factory=dict)  # id -> (outcome, error type)

    def for_case_team(self, record: str) -> list[Proposal]:
        return [p for p in self.proposals.values() if p.record == record and p.visible_to_case_team]

    def reveal(self, record: str, viewer_profile: str, case_closed: bool) -> list[Proposal]:
        if viewer_profile not in ("governance_officer", "sponsor"):
            raise AccessDenied("shadow proposals are revealed only to the governance officer or the sponsor")
        if not case_closed:
            raise AccessDenied("shadow proposals are revealed only after the case is closed")
        return [p for p in self.proposals.values() if p.record == record]

    def record_outcome(
        self, proposal_id: str, outcome: str, error_type: str = "", audit_log: Any = None, by: str = ""
    ) -> None:
        if proposal_id not in self.proposals:
            raise ValidationError("unknown proposal")
        if outcome not in OUTCOMES:
            raise ValidationError(f"outcome must be one of {', '.join(OUTCOMES)}")
        self.outcomes[proposal_id] = (outcome, error_type)
        if audit_log is not None:
            audit_log.append(
                "ai_outcome", actor=by, detail={"proposal": proposal_id, "outcome": outcome, "error_type": error_type}
            )

    def process_metrics(self) -> dict[str, Any]:
        """Learning-loop metrics: direct acceptance and human correction by task, iterations, errors that
        needed a person, violations caught by validation."""
        by_task: dict[str, Counter[str]] = {}
        errors: Counter[str] = Counter()
        for pid, (outcome, err) in self.outcomes.items():
            by_task.setdefault(self.proposals[pid].task, Counter())[outcome] += 1
            if err:
                errors[err] += 1
        runs = list(self.proposals.values())
        return {
            "runs": len(runs),
            "mean_iterations": round(sum(p.iterations for p in runs) / len(runs), 2) if runs else None,
            "violations": sum(len(p.violations) for p in runs),
            "by_task": {
                t: {
                    "n": sum(c.values()),
                    "accepted_rate": round(c["accepted"] / sum(c.values()), 3),
                    "human_correction_rate": round((c["modified"] + c["rejected"]) / sum(c.values()), 3),
                }
                for t, c in sorted(by_task.items())
            },
            "errors_needing_a_person": dict(errors),
        }


def run(
    control: AiControl,
    harnesses: HarnessRegistry,
    provider: ModelProvider,
    tenant: str,
    task: str,
    record: str,
    case: dict[str, Any],
    ledger: Ledger,
    audit_log: Any = None,
) -> Proposal | None:
    """Ask the model for a proposal at one stage. Returns None, without calling any model, when AI is off."""
    if task not in SCHEMAS:
        raise ValidationError(f"unknown AI task {task!r}")
    state = control.state_for(tenant, task)
    if state is AiState.OFF:
        return None
    harness = harnesses.approved(control.policy(tenant).harness_sha256)
    prompt = build_prompt(task, record, case)
    max_iter = int(harness.constraint("max_iterations", 2))
    content: dict[str, Any] = {}
    violations: list[str] = []
    started, iterations = time.perf_counter(), 0
    for iterations in range(1, max_iter + 1):  # noqa: B007 - the count is a recorded metric
        try:
            raw = provider.complete(harness.system_prompt, prompt)
        except Exception as exc:  # timeouts, network or vendor errors: the case continues under human control
            violations, content = [f"provider error: {type(exc).__name__}"], {}
            continue
        try:
            content, violations = validate_output(task, raw, state, int(harness.constraint("max_output_chars", 4000)))
            break
        except (ValueError, ValidationError):
            violations = ["unparseable output"]
            content = {}
    latency = round((time.perf_counter() - started) * 1000, 1)
    body = json.dumps(content, sort_keys=True, ensure_ascii=False)
    pid = hashlib.sha256(f"{tenant}|{task}|{record}|{body}|{time.time_ns()}".encode()).hexdigest()[:16]
    p = Proposal(
        pid,
        tenant,
        task,
        record,
        state,
        content,
        harness.sha256,
        provider.model_id,
        iterations,
        latency,
        tuple(violations),
    )
    ledger.proposals[pid] = p
    if audit_log is not None:
        audit_log.append(
            "ai_run",
            actor=f"ai:{provider.model_id}",
            detail={
                "proposal": pid,
                "task": task,
                "record": record,
                "state": state.value,
                "harness": harness.sha256[:16],
                "iterations": iterations,
                "latency_ms": latency,
                "violations": list(violations),
                "content_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            },
        )
    return p
