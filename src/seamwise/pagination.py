# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offset pagination for exports, so a large portfolio or board never has to be produced in one block."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

from .errors import ValidationError

T = TypeVar("T")
MAX_LIMIT = 1000


@dataclass(frozen=True)
class Page(Generic[T]):
    items: list[T]
    total: int
    offset: int
    limit: int

    @property
    def next_offset(self) -> int | None:
        nxt = self.offset + len(self.items)
        return nxt if nxt < self.total else None

    def meta(self) -> dict[str, int | None]:
        return {"total": self.total, "offset": self.offset, "limit": self.limit, "next_offset": self.next_offset}


def paginate(items: Sequence[T], limit: int, offset: int = 0) -> Page[T]:
    if not 1 <= limit <= MAX_LIMIT:
        raise ValidationError(f"limit must be between 1 and {MAX_LIMIT}")
    if offset < 0:
        raise ValidationError("offset must not be negative")
    return Page(list(items[offset : offset + limit]), len(items), offset, limit)
