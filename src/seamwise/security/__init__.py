# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Security layer (v0.7.0): structured logging with PII masking, Ed25519 seals and RFC 3161 anchoring
for the audit log and the panel archive, AES-256-GCM field encryption and optional OIDC/JWT validation
for the HTTP adapter.

`logs` and `anchor` use the standard library only, so the core engine keeps zero runtime dependencies.
`seal`, `fields` and `oidc` need the optional extra: ``pip install seamwise[security]``."""
