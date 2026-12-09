# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versioning: [SemVer 2.0.0](https://semver.org/).

## [Unreleased]

### Security
- **A panel extension loads only if a sealed audit log authorizes it at its current fingerprint.**
  `load_entry_points` would have imported every extension any installed package registered, so
  installing a package was the only control over what drew on an archived, signed sheet; it was also
  called from nowhere, so no third-party extension could actually be used. It now takes the trust
  record and fails closed without one (`panel.trust`). The fingerprint is the SHA-256 of the files the
  distribution installed, re-hashed from disk and computed without importing, because importing runs
  the code. An authorization is an `extension_authorized` audit event that counts only inside the
  prefix a seal covers, and the seal must come from the trusted key; a changed fingerprint is refused
  until authorized and sealed again; a revocation counts without a new seal. New commands
  `seamwise extensions list|authorize|revoke`, and `panel render --extensions-log … --trusted …`
  connects the loader. Breaking for any caller of `load_entry_points()`, which now requires the log
  and the trusted key.

### Changed
- **What a panel extension raises is an `ExtensionError`, with the original as its cause.** An
  extension is third-party code, and an exception from its `render` used to leave `apply_extensions`
  bare: a `KeyError` from a plug-in could not be told from one in seamwise, and the CLI printed a
  traceback. It is now an `ExtensionError` (a `SeamwiseError`, not a `ValidationError`) naming the
  extension, with the original chained as `__cause__`; the CLI exits 6. **Breaking for callers that
  caught the bare exception**, including the `TypeError` an extension gets for writing to the
  read-only view: catch `ExtensionError` and read `__cause__`. `MemoryError`, `KeyboardInterrupt` and
  `SystemExit` still pass through.

### Security
- **A seal verifier answers a malformed seal, and a malformed key file is a validation error.**
  Seals, the keys they are checked against and the files they arrive in are all things somebody
  hands over. `cryptography` answers a bad key file with `ValueError`, `TypeError` or
  `UnsupportedAlgorithm` (which subclasses neither), and all three left `seal.sign`, `seal.verify`
  with a trusted key, `sign_view` and `verify_view` untyped, as did a NUL byte in the path and a
  passphrase that is not valid text; 19 of 19 malformed key files escaped. `verify` read the sealed
  count with `int()`, so a missing, null or non-numeric count raised out of a verifier that exists
  to answer, `"2"`, `True` and `2.9` were coerced, and a count of 0 or below indexed the chain from
  its end: a self-signed seal over "0 entries" carrying the chain's last head verified as valid.
  `load_seal` let every parse failure through as whatever `json` raised, and anchors that were not
  a list made `seal verify` raise on `len()` or count a string by its length. Measured on
  3.10-3.13 across 53 malformations: 34 escaped untyped and 5 were silently accepted, none of
  either after. A missing key or seal file stays `OSError`, which the command line maps to io.
- **An extension can no longer nest past the depth bound, and its malformed output is refused.**
  The SVG an extension returns is a third party's output, and its nesting bound of 100 was enforced
  by a regex scan of the tags before the parse. A `>` inside a quoted value (`<g a="/>">`, which is
  well-formed) made the scan read a self-closing tag where the parser opened an element, so 499
  levels passed. Depth is now measured on the parsed tree, walked iteratively, and the scan is gone:
  the parse itself does not recurse (measured on 3.10-3.13 at 100,000 levels), and the recursion the
  bound protects is the write-back with `ET.tostring`, now guarded as well. A lone surrogate in the
  output left the parser as `UnicodeEncodeError`, outside the `ParseError` clause; output that is not
  a string (None, bytes) left as `TypeError`; and an extension name that cannot be encoded left as
  `UnicodeEncodeError` from the digest. All are a `ValidationError` now. Ten of the thirteen
  malformations enumerated escaped untyped; the three left are exceptions the extension's own
  `render` raises, which still propagate as they are.
- **A malformed phone view is answered, not raised on.** `verify_view` runs on a file somebody was
  sent, and seven kinds of malformed view made it throw instead of returning False: a missing key, a
  date that is not a date, a naive timestamp compared against an aware one, a signature that is not an
  object, content that will not serialize. A verifier that throws cannot be called on the input it
  exists to judge, and the traceback is itself something to hand whoever sent the file.
- **The external allow-list checks the scheme before the host.** `allows_url` read the host and
  nothing else, so `file://data.example.gov/etc/passwd` passed: the URL parses with an allowed host
  and returns a local path, and a candidate event built from it would have carried the name of an
  approved publisher and the contents of the machine. `ftp` and `gopher` failed the same way, and a
  URL with no scheme was ambiguous. Only `https` is accepted now — an allow-list names which
  publishers may be read, and only over https does the host decide what is actually read.
- **A shared lesson that arrives malformed is refused, not stored wrong.** `lesson_from_dict` is the
  boundary where a lesson from another organization's repository enters, and it raised whatever the
  construction happened to raise: a bare `KeyError`, `TypeError` or `ValueError` on sixteen kinds of
  malformed export, which a caller cannot tell apart from a bug in this code. Worse, a bare string
  where a list belongs was accepted: `what_worked: "abc"` became `('a', 'b', 'c')`, so the lesson was
  stored wrong and nothing was raised — silent corruption of borrowed knowledge, which is harder to
  notice than a crash. Every malformation is now a `ValidationError` naming the field, and a string
  is refused wherever a list of strings is expected.
- **A null in a field with a default is a 400, not a 500.** `{"external_parties": null}` reached the
  engine's arithmetic as None and raised a `TypeError`, which the API answers with a server error
  instead of the validation error a bad field deserves. `.get(name, 0)` returns the default only when
  the key is absent, never when it is present and null — and a caller that omits a field and one that
  sends it as null look the same from the outside: a serializer that writes every key, a spreadsheet
  with an empty cell, a BI tool exporting a blank. The count check now distinguishes a field whose
  absence is a legitimate state (reach, which can be genuinely unknown) from one that always has a
  value, and every field of a valid body is swept with a null in the tests.
- **A malformed feed file is refused by name, and two silent losses are now refusals.** `load_rows`
  is where another system's file enters. A spreadsheet saved in the machine's local encoding rather
  than UTF-8 came back as a `UnicodeDecodeError` and broken JSON as a `JSONDecodeError` — nothing the
  sender can act on. Worse, two malformations were silent: a header that repeated a column made the
  reader keep only the last of them, so a declared field was filled from whichever duplicate came
  last and a whole column disappeared unreported; and a row with more values than the header has
  columns had its surplus bagged under the key `None`, which is the misalignment — a separator inside
  an unquoted value, a broken export — that puts the wrong value in a declared field. That `None` also
  reached `dropped_fields`, where sorting it beside the column names raised a `TypeError` inside
  `report()`, two steps from the file that caused it and in the very method whose job is to say what
  went wrong with the batch. Each is now a `ValidationError` naming the file, the column or the row,
  and the report's ordering is total whatever a caller hands `transform`.
- **A restricted field that is not a string is sealed as what it holds, not as its JSON text.** A
  restricted field is not always a string: `people` is a list of names and `notes` can be an object.
  `encrypt_record` quietly json-encoded a non-string before sealing it and `decrypt_value` always
  returned the plaintext as text, so the two halves of the codec disagreed and nothing recorded that
  they had. Every non-string restricted field came back from a storage round trip as its JSON text —
  `'["Ana", "Luis"]'` instead of the list, `'7'` instead of `7`, `'true'` instead of `True` — with
  nothing raised anywhere. That is silent corruption of the field the module names first, and worse
  than a crash because it survives the round trip looking plausible: `record["people"][0]` returned
  `'['` instead of a name. The envelope now records the kind of its plaintext, and that kind is part
  of the associated data rather than merely carried beside it, so reinterpreting a stored value by
  flipping `pt` fails authentication — the rule of ADR 0013 applied to a declaration that decides how
  data is read. An envelope written before the kind was recorded holds text and still decrypts.
- **A value that cannot be sealed, and a plaintext that is not UTF-8, are refused by name.**
  `json.loads` accepts a lone surrogate escape, so a case record ingested from another system's JSON
  can hold a string that will not encode: `{"description": "\ud800"}` parses, and `save_history` on it
  died with `UnicodeEncodeError` from inside the crypto layer, naming neither the record nor the
  field. A value that will not serialize raised `TypeError` from `json.dumps` the same way, and on the
  way back the UTF-8 decode of the plaintext sat outside the guarded block. Each is now a
  `ValidationError` naming the record and the field.
- **A malformed history object is refused by name instead of crashing or being returned as-is.**
  `load_history` reads two objects back from storage somebody else runs, so both arrive as whatever is
  there. Of twenty-seven malformations driven through it, seventeen came back as an untyped exception
  and seven were accepted in silence. A manifest that parsed to an array, a string, a number, null or
  a boolean raised `AttributeError` from reading a field off it; deep nesting raised `RecursionError`,
  which is not a `ValueError` and so escaped the guard, the same class as the `/v1/size` finding of 30
  November in a second place; and a manifest carrying no digest at all was reported as an altered
  object, which sends whoever reads the message looking for tampering that did not happen. The body
  was parsed outside the guarded block, so broken JSON, a file written in the machine's local encoding
  rather than UTF-8, and an integer literal CPython refuses to convert all surfaced as the parser's
  own error. Worse, its shape was never checked: the digest says the object is the one the manifest
  was written for, not that it holds records, and whoever holds the two files can rewrite both. With
  no key provider the object was returned exactly as it parsed, so a function annotated to return a
  list of records handed back a dict, a string, an int or None without raising — and that is the path
  this function's docstring hands to auditors and researchers.
- **The format and the record count the manifest declares are read back.** `save_history` writes both
  into every manifest and `load_history` read neither. A declaration nothing reads is not a control,
  which is the shape ADR 0013 governs: an object written under a later format was parsed under this
  one's rules, so a field that changes meaning between formats changed it silently, and a record count
  that disagreed with the object it describes was accepted without comment. Both are checked after the
  digest, so integrity is settled before any declaration is interpreted.
- **A model answer that is not one JSON object is refused by name.** `validate_output` is where a
  model's answer enters, and a model's answer is untrusted by definition. Of thirty-seven malformations
  driven through it, fifteen came back as an untyped exception and two were accepted in silence. Eleven
  of the fifteen are the likeliest answers the function will ever see: empty because the model refused,
  wrapped in a ```json fence, prose before or after the object, truncated at the token limit, two
  objects, a Python literal, a trailing comma — all `JSONDecodeError` — and an integer literal of over
  4300 digits, which CPython refuses to convert with a plain `ValueError`. The caller cannot tell "the
  model answered badly" from "this module is broken", and the difference decides what it does next:
  `run` retries the model for the first and must not retry for the second. The fence and the
  surrounding prose are refused rather than stripped, because finding where the JSON starts inside an
  arbitrary answer is a parser of our own invention at a trust boundary.
- **The model boundary checks its own two arguments.** Both public entry points indexed `SCHEMAS` with
  the task they were handed, so an unknown task left a bare `KeyError`, indistinguishable from this
  module losing a schema it owns. And `raw` was annotated `str` with nothing enforcing it: a provider
  wrapper handing back a vendor's null content field — what a vendor returns when a model emits only
  tool calls, or refuses — made `len(raw)` raise `TypeError`, which is not a `ValueError` and so
  escapes even the guard in `run`, so the whole run died instead of recording a proposal with a
  violation. Bytes were worse because they worked, passing silently for valid UTF-8 and raising
  `UnicodeDecodeError` for anything else.
- **A model string that cannot be encoded is refused where it is read.** The silent one, and the worst
  class: validation passed and the run died two steps from the boundary that admitted the data.
  `json.loads` accepts a lone surrogate escape, and the string it yields cannot be encoded as UTF-8 —
  yet it satisfied every check in `_valid`, because it is a string and it is short. So it reached
  `content`, and `run` then hashed a body containing it: `UnicodeEncodeError`, which is not a
  `ValueError` and so escapes the guard around `validate_output` too. The model had already been
  called and nothing was recorded. The key path is worse: an unknown key is reported in `violations`,
  violations go into the audit log's `detail`, and the log hashes and writes every entry — so one
  malformed key killed the run while writing the hash-chained record of that run, which is what the
  governance process reads to know a model was called at all. A model emits a lone surrogate the
  moment it half-writes an escape for a character outside the BMP, or echoes back input that held one.
- **A proposed tag is compared against the taxonomy without being coerced.** `TAXONOMY` declares the
  stage facet as the strings "1" through "8", and the check asked whether `str(x)` was in it, so an
  integer matched its own digit string and was then stored as an integer: `{"stage": 3}` and
  `{"stage": [1, "2"]}` were accepted, and the ledger held a facet value of a type the taxonomy does
  not contain, for a human to copy into a lesson whose `tags` are declared as pairs of strings. Silent,
  like `int(True) == 1` accepting `version: true` in `lesson_from_dict`: a comparison that coerces is
  not a comparison.
- **`PROVENANCE.md`, `README.md` and `CITATION.cff` no longer cite a preprint that was never posted.**
  All three pointed at an SSRN abstract id and an author page that return 404: the English edition was
  submitted and not accepted, so a submission identifier was being cited as a publication. A dead link in
  the one file whose purpose is that every claim in it can be checked costs more than the link was worth,
  so the claim is gone and what remains is what verifies — the copyright deposit, the digests, and the
  archived releases. `PROVENANCE.md` also said "this release is 1.5.1"; it now describes the descent from
  the deposited 1.4.0 through 1.6.0, and records the Software Heritage identifiers of the release, whose
  directory id is the git tree hash and so can be reproduced from a checkout.
- **A non-finite threshold is refused, because the ordering check could not see it.** The rule set
  holds every numeric default of the framework, and its boundary tables were checked for type, sign
  and strict order — but not for finiteness, and every comparison against NaN is False, so
  `any(a >= b for a, b in pairwise(...))` never fired and a table holding NaN or Infinity passed as
  "strictly increasing". It matters because the framework's output is bands: `band_from_boundaries`
  bisects that table, bisection of a table that is not sorted returns a position nobody can account
  for, and `[1, NaN, 3, 4]` bands a value of 2.5 as 3 where the honest table bands it as 2 — no
  exception, no warning, and every reported number downstream of it. It is ADR 0013 in arithmetic: the
  check read the value of the thing it was checking. `calibration.robust_z_boundaries` carried a
  second, weaker copy of the same idea with no type check at all, so the string "abcd",
  `[False, True, 2, 3]` and four alphabetically ordered strings were accepted as calibration
  boundaries. Both go through one validator now, which requires four real, finite, non-boolean numbers
  before it looks at their order.
- **A rule set that is not an object, and sections that are not objects, are named as such.** `_validate`
  read sections off whatever it was handed: a document parsed as a number, a boolean or null raised
  `TypeError` from the membership test, `archetype_tables` parsed as a list or a string had no `.get`,
  `calibration` parsed as a list could not be subscripted, and its `robust_z_boundaries` key was never
  checked for presence, so its absence was a bare `KeyError` indistinguishable from this module losing a
  key of its own. One of the nine was silent: `response_tiers` was checked with
  `sorted(...) != ["1", ..., "5"]`, and `sorted("12345")` is exactly that list, so the string "12345"
  was accepted in place of five tier definitions — a comparison that coerces is not a check.
- **A file that is not UTF-8, or that holds a huge integer, is reported as a bad file.** `from_file`
  caught `OSError` and `json.JSONDecodeError`, which is two of the five ways the file in front of it can
  be wrong: a file in the machine's local encoding raised `UnicodeDecodeError`, an integer literal above
  CPython's 4300-digit conversion limit a bare `ValueError` (the class of CVE-2020-10735, now seen at a
  third boundary), and a path with a NUL byte a `ValueError` from `Path`. `canonical()` had the same
  asymmetry one level up: a digest mismatch on the packaged rule set was a typed integrity failure while
  a corrupted packaged file came out as the parser's error.
- **A rule set or SOP pack that cannot be hashed is refused instead of raising the codec's error.**
  `json.loads` accepts a lone surrogate escape and the string it yields cannot be encoded as UTF-8, so
  hashing a document holding one — in a value or in a key — died with `UnicodeEncodeError`; a value that
  does not serialize at all came out as the encoder's `TypeError`. Deep nesting is the third way, and it
  is worth being exact about where it lives: the accelerated parser does not recurse through Python
  frames, so what recurses is everything that walks the parsed structure, and both walkers here were
  unguarded — the canonical serialization that feeds the hash, and `_freeze` building the immutable copy.
  A valid rule set with 2000 levels inside any section the validator does not inspect raised
  `RecursionError`. Where that happens depends on the runtime, which is why the file read is now
  guarded too: CPython 3.12 and later parse 3000 levels and fail while walking the result, while
  3.10 and 3.11 raise inside the parser at about 1000. CI runs all four, and the caller is owed the
  same answer on each.
- **The SOP pack's prose references are held to the identifiers the pack defines.** Steps point at other
  procedures in their bilingual text — "continue with SOP-04" — and not in a field, so a renumbered or
  removed procedure would leave a step pointing at nothing in both languages with every structural check
  still green, in the one file whose stated purpose is that procedure text and executable steps cannot
  drift apart. A declaration nobody reads is not a control. Separately, a RACI block parsed as a list, a
  string or null raised `AttributeError` straight through the validator's guard, which caught only
  `KeyError` and `TypeError`.
- **The four public accessors of the rule set and the pack judge their arguments.** `Ruleset.section`,
  `Ruleset.boundaries`, `SopPack.get` (and so `render_markdown`) and `SopPack.role` indexed the loaded
  document with whatever they were given, so a caller's mistake was reported as this module having lost
  something of its own: `KeyError`, or `AttributeError: 'NoneType' object has no attribute 'upper'`. A
  boundary somebody can reach is a boundary that judges its own input.
- **The panel verifier answers a malformed archive instead of throwing, and no longer creates the
  archive it is asked to verify.** `panel.archive.verify` exists to be run on files somebody else
  holds: a printed sheet carries its digest, and whoever receives it runs this to prove the sheet, the
  data behind it and the chain of earlier sheets have not been altered. It caught
  `json.JSONDecodeError` and nothing else, so of fifty-seven malformations driven through the two
  JSONL boundaries, thirty-four came back as an untyped exception and eight were accepted in silence.
  A verifier that throws cannot be called on the input it exists to judge, the same class as the
  `verify_view` finding above. An index saved in the machine's local encoding raised
  `UnicodeDecodeError`; an integer literal above CPython's 4300-digit limit raised a bare `ValueError`
  that `JSONDecodeError` does not cover; a deeply nested line raised `RecursionError` from inside the
  parser on 3.10 and 3.11 and from the canonical serializer on 3.12 and later; a line parsing to a
  number, a string, null, an array or a boolean raised `TypeError`; and an entry missing any of the
  five fields this module reads raised a bare `KeyError`, which cannot be told apart from this package
  having lost a field of its own. `last_digest` and `append` read the index through the same place, so
  appending onto a corrupted archive is now refused by name too. Worst of the eight silent cases:
  `verify` read the index through `PanelArchive`, whose constructor creates `<root>/svg` because it is
  the writer, so verifying a path with a typo in it created that directory and then answered
  `(True, 0, "ok")` — the verifier manufactured the thing it verifies and passed it, and
  `selfaudit.integrity` turns that answer into the finding "panel archive hash chain: ok", which is
  read as evidence. That is ADR 0013 in the one place where the reader and the writer were the same
  object. Finally, each entry names its drawing and that name was joined onto `<root>/svg` and read
  unjudged, so an entry naming an absolute path or a `..` segment made the verifier hash a file
  elsewhere on the machine and answer about that file instead; a plain file name is now required, and
  `Path("..").name` being `".."` rather than `""` is named explicitly because it slips past the
  comparison.
- **A malformed history file is refused by name, and an array of anything is no longer accepted as an
  array of records.** `selfaudit.load_history` is where the audited data enters — an export from a
  CMMS, a spreadsheet saved as JSON, another organization's extract — and it wrapped nothing, so a
  missing file and a path that is a directory came back as `OSError`, broken JSON as
  `JSONDecodeError`, a file in the machine's local encoding as `UnicodeDecodeError`, a 4300-digit
  integer literal and a path holding a NUL byte as a bare `ValueError`, and a deeply nested file as
  `RecursionError`. It also checked the top-level shape and never what the array held, so a JSON array
  of numbers, strings, nulls or nested arrays was returned from a function annotated
  `list[dict[str, Any]]` with nothing raised — and the failure then surfaced as `AttributeError` from
  inside `data_quality`, in the middle of building the report, naming neither the file nor the record.
  The two guards together make the matrix answer uniformly: the same nested file is a parse error on
  3.10 and 3.11 and a shape error on 3.12 and later, measured on all four rather than assumed from
  one.
- **An integer literal a feed file cannot hold is refused by name, in every interpreter.** `load_rows`
  caught `json.JSONDecodeError`, which does not cover CPython's refusal to convert an integer literal
  of more than 4300 digits — its mitigation for CVE-2020-10735 — so a JSON feed file carrying one came
  out of the boundary as a bare `ValueError` in all four interpreters CI runs. This is the sixth site of
  that class after `/v1/size`, `ai/assist.py`, `ruleset.py` and `panel/archive.py`, and it survived the
  audit of 2 December because the class was not yet recognized as recurring that day. `JSONDecodeError`
  is a `ValueError` subclass, so catching the wider class covers both and the message that names the
  line and column is kept for the narrower one.
- **A feed file nested too deeply is refused by name, and the answer no longer depends on the
  interpreter.** `RecursionError` is not a `ValueError`, so it escaped `load_rows` untyped on CPython
  3.10 and 3.11, where the parser exhausts its stack around 1000 levels. On 3.12 and later the parser
  reaches 3000 levels without recursing through Python frames and the shape check refuses the file
  instead — so one and the same file was a parse error on two of the four interpreters CI runs and a
  typed refusal on the other two. Both now answer alike.
- **A feed file carrying a lone surrogate escape is refused instead of ingested.** This was the worse
  class — silent acceptance — and the distance between the file and the failure is what made it worse
  than a crash. `json.loads` accepts a lone surrogate escape and the string it produces cannot be
  encoded as UTF-8, so the file was ingested, the batch transformed and the digest computed — the
  digest survived by accident, because `json.dumps` escapes to ASCII at its default — and the column
  name travelled into `dropped_fields`, so `seamwise feeds` died with a `UnicodeEncodeError` while
  *printing* the report of the file it had just read, in the one method whose job is to say what was
  wrong with the batch. The sixth site of this class after `security/fields.py`, `ai/assist.py` and
  `ruleset.py`, so the predicate that answers it now lives once, in `serialization.encodable`, rather
  than being reimplemented per boundary. The walk that applies it is iterative, because what it walks
  is the other system's structure. The CSV path needs no check: its text comes from `bytes.decode`,
  which cannot produce a lone surrogate.
- `load_rows`'s docstring promised that every malformation is a `ValidationError` naming the file.
  That promise was false in three cases of four, and it being written there is what stopped anybody
  measuring it again. It is now true, and checked by enumeration rather than asserted.
- **A deeply nested model answer is refused by name, which refutes a closure made on 4 December.**
  `validate_output` captures `ValueError`, which does not cover `RecursionError`, so a model answer
  that opens 2000 brackets left the boundary untyped on CPython 3.10 and 3.11. It is reachable with
  `max_chars` at its default rather than theoretical: 2000 levels of nesting are exactly 4000
  characters, so the length guard does not filter it. It matters for the reason the rest of this
  boundary matters — `run` retries the model when the data is bad and must not retry when this module
  is what is broken, and an untyped exception leaves it unable to tell those apart. The case was closed
  on 4 December as "deep nesting: no finding" on a measurement taken only on 3.13, where the parser
  accepts the input and the shape check refuses it. A closure resting on one interpreter closes
  nothing when CI runs four.
- **The audit log is judged where it is read, in all four places that read it.** `verify` is the
  verifier for the hash-chained audit log, and the module says what the threat is: tampering is
  evident, not impossible, because whoever controls the file can rewrite the whole chain. It caught
  `json.JSONDecodeError` and nothing else. Of twenty-one malformations enumerated through this
  boundary, twelve left it untyped — a missing log or a directory as `OSError`, a NUL byte in the path
  and an integer literal above CPython's 4300-digit limit as bare `ValueError`s, a locale-encoded log
  as `UnicodeDecodeError`, deep nesting as `RecursionError` on 3.10 and 3.11, and five separate
  `AttributeError`s from reading `.get` off a line that parsed to a number, string, null, array or
  bool. A verifier that throws cannot be called on the input it exists to judge, and
  `selfaudit.integrity` turns its answer into the finding "audit log hash chain: ok", so a typo in a
  path had to be reported rather than raised. A log line now becomes an entry in one place, and the
  three other readers go through the same judgement: `AuditLog.append`, which indexed whatever the
  last line parsed to and so lost the entry a session was recording behind one of thirteen untyped
  exceptions; `exporting.audit_rows`, the CSV twin an auditor is pointed at, which caught nothing at
  all; and `guide._read_log`, which decides which steps a resumed run skips and keyed them with
  `entry['sop']`. The two verifiers in this package now answer the same way.
- **An audit entry that cannot be written back out is refused at the file.** `json.loads` accepts a
  lone surrogate escape and the string it yields cannot be encoded as UTF-8. Nothing was raised at the
  boundary: the entry was read, the row built, the CSV assembled — and `seamwise export --audit` then
  died with `UnicodeEncodeError` while *writing* the package, three steps from the cause and in the
  command whose whole purpose is to produce the evidence somebody else checks. Eighth site of this
  class, and the one the helper's own docstring had named since 7 December without the audit log ever
  asking the question. The same hole was still open in the panel verifier, where 6 December's guard was
  placed where its one measured case landed: a lone surrogate walks past every check in the index
  reader and raised out of `verify` on every runtime. Both are refused where the file is read, by one
  walk now shared rather than copied.
- **The session state cache is judged, and a string is no longer a list of completed steps.**
  `_load_state` checked nothing: nine of ten malformations came out untyped, and the tenth was
  accepted in silence — `completed` as the string `"SOP-01:1"` became `set("SOP-01:1")`, seven
  characters, from a function annotated to return step keys. Third sighting of that shape after
  `tuple("abc")` on 2 December and `sorted("12345")` on 5 December. The harm was bounded and is
  recorded as such: `run` unions these keys with the steps read from the log, and the log is the
  evidence, so a corrupted cache made a session repeat a step it had already recorded rather than skip
  one it had not.
- **The documented CLI exit codes hold for every malformed input.** The command line documents its
  exit codes as stable — 0 ok, 2 invalid input, 3 rule set integrity, 4 forbidden — and `main` maps
  only `ValidationError`, the two framework errors and `OSError` onto one of them. Three
  malformations escaped as a traceback and an exit code outside the contract: a path holding a NUL
  byte and an integer literal above CPython's 4300-digit limit, both bare `ValueError`s that
  `json.JSONDecodeError` does not cover, and nesting deeper than the parser's stack as a
  `RecursionError` on 3.10 and 3.11. This is the front door for `seamwise size` and
  `seamwise export --input`, so it is the boundary a person hits by mistyping a path or pointing the
  command at a file another system produced. A missing file and a directory were already exit 2
  through the io branch and stay there.
- **The hashing guard in the audit verifier does fire, and the note saying it could not was
  measuring the wrong depth.** Both chain verifiers guard `RecursionError` where an entry is hashed,
  and on 8 December that guard was written down as unreachable on every runtime that could be
  measured: reintroducing the defect made no case fail, so the premise was recorded as unproven and
  the guard kept as a belt. It was reachable all along. That probe used a fixed 2000 levels, which
  on 3.10 and 3.11 the reader refuses long before anything is hashed and which on 3.13 is nowhere
  near the ceiling, so it exercised neither side of the question. Swept across the boundary instead,
  and on all four CI runtimes for the first time: the deepest line `audit.verify` reads is 991 levels
  on 3.10 and 3.11, and at exactly that depth the entry is read fine and the hash runs out of stack
  — a window one level wide, because the two ceilings are C-level stack budgets a frame or two apart
  rather than counts of Python frames. The twin guard in `panel.archive.verify` is unreachable on all
  four with the nesting placed inside `state`, where the shape checks cannot intercept it, and that
  is now a measurement rather than a gap. Both guards stay, their comments state what was measured,
  and the boundary is swept by a test instead of sampled at one depth.

### Added

- **The public page is live at <https://mendozaantich.github.io/seamwise/>**, and `README.md` and
  `docs/GALLERY.md` point at it. The deploy workflow runs on its own now that the repository's Pages
  source is set; it was manual-only for a day because `actions/configure-pages` fails outright
  without that setting.
- **A public page, for a reader who will not clone a repository.** `site/index.html` is a single
  self-contained page — bilingual, legible on a phone, with no external fonts, scripts or stylesheets,
  matching the engine's own zero-dependency posture — that explains in plain language what the method
  is for, shows the panel the framework is built around, walks the eight stages, and states the limits:
  illustrative defaults, a hypothetical case, not validated on real incident data. It ships only files
  already committed and already checked, so a deploy cannot publish an image no test has seen, and
  `.github/workflows/pages.yml` re-checks every reference against the artifact before publishing it.
  The workflow is deliberately manual-only until the repository's Pages source is set, because
  `actions/configure-pages` fails outright without it and an automatic trigger would redden `main` on
  every push in the meantime.
- **A gallery of what the software draws, readable with nothing installed.** `docs/GALLERY.md` carries
  the eight epicentre panels and the seventeen figures in both languages, generated by this code and
  committed as they came out, so anyone can see what Seamwise produces from a browser — on a phone as
  well as a desktop — without Python, a download or a command line. `tests/test_gallery.py` regenerates
  them and fails on a single byte of drift, so the page stays evidence of what the software does rather
  than a claim about it; it also fails on a broken link and on an image whose styling a sanitizing
  renderer would strip. The read-only phone view is deliberately absent: every view expires twenty-four
  hours after it is generated, so a committed copy would be permanently expired and its own verifier
  would reject it.

### Fixed

- **Every command the documentation offers was executed in a clean environment, and the four that did
  not work as written are fixed.** Of thirty-three runnable commands, twenty-nine ran exactly as
  printed. The one real defect was `seamwise panel archive history/ && seamwise panel verify history/`
  in `README.md`: it works once per directory and fails on every run after, because an archive refuses
  to start a second chain over an existing one — correctly — but the `&&` then swallows the
  verification, so the command that was supposed to check the chain never runs at all. It is two lines
  now, as `docs/PANEL.md` already had it. The other three named input files no document showed how to
  build: `examples/` now ships a sizing input, a data contract and a feed to match, each the shape its
  schema in `schemas/` describes, and `tests/test_documentation.py` runs the documented commands
  against them so an example that stopped working fails CI instead of waiting for a reader to find it.
- **Instructions no longer pin a release version that goes stale the day after a release.** The
  verification procedure in `RELEASING.md` — the part addressed to people who did *not* cut the
  release — told them to verify and install `seamwise-1.5.1-py3-none-any.whl` when the current release
  was 1.6.0, so following it literally meant attesting a file they did not have. The README's title
  carried `v1.5.1` for the same reason. Both now use `<version>`, and the title carries none at all: a
  title without a version cannot be wrong. A test fails on any wheel filename with a version in it, in
  the files that instruct rather than record — `CHANGELOG.md` and `PROVENANCE.md` are excluded, since
  saying which version did what is their whole purpose.
- **`docs/FEEDS.md` states the two fields every data contract must declare.** `observed_on` and
  `value` are required by the loader and named in the schema's description of `fields`, but JSON
  Schema validation alone does not catch their absence — so a contract can validate and still be
  refused, which is how the first example written for this audit failed.
- **The README states up front that a language runtime is required.** A reader who has never installed
  Python had no way to tell, from a page that opens with commands, that the commands presuppose
  something the download does not contain — so a failure to run read as the software being broken. A
  note at the top now says plainly that Seamwise is not a standalone application, that Python 3.10 or
  newer must already be on the machine, that there is no installer, `.exe`, icon or window of its own,
  and that looking at what it produces requires none of that.
- **The README no longer implies the package can be installed from PyPI.** It said
  `pip install seamwise[security]`, which fails with `No matching distribution found` because Seamwise
  is not published there — the one instruction a newcomer is most likely to copy, and the one most
  likely to read as the software being broken rather than absent from an index. The install section now
  says so plainly, states that Python 3.10 or newer must already be present, gives the two routes that
  do work — the wheel attached to the release, or a clone — and names the Windows specifics that decide
  whether `pip` is found at all: ticking *Add python.exe to PATH*, and `py -m pip` when it is not.

- **The duplicate-id count no longer requires the id to be hashable.** `data_quality` built
  `set(ids)` from whatever each record's `record` field held, so a record whose id parsed as an array
  or an object raised `TypeError: unhashable type` from inside the duplicate count — out of the one
  function in this package whose purpose is to report that records look like that, so the report that
  would have named the bad record is what died on it. Every annotation was satisfied, because the
  record is a Mapping. `completeness` could not catch it either: `not in (None, "")` is an equality
  test, so an empty array or an empty object passed as a present id. `accuracy` now requires the
  identifier to be a non-empty string, and the canonical rule set and the synthetic history are
  unaffected because every id in them already is one.

### Changed

- `fields.decrypt_value` returns the value that was sealed rather than always a string, which is a
  change for callers that annotated it. `fields.encrypt_value` accepts anything JSON can represent.
- New envelopes carry a `pt` field naming the kind of their plaintext, and it is bound to the
  ciphertext. An envelope without it is read as text, so envelopes written by 1.6.0 and earlier
  still decrypt — but one of those that holds a json-encoded list still comes back as its JSON text,
  because the information needed to read it back was never written.
- `storage.load_history` now requires the manifest to be a JSON object declaring a `sha256` digest,
  the `format` this build reads, and a `records` count that agrees with the object, and requires the
  object itself to be a JSON array of objects. A store whose manifests were written by hand must
  supply all four.
- **The framework document now has a DOI, and the three files that cite it say so.** It was deposited in
  Zenodo on 3 December 2026 under CC BY-NC-ND 4.0: concept DOI `10.5281/zenodo.24806608`, version 1.7 at
  `10.5281/zenodo.24806609`. `CITATION.cff` had carried a commented placeholder since the repository was
  published, so a tool reading it got a citation with no identifier. The two Zenodo records now point at
  each other — the software `isSupplementTo` the document, the document `isSupplementedBy` the software —
  both by concept DOI, so the link survives every future version of either. `PROVENANCE.md` records the
  deposit and keeps the digest beside it: the published PDF is the one fingerprinted there, byte for
  byte, so `sha256sum` on the download is the check.

## [1.6.0] — 2026-12-01

Nine fixes, one new command, and the five findings left open by the code audit of version 1.5.0, all
closed. Every one of those five had the same shape — something the framework promises recorded and
binding was being taken on trust — and the rule that now governs them is in
[ADR 0013](docs/adr/0013-evidence-over-assertion.md).

**Four changes break callers.** Each sits on a security boundary, and each is deliberate: a boundary a
caller can satisfy by declaring it satisfied is not a boundary. What to change:

| What breaks | What to do |
|---|---|
| `HybridSignOff.validate(requester, signatures)` | Now takes the `Registry` as well: `validate(requester, signatures, registry, at=None)` |
| `FeedState.promote` raises without a log | Give the feed an `AuditLog`: `FeedState(contract, log=AuditLog(path))`. A step down still needs none |
| A paused session refuses to resume under a different SOP pack or rule set | Restore the pack the session opened under, or start a new session |
| The SVG sanitizer refuses an oversized extension fragment | Keep a fragment under 64 KB, 100 levels deep, 500 elements and 4 KB per attribute value |

One more thing to set, which does not break anything but was silently losing data before: after
rotating `SEAMWISE_FIELD_KEY`, put the retired key in `SEAMWISE_FIELD_KEYS_PREVIOUS` or the records
written under it stay unreadable.

### Added
- **`seamwise export`: flat CSV and JSON Lines for other people's tools.** One row per fact, every
  column scalar, ISO-8601 dates, a dot for the decimal mark, `true`/`false` for booleans — what Power
  BI, Excel, R, pandas, Tableau and a SQL bulk load all open with no transformation in between. Each
  table also comes as JSON Lines, which keeps what the flat form leaves out (the narrative `trace`, an
  audit entry's `detail`), so choosing the readable format loses nothing. A Frictionless
  `datapackage.json` beside them types every column. The rule set id, its digest and the input digest
  travel on every sizing row: a row that says what the band was but not which rule set decided it is
  not worth exporting. No database driver ships with this — the organization's own ETL brings data to
  the contract, and this is the other half of that bargain.
- `tests/test_install_footprint.py` holds the package to no side effects on import: no socket, no file
  written, no process or thread started, no change to `sys.path`, the working directory or the host's
  root logger, and no `SEAMWISE_*` setting read. The behaviour was already this; it is now a guarantee
  rather than a habit. Each of the five cases was confirmed to fail the test when injected.

### Security
- **A storage key that names a Windows device is refused.** `CON`, `NUL`, `COM1` and the rest resolve
  to devices there whatever the extension, so `con.json` reaches the console instead of a file: the
  write goes nowhere, the read comes back empty, and nothing explains it. Refused on every platform,
  since a store written on Linux gets read on Windows. The reserved name is the whole segment before
  the extension, not a prefix of it — `contract.json` is an ordinary key and stays one.
- **The envelope's `alg` is checked.** It travels with the data, so it is whatever whoever holds the
  file wrote. The code never obeyed it, which is right, but nothing verified it either — the shape
  algorithm-confusion bugs take. It is now verified and still never obeyed.
- **The SVG sanitizer bounds what an extension can return.** A fragment nested a thousand levels deep
  raised `RecursionError` out of the parser, so the sanitizer crashed instead of refusing, and 20 MB
  of elements or a 5 MB attribute value were accepted without a murmur. An extension draws into a
  150x22 slot and its output is not trusted, whoever wrote it: size, depth, element count and
  attribute length are now bounded, with `RecursionError` caught as a backstop.
- **A signature's tenant is now resolved against the registry instead of being taken on trust.**
  `HybridSignOff.validate` read the tenant off the `Signature` itself, so one organization could sign
  for another simply by claiming its name — defeating the one control the cross-tenant sign-off
  exists to provide. Every claim is now checked against the grants on record; under the joint policy
  the signer must be a sponsor of that tenant, as the policy already stated; and a designee's
  delegator is verified too, or `designee_of` would have been as self-asserted as the tenant was.
  `validate` therefore takes the registry: a breaking change to a security boundary, made on purpose.
- **A crash between the log entry and the state file no longer replays a step.** A step is written to
  the audit log first and `state.json` second. A process that died between the two resumed with the
  step missing from `completed`, ran it again, and left the record showing it executed twice —
  possibly with a different signer, and with nothing marking either entry as the repeat. The completed
  set is now derived from the hash-chained log as well as the state file: the log is the evidence and
  the state file is a cache that can fall behind it, not the other way round.
- **Every move on the autonomy ladder is now written to the hash-chained log.** Mode changes were
  recorded only in `FeedState.history`, a plain list held in memory that anything holding the object
  can rewrite, so a grant of autonomy — a governance decision carrying the sponsor's and the officer's
  approval — left no evidence at all (12.7; 12.8). A promotion now records who approved it, the
  ceiling and the minutes of the decision that set it; a step down records what failed to reconcile.
  `FeedState` gains a `log`, and `promote` refuses without one: an unrecorded grant of autonomy is the
  defect. A step down never refuses for want of a log, because it is a consequence of the data rather
  than a decision and must not be blocked.
- **A paused session now refuses to resume under a different procedure.** The SOP pack and rule set
  digests were recorded at `session_start` and never read back, so a session could be resumed against
  an edited pack. Steps are keyed by SOP and step number, so a completed step would have been treated
  as done even where it no longer referred to the same step — the silent substitution the digests
  exist to prevent (12.1). The recorded digests live in the hash-chained audit log, so they are
  themselves tamper-evident.
- Two unhandled exceptions at the request-parsing boundary turned small bodies into HTTP 500:
  deeply nested JSON (`RecursionError`) and an integer past CPython's 4300-digit conversion limit
  (`ValueError`, the CVE-2020-10735 mitigation). Both now answer 400. A parametrized test covers
  fourteen hostile bodies rather than the two known instances.

### Fixed
- **Rotating the field-encryption key no longer makes earlier records unreadable.** The module states
  that an envelope keeps its key id and still decrypts while that key is available, but
  `EnvKeyProvider` could hold one key, so rotating left everything written before the rotation
  permanently unreadable — a loss nobody notices until they need the data. Keys retired by earlier
  rotations go in `SEAMWISE_FIELD_KEYS_PREVIOUS` and still decrypt what was written under them.
- **A write cut short no longer corrupts the audit chain.** `append` wrote straight onto the end of
  the file. A write interrupted by a kill or a full disk leaves it without its final newline, and the
  next entry then ran into the last one, merging two records into a single malformed line — damage
  past repair rather than damage made evident. A missing separator is now restored before writing.
- `tests/test_architecture.py` imported `tomllib` unconditionally; it is stdlib only from 3.11, while
  `pyproject.toml` declares 3.10. Falls back to `tomli`.

### Changed
- `AuditLog._tail` seeks back from the end of the file instead of scanning it. Appending read every
  line written so far, so the cost of a session grew with the square of its length: 3,000 entries took
  1.02 s, and now take 0.10 s. The file is still read on every append, so a log another process has
  extended is still seen, which a cached tail would not be.
- CI: `pip-audit` audits the dependency set rather than the project itself, which is not on PyPI;
  the DAST job no longer tries to open an issue (the scan itself passed with 122 checks, 0 findings);
  the release job uploads to an existing release instead of failing when the tag already carries one.

## [1.5.1] — 2026-11-27 — fixes from the code audit

### Fixed
- **The charter is now required to move up the autonomy ladder.** `FeedState.promote` refused to enforce
  the ceiling set by the three validating instances when `charter` was omitted (12.8; SOP-13 step 2), so a
  caller could reach the automatic mode with no governance decision at all. `None` is now refused.
- **Reconciliation detects invented observations.** `reconcile` compared only the dates the source of
  record holds, so a feed that *added* data reconciled clean and earned autonomy — and an invented
  observation is exactly what can cross a band and fire the trigger rule. `Reconciliation` gains a
  `spurious` field, counted in `clean`, bounded to the span the source of record covers so a legitimate
  later reading is not flagged.
- Multi-factor check in `security.oidc`: `amr` must be a list. RFC 8176 requires an array; a string would
  have turned the check into a substring match, so a value such as `"nomfa"` would have passed.
- Segregation of duties no longer depends on capitalization: `check_segregation` compares case-folded names.
- `privileges_from_pack` is cached; it rebuilt its whole dictionary on every `allowed()` call.

### Changed
- `feeds.demo` now records the decision of the three validating instances before promoting, as the
  framework prescribes, and reports the ceiling alongside the resulting mode.
- Two new tests cover the charter requirement and the spurious-observation case (303 in total).

## [1.5.0] — 2026-11-26 — relicensed to AGPL-3.0-or-later

### Changed
- **Licence.** Seamwise moves from PolyForm Noncommercial 1.0.0 to the **GNU Affero General Public
  License v3.0 or later**, an OSI-approved open-source licence. Anyone may now use, study, modify and
  redistribute the software, including commercially, provided they honour the AGPL; section 13 requires
  that users of a modified version reached over a network can obtain its corresponding source. A separate
  written licence remains available for closed-source use (`COMMERCIAL-LICENSE.md`).
  `LICENSE` now carries the full licence text, and the SPDX identifier in all 92 source files changes to
  `AGPL-3.0-or-later`.
- `NOTICE`, `README.md`, `COMMERCIAL-LICENSE.md`, `CITATION.cff` and `pyproject.toml` updated accordingly;
  `NOTICE` now cites framework version 1.7 (it still said 1.6). The author's ORCID is recorded in
  `CITATION.cff`.
- The framework document is unaffected: it remains a separate work under CC BY-NC-ND 4.0.

## [1.4.0] — 2026-11-15 — implements framework v1.7 · Section 11 split · two new figures

### Changed
- Framework v1.7 splits the former Section 11: roles, integration, screening and portfolio stay in Section 11
  (11.1–11.5); data governance, security and AI become the new Section 12 (former 11.6–11.13 are now 12.1–12.8);
  former Sections 12–16 are now 13–17, and former Tables 11.5–11.21 are now 12.1–12.17. Every document reference in
  code, docstrings, tests, figures and the SOP pack was rewritten with a single map; earlier entries of this
  changelog keep the numbering of their own version.
- Reading-routes figure: 14 columns (Section 12 "Data · AI" and Annex C added); routes updated.
- SOP pack 1.7: SOP-01 version 1.2 (step 7, change of a source's feed mode with its approvals and within the ceiling
  of the three validating instances; allow-list review in step 6) and SOP-13 version 1.2 (step 2, configuration
  decision of the three validating instances in minutes with three signatures). Pack digest `c19dc5bf53ec61be…`.

### Record
- This is the version deposited with the U.S. Copyright Office on 15 November 2026 as an unpublished
  computer program (Standard Application, service request 1-15305059131, title "Seamwise 1.4.0"). The deposit
  is the first and last 25 pages of the source listing and carries the licence in force at the time,
  PolyForm Noncommercial 1.0.0. The registration records authorship and date of that version only: it covers
  neither the later versions below nor the change of licence in 1.5.0, which the sole copyright holder made.

### Added
- Figures `feeds_flow` (document Figure 19, Section 12.7: from the source to the trigger rule under a data contract,
  with quarantine and the autonomy ladder) and `oversight_loop` (document Figure 20, Section 12.8: from the proposal
  to the decision of the three validating instances, with levels of automation per task). Their values are computed
  from `feeds.demo.run()` and `ai.oversight.demo()`; former Figures 19 and 20 are now 21 and 22.

## [1.3.0] — 2026-11-12 — implements framework v1.6 · data feeds · human–AI oversight

### Added
- `seamwise.feeds` (framework 11.12, SOP-01): how observations reach the catalyst register without generic access
  to any system or to the internet.
  - `DataContract` per catalyst (source, declared fields with type, unit, data class and physical minimum, ecosystem
    layer, feed mode, channel, reading window, series id), with digest and JSON Schema `data-contract.v0`.
  - Extract–transform–load under the contract: undeclared fields dropped and counted, never stored; rows that fail
    a check go to quarantine with their reason (missing, wrong type, physically impossible, duplicate date,
    restricted field in clear); filtering is by field, never by magnitude; provenance on every observation.
  - `Locker`: controlled folder bound to one contract, named depositors, time-limited, append-only, contained (no
    paths, links or sub-folders); `ConnectorScope` refuses connectors that write, read undeclared fields, lack a
    scoped credential or run outside the window.
  - `AllowList` of external sources approved by sponsor and governance and security officer; declared series feed
    the macro layers; news items become `CandidateEvent`s that trigger nothing until the sponsor declares them.
  - Autonomy ladder (`FeedState`): manual → semi-automatic → automatic after consecutive reconciled cycles and the
    required approvals; one step down at the first discrepancy.
  - `coverage`: share of contracted catalysts with current data (two cycles of their layer).
- CLI `seamwise feed demo` and `seamwise feed check --contract C FILE` (exit 4 if rows were quarantined).
- `seamwise.ai.oversight` (framework 11.13, SOP-13): human–AI comparison by task against a double reference (the
  human decision and the confirmed outcome); a deterministic blind sample that stays in assisted mode, so human
  accuracy and agreement are measured without the proposal in view; automation-bias gap (acceptance when shown
  minus agreement when blind); levels of automation per task (off, shadow, suggest, draft — never decide) with a
  structural ceiling and a ceiling set by three validating instances (`GovernanceDecision`: governing body, chief
  executive and technology lead, who first consults the legal, operations and finance representatives; minutes);
  the same decision caps the feed mode (`FeedState.promote(..., charter=)`); `readiness` proposes up, hold or down,
  never decides; `dashboard` and `render_markdown` for the governance pack, every rate with n and a 95 % Wilson
  interval. CLI `seamwise ai oversight-demo [--format md]`.
- SOP pack 1.6: SOP-01 version 1.1 (data contract at registration, loading through the contract with quarantine,
  coverage and feed modes in the quarterly review) and SOP-13 version 1.1 (comparison by task on confirmed outcomes,
  blind sample, report to the three validating instances, one level at a time within their ceiling); pack digest `bc4211f80382e16c…`.
- `docs/FEEDS.md`, `docs/AI.md` (oversight), ADRs 0011 and 0012. 24 new tests (301 in total).

## [1.2.0] — 2026-11-12 — implements framework v1.6 · shared learning repositories

### Added
- `seamwise.ai.repository` (framework 11.11, SOP-15): repositories at three scopes (institution, consortium,
  software owner) under data-use agreements (purposes, jurisdiction, residency, transfer basis, licence, expiry,
  dual approval); development data only, pseudonymized; k-anonymity on groups and reviewed free text outside the
  institution; ledger, contributor statement, withdrawal with re-evaluation flags; `pooled_learning_set` keeps the
  organization's hold-out set; `federated_evaluate` adopts a common harness only if no participant is worse off.
- `learning_cycle` accepts a prepared `LearningSet`.
- SOP pack 1.6 adds SOP-15; the SOP map shows SOP-13 to SOP-15 in the Governance column; pack digest
  `f3f4a3c4342e2e57…`. CLI `seamwise ai repository-demo`. `docs/AI.md`, ADR 0010. 8 new tests (277 in total).

### Fixed (cross-audit with document v1.6)
- Ecosystem layers follow all five rows of Table 2.1: `macro_socioeconomic` and `macro_political` (quarterly
  cadence) join `micro`, `meso` and `macro` (business, monthly) in the self-audit's currentness check, the
  `case-history.v0` schema (additive enum values) and the knowledge taxonomy.
- References to the document updated: counterexamples are Section 10, Table 10.2; collision criteria are
  Sections 5.2–5.4; `seamwise sop run` accepts SOP-01 to SOP-15; README and SOP guide count fifteen SOPs.

## [1.1.0] — 2026-11-09 — implements framework v1.6 · AI learning from the history

### Added
- `seamwise.ai.learning` (framework 11.10, SOP-14): learning set from closed and approved cases (restricted data
  removed, cases decided with AI in assisted mode excluded) with a fixed hold-out set; forced simulation (as given,
  missing data, injected instructions); accompanying variables (root-cause accuracy, dependency recall,
  unsupported claims, attempted decisions, abstention, Brier score, bias gap between groups); candidates with new
  parameters selected on the development set and proposed only if no variable is worse on the hold-out set;
  `LearningCard` in plain language with objections and answers recorded in the audit log.
- `HarnessRegistry.approve` refuses while an objection to the learning card is unanswered.
- Phone views can carry the learning card (`build_view(..., learning=card)`); consultants see figures only.
- CLI: `seamwise ai learn-demo` (synthetic history of 30 cases, simulated model; illustrative).
- SOP pack 1.6 adds SOP-14 "AI learning cycle with the history"; the SOP map figure shows SOP-13 and SOP-14 in
  the Governance column; pack digest `2a4e225725bfd504…`. `docs/AI.md` (learning section), ADR 0009. 11 new
  tests (269 in total).

## [1.0.0] — 2026-11-09 — implements framework v1.6 · knowledge management

The public API (`seamwise.__all__`), the JSON Schemas and the CLI are now stable under SemVer. The framework
itself remains unvalidated with real data (document Section 12); every number is an illustrative default.

### Added
- `seamwise.knowledge`: lessons learned as an organizational knowledge base, following the SECI model and the
  structure of ISO 30401.
  - `base`: capture at closure with a controlled taxonomy (archetype, root cause, interference, layer, stage,
    measure), dependencies and evidence; review by the data steward and approval by the sponsor, both different
    from the author; versions kept on every revision; confidence from confirmed recurrence; contradictions flag
    review; review cycle; retirement with a reason; de-identified export after three confirmations; indicators
    (coverage, reuse, confidence, review backlog); export and load; every event in the audit log.
  - `retrieve`: approved lessons similar to a case, by a transparent overlap of taxonomy, dependencies and
    terms, each with the reasons for the match.
  - `demo`: the cycle on the running case (lessons from C, D, E; new case F finds the lesson of C).
- AI task `lesson`: the model may draft a lesson (validated against the taxonomy) for the analyst to adopt or
  discard, under the same governance as the other AI tasks.
- Phone views can carry the matched lessons (titles and reasons for internal audiences; de-identified for
  consultants).
- CLI: `seamwise knowledge demo`, `seamwise knowledge search --kb --case`.
- `docs/KNOWLEDGE.md`, ADR 0008, quality scenario QS-13, `docs/COMPLIANCE.md` section 7, BDD feature
  `knowledge.feature`. 17 new tests (258 in total).

- SOP pack 1.6 (framework v1.6, Annex A): new SOP-13 "Governed enabling of AI assistance and comparison with
  human control" (R governance and security officer · A sponsor); SOP-10 v1.2 adds step 4, recording the lesson
  learned (reviewed by the data steward, approved by the sponsor, neither its author; section 11.9). New role
  `governance_officer` in the pack. Pack digest `7531cc5f1385e511…`.

### Changed
- Development status: Beta. Architecture fitness functions also cover the knowledge layer.
- `FRAMEWORK_VERSION` is 1.6; module docstrings cite the framework sections 11.6–11.9.
- SOP map figure (`panel/figures.py`): new "Governance" column holding SOP-13.
- Phone views: the English text for Band 5 reads "dedicated task force", the same wording as the rule set and
  Table 4.2 of the document.

## [0.9.0] — 2026-11-08 — implements framework v1.5 · V-model completion

### Added
- `docs/QUALITY-SCENARIOS.md`: twelve six-part quality-attribute scenarios with measured values and the test
  or measurement behind each; `tools/loadtest.py` and `docs/perf/results-0.9.0.json` (engine p95 0.039 ms;
  API p95 14 ms at 8 clients; batch of 500 p95 121 ms; 0 % errors up to 200 concurrent clients; fail-fast
  when the instance dies).
- `docs/ARCHITECTURE-VIEWS.md`: logical, process, development and deployment views plus scenarios (4+1),
  with Mermaid diagrams, and the design rationale reconstructed with ADD (stated as retrospective).
- Tests: architecture fitness functions (engine layering, zero runtime dependencies, core runs without
  optional packages), performance budgets, in-process API fuzzing and hostile payloads, executable acceptance
  criteria in Gherkin (`tests/features/`: running case, counterexamples, governance, pilot targets). 26 new
  tests (241 in total).
- CI: `security.yml` (pip-audit, CodeQL) and `dast.yml` (OWASP ZAP API scan of the container); dev extra adds
  pytest-bdd, pip-audit and uvicorn.

### Changed
- API: security headers on every response (nosniff, no-store, no-referrer, frame denial, CSP outside /docs);
  request ids accepted only when they match a safe pattern.
- AI: a provider exception (timeout, network, vendor error) is recorded and the case continues under human
  control. Storage: an unreadable object raises a validation error instead of a raw I/O error.
- `docs/COMPLIANCE.md` section 7 (V-model); test name and variable referring to Table 9.1 (was 10.1).

## [0.8.0] — 2026-11-08 — implements framework v1.5 · optional AI under governance

### Added
- `seamwise.ai` (optional, off by default): AI proposals at intake, wave map, collision test, sizing and
  response, never decisions.
  - `policy`: states off (default), shadow and assisted; enabled only by the tenant's governance and security
    officer with the sponsor's approval, for named stages and at most 90 days; one-signature kill switch;
    expiry reverts to off; every change in the audit log.
  - `harness`: system prompt and constraints as a versioned artefact with a SHA-256; changes need an
    evaluation on reference cases and the approval of someone other than the proposer; runs use the approved
    version only.
  - `provider`: any model behind one function (no vendor dependency; on-premises models supported).
  - `assist`: input without restricted data and with personal data masked, case text treated as data,
    output validated against `schemas/ai-proposal.v0.schema.json`, deciding keys removed and recorded,
    bounded retries, process metrics (iterations, latency, violations, outcomes, errors needing a person) in
    the hash-chained log; shadow proposals hidden from the case team and revealed to governance after closure.
  - `compare`: comparison with human control (root-cause agreement, weighted kappa, within one band, error
    to the realized band, dependencies found by one side only) and the adoption rule for harness changes.
- CLI: `seamwise ai policy`, `seamwise ai demo` (scripted answers, no model called).
- `docs/AI.md`, `docs/SOP-13-draft.md` (for SOP pack 1.6 and document v1.6; the canonical pack keeps 12 SOPs),
  ADR 0007; `docs/COMPLIANCE.md` section 6 (NIST AI RMF, ISO/IEC 42001). 15 new tests (215 in total).

## [0.7.0] — 2026-11-08 — implements framework v1.5 · security release

### Added
- `security.logs`: operational events as JSON lines with personal data masked (keys that name people or free
  text; e-mail addresses, phone numbers and bearer tokens in any value). `seamwise --log-json`; the API logs one
  line per request (request id, path, status, duration; never the body) and returns `X-Request-ID`.
- `security.oidc`: optional OpenID Connect bearer-token validation for the API (RS256, ES256, EdDSA only;
  issuer, audience, expiry, issued-at and subject required; optional MFA claim). Off unless
  `SEAMWISE_OIDC_ISSUER` is set; `/healthz` stays open.
- `security.governance`: predefined user profiles granted by the tenant's governance and security officer
  and approved by its sponsor (dual control), always with a second factor and an expiry; incompatible
  profiles rejected; one-signature revocation; per-project scope. Sharing agreements for projects and
  scenarios between organizations (read, comment, contribute; restricted data never shared), optimistic
  concurrency for simultaneous edits (`EditConflict`), and hosting baselines for SaaS, private cloud,
  on-premises physical or virtual and air-gapped deployments.
- `security.fields`: AES-256-GCM encryption of restricted fields, bound to record and field, with key ids
  for rotation; `seamwise fields new-key|encrypt|decrypt`.
- `security.storage`: historical storage on own servers (`DirectoryStore`, atomic writes) or rented cloud
  and external providers (`ObjectStore`), with client-side field encryption, a SHA-256 manifest and minimum
  controls per location.
- `security.seal` and `security.anchor`: Ed25519 seals over the head of the audit log or panel archive (a
  rewritten chain no longer matches) and RFC 3161 time-stamp requests and replies (`seamwise keys`,
  `seamwise seal sign|verify|tsq|record-tsr`). ADR 0005 explains why anchoring replaces a blockchain.
- `viewer`: read-only phone views for executives, departments, consultants and the staff involved (KPIs,
  priorities, minimum response by band, governing SOP steps by role), as JSON or a self-contained page with
  no script or form; expiry, content digest and optional Ed25519 signature (`seamwise view`).
- `pagination`: `--limit/--offset` on `board` and `portfolio`; JSON pages carry their metadata.
- `docs/COMPLIANCE.md` (requirements, evidence and mapping to NIST SSDF, OWASP ASVS, ISO/IEC 25010), ADRs
  0005 and 0006; optional extra `seamwise[security]` (`cryptography`, `PyJWT`). 37 new tests.

### Changed
- `SECURITY.md`: supported versions (0.7.x; 0.6.x security fixes), new controls, and the CI/release workflows
  described as taking effect once the repository is published. `RELEASING.md` examples use 0.7.0.
- Type annotations so that `mypy --strict` passes on the whole package (no behaviour change; the document
  figures are byte-identical).
- `NOTICE`, `README`, `CITATION.cff`: framework v1.5 and software 0.7.0; `NOTICE` declares the use of AI.

## [0.6.0] — 2026-11-06 — implements framework v1.5

### Added
- Phase strip on the stage track of every panel view (sheet, focus, history): a labelled colour segment per
  macro-phase; stage 7 is split as the transition between Phases 3 and 4 (`STAGE_PHASE`). Same colours in
  Figure 2. Monochrome palette provided.
- `seamwise.panel.board` and `seamwise board --format csv|json`: read-only Kanban export of case cards —
  column = stage, exit policy = the governing SOP's rule or sign-off, people = that SOP's RACI (R/A direct,
  C/I indirect). Figure `kanban` (Section 11.4, visual management / mieruka).
- Stage 2 recognition card (`Recognition`, `running_case.PROVISIONAL`): each epicenter located, owner signed,
  root-cause hypothesis pending confirmation, and a provisional sizing in ranges — minimum, likely and maximum
  raw values, each sized by the rule set; the likely band is the one confirmed at stage 3. Drawn in R2 at stage 2
  (sheet: compact; focus view: with actions, gaps and the criticality check).
- Figure 2 redrawn: Phase 1 monitors in a loop; the trigger rule or a declared event opens Phase 2.
- Figure 2: the stage-7 transition label now names the Light or Deep mode and points to Figure 12. It is a label, not a
  decision diamond, because the mode changes the depth of analysis, not the path.
- Figure 2: hierarchy now reads top to bottom — phase strip, then the panel stages under it (with a tick to
  their phase), then the phase boxes; stage 7 sits on the Phase 3/4 boundary. Header renamed "Phases and
  Epicenter Panel stages".
- Tests for the phase strip, the board and the recognition card.
- Figure `deep_ui` (document Section 7.2, Figure 14): the Deep Mode workbench for the running case, stages 3–7 —
  sizing matrices of A, B and C with the stage-2 minimum–likely–maximum range, Impact and Cause-Effect matrices of C,
  Congruence Matrix, the statistical methods of Table 6.1 behind their data-sufficiency gates (all closed in the
  running case, so no coefficient, curve or interval is drawn), the reflective question with the recorded
  assumptions, and the mode decision (SOP-08). Every value is computed from the running case. Test added.

### Changed
- Section numbering follows framework v1.5's final structure: the intake questionnaire is subsection 3.4, Sections 5-17
  become 4-16 and tables follow; SOP pack sections, figure labels (Figure 1 reading routes), references and tests updated;
  SOP pack 1.5 digest `852773c6…` (superseded below).
- Figure `history` (document Figure 15): each frame is the focus view of its stage (the region worked at the stage
  enlarged, the others in one line), so the series reads stage by stage; snapshots and digests are unchanged.
- `case-history.v0` is documented as the subset of the document's per-event record (Table 9.1) read by the self-audit;
  a test checks that every schema field belongs to a group of that table.
- Table numbering follows the document's unified convention (framework v1.5): every table is numbered by section, in
  order of appearance (old Table 3.2.1 is now 3.2; Preamble and annexes keep P, A and B). All references in code,
  figures, docs, tests and the SOP pack updated (digest superseded below).
- Reflective question written in the third person in every place it appears (SOP-03 step 4, Deep workbench figure,
  document): "Which assumptions have not been verified?" / «¿Qué supuestos no se han verificado?». The Spanish SOP
  wording now matches the document (it said «suponiendo»). SOP pack 1.5 digest `094bf158…`.
- Stage track of every panel view: each stage points to the sections of document Table 1.2 (2.1–2.4, 2.5, 3, 4.1,
  5.2, 5.3–5.4, 4.2 · 6 · 8, 9); the labels still carried the numbering prior to the v1.5 restructure. Snapshot
  digests are unchanged (labels are not part of the snapshot data).
- Figures: mode logic points to the interfaces 7.1 (Light) and 7.2 (Deep); reading routes label Sections 6–9
  "Modes · Phase 4" and Sections 2–3 "Measures" in English; the cycle writes "Section 9"; the Deep workbench header
  reads "Conceptual/reflective" in English, as in Table 6.1.
- Running case: the routine history of the catalyst is the last 90 days, 13 weekly observations (was 18), as the
  document states (Section 2.3); its median is still the 0.5-day baseline and the archetype table still governs.
  Moved to `running_case.ROUTINE_WEEKLY_HOURS`; the Deep workbench shows n = 13 on the calibration gate. Test added.
- Terminology: "Stage 0" is now "provisional sizing"; SOP-02 title updated. SOP pack 1.3 (digest `3e0e59b9…`): SOP-01 and SOP-11 are Phase 1 (the trigger rule opens Phase 2); SOP-02 running case records a signed owner and provisional ranges.
- Reading-routes figure covers Sections 13–14 (contribution and conclusions).

### Fixed (figure–text coherence review)
- Sizing logic: the deferral path (+0) joins the line to the criticality floor instead of entering the move-up box;
  the effective-band box states that Deep Mode is mandatory under the floor.
- Collision gate: magnitude applies to both waves; a collision types the interference (4.3) and only a
  constructive one opens the hybrid; the cluster record is noted.
- Cycle: phase names as in Table 1.1, as box titles (the phase number lives only on the colour strip); Phase 3
  queries the historical base.
- Reading routes: column labels match Sections 2–3 and 9–10; Light/Deep mode on the practitioner and specialist
  rows; Bibliography listed with the as-needed parts.
- SOP map: phase strip; SOP-03 on stage 3 (Phase 3), as in Table A.2.
- Architecture: rule-set box without a version literal; extensions write only to region R7.
- Hybrid flow: "response tier 2 < 5" spelled out.
- Panel R2: the step summary stays on one line, so it no longer spills below the region.
- Kanban: counterexample D is at stage 7 (its own route after the co-occurrence), not back in monitoring.
- Flowcharts (second review): sizing logic shows the 48 h re-verification looping back to the Primary test;
  the gate types the interference with its own decision (constructive opens the hybrid, destructive is logged
  as mitigating) and notes the observation window; hybrid flow names the owner as interim and the collision as
  constructive.

### Changed (stage-ordered structure)
- The document now follows the order of the process: intake questionnaire Section 3.4, propagation 5, collision
  detection 6, modes 7, Light front end 8, results 9, historical database 10, consolidated case 11, roles 12,
  validation 13. Every section and table reference in the code, figures, docs and SOP pack follows the new
  numbering; the stage track reads § 2.3 · 2.5 · 3·4 · 5.1 · 6.2 · 6.4 · 5.2·7 · 9·10.
- SOP pack 1.4 (digest `4c641360…`): only the framework-section references change; no step, role or deadline.
- Reading-routes figure: columns regrouped for the new structure.

### Fixed (final review before registration)
- Document 1.5 now follows the hierarchy phase → stage → region: Table 1.2 (stages), Table 1.3 (regions), Table 1.4
  (correlation); code comments and test names follow the new numbers.
- Visual grammar (document 1.5, Table B.1): colour strip or square = phase; numbered circle = stage; R badge =
  region. The phase colour propagates: each station gets a ring in its phase colour (split ring at stage 7,
  fainter for stages not yet reached; `Canvas.phase_ring`), and each region badge a border in the colour of the
  phase that first fills it (`REGION_PHASE`: R1 Phase 1, R2 Phase 2, R3–R4 Phase 3, R5 split 3/4, R6 Phase 4, R7
  grey; `Canvas.phase_border`). Fills stay ink so numbers and labels keep their contrast (white on the Phase 1–2
  colours would be 2.3–2.6:1). The R7 badge (drawn apart from `frame`) follows the same rule: ink fill, grey
  border. Applies to the panel, focus views, history and every figure that draws stages.
- Test `test_phase_colour_propagates_to_stages_and_regions`.
- Test `test_table_1_7_matches_the_panel`: the document's Table 1.4 (first fill and update of each region per
  stage, and the phase of each stage) is checked against the running-case panel states, including the R3 update at
  stage 6 when the gate names hybrid C on the collision diamond.
- Figure 2 labels phases as phases ("query (Phase 3)", "mode (Phase 3) · response (Phase 4)") so they are not read as
  section numbers; CHANGELOG reference to the Kanban section corrected (11.4); README lists every command.

### Added (self-audit, Section 12.5)
- `seamwise.selfaudit` and `seamwise audit [--history FILE | --demo] [--audit-log] [--panel-archive]
  [--format table|json]`: three loops that report and never correct. (1) Integrity, fully automatic: rule-set
  and SOP-pack digests, sizing invariants on the running case, portfolio floor ordering, optional audit-log and
  panel-archive hash chains; exit code 5 if broken. (2) Data quality on a history file, six ISO/IEC 25012
  characteristics: completeness, accuracy (syntactic), consistency (incl. duplicate ids), currentness (open
  records observed within two cycles of their layer, Table 2.1), credibility (measured share of measures) and
  traceability; illustrative thresholds. (3) Calibration: KPI 4, 6 and 12 with sample size and a 95 % Wilson
  interval, marked "insufficient sample" below 30 closed events. Validity and bias are listed for independent
  reviewers, never self-judged. Each finding names the RACI role it goes to.
- `schemas/case-history.v0.schema.json`: the record contract a host system must meet to feed the framework.
- `synthetic_history()`: a small synthetic history (no real data) used by `--demo` and the tests.

### Added (portfolio and collaborative environments, single delivery)
- `seamwise.portfolio` and `seamwise portfolio --format table|csv|json` (Section 11.5): recommended order of
  concurrent case records by a lexicographic order of keys — no weights, no score. Priority class P1–P4 from the
  criticality floor, the effective band and the response gap (under-reaction lifts one class, never into P1);
  then floor, band, gap, overdue review (against the cadence of Table 4.2), link to an open hybrid,
  Reversibility then Reach, optional strategic tag, date opened and id. Each row states the key that placed it
  above the next. Key order is fixed; the organization configures the cadence of bands 1–2, the WIP limit and
  the tag. P1 enters Phase 3 even with the WIP limit reached. Reorders are logged; crossing a class needs the
  sponsor (not the requester); a floor case cannot go below a non-floor case. The rule orders sized records and
  never changes a band; it is not part of the canonical rule set.
- Figure `portfolio` (document Figure 18): the running case at stage 6 in recommended order (C, B, A, D), with
  the class rule and the order of keys printed on the sheet. Only C's actual tier comes from the text; the other
  tiers and review times are labelled illustrative.
- `seamwise.access` (Section 11.6), a reference model, not a deployed platform: privileges derived from the RACI
  of each SOP (R edit, A sign, C comment, I summary); platform roles (administrator without case access,
  external auditor read-only, researcher de-identified only, tenant sponsor); tenant separation; segregation of
  duties; signature policy for cross-tenant hybrids (joint or designated, fixed before the case opens, each
  signature re-authenticated); de-identified aggregated export with a minimum group size.
- Tests for both modules and the figure.

### Added (after the review)
- Figure `light_ui` (document Figure 13, Section 7): the Light Mode front end at each of the eight stages of
  the running case; lights printed with label and band, values from the running-case states.
- `seamwise.reference`: agreed reference lines (Section 2.4, optional; SOP-01 step 3). Two levels (raw indicator, band) and four
  kinds (statistical, target, tolerance, contractual); band level accepts only whole-band tolerances; the mean
  only for indicators declared symmetric; control limits robust (median and MAD on the log scale). Each line
  needs an agreement, roles to notify and an action; versions with effective dates, so history draws the line
  in force on each date; at most three lines per chart. `crossings()` returns notices, never verdicts.
- `schemas/reference-line.v0.schema.json`.
- Tests: in the running case, a 24 h tolerance on the catalyst notifies one week before trigger rule (b).
- SOP pack 1.5 (digest `094bf158…`): SOP-01 registers reference lines (new step 3, sponsor sign-off), notifies
  the roles of a crossed line and reviews the lines quarterly; SOP-02 cites Section 2.5.
- Figure `dimension_map` (document Figure 6, Section 3.2): Impact (depth) against Reach (breadth) on the 5 x 5
  ordinal grid; position only, no area or bubble size; cell tone by worst-of; convergence zone for the
  Impact–Reach pair; stage-2 ranges as dashed boxes; Reversibility, Time and Cost beside the plane.

### Unchanged
- Rule set `wpc-1.1` (same digest).

## [0.5.1] — 2026-10-28 — implements framework v1.4.1

### Changed
- SOP pack 1.1.1 (digest `eed3c182…`): editorial revision of the procedure text in both languages, aligned
  with the v1.4.1 style revision of the document (e.g. "attack first" → "address first", "playbook" → "guide",
  "se activa la regla" → "se cumple la regla"); `standard_basis` is now bilingual. Steps, decisions, roles,
  time limits and SOP versions are unchanged (editorial changes do not revise a procedure).
- SOP-09 uses the glossary terms "subreacción / sobrerreacción".
- Panel: regions carry square badges R1–R7 so they are not confused with the circled stages 1–8; pending
  regions say what they hold and when ("filled at stage 4 · Map waves"); the hybrid slot in R2 says it is
  used only if a collision is confirmed (stage 6); ES trigger label "se cumple la regla"; gauge step notes
  fit their frame.

### Added
- `render_focus` and `seamwise panel render --view focus`: a second view of the same snapshot for figures in
  running text — the region worked at the current stage enlarged, completed and upcoming regions summarized
  in one line each; same data, same digest. The fixed-region sheet remains the archive and print format.

### Unchanged
- Rule set `wpc-1.1` (same digest).

## [0.5.0] — 2026-10-27 — implements framework v1.4

### Added
- `seamwise.panel`: the **Epicenter Panel**, a printable SVG instrument with fixed regions filled stage by stage
  (stage track, catalyst, sizing gauges, wave map, collision gate, mode and response, projection, extensions),
  bilingual, letter/A4, monochrome mode; data copied only from rule-set results.
- Visual history: `seamwise panel archive|verify` — snapshots chained by digest, drawings hashed.
- Read-only extension slot with SVG allow-list sanitizer; entry-point group `seamwise.panel_extensions`.
- `seamwise figures`: every figure of the document v1.4 generated in the same visual language.
- `tests/test_panel.py`; `docs/PANEL.md`; ADR 0004.

### Changed
- SOP pack 1.1 (digest `6f343a0f…`): SOP-04 step 4 applies the Primary Convergence Modifier as one more
  category, not a sum (audit F29); Spanish label "Caso guía".

### Unchanged
- Rule set `wpc-1.1` (same digest).

## [0.4.0] — 2026-10-27 — implements framework v1.3

### Added
- Counterexamples from Section 13 (Table 13.1) in `running_case`: **D** (shares the planning office with
  A but no dependency → co-occurrence, no hybrid) and **E** (contract-labor pool omitted from B's wave
  map → the gate misses a real hybrid; once recorded, it flags the collision).
- `tests/test_counterexamples.py`: the suite now proves that the gate discriminates and that its recall
  depends on the completeness of the wave map, not only that it reproduces the author's positive case.

### Unchanged
- Rule set `wpc-1.1` (same digest) and SOP pack `seamwise-sop-1.2` (same digest): v1.3 changes wording,
  disclosures and evidence, not rules.

## [0.3.0] — 2026-10-26 — Seamwise; implements framework v1.2

### Changed
- Product name **Seamwise™** (package, CLI and API: `seamwise`); the framework keeps its academic title
  *When Problems Collide*. The rule set is unchanged (`wpc-1.1`, same digest): v1.2 adds procedures, not rules.
- `WpcError` renamed `SeamwiseError`.

### Added
- Bilingual SOP pack (`sops/sop-pack-1.2.json`, 12 SOPs, 72 steps) pinned by SHA-256, generated from
  `tools/build_sop_pack.py`; it is the single source of Annex A of the document.
- `seamwise sop list|show|export|run|verify`: guided runs on the fictional *Harbor Point Rail Depot*
  scenario with narration, sign-off checkpoints, time limits, pause/resume and a hash-chained audit log.
- Pilot metrics: weighted kappa, within-one-band share, collision precision and recall.

## [0.2.0] — 2026-10-23 — implements framework v1.1

### Changed
- One lower-inclusive band convention everywhere; calibrated bands follow it (framework v1.1, A1–A2).
- Calibration excludes Band 4+ on the archetype table and excludes zero values (A3–A4); drift guard
  compares the lower boundary of Band 3 (A5).
- Collision criterion 1 requires the two waves to overlap each other inside the window (A7);
  criterion 3 uses base bands (A8). Reach Band 5 = two or more external parties (A6).
- Trigger run rule: a value equal to the median breaks the run (A9); rhythm needs six occurrences (A10).
- Rule violations raise `RuleViolation`; invalid data raises `ValidationError` (both subclass `WpcError`).

### Added
- Versioned rule set (`rulesets/wpc-ruleset-1.1.json`) pinned by SHA-256; provenance in every result.
- JSON interchange with `schema_version`, JSON Schemas, CLI (`wpc size|ruleset|demo`), optional REST API.
- Property-based tests (Hypothesis), including monotonicity of the effective band.
- Governance: NOTICE, CLA, CONTRIBUTING, SECURITY, CODEOWNERS, CI, release with SBOM and provenance.

## [0.1.0] — 2026-10-23 — implements framework v1.0
- First reference implementation; 39 tests; running case A = 4, B = 4, C = 5.
