# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which panel extensions may load: authorized fingerprints in a sealed audit log (`panel.trust`)."""

import base64
import hashlib
import importlib
import json
import sys

import pytest

from seamwise import ExtensionError, ValidationError
from seamwise.audit import AuditLog
from seamwise.cli import main as cli
from seamwise.panel import running_case_states, trust
from seamwise.panel.extensions import apply_extensions, load_entry_points
from seamwise.security import seal

MOD = "seamwise_fake_ext"
BODY = (
    "IMPORTED = True\n"
    "class Chip:\n"
    "    name = 'chip'\n"
    "    def render(self, data, width, height):\n"
    '        return \'<rect x="0" y="0" width="9" height="9"/>\'\n'
)


def _record_line(path, data):
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    return f"{path},sha256={digest},{len(data)}"


@pytest.fixture
def site(tmp_path, monkeypatch):
    """A distribution installed the way a wheel would be: a module, its dist-info and a RECORD."""
    root = tmp_path / "site"
    info = root / f"{MOD}-1.0.dist-info"
    info.mkdir(parents=True)

    def install(body=BODY, version="1.0"):
        files = {
            f"{MOD}.py": body.encode(),
            f"{info.name}/METADATA": f"Metadata-Version: 2.1\nName: {MOD}\nVersion: {version}\n".encode(),
            f"{info.name}/entry_points.txt": f"[{trust.GROUP}]\nchip = {MOD}:Chip\n".encode(),
        }
        for rel, data in files.items():
            (root / rel).write_bytes(data)
        lines = [_record_line(rel, data) for rel, data in files.items()] + [f"{info.name}/RECORD,,"]
        (info / "RECORD").write_text("\n".join(lines) + "\n")
        importlib.invalidate_caches()

    install()
    monkeypatch.syspath_prepend(str(root))
    sys.modules.pop(MOD, None)
    yield install, root
    sys.modules.pop(MOD, None)


@pytest.fixture
def keys(tmp_path):
    return seal.generate_keys(tmp_path / "keys")


def _sealed(log, key):
    seal.write_seal(log, seal.sign(log, key))


def test_listing_fingerprints_without_importing(site):
    [ep] = [e for e in trust.installed() if e.name == "chip"]
    d = trust.describe(ep)
    assert d["distribution"] == MOD and d["version"] == "1.0" and len(d["fingerprint"]) == 64
    assert trust.describe(ep)["fingerprint"] == d["fingerprint"]  # stable
    assert MOD not in sys.modules  # nothing was imported to compute it


def test_an_authorized_extension_loads_and_draws(tmp_path, site, keys):
    log = tmp_path / "trust.jsonl"
    trust.authorize(log, "chip")
    _sealed(log, keys[0])
    exts = load_entry_points(log, keys[1])
    assert [e.name for e in exts] == ["chip"]
    st = apply_extensions(running_case_states("en")[-1], exts)
    assert st.extensions[0].name == "chip"


def test_an_unauthorized_extension_is_refused_and_never_imported(tmp_path, site, keys):
    log = tmp_path / "trust.jsonl"
    AuditLog(log).append("session_start")
    _sealed(log, keys[0])
    report = trust.load_trusted(log, keys[1])
    assert report.loaded == [] and "not authorized" in report.refused["chip"]
    assert MOD not in sys.modules


def test_an_authorization_appended_after_the_seal_does_not_count(tmp_path, site, keys):
    """Whoever can write the log could otherwise grant themselves one."""
    log = tmp_path / "trust.jsonl"
    AuditLog(log).append("session_start")
    _sealed(log, keys[0])
    trust.authorize(log, "chip")  # not resealed
    report = trust.load_trusted(log, keys[1])
    assert report.loaded == [] and "not authorized" in report.refused["chip"]
    assert MOD not in sys.modules


def test_a_changed_extension_is_refused_until_ratified_again(tmp_path, site, keys):
    install, _ = site
    log = tmp_path / "trust.jsonl"
    trust.authorize(log, "chip")
    _sealed(log, keys[0])
    install(BODY.replace("9", "8"), version="1.1")  # an upgrade, or a file edited after install
    report = trust.load_trusted(log, keys[1])
    assert report.loaded == [] and "1.0 -> 1.1" in report.refused["chip"]
    assert MOD not in sys.modules
    trust.authorize(log, "chip")
    _sealed(log, keys[0])
    assert [e.name for e in trust.load_trusted(log, keys[1]).loaded] == ["chip"]


def test_a_file_edited_behind_its_record_changes_the_fingerprint(site):
    _, root = site
    [ep] = [e for e in trust.installed() if e.name == "chip"]
    before = trust.describe(ep)["fingerprint"]
    (root / f"{MOD}.py").write_text(BODY + "EVIL = 1\n")  # RECORD left as it was
    assert trust.describe(ep)["fingerprint"] != before


def test_a_revocation_counts_without_a_new_seal(tmp_path, site, keys):
    log = tmp_path / "trust.jsonl"
    trust.authorize(log, "chip")
    _sealed(log, keys[0])
    trust.revoke(log, "chip")  # not resealed: taking trust away never waits for a signature
    assert "not authorized" in trust.load_trusted(log, keys[1]).refused["chip"]


def test_the_trust_record_must_hold_or_nothing_loads(tmp_path, site, keys):
    log = tmp_path / "trust.jsonl"
    trust.authorize(log, "chip")
    with pytest.raises(ValidationError, match="no seal"):
        trust.load_trusted(log, keys[1])
    _, other_pub = seal.generate_keys(tmp_path / "other")
    _sealed(log, keys[0])
    with pytest.raises(ValidationError, match="does not hold"):  # sealed, but not by the trusted key
        trust.load_trusted(log, other_pub)
    other_priv = tmp_path / "other" / "seamwise-seal.key"
    _sealed(log, other_priv)  # a self-signed seal over the same log
    with pytest.raises(ValidationError, match="does not hold"):
        trust.load_trusted(log, keys[1])
    assert MOD not in sys.modules


def test_an_extension_that_fails_to_import_is_an_extension_error(tmp_path, site, keys):
    install, _ = site
    install("raise RuntimeError('boom at import')\n")
    log = tmp_path / "trust.jsonl"
    trust.authorize(log, "chip")
    _sealed(log, keys[0])
    with pytest.raises(ExtensionError) as exc:
        trust.load_trusted(log, keys[1])
    assert isinstance(exc.value.__cause__, RuntimeError)


def test_the_command_line_authorizes_seals_and_renders(tmp_path, site, keys, capsys):
    log = tmp_path / "trust.jsonl"
    assert cli(["extensions", "authorize", "chip", "--trust-log", str(log), "--key", str(keys[0])]) == 0
    out = tmp_path / "p"
    argv = ["panel", "render", "--stage", "8", "--out", str(out), "--extensions-log", str(log)]
    assert cli(argv) == 2  # no trusted key: refused rather than any seal accepted
    assert cli([*argv, "--trusted", str(keys[1])]) == 0
    assert "<rect" in next(out.glob("*.svg")).read_text()
    capsys.readouterr()
    assert cli(["extensions", "revoke", "chip", "--trust-log", str(log)]) == 0
    assert cli([*argv, "--trusted", str(keys[1])]) == 0
    err = [json.loads(x) for x in capsys.readouterr().err.splitlines() if x.startswith("{")]
    assert {"extension_refused": "chip", "reason": "not authorized in the sealed log"} in err
