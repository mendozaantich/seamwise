# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Command-line interface. JSON in, JSON out; exit codes are stable and documented:
0 ok · 2 invalid input · 3 rule set integrity failure · 4 forbidden by a framework rule ·
5 verification failed · 6 a panel extension (third-party code) failed."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import FRAMEWORK_VERSION, __version__, exporting
from .errors import ExtensionError, RulesetIntegrityError, RuleViolation, ValidationError
from .ruleset import Ruleset, canonical
from .serialization import input_from_dict, result_to_dict
from .sizing import size

MAX_INPUT_BYTES = 1_000_000


def _read_json(source: str) -> Any:
    """The command line's JSON entry: standard input, or a path the caller chose.

    Every way the input can be malformed has to be a `ValidationError`, because the exit codes at
    the top of this module are documented as stable and `main` maps only `ValidationError`, the two
    framework errors and `OSError` onto one. Anything else is a traceback and an exit code that is
    not in the contract -- which is what a bare `ValueError` and a `RecursionError` were.
    """
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1) if source == "-" else Path(source).read_bytes()
    except ValueError as exc:
        # A path holding a NUL byte raises a bare `ValueError`, not an `OSError`, so the io branch
        # in `main` does not cover it. A missing file and a directory do, and stay exit 2 there.
        raise ValidationError(f"not a usable input path: {exc}") from exc
    if len(raw) > MAX_INPUT_BYTES:
        raise ValidationError("input larger than 1 MB")
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError as exc:
        # `ValueError`, not `(UnicodeDecodeError, json.JSONDecodeError)`: both of those are
        # `ValueError` subclasses, and so is the bare one CPython raises for an integer literal
        # above its 4300-digit conversion limit, which the narrower pair left uncovered.
        raise ValidationError(f"invalid JSON: {exc}") from exc
    except RecursionError as exc:
        # 3.10 and 3.11 raise inside the parser at about 1000 levels; 3.12 and later parse far
        # deeper and the input is then refused by its shape.
        raise ValidationError("input is nested too deeply to read") from exc


def _cmd_size(args: argparse.Namespace) -> int:
    rs = Ruleset.from_file(args.ruleset) if args.ruleset else canonical()
    data = _read_json(args.input)
    items = data if isinstance(data, list) else [data]
    out = [result_to_dict(size(input_from_dict(d), ruleset=rs)) for d in items]
    print(json.dumps(out if isinstance(data, list) else out[0], indent=2, ensure_ascii=False))
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    rs = Ruleset.from_file(args.ruleset) if args.ruleset else canonical()
    tables: dict[str, list[dict[str, Any]]] = {}
    if args.input:
        data = _read_json(args.input)
        items = data if isinstance(data, list) else [data]
        tables["sizings"] = exporting.sizing_rows(size(input_from_dict(d), ruleset=rs) for d in items)
    if args.audit:
        tables["audit"] = exporting.audit_rows(args.audit)
    if not tables:
        raise ValidationError("nothing to export: pass --input, --audit, or both")
    written = exporting.write_package(args.out, tables, bom=args.bom)
    print(json.dumps({"out": str(args.out), "files": [p.name for p in written]}, indent=2))
    return 0


def _cmd_ruleset(args: argparse.Namespace) -> int:
    rs = Ruleset.from_file(args.file) if args.file else canonical()
    print(json.dumps({"ruleset_id": rs.ruleset_id, "sha256": rs.sha256, "canonical": rs.canonical}, indent=2))
    return 0 if (rs.canonical or not args.require_canonical) else 3


def _cmd_demo(_: argparse.Namespace) -> int:
    from .demo import main

    main()
    return 0


def _cmd_sop(args: argparse.Namespace) -> int:
    from .audit import verify
    from .guide import main_run
    from .sop import canonical_pack, export_markdown, raci_text, render_markdown

    pack = canonical_pack()
    if args.sop_command == "list":
        for s in pack.sops:
            print(
                f"{s['id']}  {s['title'][args.lang]:<62} §{', '.join(s['sections'])}  [{raci_text(pack, s, args.lang)}]"
            )
        return 0
    if args.sop_command == "show":
        print(render_markdown(pack, args.sop_id, args.lang))
        return 0
    if args.sop_command == "export":
        print(export_markdown(pack, args.lang))
        return 0
    if args.sop_command == "run":
        return main_run(args.sop_ids, args.session, args.lang, args.auto)
    ok, n, message = verify(Path(args.session) / "audit.jsonl")
    print(json.dumps({"verified": ok, "entries": n, "detail": message}, indent=2))
    return 0 if ok else 5


def _paged(items: list[Any], args: argparse.Namespace, render: Any) -> str:
    """Apply --limit/--offset. JSON output gains an envelope with the page metadata; CSV keeps its shape."""
    if args.limit is None:
        return str(render(items))
    from .pagination import paginate

    page = paginate(items, args.limit, args.offset)
    text = str(render(page.items))
    if args.format == "json":
        return json.dumps({**page.meta(), "items": json.loads(text)}, ensure_ascii=False, indent=2)
    return text


def _cmd_board(args: argparse.Namespace) -> int:
    from .panel.board import export, running_case_board

    cards = running_case_board(args.lang)
    text = _paged(cards, args, lambda items: export(items, args.format))
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        print(text, end="" if text.endswith("\n") else "\n")
    return 0


def _cmd_portfolio(args: argparse.Namespace) -> int:
    from .portfolio import class_label, export, rank, running_case_portfolio

    ranked = rank(running_case_portfolio(args.lang), lang=args.lang)
    if args.format == "table":
        lines = []
        for r in ranked:
            it = r.item
            lines.append(
                f"{r.position}  {class_label(r.priority_class, args.lang):<14} {it.record}  B{it.effective_band}"
                f"  tier {it.required_tier}/{it.actual_tier}  gap {r.gap}  review {r.overdue:.2f}"
                f"  {('> ' + r.decided_by) if r.decided_by else ''}".rstrip()
            )
        text = "\n".join(lines) + "\n"
    else:
        text = _paged(ranked, args, lambda items: export(items, args.format, args.lang))
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        print(text, end="" if text.endswith("\n") else "\n")
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    from datetime import date

    from .selfaudit import load_history, run, synthetic_history

    history = synthetic_history() if args.demo else load_history(args.history) if args.history else None
    today = date.fromisoformat(args.today) if args.today else (date(2026, 3, 1) if args.demo else None)
    rep = run(history, today, audit_log=args.audit_log, panel_archive=args.panel_archive)
    if args.format == "json":
        print(rep.to_json())
    else:
        for f in rep.findings:
            val = "" if f.value is None else f" {f.value:.3f}"
            ci = f" [{f.interval[0]:.3f}, {f.interval[1]:.3f}]" if f.interval and f.n else ""
            n = f" n={f.n}" if f.n else ""
            print(f"{f.loop:<12} {f.status:<20} {f.check}{val}{ci}{n}  -> {f.role}")
    return 0 if rep.integrity_ok else 5


def _cmd_panel(args: argparse.Namespace) -> int:
    from .panel import Theme, render_focus, render_panel, running_case_states
    from .panel.archive import PanelArchive, verify
    from .panel.extensions import KpiChip, apply_extensions

    if args.panel_command == "verify":
        ok, n, msg = verify(args.archive)
        print(json.dumps({"ok": ok, "snapshots": n, "detail": msg}))
        return 0 if ok else 5
    theme = Theme(lang=args.lang, paper=args.paper, mono=args.mono)
    states = running_case_states(args.lang)
    if args.panel_command == "render":
        stages = range(1, 9) if args.stage == "all" else [int(args.stage)]
        exts: list[Any] = []
        if args.demo_extension:
            exts.append(KpiChip("collisions", "collisions" if args.lang == "en" else "colisiones"))
        if args.extensions_log:
            from .panel.trust import load_trusted

            if not args.trusted:
                raise ValidationError("--extensions-log needs --trusted: without the key any seal would do")
            report = load_trusted(args.extensions_log, args.trusted, args.extensions_seal)
            exts.extend(report.loaded)
            for name, why in sorted(report.refused.items()):
                print(json.dumps({"extension_refused": name, "reason": why}), file=sys.stderr)
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        for st in states:
            if st.stage in stages:
                if exts:
                    st = apply_extensions(st, exts)
                suffix = "-focus" if args.view == "focus" else ""
                path = out / f"panel-{args.lang}-stage{st.stage}{suffix}.svg"
                svg = render_focus(st, theme) if args.view == "focus" else render_panel(st, theme)
                path.write_text(svg, encoding="utf-8")
                print(json.dumps({"stage": st.stage, "file": str(path), "digest": st.digest}))
        return 0
    arch = PanelArchive(Path(args.archive))
    if arch.entries():
        raise ValidationError("archive is not empty; the running case starts a new chain")
    for st in states:
        e = arch.append(st, theme)
        print(json.dumps({"seq": e["seq"], "stage": e["stage"], "digest": e["digest"]}))
    return 0


def _cmd_figures(args: argparse.Namespace) -> int:
    from .panel import Theme
    from .panel.figures import FIGURES

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, fn in FIGURES.items():
        path = out / f"{name}-{args.lang}.svg"
        path.write_text(fn(Theme(lang=args.lang, mono=args.mono)), encoding="utf-8")
        print(path)
    return 0


def _page_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--limit", type=int, help="page size (1-1000); JSON output then carries page metadata")
    p.add_argument("--offset", type=int, default=0, help="first item of the page (default 0)")


def _cmd_keys(args: argparse.Namespace) -> int:
    from .security.seal import generate_keys

    priv, pub = generate_keys(args.out, args.name)
    print(json.dumps({"private_key": str(priv), "public_key": str(pub)}, indent=2))
    return 0


def _cmd_extensions(args: argparse.Namespace) -> int:
    from .panel import trust
    from .security.seal import sign, write_seal

    if args.action == "list":
        rows = []
        for ep in trust.installed():
            try:
                rows.append(trust.describe(ep))
            except ValidationError as exc:
                rows.append({"extension": ep.name, "value": ep.value, "error": str(exc)})
        print(json.dumps(rows, indent=2))
        return 0
    if args.action == "authorize":
        # Appending and sealing are one step: the steward's signature over the log is the
        # ratification, and an authorization outside the sealed prefix does not count.
        entry = trust.authorize(args.log, args.name, actor=args.actor)
        s = sign(args.log, args.key, signer_role=args.actor)
        out = {"authorized": entry["detail"], "seq": entry["seq"], "seal": str(write_seal(args.log, s))}
    else:
        entry = trust.revoke(args.log, args.name, actor=args.actor)
        out = {"revoked": args.name, "seq": entry["seq"]}
        if args.key:
            out["seal"] = str(write_seal(args.log, sign(args.log, args.key, signer_role=args.actor)))
    print(json.dumps(out, indent=2))
    return 0


def _cmd_seal(args: argparse.Namespace) -> int:
    from .security import anchor
    from .security.seal import load_seal, seal_path, sign, verify, write_seal

    if args.action == "sign":
        s = sign(args.target, args.key, signer_role=args.role)
        path = write_seal(args.target, s)
        print(
            json.dumps({"seal": str(path), "entries": s["entries"], "head": s["head"], "key_id": s["key_id"]}, indent=2)
        )
        return 0
    seal_file = Path(args.seal) if args.seal else seal_path(args.target)
    s = load_seal(seal_file)
    if args.action == "verify":
        chk = verify(args.target, s, args.trusted)
        print(
            json.dumps(
                {
                    "verified": chk.ok,
                    "trusted_key": chk.trusted_key,
                    "new_entries": chk.new_entries,
                    "detail": chk.message,
                    "anchors": len(s.get("anchors", [])),
                },
                indent=2,
            )
        )
        return 0 if chk.ok else 5
    if args.action == "tsq":
        out = args.out or str(seal_file.with_suffix(".tsq"))
        print(json.dumps(anchor.request(s, out), indent=2))
        return 0
    a = anchor.record(s, args.tsq, args.tsr, args.tsa or "")
    seal_file.write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(a, indent=2))
    return 0


def _cmd_fields(args: argparse.Namespace) -> int:
    from .security import fields

    if args.action == "new-key":
        print(fields.new_key())
        return 0
    data = _read_json(args.input)
    records = data if isinstance(data, list) else [data]
    provider = fields.EnvKeyProvider()
    fn = fields.encrypt_record if args.action == "encrypt" else fields.decrypt_record
    out = [fn(r, provider) for r in records]
    text = json.dumps(out if isinstance(data, list) else out[0], ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


def _cmd_view(args: argparse.Namespace) -> int:
    from .viewer import build_view, render_html, sign_view

    view = build_view(args.audience, args.lang, hours_valid=args.hours)
    if args.sign_key:
        view = sign_view(view, args.sign_key)
    text = render_html(view) if args.format == "html" else json.dumps(view, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


def _cmd_ai(args: argparse.Namespace) -> int:
    from .ai.compare import demo
    from .ai.policy import AiPolicy

    if args.action == "policy":
        print(json.dumps(AiPolicy(args.tenant).to_dict(), indent=2))
    elif args.action == "repository-demo":
        from .ai.repository import demo as repo_demo

        print(json.dumps(repo_demo(), indent=2, ensure_ascii=False))
    elif args.action == "oversight-demo":
        from .ai.oversight import demo as oversight_demo

        d = oversight_demo()
        print(d["markdown"] if args.format == "md" else json.dumps(d, indent=2, ensure_ascii=False))
    elif args.action == "learn-demo":
        from .ai.learning import demo as learn_demo

        print(json.dumps(learn_demo(), indent=2, ensure_ascii=False))
    else:
        print(json.dumps(demo(), indent=2, ensure_ascii=False))
    return 0


def _cmd_feed(args: argparse.Namespace) -> int:
    if args.action == "demo":
        from .feeds.demo import run

        print(json.dumps(run(), indent=2, ensure_ascii=False, default=str))
        return 0
    from .feeds.contract import from_dict
    from .feeds.etl import read_file, transform

    contract = from_dict(_read_json(args.contract))
    rows, digest = read_file(Path(args.file))
    batch = transform(rows, contract, recorded_by=args.recorded_by, file_digest_hex=digest)
    print(json.dumps(batch.report(), indent=2, ensure_ascii=False))
    return 0 if not batch.quarantined else 4


def _cmd_knowledge(args: argparse.Namespace) -> int:
    if args.action == "demo":
        from .knowledge.demo import run

        print(json.dumps(run(), indent=2, ensure_ascii=False))
        return 0
    from .knowledge.base import KnowledgeBase, load
    from .knowledge.retrieve import similar
    from .security.governance import Registry

    exported = _read_json(args.kb)
    if not isinstance(exported, list) or not exported:
        raise ValidationError("the knowledge base file must be a non-empty JSON array (KnowledgeBase.export())")
    kb = load(KnowledgeBase(Registry(), str(exported[0]["tenant"])), exported)
    query = _read_json(args.case)
    print(json.dumps([m.to_dict() for m in similar(kb, query, k=args.k)], indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="seamwise", description="Seamwise — find the problems nobody owns")
    p.add_argument("--version", action="version", version=f"seamwise {__version__} (framework {FRAMEWORK_VERSION})")
    p.add_argument("--log-json", action="store_true", help="write operational events as masked JSON lines to stderr")
    p.add_argument("--log-level", default="INFO", choices=("DEBUG", "INFO", "WARNING", "ERROR"))
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("size", help="size one problem (JSON object) or many (JSON array)")
    s.add_argument("input", help="path to JSON input, or - for stdin")
    s.add_argument("--ruleset", help="custom (calibrated) rule set JSON; results are marked non-canonical")
    s.set_defaults(func=_cmd_size)
    e = sub.add_parser(
        "export",
        help="flat CSV and JSON Lines for other tools, with a Frictionless datapackage.json beside them",
    )
    e.add_argument("--input", help="JSON file of sizing inputs (object or array)")
    e.add_argument("--audit", help="audit log (JSON Lines) to flatten alongside")
    e.add_argument("--out", required=True, help="directory to write the data package into")
    e.add_argument("--ruleset", help="rule set file (defaults to the canonical one)")
    e.add_argument("--bom", action="store_true", help="prefix the CSV with a BOM, which Excel on Windows needs")
    e.set_defaults(func=_cmd_export)
    r = sub.add_parser("ruleset", help="show rule set identity and digest")
    r.add_argument("file", nargs="?")
    r.add_argument("--require-canonical", action="store_true", help="exit 3 unless the rule set is canonical")
    r.set_defaults(func=_cmd_ruleset)
    d = sub.add_parser("demo", help="run the document's running case")
    d.set_defaults(func=_cmd_demo)

    sp = sub.add_parser("sop", help="standard operating procedures (Annex A): list, show, export, run, verify")
    sp.set_defaults(func=_cmd_sop)
    ss = sp.add_subparsers(dest="sop_command", required=True)
    for name, text in (("list", "list all SOPs"), ("export", "print the whole pack as Markdown")):
        x = ss.add_parser(name, help=text)
        x.add_argument("--lang", choices=("en", "es"), default="en")
    x = ss.add_parser("show", help="print one SOP")
    x.add_argument("sop_id")
    x.add_argument("--lang", choices=("en", "es"), default="en")
    x = ss.add_parser("run", help="guided run on the fictional training scenario (pause with p, resume later)")
    x.add_argument("sop_ids", nargs="*", help="SOP-01 … SOP-15, or all (default)")
    x.add_argument("--session", default="seamwise-session", help="folder for state and audit log")
    x.add_argument("--lang", choices=("en", "es"), default="en")
    x.add_argument("--auto", action="store_true", help="non-interactive: accept every default")
    x = ss.add_parser("verify", help="verify the hash chain of a session's audit log (exit 5 if broken)")
    x.add_argument("session")

    pp = sub.add_parser("panel", help="Epicenter Panel (Annex B): render, archive, verify")
    pp.set_defaults(func=_cmd_panel)
    ps = pp.add_subparsers(dest="panel_command", required=True)
    for name, text in (
        ("render", "render running-case panels as printable SVG"),
        ("archive", "write the eight running-case snapshots into a hash-chained archive"),
    ):
        x = ps.add_parser(name, help=text)
        x.add_argument("--lang", choices=("en", "es"), default="en")
        x.add_argument("--paper", choices=("letter", "a4"), default="letter")
        x.add_argument("--mono", action="store_true", help="black-and-white printing")
        if name == "render":
            x.add_argument("--stage", default="all", choices=["all", *map(str, range(1, 9))])
            x.add_argument("--out", default="panels")
            x.add_argument("--demo-extension", action="store_true", help="show an example read-only extension")
            x.add_argument(
                "--extensions-log", help="sealed audit log authorizing installed extensions (see `extensions`)"
            )
            x.add_argument("--extensions-seal", help="seal of that log (default: next to it)")
            x.add_argument("--trusted", help="public key the extensions log must be sealed with")
            x.add_argument(
                "--view",
                choices=("sheet", "focus"),
                default="sheet",
                help="sheet: fixed regions (archive, print); focus: current stage enlarged (figures in text)",
            )
        else:
            x.add_argument("archive")
    x = ps.add_parser("verify", help="verify a panel archive (exit 5 if altered)")
    x.add_argument("archive")

    bp = sub.add_parser("board", help="Kanban view (Section 11.4): read-only export of case cards (CSV or JSON)")
    bp.add_argument("--lang", choices=("en", "es"), default="en")
    bp.add_argument("--format", choices=("csv", "json"), default="csv")
    bp.add_argument("--out")
    _page_args(bp)
    bp.set_defaults(func=_cmd_board)
    op = sub.add_parser(
        "portfolio", help="epicenter portfolio (Section 11.5): recommended order of the running case's records"
    )
    op.add_argument("--lang", choices=("en", "es"), default="en")
    op.add_argument("--format", choices=("table", "csv", "json"), default="table")
    op.add_argument("--out")
    _page_args(op)
    op.set_defaults(func=_cmd_portfolio)
    ap = sub.add_parser(
        "audit", help="self-audit (Section 13.5): integrity, data quality and calibration; reports, never corrects"
    )
    ap.add_argument("--history", help="JSON array of case records")
    ap.add_argument("--demo", action="store_true", help="use a small synthetic history (no real data)")
    ap.add_argument("--today", help="reference date for currentness (YYYY-MM-DD)")
    ap.add_argument("--audit-log")
    ap.add_argument("--panel-archive")
    ap.add_argument("--format", choices=("table", "json"), default="table")
    ap.set_defaults(func=_cmd_audit)
    ep = sub.add_parser(
        "extensions", help="list, authorize or revoke panel extensions in a sealed log (needs seamwise[security])"
    )
    ep.set_defaults(func=_cmd_extensions)
    eps = ep.add_subparsers(dest="action", required=True)
    eps.add_parser("list", help="installed extensions and their fingerprints, without importing them")
    for name, text in (
        ("authorize", "authorize an installed extension at its current fingerprint and reseal the log"),
        ("revoke", "revoke an extension; takes effect without a new seal"),
    ):
        x = eps.add_parser(name, help=text)
        x.add_argument("name")
        x.add_argument("--trust-log", dest="log", required=True, help="the audit log that holds the authorizations")
        x.add_argument("--key", required=name == "authorize", help="private seal key: signing is the ratification")
        x.add_argument("--actor", default="data_steward")

    kp = sub.add_parser("keys", help="generate an Ed25519 key pair for seals (needs seamwise[security])")
    kp.add_argument("--out", default="keys")
    kp.add_argument("--name", default="seamwise-seal")
    kp.set_defaults(func=_cmd_keys)
    sl = sub.add_parser(
        "seal", help="sign, verify and time-stamp an audit log or panel archive (needs seamwise[security])"
    )
    sl.set_defaults(func=_cmd_seal)
    ssl_ = sl.add_subparsers(dest="action", required=True)
    x = ssl_.add_parser("sign", help="seal the chain's current head with a private key")
    x.add_argument("target", help="audit log file or panel archive directory")
    x.add_argument("--key", required=True)
    x.add_argument("--role", default="data_steward")
    x = ssl_.add_parser("verify", help="verify a seal (exit 5 if invalid)")
    x.add_argument("target")
    x.add_argument("--seal")
    x.add_argument("--trusted", help="public key the seal must come from")
    x = ssl_.add_parser("tsq", help="write an RFC 3161 time-stamp request for the sealed head")
    x.add_argument("target")
    x.add_argument("--seal")
    x.add_argument("--out")
    x = ssl_.add_parser("record-tsr", help="check a time-stamp reply and add it to the seal's anchors")
    x.add_argument("target")
    x.add_argument("--seal")
    x.add_argument("--tsq", required=True)
    x.add_argument("--tsr", required=True)
    x.add_argument("--tsa", help="time-stamp authority URL, for the record")
    fe = sub.add_parser("fields", help="AES-256-GCM encryption of restricted fields (needs seamwise[security])")
    fe.set_defaults(func=_cmd_fields)
    fes = fe.add_subparsers(dest="action", required=True)
    fes.add_parser("new-key", help="print a new 256-bit key for SEAMWISE_FIELD_KEY")
    for name in ("encrypt", "decrypt"):
        x = fes.add_parser(
            name, help=f"{name} the restricted fields of a record or array (key from SEAMWISE_FIELD_KEY)"
        )
        x.add_argument("input", help="JSON file, or - for stdin")
        x.add_argument("--out")
    vp = sub.add_parser(
        "view", help="read-only view for phones: KPIs, priorities, required actions or staff instructions"
    )
    vp.add_argument("--audience", choices=("executive", "department", "consultant", "staff"), default="executive")
    vp.add_argument("--lang", choices=("en", "es"), default="en")
    vp.add_argument("--format", choices=("html", "json"), default="html")
    vp.add_argument("--hours", type=int, default=24, help="validity in hours (1-168)")
    vp.add_argument("--sign-key", help="Ed25519 seal key to sign the view (needs seamwise[security])")
    vp.add_argument("--out")
    vp.set_defaults(func=_cmd_view)
    aip = sub.add_parser("ai", help="optional AI assistance under governance: default policy (off) or shadow-mode demo")
    aip.set_defaults(func=_cmd_ai)
    ais = aip.add_subparsers(dest="action", required=True)
    x = ais.add_parser("policy", help="print the default AI policy of a tenant (off: human control only)")
    x.add_argument("--tenant", default="your-organization")
    ais.add_parser("demo", help="shadow-mode comparison on the running case with scripted answers (no model called)")
    ais.add_parser(
        "repository-demo",
        help="two synthetic organizations pool into a shared repository; federated evaluation (SOP-15; illustrative)",
    )
    x = ais.add_parser(
        "oversight-demo",
        help="human-AI comparison by task with a blind sample and the board's dashboard (12.8; illustrative)",
    )
    x.add_argument("--format", choices=("json", "md"), default="json")
    ais.add_parser(
        "learn-demo", help="learning cycle with a synthetic history and a simulated model (SOP-14; illustrative)"
    )
    fd = sub.add_parser("feed", help="data feeds (Section 12.7): contracts, lockers, quarantine, autonomy ladder")
    fd.set_defaults(func=_cmd_feed)
    fds = fd.add_subparsers(dest="action", required=True)
    fds.add_parser("demo", help="the three feed modes on the running case (synthetic data; illustrative)")
    x = fds.add_parser("check", help="validate a CSV or JSON file against a data contract (exit 4 if rows quarantined)")
    x.add_argument("--contract", required=True, help="data contract (JSON, schemas/data-contract.v0)")
    x.add_argument("file", help=".csv or .json file")
    x.add_argument("--recorded-by", default="manual-check")
    kn = sub.add_parser("knowledge", help="lessons learned: demo of the knowledge cycle, or search similar lessons")
    kn.set_defaults(func=_cmd_knowledge)
    kns = kn.add_subparsers(dest="action", required=True)
    kns.add_parser("demo", help="capture, review, approve and retrieve lessons on the running case")
    x = kns.add_parser("search", help="approved lessons similar to a case (tags, dependencies, text)")
    x.add_argument("--kb", required=True, help="JSON export of a knowledge base")
    x.add_argument("--case", required=True, help='JSON: {"tags": {...}, "dependencies": [...], "text": "..."}')
    x.add_argument("-k", type=int, default=3)
    fp = sub.add_parser("figures", help="write the document figures as SVG")
    fp.add_argument("--lang", choices=("en", "es"), default="en")
    fp.add_argument("--mono", action="store_true")
    fp.add_argument("--out", default="figures")
    fp.set_defaults(func=_cmd_figures)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    from .security.logs import configure, get_logger

    if args.log_json:
        configure(args.log_level)
    log = get_logger("cli")
    action = getattr(args, "action", None)
    code, error = 0, ""
    try:
        code = args.func(args)
    except ValidationError as exc:
        code, error = 2, "validation"
        print(json.dumps({"error": "validation", "detail": str(exc)}), file=sys.stderr)
    except RulesetIntegrityError as exc:
        code, error = 3, "ruleset_integrity"
        print(json.dumps({"error": "ruleset_integrity", "detail": str(exc)}), file=sys.stderr)
    except RuleViolation as exc:
        code, error = 4, "rule_violation"
        print(json.dumps({"error": "rule_violation", "detail": str(exc)}), file=sys.stderr)
    except ExtensionError as exc:
        code, error = 6, "extension"
        cause = exc.__cause__
        print(
            json.dumps(
                {"error": "extension", "extension": exc.extension, "detail": str(exc), "cause": type(cause).__name__}
            ),
            file=sys.stderr,
        )
    except OSError as exc:
        code, error = 2, "io"
        print(json.dumps({"error": "io", "detail": str(exc)}), file=sys.stderr)
    log.info("command", extra={"command": args.command, "action": action, "exit_code": code, "error": error})
    return code


if __name__ == "__main__":
    raise SystemExit(main())
