# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Extension slot (region 7 of the panel).

Extensions add readings (KPIs, projections, links to other systems) without touching the method:

* they receive a read-only, deep-copied view of the panel data, never the rule set;
* their output is drawn only inside the extension slot, labelled "outside the rule set";
* their SVG is sanitized to an allow-list of drawing elements (no scripts, links or external refs);
* their output is part of the snapshot digest, so an archived sheet records what was shown.

Third-party packages register extensions under the entry-point group ``seamwise.panel_extensions``; one
loads only if a sealed audit log authorizes it at its current fingerprint (``panel.trust``)."""

from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Protocol, runtime_checkable

from ..errors import ExtensionError, ValidationError
from ..serialization import encodable
from .state import ExtensionBlock, PanelState

SLOT_W, SLOT_H = 150, 22
ALLOWED = {"g", "rect", "circle", "line", "path", "text", "tspan", "polyline", "polygon", "title"}
_FORBIDDEN_ATTR = re.compile(r"^(on|href$|xlink:href$|style$)", re.I)
SVG_NS = "http://www.w3.org/2000/svg"

# An extension draws into a slot of SLOT_W x SLOT_H. These bounds sit far above anything that fits
# there and far below anything that hurts: output is not trusted, whoever wrote the extension.
MAX_FRAGMENT = 64 * 1024  # characters in the fragment
MAX_DEPTH = 100  # nesting; writing the parsed tree back out recurses once per level
MAX_ELEMENTS = 500
MAX_ATTR = 4096  # characters in one attribute value


@runtime_checkable
class PanelExtension(Protocol):
    name: str

    def render(self, data: Mapping[str, Any], width: int, height: int) -> str:
        """Return an SVG fragment (elements only) that fits in width x height."""


def _freeze(obj: Any) -> Any:
    if isinstance(obj, dict):
        return MappingProxyType({k: _freeze(v) for k, v in obj.items()})
    if isinstance(obj, (list, tuple)):
        return tuple(_freeze(v) for v in obj)
    return obj


def sanitize(fragment: str) -> str:
    if not isinstance(fragment, str):
        raise ValidationError(f"extension output must be a string, not {type(fragment).__name__}")
    if len(fragment) > MAX_FRAGMENT:
        raise ValidationError(f"extension output is larger than {MAX_FRAGMENT} characters")
    low = fragment.lower()
    if "<!doctype" in low or "<!entity" in low or "<script" in low or "<foreignobject" in low:
        raise ValidationError("extension output contains a forbidden construct")
    if not encodable(fragment):
        # The parser encodes the fragment to UTF-8 first, and a lone surrogate makes that raise
        # UnicodeEncodeError -- a ValueError the parse clause below does not catch.
        raise ValidationError("extension output contains a character that cannot be encoded")
    try:
        root = ET.fromstring(f'<g xmlns="{SVG_NS}">{fragment}</g>')  # noqa: S314 - screened above
    except ET.ParseError as exc:
        raise ValidationError(f"extension output is not well-formed SVG: {exc}") from exc
    # Depth is measured on the parsed tree, not on the text. The parse does not recurse: measured on
    # 3.10-3.13, it reads 100,000 levels. What recurses is `ET.tostring` below, once per level, and
    # it is what a fragment a thousand levels deep used to exhaust. A scan of the tags before the
    # parse used to stand in for this, and a `>` inside a quoted value (`<g a="/>">`) defeated it:
    # the scan read a self-closing tag where the parser opened an element, and 499 levels passed a
    # bound of 100. Walked with an explicit stack, for the same reason the bound exists.
    n = 0
    stack: list[tuple[ET.Element, int]] = [(root, 0)]
    while stack:
        el, depth = stack.pop()
        n += 1
        if depth > MAX_DEPTH:
            raise ValidationError(f"extension output nests deeper than {MAX_DEPTH} levels")
        stack.extend((ch, depth + 1) for ch in el)
        if n > MAX_ELEMENTS:
            raise ValidationError(f"extension output has more than {MAX_ELEMENTS} elements")
        tag = el.tag.split("}")[-1]
        if tag not in ALLOWED:
            raise ValidationError(f"extension element <{tag}> is not allowed")
        for attr in list(el.attrib):
            local = attr.split("}")[-1]
            if len(el.attrib[attr]) > MAX_ATTR:
                raise ValidationError(f"extension attribute {local!r} is longer than {MAX_ATTR} characters")
            if _FORBIDDEN_ATTR.match(local) or "url(" in el.attrib[attr].replace(" ", "").lower():
                raise ValidationError(f"extension attribute {local!r} is not allowed")
    ET.register_namespace("", SVG_NS)
    try:
        inner = "".join(ET.tostring(ch, encoding="unicode") for ch in root)
    except RecursionError as exc:
        # Within MAX_DEPTH this fires only when the caller's own stack is already most of the way
        # to the limit: measured on 3.10-3.13 at the default limit, a tree MAX_DEPTH deep fails here
        # from about 895 frames down. Rare, but it is the error loose, so it is typed.
        raise ValidationError("extension output nests too deeply to write back out") from exc
    return re.sub(r'\sxmlns(:\w+)?="[^"]*"', "", inner)


def apply_extensions(state: PanelState, extensions: Iterable[PanelExtension]) -> PanelState:
    """Return a new state with the extensions' sanitized output in the slot (max 4)."""
    blocks = []
    for ext in list(extensions)[:4]:
        if not isinstance(ext, PanelExtension):
            raise ValidationError("not a PanelExtension")
        data = _freeze(copy.deepcopy(state.to_dict()))
        name = str(ext.name)
        if not encodable(name):
            raise ValidationError("extension name contains a character that cannot be encoded")
        try:
            out = ext.render(data, SLOT_W, SLOT_H)
        except MemoryError:
            raise  # a condition of the process, not of the extension: wrapping it would misattribute it
        except Exception as exc:
            # Third-party code: whatever it raises is typed at the boundary, with the original chained
            # as the cause. That includes the `TypeError` an extension gets for writing to the
            # read-only view. `KeyboardInterrupt` and `SystemExit` are not `Exception` and pass.
            raise ExtensionError(name, exc) from exc
        blocks.append(ExtensionBlock(name, sanitize(out)))
    return replace(state, extensions=tuple(blocks))


def load_entry_points(
    log: str | Path, trusted: str | Path, seal_file: str | Path | None = None
) -> list[PanelExtension]:
    """The installed extensions a sealed audit log authorizes, at the fingerprint it authorized.

    Used to load every extension registered in the environment, which made installing a package
    the only control over what drew on an archived sheet. Now it takes the trust record and fails
    closed without one; see `panel.trust`. Refusals are in `panel.trust.load_trusted`'s report."""
    from .trust import load_trusted

    loaded: list[PanelExtension] = load_trusted(log, trusted, seal_file).loaded
    return loaded


class KpiChip:
    """Example extension: one labelled value computed from the panel data (here: gates passed)."""

    def __init__(self, name: str, label: str) -> None:
        self.name = name
        self.label = label

    def render(self, data: Mapping[str, Any], width: int, height: int) -> str:
        n = sum(1 for g in data.get("gates", ()) if g["outcome"] == "collision")
        return (
            f'<rect x="0" y="0" width="{width}" height="{height}" rx="4" fill="#FFFFFF" stroke="#6B7A8C"/>'
            f'<text x="8" y="15" font-size="11" fill="#1F3A5F">{self.label}: {n}</text>'
        )
