# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""v0.7.0 security layer: masked JSON logging, Ed25519 seals, RFC 3161 requests, field encryption,
OIDC bearer tokens in the API, and pagination."""

import base64
import hashlib
import io
import json
import logging
import shutil
import subprocess
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa

from seamwise import ValidationError
from seamwise.audit import AuditLog
from seamwise.cli import main as cli
from seamwise.pagination import paginate
from seamwise.panel import running_case_states
from seamwise.panel.archive import PanelArchive
from seamwise.security import anchor, fields, logs, seal
from seamwise.security.oidc import AuthError, OidcConfig, TokenValidator


# ---- structured logging -------------------------------------------------------------------------------
def test_mask_redacts_sensitive_keys_and_patterns():
    out = logs.mask(
        {
            "reporter": "Ana Pérez",
            "detail": {"note": "write to ana@example.org or +1 407 555 0199", "owner": "x"},
            "auth": "Bearer abc.def.ghi",
            "band": 4,
        }
    )
    assert out["reporter"] == logs.REDACTED
    assert out["detail"]["owner"] == logs.REDACTED
    assert "ana@example.org" not in out["detail"]["note"] and "555" not in out["detail"]["note"]
    assert "abc.def" not in out["auth"]
    assert out["band"] == 4


def test_json_logging_one_masked_line_per_event():
    buf = io.StringIO()
    log = logs.configure("INFO", buf)
    try:
        log.info("intake received", extra={"reporter": "Ana", "record": "C", "contact": "ana@example.org"})
        line = json.loads(buf.getvalue().strip())
        assert line["event"] == "intake received" and line["level"] == "INFO" and line["record"] == "C"
        assert line["reporter"] == logs.REDACTED and line["contact"] == logs.REDACTED
    finally:
        for h in list(log.handlers):
            log.removeHandler(h)


def test_cli_log_json_writes_command_event(capsys):
    assert cli(["--log-json", "ruleset"]) == 0
    events = [json.loads(x) for x in capsys.readouterr().err.splitlines() if x.startswith("{")]
    assert any(e["event"] == "command" and e["command"] == "ruleset" and e["exit_code"] == 0 for e in events)
    log = logging.getLogger("seamwise")
    for h in list(log.handlers):
        log.removeHandler(h)


# ---- seals ------------------------------------------------------------------------------------------
@pytest.fixture
def keys(tmp_path):
    return seal.generate_keys(tmp_path / "keys")


def _log(path, n=3):
    log = AuditLog(path)
    for i in range(n):
        log.append("step", sop="SOP-04", step=i + 1, actor="analyst")
    return log


def test_key_files_private_mode_and_no_overwrite(tmp_path, keys):
    priv, pub = keys
    assert oct(priv.stat().st_mode & 0o777) == "0o600" and pub.exists()
    with pytest.raises(ValidationError):
        seal.generate_keys(tmp_path / "keys")


def test_seal_audit_log_valid_then_grows(tmp_path, keys):
    path = tmp_path / "audit.jsonl"
    log = _log(path)
    s = seal.sign(path, keys[0])
    chk = seal.verify(path, s, trusted=keys[1])
    assert chk.ok and chk.trusted_key and chk.new_entries == 0
    log.append("later", sop="SOP-09", step=1)
    chk = seal.verify(path, s, trusted=keys[1])
    assert chk.ok and chk.new_entries == 1  # the seal still covers its prefix


def test_seal_detects_rewritten_chain(tmp_path, keys):
    path = tmp_path / "audit.jsonl"
    _log(path)
    s = seal.sign(path, keys[0])
    path.unlink()
    _log(path)  # same length, rebuilt chain: hashes differ (timestamps), so the sealed head is gone
    assert not seal.verify(path, s).ok


def test_seal_detects_altered_seal_and_untrusted_key(tmp_path, keys):
    path = tmp_path / "audit.jsonl"
    _log(path)
    s = seal.sign(path, keys[0])
    forged = dict(s, entries=2)
    assert not seal.verify(path, forged).ok
    _, other_pub = seal.generate_keys(tmp_path / "other")
    assert not seal.verify(path, s, trusted=other_pub).ok


def test_seal_panel_archive_and_cli(tmp_path, keys, capsys):
    arch = PanelArchive(tmp_path / "panels")
    for st in running_case_states("en")[:3]:
        arch.append(st)
    assert cli(["seal", "sign", str(tmp_path / "panels"), "--key", str(keys[0])]) == 0
    assert (tmp_path / "panels" / "seal.json").exists()
    assert cli(["seal", "verify", str(tmp_path / "panels"), "--trusted", str(keys[1])]) == 0
    out = json.loads(capsys.readouterr().out.split("\n}\n")[-2] + "\n}")
    assert out["verified"] and out["trusted_key"]


def test_passphrase_protected_key(tmp_path, monkeypatch):
    monkeypatch.setenv(seal.PASSPHRASE_ENV, "correct horse")
    priv, pub = seal.generate_keys(tmp_path / "k")
    assert b"ENCRYPTED" in priv.read_bytes()
    path = tmp_path / "audit.jsonl"
    _log(path)
    assert seal.verify(path, seal.sign(path, priv), trusted=pub).ok


def _key_files(tmp_path):
    """Every way a key file somebody hands over can be wrong, each written next to the others."""
    from cryptography.hazmat.primitives import serialization as ser

    k = ed25519.Ed25519PrivateKey.generate()
    oid, unknown = bytes.fromhex("06032b6570"), bytes.fromhex("06032b6579")  # Ed25519, then 1.3.101.121
    der = k.private_bytes(ser.Encoding.DER, ser.PrivateFormat.PKCS8, ser.NoEncryption())
    pub_der = k.public_key().public_bytes(ser.Encoding.DER, ser.PublicFormat.SubjectPublicKeyInfo)
    assert oid in der and oid in pub_der  # the substitution below must take

    def pem(label, body):
        return b"-----BEGIN " + label + b"-----\n" + base64.encodebytes(body) + b"-----END " + label + b"-----\n"

    files = {
        "empty": b"",
        "garbage": b"hello",
        "bad base64 inside the armor": b"-----BEGIN PRIVATE KEY-----\n!!!!\n-----END PRIVATE KEY-----\n",
        "not UTF-8": b"\xff\xfe\x00junk",
        "DER, not PEM": der,
        "unknown key type (UnsupportedAlgorithm)": pem(b"PRIVATE KEY", der.replace(oid, unknown)),
        "unknown public key type": pem(b"PUBLIC KEY", pub_der.replace(oid, unknown)),
    }
    out = {}
    for i, (name, data) in enumerate(files.items()):
        out[name] = tmp_path / f"bad{i}.pem"
        out[name].write_bytes(data)
    out["encrypted"] = tmp_path / "enc.key"
    out["encrypted"].write_bytes(
        k.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.BestAvailableEncryption(b"pw"))
    )
    out["plain"] = tmp_path / "plain.key"
    out["plain"].write_bytes(k.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
    return out


def test_a_malformed_key_file_is_a_validation_error(tmp_path, keys, monkeypatch):
    """`cryptography` answers a bad key with `ValueError`, `TypeError` or `UnsupportedAlgorithm`,
    which subclasses neither; all three, and a NUL in the path, used to leave `sign` and `verify`
    untyped. Signing reads the private key and verifying against a trusted key reads the public one."""
    path = tmp_path / "audit.jsonl"
    _log(path)
    s = seal.sign(path, keys[0])
    files = _key_files(tmp_path)
    monkeypatch.delenv(seal.PASSPHRASE_ENV, raising=False)
    bad = [v for k, v in files.items() if k not in ("encrypted", "plain")]
    for f in [*bad, keys[1], "a\0b.key"]:  # a public key where the private one goes, too
        with pytest.raises(ValidationError):
            seal.sign(path, f)
    for f in [*bad, keys[0], "a\0b.pub"]:  # and the other way round
        with pytest.raises(ValidationError):
            seal.verify(path, s, trusted=f)
    with pytest.raises(ValidationError):  # encrypted, and no passphrase set
        seal.sign(path, files["encrypted"])
    monkeypatch.setenv(seal.PASSPHRASE_ENV, "wrong")
    with pytest.raises(ValidationError):
        seal.sign(path, files["encrypted"])
    with pytest.raises(ValidationError):  # a passphrase set for a key that is not encrypted
        seal.sign(path, files["plain"])
    monkeypatch.setenv(seal.PASSPHRASE_ENV, "pw")
    assert seal.sign(path, files["encrypted"])["entries"] == 3  # the fixture itself is sound
    with pytest.raises(FileNotFoundError):  # a missing file stays an OSError: the CLI maps it to io
        seal.sign(path, tmp_path / "missing.key")


def test_a_passphrase_that_is_not_text_is_refused_without_echoing_it(tmp_path, monkeypatch):
    # Bytes in the environment that are not valid in the locale reach Python as lone surrogates.
    monkeypatch.setenv(seal.PASSPHRASE_ENV, "s3cr\udc80t")
    with pytest.raises(ValidationError) as exc:
        seal.generate_keys(tmp_path / "k")
    assert "s3cr" not in str(exc.value)
    assert not (tmp_path / "k" / "seamwise-seal.key").exists()  # refused before anything is written


def _self_signed(s, **fields):
    """A seal re-signed with a key of its own: the signature verifies, so whatever it carries
    reaches the checks after it. Without a trusted key, that is anybody's seal."""
    from cryptography.hazmat.primitives import serialization as ser

    k = ed25519.Ed25519PrivateKey.generate()
    raw = k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    d = {key: v for key, v in s.items() if key not in ("signature", "anchors")}
    d.update(public_key=base64.b64encode(raw).decode(), key_id=seal.key_id(raw))
    for key, v in fields.items():
        if v is KeyError:
            d.pop(key)
        else:
            d[key] = v
    d["signature"] = base64.b64encode(k.sign(seal._signed_part(d))).decode()
    d["anchors"] = []
    return d


def test_a_seal_entry_count_outside_its_domain_is_answered_not_raised_or_coerced(tmp_path, keys):
    """`int(seal["entries"])` raised on a missing, null, non-numeric or NaN count, coerced "2", True
    and 2.9, and let 0 or a negative count index the chain from its end: a seal over "0 entries"
    whose head was the chain's last verified as valid."""
    path = tmp_path / "audit.jsonl"
    _log(path)
    s = seal.sign(path, keys[0])
    heads = seal.read_chain(path).heads
    assert seal.verify(path, _self_signed(s)).ok  # the re-signing itself is sound
    cases = {
        "missing": {"entries": KeyError},
        "null": {"entries": None},
        "text": {"entries": "abc"},
        "NaN": {"entries": float("nan")},
        "list": {"entries": [2]},
        "far below zero": {"entries": -99},
        "numeric text": {"entries": "2", "head": heads[1]},
        "bool": {"entries": True, "head": heads[0]},
        "float": {"entries": 2.9, "head": heads[1]},
        "zero, with the last head": {"entries": 0, "head": heads[-1]},
        "minus one, with the one before": {"entries": -1, "head": heads[-2]},
    }
    for name, change in cases.items():
        chk = seal.verify(path, _self_signed(s, **change))
        assert not chk.ok, name
    chk = seal.verify(path, _self_signed(s, head=KeyError))
    assert not chk.ok and "sealed head" in chk.message


def test_a_seal_file_that_does_not_parse_is_a_validation_error(tmp_path):
    """`load_seal` read with `json.loads(read_text())`, so a seal file somebody sent left it as
    `UnicodeDecodeError`, `JSONDecodeError`, `RecursionError` or a bare `ValueError`."""
    files = {
        "not UTF-8": b"\xff{}",
        "broken JSON": b"{",
        "integer past the 4300-digit limit": b'{"format":"seamwise-seal-1","entries":' + b"9" * 5000 + b"}",
        # deep enough for every interpreter: 3.10 and 3.11 give out near 1000, 3.12+ much deeper
        "nested past the parser's stack": b"[" * 100_000 + b"]" * 100_000,
    }
    for data in files.values():
        f = tmp_path / "seal.json"
        f.write_bytes(data)
        with pytest.raises(ValidationError, match="seal"):
            seal.load_seal(f)
    with pytest.raises(ValidationError):
        seal.load_seal("a\0b.json")
    with pytest.raises(FileNotFoundError):  # stays an OSError: the CLI maps it to io
        seal.load_seal(tmp_path / "missing.json")


@pytest.mark.parametrize("anchors", [5, None, "x", {"a": 1}])
def test_a_seal_whose_anchors_are_not_a_list_is_refused(tmp_path, keys, anchors, capsys):
    """Anchors are outside the signature, so a change to them keeps the seal valid. A number or null
    made `seal verify` raise `TypeError` on `len`; a string or an object was counted by its length."""
    path = tmp_path / "audit.jsonl"
    _log(path)
    f = tmp_path / "seal.json"
    f.write_text(json.dumps(dict(seal.sign(path, keys[0]), anchors=anchors)), encoding="utf-8")
    with pytest.raises(ValidationError):
        seal.load_seal(f)
    assert cli(["seal", "verify", str(path), "--seal", str(f)]) == 2  # the validation exit code


# ---- RFC 3161 -------------------------------------------------------------------------------------------
def test_time_stamp_request_carries_the_head(tmp_path, keys):
    path = tmp_path / "audit.jsonl"
    _log(path)
    s = seal.sign(path, keys[0])
    pending = anchor.request(s, tmp_path / "head.tsq")
    der = (tmp_path / "head.tsq").read_bytes()
    assert der[0] == 0x30 and bytes.fromhex(s["head"]) in der and pending["nonce"] > 0
    if shutil.which("openssl"):
        text = subprocess.run(  # noqa: S603 - fixed arguments
            ["openssl", "ts", "-query", "-in", str(tmp_path / "head.tsq"), "-text"],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        assert "sha256" in text and "Certificate required: yes" in text
        assert s["head"][:8].upper() in text.replace(":", "").replace(" ", "").upper()


def test_time_stamp_reply_checks(tmp_path, keys):
    path = tmp_path / "audit.jsonl"
    _log(path)
    s = seal.sign(path, keys[0])
    anchor.request(s, tmp_path / "h.tsq")
    head = bytes.fromhex(s["head"])
    granted = anchor._tlv(0x30, anchor._tlv(0x30, anchor._int(0)) + anchor._tlv(0x04, head))
    (tmp_path / "h.tsr").write_bytes(granted)
    a = anchor.record(s, tmp_path / "h.tsq", tmp_path / "h.tsr", "https://tsa.example")
    assert a["status"] == "granted" and s["anchors"][-1]["tsr_sha256"] == a["tsr_sha256"]
    rejected = anchor._tlv(0x30, anchor._tlv(0x30, anchor._int(2)))
    (tmp_path / "r.tsr").write_bytes(rejected)
    with pytest.raises(ValidationError):
        anchor.record(s, tmp_path / "h.tsq", tmp_path / "r.tsr")
    other = anchor._tlv(0x30, anchor._tlv(0x30, anchor._int(0)) + anchor._tlv(0x04, b"\x00" * 32))
    (tmp_path / "o.tsr").write_bytes(other)
    with pytest.raises(ValidationError):
        anchor.record(s, tmp_path / "h.tsq", tmp_path / "o.tsr")
    # anchors are outside the signed part: recording one keeps the seal valid
    assert seal.verify(path, s).ok


def test_time_stamp_request_rejects_non_sha256():
    with pytest.raises(ValidationError):
        anchor.build_request("abcd")


# ---- field encryption ------------------------------------------------------------------------------------
@pytest.fixture
def field_key(monkeypatch):
    monkeypatch.setenv(fields.KEY_ENV, fields.new_key())
    monkeypatch.setenv(fields.KEY_ID_ENV, "pilot-1")
    return fields.EnvKeyProvider()


def test_encrypt_restricted_fields_round_trip(field_key):
    rec = {"id": "C", "effective_band": 5, "description": "Parts release blocked", "reporter": "Ana"}
    enc = fields.encrypt_record(rec, field_key)
    assert (
        enc["effective_band"] == 5 and fields.is_envelope(enc["description"]) and enc["description"]["kid"] == "pilot-1"
    )
    assert "Parts" not in json.dumps(enc)
    assert fields.decrypt_record(enc, field_key) == rec


def test_envelope_bound_to_record_and_field(field_key):
    enc = fields.encrypt_record({"id": "C", "description": "x", "reporter": "y"}, field_key)
    with pytest.raises(ValidationError):
        fields.decrypt_value(enc["description"], "B", "description", field_key)  # moved to another record
    with pytest.raises(ValidationError):
        fields.decrypt_value(enc["description"], "C", "reporter", field_key)  # moved to another field
    tampered = dict(enc["description"], ct=base64.b64encode(b"\x00" * 24).decode())
    with pytest.raises(ValidationError):
        fields.decrypt_value(tampered, "C", "description", field_key)


def test_a_rotated_key_still_reads_what_it_wrote(monkeypatch):
    """The module promises that an envelope keeps its key id and still decrypts while that key is
    available. The provider could hold one key, so rotating left every record written before the
    rotation permanently unreadable — a loss nobody notices until they need the data."""
    first = fields.new_key()
    monkeypatch.setenv(fields.KEY_ENV, first)
    monkeypatch.setenv(fields.KEY_ID_ENV, "k1")
    monkeypatch.delenv(fields.PREVIOUS_KEYS_ENV, raising=False)
    old_envelope = fields.encrypt_value("Ana Pérez", "CASE-1", "reporter", fields.EnvKeyProvider())

    monkeypatch.setenv(fields.KEY_ENV, fields.new_key())
    monkeypatch.setenv(fields.KEY_ID_ENV, "k2")
    monkeypatch.setenv(fields.PREVIOUS_KEYS_ENV, json.dumps({"k1": first}))
    rotated = fields.EnvKeyProvider()

    assert fields.decrypt_value(old_envelope, "CASE-1", "reporter", rotated) == "Ana Pérez"
    fresh = fields.encrypt_value("Luis", "CASE-2", "owner", rotated)
    assert fresh["kid"] == "k2"
    assert fields.decrypt_value(fresh, "CASE-2", "owner", rotated) == "Luis"


def test_rotation_settings_are_checked(monkeypatch):
    monkeypatch.setenv(fields.KEY_ENV, fields.new_key())
    monkeypatch.setenv(fields.KEY_ID_ENV, "k1")
    monkeypatch.setenv(fields.PREVIOUS_KEYS_ENV, "not json")
    with pytest.raises(ValidationError, match="not valid JSON"):
        fields.EnvKeyProvider()
    monkeypatch.setenv(fields.PREVIOUS_KEYS_ENV, json.dumps({"k1": fields.new_key()}))
    with pytest.raises(ValidationError, match="must not contain the current key id"):
        fields.EnvKeyProvider()
    monkeypatch.setenv(fields.PREVIOUS_KEYS_ENV, json.dumps({"k0": base64.b64encode(b"short").decode()}))
    with pytest.raises(ValidationError, match="32 bytes"):
        fields.EnvKeyProvider()


def test_the_envelope_algorithm_is_checked_and_never_obeyed(field_key):
    """The envelope travels with the data, so `alg` is whatever whoever holds the file wrote. Obeying
    it is how algorithm-confusion bugs start; it is verified and the code uses its own."""
    env = fields.encrypt_value("x", "C", "description", field_key)
    with pytest.raises(ValidationError, match="unsupported envelope algorithm"):
        fields.decrypt_value(dict(env, alg="ROT13"), "C", "description", field_key)
    with pytest.raises(ValidationError, match="unsupported envelope algorithm"):
        fields.decrypt_value({k: v for k, v in env.items() if k != "alg"}, "C", "description", field_key)


def test_a_restricted_field_that_is_not_a_string_survives_the_round_trip(field_key):
    """`people` is a list and `notes` can be an object, and the envelope carried no record of which it
    held: the writer JSON-encoded a non-string and the reader handed back that JSON text. Nothing was
    raised, so `record["people"][0]` returned `'['` instead of a name — the kind of corruption that is
    worse than a crash because it survives the round trip looking plausible."""
    rec = {
        "id": "C-1",
        "description": "a cracked rail",
        "people": ["Ana", "Luis"],
        "notes": {"shift": "night", "crew": 4},
        "reporter": 7,
        "reviewer": True,
        "owner": 2.5,
        "effective_band": 3,
    }
    back = fields.decrypt_record(fields.encrypt_record(rec, field_key), field_key)
    assert back == rec
    for name in ("people", "notes", "reporter", "reviewer", "owner"):
        assert type(back[name]) is type(rec[name]), name


def test_the_plaintext_kind_is_bound_to_the_ciphertext(field_key):
    """The kind decides how the plaintext is read back, so it cannot merely travel beside it: an
    envelope whose `pt` is flipped would otherwise have its value reinterpreted by whoever holds the
    file — a string read as JSON, or a list handed back as text."""
    text = fields.encrypt_value("Ana Pérez", "C-1", "description", field_key)
    doc = fields.encrypt_value(["Ana", "Luis"], "C-1", "people", field_key)
    assert (text["pt"], doc["pt"]) == ("text", "json")
    with pytest.raises(ValidationError, match="altered, moved or wrong key"):
        fields.decrypt_value(dict(text, pt="json"), "C-1", "description", field_key)
    with pytest.raises(ValidationError, match="altered, moved or wrong key"):
        fields.decrypt_value(dict(doc, pt="text"), "C-1", "people", field_key)
    with pytest.raises(ValidationError, match="unsupported envelope plaintext kind"):
        fields.decrypt_value(dict(doc, pt="pickle"), "C-1", "people", field_key)
    # An envelope written before the kind was recorded holds text and still decrypts.
    assert fields.decrypt_value({k: v for k, v in text.items() if k != "pt"}, "C-1", "description", field_key) == (
        "Ana Pérez"
    )


def test_a_value_that_cannot_be_sealed_is_refused_by_name(field_key):
    """`json.loads` accepts a lone surrogate escape, so a record ingested from another system's JSON
    can hold a string that will not encode. Both failures used to surface as the codec's own error from
    inside the crypto layer, naming neither the record nor the field."""
    surrogate = json.loads('{"description": "\\ud800", "people": ["\\udc80"]}')
    for name in ("description", "people"):
        with pytest.raises(ValidationError, match=f"cannot encrypt {name} of C-1"):
            fields.encrypt_record({"id": "C-1", name: surrogate[name]}, field_key)
    with pytest.raises(ValidationError, match="will not serialize to JSON"):
        fields.encrypt_record({"id": "C-1", "people": {1, 2}}, field_key)


def test_a_plaintext_that_is_not_utf8_is_refused_by_name(field_key):
    """Only the key holder can forge a ciphertext that authenticates and decodes to something that is
    not UTF-8 — which is to say an envelope written by another tool or an earlier version. The decode
    sat outside the guarded block, so it came back as the codec's error."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    env = fields.encrypt_value("x", "C-1", "description", field_key)
    _, key = field_key.current()
    nonce = base64.b64decode(env["nonce"])
    raw = AESGCM(key).encrypt(nonce, b"\xff\xfe", b"seamwise|C-1|description")
    forged = dict(env, ct=base64.b64encode(raw).decode())
    with pytest.raises(ValidationError, match="plaintext is not valid UTF-8"):
        fields.decrypt_value(forged, "C-1", "description", field_key)


def test_field_key_validation(monkeypatch):
    monkeypatch.setenv(fields.KEY_ENV, base64.b64encode(b"short").decode())
    with pytest.raises(ValidationError):
        fields.EnvKeyProvider()
    with pytest.raises(ValidationError):
        fields.encrypt_record({"description": "x"}, None)  # type: ignore[arg-type]


def test_fields_cli(tmp_path, field_key, capsys):
    src = tmp_path / "r.json"
    src.write_text(json.dumps([{"id": "A", "notes": "n", "effective_band": 4}]))
    assert cli(["fields", "encrypt", str(src), "--out", str(tmp_path / "e.json")]) == 0
    assert cli(["fields", "decrypt", str(tmp_path / "e.json")]) == 0
    assert json.loads(capsys.readouterr().out)[0]["notes"] == "n"


# ---- OIDC -------------------------------------------------------------------------------------------------
ISS, AUD = "https://id.example.org", "seamwise-api"


@pytest.fixture
def rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _token(key, **over):
    now = int(time.time())
    claims = {"iss": ISS, "aud": AUD, "sub": "user-1", "iat": now, "exp": now + 300, "amr": ["pwd", "mfa"]}
    claims.update(over)
    return jwt.encode(claims, key, algorithm="RS256")


def _validator(key, mfa=False):
    return TokenValidator(
        OidcConfig(ISS, AUD, "https://id.example.org/jwks", mfa), key_resolver=lambda _t: key.public_key()
    )


def test_oidc_accepts_valid_and_rejects_bad_tokens(rsa_key):
    v = _validator(rsa_key, mfa=True)
    assert v.validate("Bearer " + _token(rsa_key))["sub"] == "user-1"
    for bad in (
        None,
        "Basic abc",
        "Bearer " + _token(rsa_key, exp=int(time.time()) - 3600),
        "Bearer " + _token(rsa_key, aud="other"),
        "Bearer " + _token(rsa_key, iss="https://evil.example"),
        "Bearer " + _token(rsa_key, amr=["pwd"]),
        "Bearer "
        + jwt.encode({"iss": ISS, "aud": AUD, "sub": "x", "iat": 1, "exp": 2**31}, "s" * 32, algorithm="HS256"),
        "Bearer " + _token(rsa.generate_private_key(public_exponent=65537, key_size=2048)),
    ):
        with pytest.raises(AuthError):
            v.validate(bad)


def test_oidc_config_from_env():
    assert OidcConfig.from_env({}) is None
    with pytest.raises(ValidationError):
        OidcConfig.from_env({"SEAMWISE_OIDC_ISSUER": ISS})
    with pytest.raises(ValidationError):
        OidcConfig.from_env({"SEAMWISE_OIDC_ISSUER": "http://id", "SEAMWISE_OIDC_AUDIENCE": AUD})
    cfg = OidcConfig.from_env({"SEAMWISE_OIDC_ISSUER": ISS, "SEAMWISE_OIDC_AUDIENCE": AUD})
    assert cfg is not None and cfg.jwks_url == ISS + "/.well-known/jwks.json"


def test_api_requires_token_when_oidc_enabled(rsa_key):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from seamwise.api import create_app

    client = TestClient(create_app(_validator(rsa_key)))
    assert client.get("/healthz").status_code == 200  # health checks stay open
    r = client.get("/v1/ruleset")
    assert r.status_code == 401 and r.headers["WWW-Authenticate"] == "Bearer" and "X-Request-ID" in r.headers
    ok = client.get("/v1/ruleset", headers={"Authorization": "Bearer " + _token(rsa_key)})
    assert ok.status_code == 200 and ok.json()["canonical"]


# ---- pagination -------------------------------------------------------------------------------------------
def test_paginate_and_cli_envelope(capsys):
    p = paginate(list(range(10)), 4, 8)
    assert p.items == [8, 9] and p.next_offset is None and paginate(list(range(10)), 4).next_offset == 4
    with pytest.raises(ValidationError):
        paginate([1], 0)
    with pytest.raises(ValidationError):
        paginate([1], 1, -1)
    assert cli(["portfolio", "--format", "json", "--limit", "2"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["limit"] == 2 and len(out["items"]) == 2 and out["total"] == 4 and out["next_offset"] == 2
    assert cli(["board", "--format", "csv", "--limit", "1", "--offset", "1"]) == 0
    assert len(capsys.readouterr().out.strip().splitlines()) == 2  # header + one card


def test_ed25519_only_for_seals(tmp_path):
    from cryptography.hazmat.primitives import serialization

    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    p = tmp_path / "rsa.key"
    p.write_bytes(
        other.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    path = tmp_path / "audit.jsonl"
    _log(path)
    with pytest.raises(ValidationError):
        seal.sign(path, p)
    assert isinstance(ed25519.Ed25519PrivateKey.generate(), ed25519.Ed25519PrivateKey)


# ---- governed access, sharing and deployment -------------------------------------------------------------
from datetime import datetime, timedelta, timezone  # noqa: E402

from seamwise.access import Classification  # noqa: E402
from seamwise.errors import AccessDenied, EditConflict  # noqa: E402
from seamwise.security import governance as gov  # noqa: E402
from seamwise.security import storage  # noqa: E402

T0 = datetime(2026, 11, 9, tzinfo=timezone.utc)


def _g(user, profile, by="gov", appr="spon", days=90, tenant="T1", **kw):
    return gov.Grant(
        user,
        tenant,
        profile,
        frozenset(kw.pop("projects", {"*"})),
        by,
        appr,
        T0,
        T0 + timedelta(days=days),
        kw.pop("mfa", True),
        kw.pop("evidence", "cert-001"),
    )


@pytest.fixture
def reg():
    r = gov.Registry()
    r.bootstrap(_g("gov", gov.Profile.GOVERNANCE_OFFICER, "platform", "legal-rep"))
    r.bootstrap(_g("spon", gov.Profile.SPONSOR, "platform", "legal-rep"))
    return r


def test_profiles_granted_with_dual_control_and_mfa(reg):
    reg.grant(_g("ana", gov.Profile.DEEP_ANALYST))
    actors = reg.authorize("ana", "T1", "P1", {"sub": "ana", "amr": ["pwd", "mfa"]}, at=T0 + timedelta(days=1))
    assert actors[0].role == "analyst"
    with pytest.raises(AccessDenied):
        reg.authorize("ana", "T1", "P1", {"sub": "ana", "amr": ["pwd"]}, at=T0)  # no second factor
    with pytest.raises(AccessDenied):
        reg.authorize("ana", "T1", "P1", {"amr": ["mfa"]}, at=T0 + timedelta(days=91))  # expired


def test_grant_rules(reg):
    with pytest.raises(AccessDenied):
        reg.grant(_g("bob", gov.Profile.LIGHT_OPERATOR, by="spon", appr="spon"))  # not proposed by governance
    with pytest.raises(AccessDenied):
        reg.grant(_g("gov", gov.Profile.EXTERNAL_AUDITOR))  # self-grant
    with pytest.raises(ValidationError):
        reg.grant(_g("bob", gov.Profile.LIGHT_OPERATOR, mfa=False))
    with pytest.raises(ValidationError):
        reg.grant(_g("bob", gov.Profile.EXTERNAL_AUDITOR, days=200))  # longer than 90 days
    with pytest.raises(ValidationError):
        reg.grant(_g("bob", gov.Profile.DEEP_ANALYST, evidence=""))  # Table P.2 evidence
    reg.grant(_g("eve", gov.Profile.EXTERNAL_AUDITOR))
    with pytest.raises(ValidationError):
        reg.grant(_g("eve", gov.Profile.DEEP_ANALYST))  # incompatible profiles


def test_revocation_single_signature_and_ceiling(reg):
    reg.grant(_g("ana", gov.Profile.DATA_STEWARD))
    assert reg.ceiling("ana", "T1", T0 + timedelta(days=1)) is Classification.INTERNAL
    assert reg.revoke("ana", "T1", gov.Profile.DATA_STEWARD, by="spon", at=T0 + timedelta(days=2)) == 1
    with pytest.raises(AccessDenied):
        reg.authorize("ana", "T1", "P1", {"amr": ["mfa"]}, at=T0 + timedelta(days=3))
    with pytest.raises(AccessDenied):
        reg.revoke("x", "T1", gov.Profile.SPONSOR, by="ana")


def test_project_scope(reg):
    reg.grant(_g("ana", gov.Profile.LIGHT_OPERATOR, projects={"P1"}))
    assert reg.authorize("ana", "T1", "P1", {"amr": ["mfa"]}, at=T0)
    with pytest.raises(AccessDenied):
        reg.authorize("ana", "T1", "P2", {"amr": ["mfa"]}, at=T0)


def test_shared_project_agreement(reg):
    reg.bootstrap(_g("gov2", gov.Profile.GOVERNANCE_OFFICER, "platform", "legal", tenant="T2"))
    ok = gov.ShareAgreement(
        "P1",
        "T1",
        frozenset({"T2"}),
        gov.ShareAccess.CONTRIBUTE,
        Classification.INTERNAL,
        {"T1": "gov", "T2": "gov2"},
        T0 + timedelta(days=30),
        "joint",
    )
    ok.validate(reg, T0)
    assert ok.permits("T2", Classification.INTERNAL, gov.ShareAccess.COMMENT)
    assert not ok.permits("T2", Classification.RESTRICTED, gov.ShareAccess.READ)
    assert not ok.permits("T3", Classification.SHAREABLE, gov.ShareAccess.READ)
    with pytest.raises(AccessDenied):
        gov.ShareAgreement(
            "P1",
            "T1",
            frozenset({"T2"}),
            gov.ShareAccess.READ,
            Classification.INTERNAL,
            {"T1": "gov"},
            T0 + timedelta(days=30),
        ).validate(reg, T0)
    with pytest.raises(ValidationError):
        gov.ShareAgreement(
            "P1",
            "T1",
            frozenset({"T2"}),
            gov.ShareAccess.READ,
            Classification.RESTRICTED,
            {"T1": "gov", "T2": "gov2"},
            T0 + timedelta(days=30),
        ).validate(reg, T0)


def test_optimistic_concurrency():
    assert gov.check_version(3, 3) == 4
    with pytest.raises(EditConflict):
        gov.check_version(3, 4)


def test_deployment_and_storage_baselines():
    assert "internal_tsa" in gov.deployment_gaps(gov.Deployment.AIR_GAPPED, [])
    full = gov.BASELINES[gov.Deployment.SAAS]
    assert gov.deployment_gaps(gov.Deployment.SAAS, full) == []
    gaps = storage.location_gaps(storage.Location.EXTERNAL_PROVIDER, ["sha256_manifest"])
    assert "data_processing_agreement" in gaps and "client_side_field_encryption" in gaps


def _stored(objs: dict[str, bytes], manifest: bytes | None = None, body: bytes | None = None):
    """The two objects of a history, as a store that hands back whatever storage holds."""
    objs["h.json"] = body if body is not None else json.dumps([{"id": "C-1"}]).encode()
    objs["h.manifest.json"] = (
        manifest
        if manifest is not None
        else json.dumps(
            {
                "object": "h.json",
                "sha256": hashlib.sha256(objs["h.json"]).hexdigest(),
                "records": 1,
                "encrypted_fields": list(fields.RESTRICTED_FIELDS),
                "format": storage.HISTORY_FORMAT,
            }
        ).encode()
    )
    return storage.ObjectStore(objs.__setitem__, objs.__getitem__)


def _digested(body: bytes, **over) -> bytes:
    m = {"object": "h.json", "sha256": hashlib.sha256(body).hexdigest(), "records": 1, "format": storage.HISTORY_FORMAT}
    m.update(over)
    return json.dumps(m).encode()


@pytest.mark.parametrize(
    "manifest",
    [
        b"[]",
        b'"a manifest"',
        b"7",
        b"null",
        b"true",
        b"{oops",
        "ñ".encode("latin-1") + b"{}",
        b"[" * 60000 + b"]" * 60000,
        b'{"object": "h.json"}',
        b'{"sha256": ["x"]}',
        b'{"sha256": null}',
    ],
)
def test_a_malformed_manifest_is_refused_by_name(manifest):
    """The manifest comes back from storage somebody else runs. A manifest that parsed to an array, a
    string or a number raised `AttributeError` from reading a field off it, deep nesting raised
    `RecursionError`, and a manifest with no digest at all was reported as an altered object — which
    sends whoever reads the message looking for tampering that did not happen."""
    with pytest.raises(ValidationError, match=r"h\.manifest\.json"):
        storage.load_history(_stored({}, manifest=manifest), "h")


@pytest.mark.parametrize(
    "body",
    [
        b"not json at all",
        "ñ".encode("latin-1"),
        b"[" * 60000 + b"]" * 60000,
        b"[" + b"9" * 5000 + b"]",
        b'{"a": 1}',
        b'"a history"',
        b"7",
        b"null",
        b"[1, 2, 3]",
        b'["a"]',
        b"[[]]",
    ],
)
@pytest.mark.parametrize("with_key", [True, False])
def test_a_history_object_that_is_not_records_is_refused(body, with_key, field_key):
    """The digest says the object is the one the manifest was written for, not that it holds records —
    and whoever holds the two files can rewrite both. Four of these bodies raised the parser's own
    error because the body was parsed outside the guarded block, and the rest were worse: with no key
    provider the object was returned exactly as it parsed, so a caller annotated for a list of records
    got a dict, a string, an int or None. That is the path this function's docstring hands to auditors
    and researchers."""
    store = _stored({}, manifest=_digested(body), body=body)
    with pytest.raises(ValidationError, match=r"h\.json"):
        storage.load_history(store, "h", field_key if with_key else None)


def test_the_manifest_format_and_record_count_are_read_back():
    """Both are written by `save_history` and neither was ever read. A declaration nothing reads is
    not a control (ADR 0013): an object written under a later format would be parsed under this one's
    rules, which is how a field silently changes meaning between versions, and a count that disagrees
    with the object means the two files were not written from the same data."""
    body = json.dumps([{"id": "C-1"}, {"id": "C-2"}]).encode()
    with pytest.raises(ValidationError, match="is not the 'seamwise-history-1'"):
        storage.load_history(_stored({}, manifest=_digested(body, format="seamwise-history-2"), body=body), "h")
    with pytest.raises(ValidationError, match="is not the 'seamwise-history-1'"):
        storage.load_history(_stored({}, manifest=_digested(body, format=None), body=body), "h")
    with pytest.raises(ValidationError, match="declares 1 records and the object holds 2"):
        storage.load_history(_stored({}, manifest=_digested(body, records=1), body=body), "h")
    assert storage.load_history(_stored({}, manifest=_digested(body, records=2), body=body), "h") == [
        {"id": "C-1"},
        {"id": "C-2"},
    ]


def test_history_on_own_server_and_object_store(tmp_path, field_key):
    recs = [{"id": "C", "effective_band": 5, "description": "parts release blocked"}]
    own = storage.DirectoryStore(tmp_path / "srv")
    storage.save_history(own, "history/2026", recs, field_key)
    assert "parts release" not in (tmp_path / "srv/history/2026.json").read_text()
    assert storage.load_history(own, "history/2026", field_key) == recs
    assert fields.is_envelope(storage.load_history(own, "history/2026")[0]["description"])  # no key: stays encrypted
    blobs: dict[str, bytes] = {}
    cloud = storage.ObjectStore(blobs.__setitem__, blobs.__getitem__, prefix="tenant-t1/")
    storage.save_history(cloud, "h", recs, field_key)
    blobs["tenant-t1/h.json"] = blobs["tenant-t1/h.json"].replace(b"5", b"4")
    with pytest.raises(ValidationError):
        storage.load_history(cloud, "h", field_key)
    with pytest.raises(ValidationError):
        own.put("../escape", b"x")


@pytest.mark.parametrize("key", ["CON", "con", "con.json", "nul", "com1", "LPT9.txt", "a/con/b"])
def test_a_key_that_names_a_windows_device_is_refused(tmp_path, key):
    """Windows resolves these to devices whatever the extension, so `con.json` reaches the console
    rather than a file: the write goes nowhere, the read comes back empty, and nothing explains it.
    Refused on every platform, because a store written on Linux gets read on Windows."""
    with pytest.raises(ValidationError, match="reserved device name"):
        storage.DirectoryStore(tmp_path / "srv").put(key, b"x")


@pytest.mark.parametrize("key", ["contract.json", "consola", "nullable", "a/b/c", "com10"])
def test_a_key_that_merely_begins_like_one_is_not(tmp_path, key):
    """The reserved name is the whole segment before the extension, not a prefix of it. Checking the
    prefix would refuse `contract.json`, which is an entirely ordinary key here."""
    store = storage.DirectoryStore(tmp_path / "srv")
    store.put(key, b"x")
    assert store.get(key) == b"x"


# ---- read-only phone views -----------------------------------------------------------------------------------
from seamwise import viewer  # noqa: E402


@pytest.mark.parametrize("audience", viewer.AUDIENCES)
def test_view_per_audience_is_read_only_and_bounded(audience):
    v = viewer.build_view(audience, "es")
    assert v["read_only"] and v["data_class"] in ("internal", "shareable")
    page = viewer.render_html(v)
    assert "<script" not in page and "<form" not in page and "<input" not in page
    assert "default-src 'none'" in page
    text = json.dumps(v["content"], ensure_ascii=False)
    if audience == "consultant":
        assert set(v["content"]) == {"kpis"} and "Aprobación" not in text  # aggregates only
    assert viewer.verify_view(v)


def test_view_kpis_match_portfolio_and_table_4_2():
    v = viewer.build_view("executive", "en")
    k = v["content"]["kpis"]
    assert k == {"open": 4, "p1": 1, "under": 1, "overdue": 2, "hybrids": 1}
    c = v["content"]["priorities"][0]
    assert c["record"] == "C" and c["band"] == 5 and c["required_response"].startswith("Executive sponsor")


def test_staff_view_carries_sop_steps_for_roles():
    v = viewer.build_view("staff", "en")
    a = next(i for i in v["content"]["instructions"] if i["record"] == "A")
    assert a["governing_sop"] == "SOP-06" and a["steps"][0].startswith("1. ") and a["for_roles"]["R"]


def test_view_signature_expiry_and_tampering(tmp_path, keys):
    v = viewer.sign_view(viewer.build_view("department", "en", hours_valid=1), str(keys[0]))
    assert viewer.verify_view(v, str(keys[1]))
    tampered = json.loads(json.dumps(v))
    tampered["content"]["cases"][0]["band"] = 1
    assert not viewer.verify_view(tampered)
    later = datetime.now(timezone.utc) + timedelta(hours=2)
    assert not viewer.verify_view(v, now=later)
    _, other = seal.generate_keys(tmp_path / "x")
    assert not viewer.verify_view(v, str(other))
    with pytest.raises(ValidationError):
        viewer.build_view("public")
    with pytest.raises(ValidationError):
        viewer.build_view("staff", hours_valid=500)


def test_view_cli(tmp_path):
    assert cli(["view", "--audience", "staff", "--lang", "es", "--out", str(tmp_path / "v.html")]) == 0
    assert "Qué hacer ahora" in (tmp_path / "v.html").read_text(encoding="utf-8")
