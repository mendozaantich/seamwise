# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Model providers behind one function, so no vendor is built in (dependency inversion).

Wrap any SDK or a local model: ``CallableProvider("vendor-model-x", lambda system, prompt: client(...))``.
Organizations that cannot send data out use a model hosted on their own servers the same way."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol


class ModelProvider(Protocol):
    model_id: str

    def complete(self, system: str, prompt: str) -> str: ...


@dataclass
class CallableProvider:
    model_id: str
    fn: Callable[[str, str], str]

    def complete(self, system: str, prompt: str) -> str:
        return self.fn(system, prompt)


@dataclass
class ScriptedProvider:
    """Deterministic answers keyed by (task, record): for tests, demos and the reference-case evaluation."""

    model_id: str
    answers: Mapping[tuple[str, str], object]

    def complete(self, system: str, prompt: str) -> str:
        head = json.loads(prompt.split("\n", 1)[0])
        answer = self.answers.get((head["task"], head["record"]), {"missing_data": ["no scripted answer"]})
        return answer if isinstance(answer, str) else json.dumps(answer)
