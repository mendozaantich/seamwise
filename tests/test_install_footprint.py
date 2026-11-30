# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What installing and importing this package does to its host (Section 12.1).

A library is judged by a security team on its side effects, not on its intentions: a package that opens
a socket, writes a file, starts a thread or reconfigures logging the moment it is imported is a package
that has to be justified before it can be used. These tests hold the line at nothing, so the claim in
SECURITY.md stays true as the code changes rather than being true by habit."""

from __future__ import annotations

import subprocess
import sys
import textwrap

PROBE = textwrap.dedent(
    """
    import builtins, json, os, socket, subprocess, sys, threading

    found = []
    _open = builtins.open

    def guard_open(f, mode="r", *a, **k):
        if any(c in str(mode) for c in "wxa+"):
            found.append("writes " + str(f))
        return _open(f, mode, *a, **k)

    def guard_connect(self, addr):
        found.append("connects to " + str(addr))
        raise OSError("blocked")

    def guard_spawn(*a, **k):
        found.append("spawns " + str(a[:1]))
        raise OSError("blocked")

    class SpyEnviron(dict):
        def get(self, k, d=None):
            if str(k).startswith("SEAMWISE"):
                found.append("reads env " + str(k))
            return super().get(k, d)
        def __getitem__(self, k):
            if str(k).startswith("SEAMWISE"):
                found.append("reads env " + str(k))
            return super().__getitem__(k)

    # Counting live threads misses one that finishes before the count is taken, so what is caught is
    # the act of starting one.
    _start = threading.Thread.start

    def guard_thread(self, *a, **k):
        found.append("starts a thread")
        return _start(self, *a, **k)

    threading.Thread.start = guard_thread
    import _thread

    _spawn_raw = _thread.start_new_thread

    def guard_raw_thread(*a, **k):
        found.append("starts a raw thread")
        return _spawn_raw(*a, **k)

    _thread.start_new_thread = guard_raw_thread

    builtins.open = guard_open
    socket.socket.connect = guard_connect
    subprocess.run = guard_spawn
    subprocess.Popen = guard_spawn
    os.environ = SpyEnviron(os.environ)

    threads, path, cwd = threading.active_count(), list(sys.path), os.getcwd()
    handlers = len(__import__("logging").getLogger().handlers)

    __import__(sys.argv[1])

    if threading.active_count() != threads:
        found.append("leaves a thread running")
    if sys.path != path:
        found.append("changes sys.path")
    if os.getcwd() != cwd:
        found.append("changes the working directory")
    if len(__import__("logging").getLogger().handlers) != handlers:
        found.append("configures the root logger")
    print(json.dumps(found))
    """
)

MODULES = ["seamwise", "seamwise.cli", "seamwise.panel", "seamwise.security.fields", "seamwise.api"]


def _side_effects_of_importing(module: str) -> list[str]:
    out = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, "-c", PROBE, module], capture_output=True, text=True, check=True, timeout=120
    )
    import json

    return list(json.loads(out.stdout.strip().splitlines()[-1]))


def test_importing_the_package_has_no_side_effects() -> None:
    """No socket, no file written, no process, no thread, no change to sys.path, the working directory
    or the host's logging — and no SEAMWISE_* setting read. Configuration is read where it is used, so
    importing the library never depends on, or reveals, how the host is configured."""
    for module in MODULES:
        assert _side_effects_of_importing(module) == [], module
