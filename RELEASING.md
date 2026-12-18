# Releasing and verifying

## Owner: cutting a release
1. All CI checks green on `main`; `CHANGELOG.md` updated; version bumped in `pyproject.toml` and
   `src/seamwise/__init__.py`.
2. Regenerate the gallery, because the panels carry the version that drew them and would otherwise
   state the old one on a page offered as evidence of what the software does. The commands are in
   `docs/GALLERY.md`; `tests/test_gallery.py` fails until it is done, so CI will not let the step be
   skipped. Commit the result before tagging.
3. Create a **signed** tag: `git tag -s v<version> -m "seamwise <version> (framework v1.7)"` and push it.
4. The `release` workflow builds the wheel and sdist, generates a CycloneDX SBOM, records SHA-256
   checksums and publishes signed build-provenance attestations with the GitHub release.
5. Register each release that changes protected expression with the U.S. Copyright Office (computer
   program), and deposit it in Zenodo (or OSF with embargo) to obtain a dated, citable record.

## Zenodo metadata

Zenodo reads `.zenodo.json` and, when that file exists, ignores `CITATION.cff` for the archived record.
`.zenodo.json` is what declares that Seamwise is derived from the When Problems Collide document
(relation `isDerivedFrom`, concept DOI 10.5281/zenodo.24806608), which `CITATION.cff` has no field for.
It deliberately carries no `description` or `version`: Zenodo takes those from the release notes and the
tag. Keep title, creators, licence and keywords identical in both files; change one, change the other.

## Writing the release notes

Zenodo archives the GitHub release description as the record's description, and **it does not render
Markdown**. Asterisks, pipes and `[text](link)` arrive literally and stay there permanently, on the page
a reader lands on after following the DOI. The 1.6.0 record had to be rewritten by hand for exactly this.

So the notes that go in a release are written to survive losing their formatting:

- **Prose over structure.** A sentence that carries its own meaning reads the same formatted or not. A
  table does not: unrendered, it becomes a row of pipes.
- **Full URLs, not reference links.** `https://github.com/.../0013-...md` works as plain text;
  `[ADR 0013](docs/adr/0013-...md)` does not, and a repository-relative path resolves nowhere from
  Zenodo even when it does render.
- **No inline code fences for anything the sentence needs.** Backticks are not punctuation to a reader
  who sees them.
- **The whole changelog is not a release description.** A citable landing page states what the software
  is, what changed at the level of a reader deciding whether to upgrade, and links to `CHANGELOG.md` for
  the rest. The record is read by people arriving from a DOI, not by maintainers reading a diff.

After publishing, open the Zenodo record and read it as a stranger would. If the description shows
`**`, `|` or a bare `](`, fix it there: editing the record's metadata does not change its DOI.

## Users: verifying a release before use
```bash
gh attestation verify seamwise-<version>-py3-none-any.whl --owner mendozaantich
sha256sum -c SHA256SUMS
pip install seamwise-<version>-py3-none-any.whl
seamwise ruleset --require-canonical      # exit 0 only for the author's unmodified rule set
```
