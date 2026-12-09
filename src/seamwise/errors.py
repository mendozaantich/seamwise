# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exception hierarchy. Callers can catch `SeamwiseError` for anything raised by this package."""

from __future__ import annotations


class SeamwiseError(Exception):
    """Base class for all errors raised by seamwise."""


class ValidationError(SeamwiseError, ValueError):
    """Input data violates the framework's definitions (missing, out-of-range or malformed values)."""


class RulesetIntegrityError(SeamwiseError):
    """A rule set file is malformed or claims to be canonical but its digest does not match."""


class RuleViolation(SeamwiseError):
    """An operation the framework forbids, e.g. opening a hybrid record without a collision."""


class OverrideNotAuthorized(SeamwiseError, PermissionError):
    """A mode override needs sponsor approval or would bypass the criticality floor."""


class AccessDenied(SeamwiseError, PermissionError):
    """No active, approved profile grant (or no second factor) for the requested access."""


class ExtensionError(SeamwiseError):
    """A panel extension -- third-party code loaded by entry point -- raised while rendering.

    The extension's own exception is kept as ``__cause__``, so nothing about what went wrong is lost;
    what this adds is the boundary. Without it, a `KeyError` from a plug-in left seamwise looking
    exactly like a `KeyError` from seamwise. Not a `ValidationError`: the input to the extension was
    the package's own panel data, and what failed was the extension."""

    def __init__(self, extension: str, cause: BaseException) -> None:
        super().__init__(f"extension {extension!r} failed while rendering: {type(cause).__name__}: {cause}")
        self.extension = extension


class EditConflict(SeamwiseError):
    """A shared record changed since it was read: reload and reapply (optimistic concurrency)."""
