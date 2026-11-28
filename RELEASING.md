# Releasing and verifying

## Owner: cutting a release
1. All CI checks green on `main`; `CHANGELOG.md` updated; version bumped in `pyproject.toml` and
   `src/seamwise/__init__.py`.
2. Create a **signed** tag: `git tag -s v1.5.1 -m "seamwise 1.5.1 (framework v1.7)"` and push it.
3. The `release` workflow builds the wheel and sdist, generates a CycloneDX SBOM, records SHA-256
   checksums and publishes signed build-provenance attestations with the GitHub release.
4. Register each release that changes protected expression with the U.S. Copyright Office (computer
   program), and deposit it in Zenodo (or OSF with embargo) to obtain a dated, citable record.

## Users: verifying a release before use
```bash
gh attestation verify seamwise-1.5.1-py3-none-any.whl --owner mendozaantich
sha256sum -c SHA256SUMS
pip install seamwise-1.5.1-py3-none-any.whl
seamwise ruleset --require-canonical      # exit 0 only for the author's unmodified rule set
```
