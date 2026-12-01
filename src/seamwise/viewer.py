# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only views for phones (framework v1.7, Section 12.2): information screens, KPIs, required actions and
staff instructions.

A view is a snapshot built for one audience, never an entry point: it has no forms, runs no script and
cannot change a record. It exists so that departments, executives, consultants and the staff involved can
follow a case and act on it from a phone app, a messaging channel or a mobile browser.

* Audiences: `executive` (KPI tiles and priorities), `department` (cases by stage with the minimum response
  each band requires, Table 4.2), `consultant` (KPIs only, aggregated: no titles or roles) and `staff`
  (the steps of the governing SOP for the people involved, by role).
* Data class: a view carries at most internal data; consultant views carry only shareable aggregates.
  Restricted data (people, reporters, incident detail) never appears.
* Every view states when it was generated and when it expires, the rule-set and SOP-pack digests it was
  computed with, and a SHA-256 of its content; it can be signed with the Ed25519 seal key
  (``seamwise[security]``) so the receiving app can check that it came from the organization unaltered."""

from __future__ import annotations

import base64
import hashlib
import html
import json
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from typing import Any

from .errors import ValidationError
from .panel.board import Card, running_case_board
from .portfolio import Ranked, class_label, rank, running_case_portfolio
from .ruleset import canonical
from .sop import canonical_pack

AUDIENCES = ("executive", "department", "consultant", "staff")
FORMAT = "seamwise-view-1"

# Table 4.2 of the framework document (minimum response and review cadence by effective band).
TIER_TEXT: dict[str, dict[int, tuple[str, str]]] = {
    "en": {
        1: ("Local owner handles it in the routine flow; log only", "None beyond routine"),
        2: ("Local owner; team lead informed; fix within the normal cycle", "Next routine review"),
        3: ("Named owner; time-boxed corrective plan; Light Mode sufficient", "Weekly"),
        4: ("Cross-functional response team; Deep Mode assessment; director-level sponsor", "Twice weekly"),
        5: (
            "Executive sponsor; dedicated working team; resonance-control plan",
            "Daily until the effective band falls below 3",
        ),
    },
    "es": {
        1: (
            "El responsable local lo gestiona en el flujo rutinario; solo se registra",
            "Ninguna más allá de la rutina",
        ),
        2: (
            "Responsable local; se informa al líder del equipo; corrección dentro del ciclo normal",
            "Próxima revisión rutinaria",
        ),
        3: ("Responsable designado; plan correctivo con plazo definido; basta el Modo Light", "Semanal"),
        4: (
            "Equipo de respuesta interfuncional; evaluación en Modo Deep; patrocinador de nivel directivo",
            "Dos veces por semana",
        ),
        5: (
            "Patrocinador ejecutivo; equipo de trabajo dedicado; plan de control de resonancia",
            "Diaria hasta que la banda efectiva baje de 3",
        ),
    },
}

L10N: dict[str, dict[str, Any]] = {
    "en": {
        "title": "Seamwise · case view",
        "read_only": "Read only",
        "expires": "valid until",
        "kpis": "Indicators",
        "open": "Open records",
        "p1": "P1 records",
        "under": "P1 under-reacting",
        "overdue": "Overdue reviews",
        "hybrids": "Open hybrids",
        "priorities": "Priorities",
        "cases": "Cases by stage",
        "actions": "Required response",
        "review": "Review",
        "steps": "What to do now",
        "stage": "Stage",
        "band": "Band",
        "tier": "response tier",
        "gap": "under-reaction",
        "footer": "Snapshot for viewing only. Decisions and records are made in Seamwise.",
        "lessons": "Lessons learned",
        "confidence": "confidence",
        "aud": {
            "executive": "executives",
            "department": "departments",
            "consultant": "consultants",
            "staff": "staff involved",
        },
    },
    "es": {
        "title": "Seamwise · vista del caso",
        "read_only": "Solo lectura",
        "expires": "válida hasta",
        "kpis": "Indicadores",
        "open": "Registros abiertos",
        "p1": "Registros P1",
        "under": "P1 en subreacción",
        "overdue": "Revisiones vencidas",
        "hybrids": "Híbridos abiertos",
        "priorities": "Prioridades",
        "cases": "Casos por etapa",
        "actions": "Respuesta requerida",
        "review": "Revisión",
        "steps": "Qué hacer ahora",
        "stage": "Etapa",
        "band": "Banda",
        "tier": "nivel de respuesta",
        "gap": "subreacción",
        "footer": "Instantánea solo para consulta. Las decisiones y los registros se hacen en Seamwise.",
        "lessons": "Lecciones aprendidas",
        "confidence": "confianza",
        "aud": {
            "executive": "directivos",
            "department": "departamentos",
            "consultant": "consultores",
            "staff": "personal implicado",
        },
    },
}


def _kpis(ranked: list[Ranked], cards: list[Card]) -> dict[str, int]:
    return {
        "open": len(ranked),
        "p1": sum(1 for r in ranked if r.priority_class == 1),
        "under": sum(1 for r in ranked if r.priority_class == 1 and r.gap > 0),  # Table 8.1, P1 under-reacting
        "overdue": sum(1 for r in ranked if r.overdue > 1),  # Table 8.1, overdue reviews
        "hybrids": sum(1 for c in cards if c.hybrid),
    }


def _steps(sop_id: str, lang: str, limit: int = 6) -> list[str]:
    sop = next(s for s in canonical_pack().data["sops"] if s["id"] == sop_id)
    return [f"{st['n']}. {st['text'][lang]}" for st in sop["steps"][:limit]]


def build_view(
    audience: str,
    lang: str = "en",
    *,
    hours_valid: int = 24,
    now: datetime | None = None,
    ranked: list[Ranked] | None = None,
    cards: list[Card] | None = None,
    lessons: list[dict[str, Any]] | None = None,
    learning: Any = None,
) -> dict[str, Any]:
    """Build a read-only view for an audience. Defaults to the document's running case."""
    if audience not in AUDIENCES:
        raise ValidationError(f"audience must be one of {', '.join(AUDIENCES)}")
    if lang not in TIER_TEXT:
        raise ValidationError("lang must be en or es")
    if not 1 <= hours_valid <= 168:
        raise ValidationError("a view is valid for 1 to 168 hours")
    ranked = ranked if ranked is not None else rank(running_case_portfolio(lang), lang=lang)
    cards = cards if cards is not None else running_case_board(lang)
    t0 = now or datetime.now(timezone.utc)
    tiers = TIER_TEXT[lang]
    by_record = {c.record: c for c in cards}
    content: dict[str, Any] = {"kpis": _kpis(ranked, cards)}
    if audience == "executive":
        content["priorities"] = [
            {
                "record": r.item.record,
                "title": r.item.title,
                "class": class_label(r.priority_class, lang),
                "band": r.item.effective_band,
                "stage": r.item.stage,
                "required_tier": r.item.required_tier,
                "actual_tier": r.item.actual_tier,
                "under_reaction": r.gap,
                "required_response": tiers[r.item.required_tier][0],
            }
            for r in ranked
        ]
    elif audience == "department":
        content["cases"] = [
            {
                "record": c.record,
                "title": c.title,
                "stage": c.stage,
                "stage_name": c.stage_name,
                "band": c.effective_band,
                "governing_sop": c.governing_sop,
                "exit_policy": c.exit_policy,
                "responsible_role": c.responsible,
                "accountable_role": c.accountable,
                "required_response": tiers[c.effective_band][0],
                "review": tiers[c.effective_band][1],
            }
            for c in sorted(cards, key=lambda c: (c.stage, c.record))
        ]
    elif audience == "staff":
        content["instructions"] = [
            {
                "record": c.record,
                "title": c.title,
                "stage": c.stage,
                "stage_name": c.stage_name,
                "governing_sop": c.governing_sop,
                "for_roles": {"R": c.responsible, "A": c.accountable},
                "steps": _steps(c.governing_sop, lang),
                "exit_policy": c.exit_policy,
            }
            for c in sorted(cards, key=lambda c: (c.stage, c.record))
            if c.record in by_record
        ]
    if lessons:
        # approved lessons from the knowledge base (`knowledge.retrieve.Match.to_dict`); consultants get the
        # de-identified form only (no title or pattern)
        keep = (
            ("lesson", "confidence", "what_worked")
            if audience == "consultant"
            else ("lesson", "title", "confidence", "what_worked", "reasons")
        )
        content["lessons"] = [{k: v for k, v in m.items() if k in keep} for m in lessons]
    if learning is not None:
        # a learning card (`ai.learning.LearningCard`): plain language for people; figures only for consultants
        content["learning"] = learning.to_view(lang, audience)
    body = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "format": FORMAT,
        "audience": audience,
        "lang": lang,
        "read_only": True,
        "data_class": "shareable" if audience == "consultant" else "internal",
        "generated_at": t0.isoformat(),
        "valid_until": (t0 + timedelta(hours=hours_valid)).isoformat(),
        "ruleset_sha256": canonical().sha256,
        "sop_pack_sha256": canonical_pack().sha256,
        "content_sha256": hashlib.sha256(body).hexdigest(),
        "content": content,
    }


def sign_view(view: dict[str, Any], private_key: str) -> dict[str, Any]:
    """Attach an Ed25519 signature over the view (needs seamwise[security])."""
    from .security.seal import _canon, _load_private, _public_raw, key_id

    key = _load_private(private_key)
    unsigned = {k: v for k, v in view.items() if k != "signature"}
    pub = _public_raw(key.public_key())
    return {
        **unsigned,
        "signature": {
            "alg": "Ed25519",
            "key_id": key_id(pub),
            "public_key": base64.b64encode(pub).decode("ascii"),
            "value": base64.b64encode(key.sign(_canon(unsigned))).decode("ascii"),
        },
    }


def verify_view(view: dict[str, Any], trusted_public_key: str | None = None, now: datetime | None = None) -> bool:
    """True if the content hash matches, the view has not expired and, when signed, the signature is valid
    (and made with the trusted key, if given).

    This is run on a file somebody was sent, so a malformed one is answered rather than raised on: a
    missing key, a date that is not a date, a naive timestamp or a signature that is not an object all
    mean the same thing here, which is that the view is not genuine. A verifier that throws is a
    verifier that cannot be called on the input it exists to judge."""
    if not isinstance(view, Mapping) or "content" not in view:
        return False
    try:
        body = json.dumps(view["content"], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError):  # content that will not serialize cannot have produced the digest
        return False
    if hashlib.sha256(body).hexdigest() != view.get("content_sha256"):
        return False
    try:
        expires = datetime.fromisoformat(str(view["valid_until"]))
    except (KeyError, TypeError, ValueError):
        return False
    if expires.tzinfo is None:  # comparing a naive instant to an aware one raises rather than decides
        return False
    if (now or datetime.now(timezone.utc)) >= expires:
        return False
    sig = view.get("signature")
    if sig is None:
        return trusted_public_key is None
    if not isinstance(sig, Mapping) or not {"public_key", "value"} <= set(sig):
        return False
    from cryptography.hazmat.primitives.asymmetric import ed25519

    from .security.seal import _canon, _load_public, _public_raw

    try:
        pub = base64.b64decode(sig["public_key"])
    except (TypeError, ValueError):
        return False
    if trusted_public_key is not None and _public_raw(_load_public(trusted_public_key)) != pub:
        return False
    try:
        ed25519.Ed25519PublicKey.from_public_bytes(pub).verify(
            base64.b64decode(sig["value"]), _canon({k: v for k, v in view.items() if k != "signature"})
        )
    except Exception:
        return False
    return True


CSS = (
    ":root{--bg:#f6f7f9;--card:#fff;--ink:#1d2733;--muted:#5d6b7a;--line:#dde3ea;--acc:#1f3a5f;--warn:#b42318}"
    "@media (prefers-color-scheme:dark){:root{--bg:#11161c;--card:#1a222b;--ink:#e8edf2;--muted:#9aa7b4;"
    "--line:#2b3642;--acc:#8fb3e0;--warn:#ff8a7a}}"
    "*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);"
    "font:15px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}"
    "header{padding:16px;background:var(--acc);color:#fff}header h1{font-size:17px;margin:0}"
    "header p{margin:4px 0 0;font-size:12px;opacity:.85}main{padding:12px 16px 24px;max-width:640px;margin:auto}"
    "h2{font-size:14px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin:20px 0 8px}"
    ".tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}"
    ".tile,.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px}"
    ".tile b{display:block;font-size:24px}.tile span{font-size:12px;color:var(--muted)}"
    ".card{margin-bottom:8px}.card h3{font-size:15px;margin:0 0 4px}.meta{font-size:12px;color:var(--muted)}"
    ".band{display:inline-block;min-width:28px;text-align:center;border-radius:6px;padding:1px 6px;"
    "font-weight:700;background:var(--acc);color:#fff;margin-right:6px}.warn{color:var(--warn);font-weight:600}"
    "ol{margin:6px 0 0;padding-left:20px}footer{font-size:12px;color:var(--muted);padding:0 16px 24px;"
    "max-width:640px;margin:auto}"
)


def render_html(view: dict[str, Any]) -> str:
    """A self-contained, phone-sized page: no script, no form, no external resource."""
    lang = view["lang"]
    tx = L10N[lang]
    e = html.escape
    c = view["content"]
    parts = [
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        '<meta name="referrer" content="no-referrer"><meta name="robots" content="noindex">',
        f"<title>{e(tx['title'])}</title><style>{CSS}</style></head><body>",
        f"<header><h1>{e(tx['title'])}</h1><p>{e(tx['read_only'])} · {e(tx['aud'][view['audience']])} · "
        f"{e(tx['expires'])} {e(view['valid_until'][:16].replace('T', ' '))} UTC</p></header><main>",
        f"<h2>{e(tx['kpis'])}</h2><div class=tiles>",
    ]
    for k in ("open", "p1", "under", "overdue", "hybrids"):
        cls = " warn" if k in ("under", "overdue") and c["kpis"][k] else ""
        parts.append(f"<div class=tile><b class='{cls.strip()}'>{c['kpis'][k]}</b><span>{e(tx[k])}</span></div>")
    parts.append("</div>")
    if "priorities" in c:
        parts.append(f"<h2>{e(tx['priorities'])}</h2>")
        for p in c["priorities"]:
            gap = f" · <span class=warn>{e(tx['gap'])} {p['under_reaction']}</span>" if p["under_reaction"] else ""
            parts.append(
                f"<div class=card><h3><span class=band>B{p['band']}</span>{e(p['record'])} · {e(p['title'])}</h3>"
                f"<div class=meta>{e(p['class'])} · {e(tx['stage'])} {p['stage']} · {e(tx['tier'])} "
                f"{p['actual_tier']}/{p['required_tier']}{gap}</div><div>{e(p['required_response'])}</div></div>"
            )
    if "cases" in c:
        parts.append(f"<h2>{e(tx['cases'])}</h2>")
        for k in c["cases"]:
            parts.append(
                f"<div class=card><h3><span class=band>B{k['band']}</span>{e(k['record'])} · {e(k['title'])}</h3>"
                f"<div class=meta>{e(tx['stage'])} {k['stage']} · {e(k['stage_name'])} · {e(k['governing_sop'])} · "
                f"R: {e(k['responsible_role'])} · A: {e(k['accountable_role'])}</div>"
                f"<div><b>{e(tx['actions'])}:</b> {e(k['required_response'])}</div>"
                f"<div class=meta>{e(tx['review'])}: {e(k['review'])} · {e(k['exit_policy'])}</div></div>"
            )
    if "instructions" in c:
        parts.append(f"<h2>{e(tx['steps'])}</h2>")
        for k in c["instructions"]:
            steps = "".join(f"<li>{e(s.split('. ', 1)[1] if '. ' in s else s)}</li>" for s in k["steps"])
            parts.append(
                f"<div class=card><h3>{e(k['record'])} · {e(k['title'])}</h3>"
                f"<div class=meta>{e(tx['stage'])} {k['stage']} · {e(k['stage_name'])} · {e(k['governing_sop'])} · "
                f"R: {e(k['for_roles']['R'])} · A: {e(k['for_roles']['A'])}</div><ol>{steps}</ol>"
                f"<div class=meta>{e(k['exit_policy'])}</div></div>"
            )
    if "lessons" in c:
        parts.append(f"<h2>{e(tx['lessons'])}</h2>")
        for m in c["lessons"]:
            worked = "".join(f"<li>{e(w)}</li>" for w in m.get("what_worked", []))
            title = e(m.get("title", m["lesson"]))
            parts.append(
                f"<div class=card><h3>{title}</h3><div class=meta>{e(tx['confidence'])}: {e(m['confidence'])}"
                f"{' · ' + e('; '.join(m['reasons'])) if m.get('reasons') else ''}</div><ol>{worked}</ol></div>"
            )
    if "learning" in c:
        lc = c["learning"]
        parts.append(f"<h2>{e(lc['title'])}</h2><div class=card><div><b>{e(lc['decision'])}</b></div>")
        if lc.get("what_changed"):
            parts.append("<ol>" + "".join(f"<li>{e(x)}</li>" for x in lc["what_changed"]) + "</ol>")
        for r in lc["measures"]:
            vals = [x for k, x in r.items() if k != "measure"]
            parts.append(f"<div class=meta>{e(r['measure'])}: {vals[0]} → {vals[1]}</div>")
        for x in [lc.get("data", ""), *lc.get("limits", []), lc.get("how_to_object", "")]:
            if x:
                parts.append(f"<div class=meta>{e(x)}</div>")
        parts.append("</div>")
    parts.append(
        f"</main><footer>{e(tx['footer'])}<br>SHA-256 {e(view['content_sha256'][:16])}… · "
        f"rules {e(view['ruleset_sha256'][:12])} · SOP {e(view['sop_pack_sha256'][:12])}</footer></body></html>"
    )
    return "".join(parts)
