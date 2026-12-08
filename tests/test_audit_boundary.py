# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The audit log is a JSON Lines file whoever holds it can rewrite, and four places read it.

Each test passes one malformation through one of those four -- the verifier, the writer's tail,
the CSV twin and the resume path -- and asserts the invariant rather than one runtime's answer:
nothing untyped escapes. The answer itself is version-dependent in one case, deep nesting, where
what catches a line depends on the runtime and on how deep it is: the reader stops accepting at
991 levels on 3.10 and 3.11 and at about 9996 on 3.12 and 3.13, and just below that boundary the
entry has still to be hashed, which on 3.10 and 3.11 is where the stack runs out. A test demanding
one of those answers would fail on half the matrix CI runs, so the invariant is what is asserted.
"""

import contextlib
import json

import pytest

from seamwise import exporting
from seamwise.audit import AuditLog, read_entries, verify
from seamwise.errors import ValidationError
from seamwise.guide import _load_state, _read_log


def _log(tmp_path, entries=3):
    log = AuditLog(tmp_path / "audit.jsonl")
    for i in range(1, entries + 1):
        log.append("step", sop="SOP-01", step=i, actor="ana")
    return log.path


def _nested(levels: int = 2000) -> str:
    """Built as text: with `json.dumps` the preparation itself recurses on 3.10 and 3.11."""
    return "[" * levels + "1" + "]" * levels


def _replace_last(path, line):
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[-1] = line
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _keep_chain(path, extra):
    """Rewrite the last entry keeping its own seq, prev and hash, so the reader gets past the
    chain checks and reaches the point where the entry is hashed."""
    lines = path.read_text(encoding="utf-8").splitlines()
    e = json.loads(lines[-1])
    lines[-1] = '{{"seq": {}, "prev": "{}", "hash": "{}", {}}}'.format(e["seq"], e["prev"], e["hash"], extra)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


BAD_LINES = [
    ("will not parse", '{"seq": 2, "hash": '),
    ("number", "42"),
    ("string", '"hello"'),
    ("null", "null"),
    ("array", "[1, 2, 3]"),
    ("bool", "true"),
    ("two objects", "{}{}"),
    ("integer literal over the 4300-digit limit", '{"seq": [' + "1" * 4400 + "]}"),
    ("nested too deeply", '{"seq": 2, "detail": ' + _nested() + "}"),
]

# Every malformation above except the last one is refused on every runtime. Deep nesting is not:
# see `test_deep_nesting_is_answered_or_read_but_never_untyped` for why it is asserted separately.
ALWAYS_REFUSED = [x for x in BAD_LINES if x[0] != "nested too deeply"]


def test_a_log_that_is_not_there_is_answered_and_not_raised(tmp_path):
    """`selfaudit.integrity` turns this answer into the finding "audit log hash chain: ok", so a
    typo in the path has to be reported. It used to come out as `FileNotFoundError`."""
    ok, n, msg = verify(tmp_path / "typo.jsonl")
    assert (ok, n) == (False, 0) and "no audit log" in msg
    (tmp_path / "adir").mkdir()
    assert verify(tmp_path / "adir")[0] is False
    assert verify(str(tmp_path / "a\x00b.jsonl"))[0] is False


def test_a_log_saved_in_the_local_encoding_is_answered(tmp_path):
    """Raised while the file is decoded lazily during iteration, not at `open`."""
    path = _log(tmp_path)
    path.write_bytes(path.read_bytes().replace(b'"actor": "ana"', b'"actor": "an\xe9"'))
    ok, _n, msg = verify(path)
    assert ok is False and "cannot read audit log" in msg


@pytest.mark.parametrize("label,line", BAD_LINES, ids=[x[0] for x in BAD_LINES])
def test_a_line_that_is_not_an_entry_is_answered(tmp_path, label, line):
    assert verify(_replace_last(_log(tmp_path), line))[0] is False


@pytest.mark.parametrize("label,line", ALWAYS_REFUSED, ids=[x[0] for x in ALWAYS_REFUSED])
def test_the_same_line_is_refused_by_name_to_a_reader(tmp_path, label, line):
    """The verifier answers; a reader that hands entries on raises, naming the line."""
    with pytest.raises(ValidationError):
        read_entries(_replace_last(_log(tmp_path), line))


@pytest.mark.parametrize("where", ['"actor": "\\udcff"', '"\\udcff": "v"'], ids=["in a value", "in a key"])
def test_an_entry_that_cannot_be_encoded_is_refused_at_the_file(tmp_path, where):
    """`json.loads` accepts a lone surrogate escape and the string it yields cannot be encoded as
    UTF-8. It was accepted, and `seamwise export --audit` then died with `UnicodeEncodeError`
    while *writing* the package -- three steps from the file, in the command whose job is to
    produce the evidence somebody else checks."""
    path = _keep_chain(_log(tmp_path), where)
    ok, _n, msg = verify(path)
    assert ok is False and "not encodable as UTF-8" in msg
    with pytest.raises(ValidationError):
        exporting.audit_rows(path)


def test_a_valid_log_exports_a_package_that_can_actually_be_written(tmp_path):
    """The property the guard restores, asserted the way the command exercises it: the rows are
    written out, which is where the unencodable string used to raise."""
    rows = exporting.audit_rows(_log(tmp_path))
    assert len(rows) == 3
    written = exporting.write_package(tmp_path / "out", {"audit": rows})
    assert written and (tmp_path / "out" / "audit.csv").read_text(encoding="utf-8")


def test_blank_lines_are_tolerated_but_a_removed_entry_is_not(tmp_path):
    """Both halves, because skipping blank lines looks like a silent acceptance and is not:
    inserting one loses no entry, and deleting an entry breaks the chain at the next one."""
    path = _log(tmp_path)
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text(lines[0] + "\n\n" + "\n".join(lines[1:]) + "\n", encoding="utf-8")
    assert verify(path) == (True, 3, verify(path)[2])
    assert verify(path)[:2] == (True, 3)
    path.write_text(lines[0] + "\n\n" + lines[2] + "\n", encoding="utf-8")
    ok, n, msg = verify(path)
    assert ok is False and n == 1 and "chain broken" in msg


@pytest.mark.parametrize("label,line", BAD_LINES, ids=[x[0] for x in BAD_LINES])
def test_append_refuses_to_chain_onto_a_last_line_that_is_not_an_entry(tmp_path, label, line):
    """The caller is a session recording what it just did; it cannot act on a `TypeError`."""
    path = _replace_last(_log(tmp_path), line)
    with pytest.raises(ValidationError):
        AuditLog(path).append("step", sop="SOP-01", step=9)


@pytest.mark.parametrize("field", ["seq", "hash"])
def test_append_refuses_a_last_line_with_no_sequence_or_hash_to_chain_onto(tmp_path, field):
    path = _log(tmp_path)
    lines = path.read_text(encoding="utf-8").splitlines()
    e = json.loads(lines[-1])
    e.pop(field)
    lines[-1] = json.dumps(e, sort_keys=True, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="chain this entry onto"):
        AuditLog(path).append("step", sop="SOP-01", step=9)


def test_append_refuses_a_sequence_number_that_is_a_bool(tmp_path):
    """A bool is an int in Python, so `True` would otherwise pass as the sequence number 1."""
    path = _keep_chain(_log(tmp_path), '"x": 1')
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[-1] = '{"seq": true, "prev": "p", "hash": "h"}'
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        AuditLog(path).append("step", sop="SOP-01", step=9)


@pytest.mark.parametrize("bad", ["adir", "a\x00b.jsonl"], ids=["a directory", "a NUL byte in the path"])
def test_a_path_that_cannot_be_a_log_is_refused_by_name(tmp_path, bad):
    (tmp_path / "adir").mkdir()
    with pytest.raises(ValidationError, match="audit log"):
        AuditLog(tmp_path / bad).append("step", sop="SOP-01", step=1)


@pytest.mark.parametrize("label,line", ALWAYS_REFUSED, ids=[x[0] for x in ALWAYS_REFUSED])
def test_the_resume_path_refuses_a_log_it_cannot_read(tmp_path, label, line):
    with pytest.raises(ValidationError):
        _read_log(_replace_last(_log(tmp_path), line))


@pytest.mark.parametrize(
    "entry",
    ['{"event": "step", "step": 1}', '{"event": "step", "sop": "SOP-01"}', '{"event": "step", "sop": 1, "step": 1}'],
    ids=["no sop", "no step", "sop is a number"],
)
def test_a_step_entry_that_cannot_be_keyed_is_refused(tmp_path, entry):
    """Steps are matched by SOP and step number, so an entry with neither cannot be keyed at all.
    It used to come out as `KeyError`."""
    path = _log(tmp_path, entries=1)
    path.write_text(path.read_text(encoding="utf-8") + entry + "\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="step entry"):
        _read_log(path)


def test_a_session_start_detail_that_is_not_an_object_is_refused(tmp_path):
    """`_refuse_if_procedure_changed` reads the recorded digests off it; it was an
    `AttributeError` there, in the one function that exists to refuse a changed procedure."""
    path = tmp_path / "audit.jsonl"
    path.write_text('{"event": "session_start", "detail": [1, 2]}\n', encoding="utf-8")
    with pytest.raises(ValidationError, match="detail"):
        _read_log(path)


@pytest.mark.parametrize(
    "raw",
    ['{"completed": ', "42", '"x"', "null", "[1, 2]", '{"completed": 7}', '{"completed": [1]}'],
    ids=["will not parse", "number", "string", "null", "array", "not a list", "not step keys"],
)
def test_the_session_state_cache_is_judged(tmp_path, raw):
    path = tmp_path / "state.json"
    path.write_text(raw, encoding="utf-8")
    with pytest.raises(ValidationError):
        _load_state(path)


def test_a_string_is_not_a_list_of_completed_steps(tmp_path):
    """`set("SOP-01:1")` is seven characters. Third sighting of this shape, after `tuple("abc")`
    on 2 December and `sorted("12345")` on 5 December: a conversion is not a check."""
    path = tmp_path / "state.json"
    path.write_text('{"completed": "SOP-01:1"}', encoding="utf-8")
    with pytest.raises(ValidationError, match="completed"):
        _load_state(path)
    path.write_text('{"version": "x"}', encoding="utf-8")
    assert _load_state(path)["completed"] == []


def test_deep_nesting_is_answered_or_read_but_never_untyped(tmp_path):
    """The one malformation whose answer depends on the runtime, and the asymmetry is information
    rather than noise: 3.10 and 3.11 raise inside the parser at about a thousand levels, while
    3.12 and later parse three thousand and leave the recursion to whoever walks the result. Both
    answers are correct, so what is asserted is the invariant that holds on all four -- the
    verifier answers, the readers either refuse by name or read it, and nothing untyped escapes.
    Any other exception propagates out of this test, which is the assertion."""
    path = _replace_last(_log(tmp_path), '{"seq": 2, "detail": ' + _nested() + "}")
    assert verify(path)[0] is False
    for read in (read_entries, _read_log):
        with contextlib.suppress(ValidationError):
            read(path)


def test_a_valid_log_still_verifies_and_still_resumes(tmp_path):
    """The positive half: none of the guards above refuse a log this package wrote."""
    path = _log(tmp_path)
    ok, n, msg = verify(path)
    assert ok is True and n == 3 and "3 entries verified" in msg
    started, steps = _read_log(path)
    assert started is None and steps == {"SOP-01:1", "SOP-01:2", "SOP-01:3"}
    assert len(read_entries(path)) == 3


def _parser_ceiling() -> int:
    """Deepest nesting `json.loads` accepts on this runtime, by doubling then bisecting.

    No file is written, so it is cheap, and it is used only to place the window the test below
    sweeps through `verify`. The boundary that matters sits a frame or two lower and moves with
    the call stack, which is exactly why the window is swept instead of a depth being picked.
    """

    def accepts(levels: int) -> bool:
        try:
            json.loads(_nested(levels))
        except RecursionError:
            return False
        return True

    lo = hi = 1
    while accepts(hi):
        lo, hi = hi, hi * 2
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if accepts(mid):
            lo = mid
        else:
            hi = mid
    return lo


def _log_with_deep_last_line(root, depth: int):
    """A two-entry log whose last line is a well-chained entry nested `depth` levels deep.

    The `prev` and the `seq` have to be right: without them `verify` answers at the chain check
    and never asks for the hash, which is how an earlier probe of this reported that the guard
    could not be reached. The asserts are on the fixture, not on the result.
    """
    log = AuditLog(root / "audit.jsonl")
    log.append("step", sop="SOP-01", step=1, actor="ana")
    log.append("step", sop="SOP-01", step=2, actor="ana")
    lines = log.path.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    line = f'{{"seq": 2, "prev": "{first["hash"]}", "detail": {_nested(depth)}}}'
    assert f'"prev": "{first["hash"]}"' in line
    assert '"seq": 2' in line
    log.path.write_text(lines[0] + "\n" + line + "\n", encoding="utf-8")
    return log.path


def test_nothing_untyped_escapes_verify_across_the_whole_nesting_boundary(tmp_path):
    """Sweeps the boundary instead of picking a depth, which is what makes the guard reachable.

    Measured on all four CI runtimes: on 3.10 and 3.11 a line nested to 991 levels is read fine
    and then raises where it is hashed, one level below where the reader starts refusing, so the
    hashing guard fires in a window exactly one level wide. On 3.12 and 3.13 that window is empty
    -- the deepest line the reader accepts still hashes. Both are correct answers and neither can
    be asserted across the matrix, so what is asserted is that `verify` answers every depth in the
    window by name, never by raising. Any other exception propagates, which is the assertion.
    """
    ceiling = _parser_ceiling()
    answers = set()
    for depth in range(ceiling - 6, ceiling + 2):
        path = _log_with_deep_last_line(tmp_path / f"d{depth}", depth)
        ok, _, msg = verify(path)
        assert ok is False
        if "nested too deeply to read" in msg:
            answers.add("read")
        elif "nested too deeply to hash" in msg:
            answers.add("hash")
        elif "hash mismatch" in msg:
            answers.add("hashed")
        else:
            raise AssertionError(f"depth {depth}: unexpected answer {msg!r}")
    # Both ends of the window have to be exercised, or the sweep moved off the boundary and the
    # run proves nothing. The middle answer, "hash", is the version-dependent one.
    assert {"read", "hashed"} <= answers, answers
