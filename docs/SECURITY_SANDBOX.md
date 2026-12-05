# TomOS sandbox security boundary

## Current implementation

The first sandbox runner is Linux-only and uses bubblewrap (bwrap). It is deliberately disabled unless the backend process is configured with TOMOS_SANDBOX_ENABLED=1, bubblewrap is installed, and a runtime probe confirms that the host can create the required namespaces. The probe is cached for the lifetime of the backend process. The status endpoint is GET /api/coding/sandbox and reports whether the runtime probe passed.

Approved coding-workspace checks are routed through this runner. If the runtime is disabled, unavailable, or cannot start, the check fails closed; it never falls back to host execution. The existing REA process integration is temporarily disabled until it can use the same boundary.

## Isolation policy

- Separate namespaces are requested with bubblewrap --unshare-all, including a network namespace with no network access.
- Only the selected repository workspace is mounted read-write at /workspace.
- System runtime directories are mounted read-only as needed to launch tools.
- The user's home directory, Git configuration, credential stores, and inherited host environment are not mounted or passed through.
- A private temporary directory is provided as /tmp; HOME points there.
- CPU time (300 seconds), address space (2 GiB), file size (256 MiB), open files (128), process-count hint (64 via RLIMIT_NPROC; this is per-UID and is not a strong per-job process quota), and core dumps are constrained.
- Optional delegated cgroup v2 enforcement is available when `TOMOS_CGROUP_ROOT` points to a service-manager-delegated cgroup subtree exposing `cpu`, `memory` and `pids`. Each run receives its own child cgroup with a 2 GiB memory cap, 64-process cap, and a two-CPU quota; swap is disabled and `memory.oom.group` is enabled where supported. The runner attaches itself before executing bubblewrap, kills remaining group members on completion/timeout, and removes the per-run cgroup. If a cgroup root is configured but invalid, execution fails closed. Set `TOMOS_CGROUP_REQUIRED=1` to make a delegated cgroup mandatory; without it, the existing RLIMIT-only fallback remains and is not equivalent to cgroup isolation.
- The trusted launcher applies RLIMITs and joins the delegated cgroup before replacing itself with bubblewrap. This avoids Python `preexec_fn` callbacks from worker threads.
- When libseccomp is available, bubblewrap receives a compiled cBPF deny-list through `--seccomp`. It blocks selected privileged/kernel interfaces (including mount operations, ptrace, BPF, module loading, namespace entry/creation and io_uring); `clone3` returns ENOSYS for libc fallback, and `clone(CLONE_NEWUSER)` is denied. This is a conservative deny-list, not a complete syscall allowlist or a formal security proof.
- Set `TOMOS_SECCOMP_REQUIRED=1` to make libseccomp mandatory. The default `TOMOS_SECCOMP_ENABLED=1` applies the filter when libseccomp is available; if the library is absent and seccomp is not required, the sandbox can still run without this additional filter.
- Curated runtime profiles can be mounted read-only from `TOMOS_RUNTIME_ROOT`. Each profile is a directory with a `runtime.json` manifest containing its name, version and executable mappings, for example `{"name":"python","version":"3.12","executables":{"python":"bin/python","pytest":"bin/pytest"}}`. The runner validates paths and executable files, then runs the mapped executable from `/opt/tomos-runtime`. For a hermetic root filesystem, set `"rootfs":"rootfs"` and map executables relative to that image, for example `{"name":"python","version":"3.12","rootfs":"rootfs","executables":{"python":"usr/bin/python3"}}`; the rootfs must contain `/proc`, `/dev` and `/tmp` mountpoints. Full-rootfs profiles replace the host system mounts; overlay profiles still use host system libraries read-only. Approved checks select Python, Node, Rust or Go profiles when a runtime root is configured.
- The subprocess has a hard wall-clock timeout of at most 300 seconds. Background checks expose progress updates, cancellation and persistent SQLite history; interrupted jobs are marked when the backend restarts, not automatically resumed.
- Each execution attempt is written to a user-local JSONL audit log with mode 0600. A start record is written before launching the process, so an unavailable audit destination blocks execution; completion, timeout and launch outcomes are then recorded. If audit logging fails, execution is treated as failed.

## Enablement

Install bubblewrap using the operating system package manager, then set TOMOS_SANDBOX_ENABLED=1 in the backend service environment and restart the backend. Do not enable this on a shared or untrusted host without reviewing the host's user-namespace and bubblewrap configuration. The runner is Linux-only; Windows and macOS report unavailable and refuse execution.

## Known limitations and next hardening

This is an initial containment layer, not a claim of a formally verified sandbox. The runtime probe verifies that bubblewrap can launch a minimal process with the requested namespaces, but it does not prove that the host kernel is uncompromised or that every future sandbox invocation will succeed. The runner still does not provide a complete syscall allowlist, mandatory cgroup-enforced memory/PID quotas unless `TOMOS_CGROUP_REQUIRED=1` is configured (the RLIMIT-only fallback is weaker), a maintained build/signing pipeline for per-tool root-filesystem images, read-only source mounts with a separate output directory, signed audit records, or a cross-platform Windows sandbox. Address these before enabling arbitrary generated skill execution. Skill execution remains disabled: this runner currently serves explicitly approved coding checks only. REA is disabled until integrated and tested inside the same boundary.
