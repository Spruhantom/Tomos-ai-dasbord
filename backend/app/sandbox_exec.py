"""Trusted pre-exec launcher for sandboxed commands.

This helper applies process limits and joins the delegated cgroup before replacing
itself with bubblewrap. It avoids Python preexec_fn in the multithreaded API.
"""
from __future__ import annotations

import json
import os
import resource
import sys


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("invalid sandbox launcher arguments")
    cgroup = sys.argv[1]
    command = json.loads(sys.argv[2])
    if not isinstance(command, list) or not command or not all(isinstance(x, str) for x in command):
        raise SystemExit("invalid sandbox command")
    resource.setrlimit(resource.RLIMIT_CPU, (300, 300))
    resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
    resource.setrlimit(resource.RLIMIT_FSIZE, (256 * 1024**2, 256 * 1024**2))
    resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
    if hasattr(resource, "RLIMIT_NPROC"):
        resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.setsid()
    if cgroup:
        with open(os.path.join(cgroup, "cgroup.procs"), "w", encoding="ascii") as stream:
            stream.write(str(os.getpid()))
    environment = {"PATH": "/usr/local/bin:/usr/bin:/bin", "CI": "1"}
    os.execvpe(command[0], command, environment)


if __name__ == "__main__":
    main()
