# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Extension slot (region 7 of the panel).

Extensions add readings (KPIs, projections, links to other systems) without touching the method:

* they receive a read-only, deep-copied view of the panel data, never the rule set;
* their output is drawn only inside the extension slot, labelled "outside the rule set";
* their SVG is sanitized to an allow-list of drawing elements (no scripts, links or external refs);
* their output is part of the snapshot digest, so an archived sheet records what was shown.

Third-party packages register extensions under the entry-point group ``seamwise.panel_extensions``."""

from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping
from dataclasses import replace
from types import MappingProxyType
from typing import Any, Protocol, runtime_checkable

from ..errors import ValidationError
from .state import ExtensionBlock, PanelState

SLOT_W, SLOT_H = 150, 22
ALLOWED = {"g", "rect", "circle", "line", "path", "text", "tspan", "polyline", "polygon", "title"}
_FORBIDDEN_ATTR = re.compile(r"^(on|href$|xlink:href$|style$)", re.I)
SVG_NS = "http://www.w3.org/2000/svg"

# An extension draws into a slot of SLOT_W x SLOT_H. These bounds sit far above anything that fits
# there and far below anything that hurts: output is not trusted, whoever wrote the extension.
MAX_FRAGMENT = 64 * 1024  # characters in the fragment
MAX_DEPTH = 100  # nesting; the parser recurses, and ~1000 levels exhaust the stack
MAX_ELEMENTS = 500
MAX_ATTR = 4096  # characters in one attribute value


def _depth_exceeds(fragment: str, limit: int) -> bool:
    """Nesting depth from a scan of the tags, before the parser sees it. Measuring it afterwards would
    mean surviving the parse, and the parse is what the stack runs out on."""
    depth = 0
    for m in re.finditer(r"<\s*(/?)\s*([A-Za-z][\w:.-]*)([^>]*)>", fragment):
        closing, _, rest = m.groups()
        if closing:
            depth -= 1
        elif not rest.rstrip().endswith("/"):
            depth += 1
            if depth > limit:
                return True
    return False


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
    if len(fragment) > MAX_FRAGMENT:
        raise ValidationError(f"extension output is larger than {MAX_FRAGMENT} characters")
    low = fragment.lower()
    if "<!doctype" in low or "<!entity" in low or "<script" in low or "<foreignobject" in low:
        raise ValidationError("extension output contains a forbidden construct")
    if _depth_exceeds(fragment, MAX_DEPTH):
        raise ValidationError(f"extension output nests deeper than {MAX_DEPTH} levels")
    try:
        root = ET.fromstring(f'<g xmlns="{SVG_NS}">{fragment}</g>')  # noqa: S314 - screened above
    except ET.ParseError as exc:
        raise ValidationError(f"extension output is not well-formed SVG: {exc}") from exc
    except RecursionError as exc:
        # The depth scan above runs on tags; a shape it does not count the same way as the parser
        # still must not leave the stack exhausted and the error loose.
        raise ValidationError("extension output nests too deeply to parse") from exc
    for n, el in enumerate(root.iter(), start=1):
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
    inner = "".join(ET.tostring(ch, encoding="unicode") for ch in root)
    return re.sub(r'\sxmlns(:\w+)?="[^"]*"', "", inner)


def apply_extensions(state: PanelState, extensions: Iterable[PanelExtension]) -> PanelState:
    """Return a new state with the extensions' sanitized output in the slot (max 4)."""
    blocks = []
    for ext in list(extensions)[:4]:
        if not isinstance(ext, PanelExtension):
            raise ValidationError("not a PanelExtension")
        data = _freeze(copy.deepcopy(state.to_dict()))
        blocks.append(ExtensionBlock(str(ext.name), sanitize(ext.render(data, SLOT_W, SLOT_H))))
    return replace(state, extensions=tuple(blocks))


def load_entry_points() -> list[PanelExtension]:
    from importlib.metadata import entry_points

    out: list[PanelExtension] = []
    for ep in entry_points(group="seamwise.panel_extensions"):
        obj = ep.load()
        inst = obj() if isinstance(obj, type) else obj
        if isinstance(inst, PanelExtension):
            out.append(inst)
    return out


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
