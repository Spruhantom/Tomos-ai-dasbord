# Agentic Coding Workspace

The Coding Workspace is a core TomOS dashboard feature. It connects a GitHub repository to a local workspace and uses the selected TomOS model to prepare reviewable changes.

## Current capabilities

This feature is part of the core TomOS product, not a paid add-on or optional extension.

- Clone a GitHub HTTPS repository into the backend's local workspace directory.
- Browse repository files and read bounded UTF-8 source files.
- Select up to eight files (40 KB combined) as model context.
- Ask the selected LM Studio, Ollama, OpenAI-compatible or TomOS-managed llama.cpp model for a structured plan and up to six complete-file edits.
- Review the plan and proposed file contents before applying anything.
- Create a rollback backup before applying approved edits.
- Restore a backup with an explicit rollback approval.
- Inspect Git status, create feature branches, commit selected files and open GitHub pull requests.
- Run a fixed set of approved project checks.
- Ask the selected model to review the current Git diff.
- Use specialist-agent handoffs for research, architecture and QA/security review.
- Create persistent multi-step autonomous task runs with a bounded 2–8 step outline, saved progress and one focused implementation plan per step.
- Advance an agent run only after its current step's generated file changes have been applied through the explicit approval endpoint; each step retains the existing per-file approval and rollback controls.
- Restore in-progress agent-run state after a backend restart. If a generated plan is lost on restart, regenerate the current step rather than silently replaying changes.
- Display the sandbox readiness and execution boundary in the Coding Workspace.
- Let a multi-step coding agent request a named allowlisted sandbox check with a recorded rationale; the user must explicitly approve or reject each request before execution.
- Inspect completed sandbox output with the selected model, store bounded findings and suggested fixes as durable evidence, and include that evidence in the next focused coding step.
- Run approved checks as background jobs with live progress, cancellation and persistent recent-task history. Heartbeats and failure categories make interrupted work easier to diagnose and retry. Admission is limited to one active check per workspace and two active checks across the backend.
- Stream job-state changes through the coding-job events API; interrupted tasks are retained in history after a backend restart. Job records include heartbeat timestamps, retry lineage, attempt numbers and failure categories so a user can decide whether to retry.

## Configuration

The backend stores cloned repositories under `TOMOS_CODING_ROOT`, defaulting to `~/.local/share/tomos-ai-command-centre/coding-workspaces`. Workspace metadata and rollback backups are stored under `TOMOS_DATA_DIR` (default `~/.local/share/tomos-ai-command-centre`). Restrict access to this directory because it contains source code and may contain uncommitted project work.

For private repository cloning, pushing and pull-request creation, configure `GITHUB_TOKEN` (or `GH_TOKEN`) in the backend environment. Keep the token out of frontend settings, logs and repository files. Use a fine-grained token restricted to the required repositories and contents/pull-request permissions. Without a token, public repositories can be cloned, but push and PR creation are unavailable.

## Execution and approval model

TomOS does not expose an unrestricted shell in this implementation. It supports only the following user-approved commands:

- `pytest`
- `python -m pytest`
- `npm test`
- `npm run build`
- `cargo test`
- `go test ./...`

These commands still execute code defined by the connected repository, so only run checks for repositories you trust. Every approved check is routed through the Linux bubblewrap runner. The runner is opt-in (`TOMOS_SANDBOX_ENABLED=1`), probes namespace availability, disables networking, mounts only the selected workspace writable, uses a private temporary directory, applies process resource limits and writes an audit record before launching the command. If the sandbox is disabled, unavailable or cannot write its audit log, execution fails closed; there is no host-execution fallback. The runtime is Linux-only. On supported Ubuntu/Debian, Fedora/RHEL and Arch-family systems, the Linux installer can provision bubblewrap and libseccomp and explicitly enable the service with `--enable-sandbox`; ordinary installs leave it disabled. The installer sets `TOMOS_SECCOMP_REQUIRED=1` for that opt-in path, while cgroup enforcement remains separately configurable. The status endpoint `GET /api/coding/sandbox` reports cgroup, seccomp and curated runtime readiness, plus actionable Linux diagnostics for missing bubblewrap, namespace restrictions, disabled sandbox mode, unavailable cgroup controllers, seccomp and curated runtime configuration. If `TOMOS_RUNTIME_ROOT` is configured, each approved check selects its matching `python`, `node`, `rust` or `go` profile and runs the manifest-mapped executable from a read-only runtime mount. Profiles can be executable overlays using host libraries or full rootfs images that replace the host system mounts. A maintained image build/signing pipeline is still outstanding. When libseccomp is present, bubblewrap installs a conservative deny-list filter; set `TOMOS_SECCOMP_REQUIRED=1` to refuse execution without it. Set `TOMOS_CGROUP_REQUIRED=1` to require delegated cgroup v2 limits. See [Sandbox Security](SECURITY_SANDBOX.md) for the threat boundary and limitations.

Agent tool requests are persisted with pending, starting, approved, rejected, start-failed and inspected states. Only the six fixed check names in the allowlist are accepted; the agent cannot supply executable text, arguments, paths or environment variables. Approval starts the existing sandbox job runner, with its network-disabled source snapshot and separate output directory. The model may inspect bounded stdout/stderr and suggest fixes, but cannot apply them or run another check without another explicit approval. Non-zero process exit codes are recorded as failed checks and retained as evidence.

Model-generated changes are returned as complete file replacements. Each file has its own approval checkbox; only selected files are applied and remaining edits stay pending. Applying changes creates a backup outside the Git working tree. Coding-agent sessions persist task context, selected paths, event history and checkpoints in a local SQLite database so a user can restore context after restarting the backend. A restored session must generate a fresh plan before any edits can be applied; ephemeral plan IDs are deliberately not trusted across restarts. Review the Git diff and run tests before committing. Branch creation, commits, pushes and pull-request creation each require a separate explicit approval. TomOS never merges a pull request automatically.

## REA support

REA (Reverse Engineer Anything) is currently **disabled** in the Coding Workspace. The previous CLI execution path has been removed from the active feature flow because it did not yet run inside the bubblewrap boundary. The UI reports this state explicitly. REA will not be re-enabled until its CLI/MCP execution, tool discovery and evidence handling are integrated and tested inside the same sandbox used for approved coding checks.

## Known limitations

- Autonomous coding is supervised and step-based, not an unrestricted long-running tool loop: the model outlines 2–8 steps, generates one step plan at a time, and waits for per-file approval and successful application before progressing. The user explicitly requests generation of each next step. It may request an allowlisted sandbox check only after a coding step is completed; every command requires a separate approval, and the model can only inspect results and propose fixes.
- Specialist handoffs are available for research, architecture and QA/security review. Approved checks now run as cancellable background jobs with live status/progress, SSE updates and persistent SQLite history; interrupted jobs are not automatically resumed after a restart.
- The sandbox is an initial Linux containment layer, not a formally verified security boundary. It includes an optional libseccomp deny-list and optional delegated cgroup v2 quotas. Full rootfs profiles are supported, but curated image creation, provenance and signing still need a maintained pipeline. `RLIMIT_NPROC` is a per-UID limit and is not a strong per-job process quota.
- File browsing is intentionally bounded and excludes common dependency/build directories.
- The current UI presents complete-file proposals with per-file approval; per-hunk diff approval and conflict-aware rollback are still planned. Autonomous runs do not execute arbitrary commands or commit, push, open pull requests or merge changes on their own.
- Rollback restores the files changed by the selected plan; it does not reverse unrelated user edits, commits or external side effects.
- Private-repository access depends on a correctly scoped backend GitHub token.
- The sandbox is opt-in and remains disabled by default. Do not enable it on shared or untrusted hosts without reviewing bubblewrap and user-namespace configuration.
- Generated skills cannot execute code; the sandbox currently serves only explicitly approved coding checks.

## Supervised failure recovery

The Coding Workspace can turn an inspected failed or interrupted sandbox check into a bounded recovery cycle:

1. Inspect the terminal job output. The model treats stdout/stderr and repository text as untrusted evidence.
2. Ask the agent to propose a focused recovery patch. It receives the failed check, failure category and bounded inspection evidence; it cannot execute commands or edit files.
3. Review every proposed file. Recovery patches require explicit approval of the complete patch and are applied through the existing backup/rollback mechanism.
4. After the patch is applied, request a verification check. The exact allowlisted command is shown and requires a separate explicit approval before it starts in the existing isolated sandbox.
5. Inspect the new result. A passing check completes the recovery. A failure returns the cycle to manual review and allows another focused patch.

Recovery state and patch content are stored in the coding-agent SQLite database so pending reviews can be restored after a backend restart. Each recovery cycle is capped at three approved verification attempts. On the third failed attempt the cycle stops and requires manual review; it never loops or retries automatically. A rejected test request does not consume an attempt. Recovery does not create commits, push branches, open pull requests or merge changes.

### Recovery validation

CI now exercises the recovery guardrails in separate disposable test workspaces:

- A deterministic red/green regression check runs through real bubblewrap/seccomp: the initial deliberately failing check is captured as a failure, a reviewed fixture change is applied, and the same check passes.
- Store tests verify that rejected verification approvals do not consume attempts, duplicate starts cannot increment the counter twice, incomplete patch approval is blocked, and the three-attempt ceiling is enforced.
- A workspace-level rollback test verifies that applying a patch changes only its selected file and that restoring its backup requires explicit approval and returns the original file contents.

The live bubblewrap test is opt-in at the fixture level and skips when the CI host does not permit the required unprivileged namespace/seccomp facilities; the mocked/state-machine tests still run independently. The Linux installer has a separate explicit `--enable-sandbox` option that installs bubblewrap and libseccomp and enables the backend service with seccomp required. Normal installation does not enable sandbox execution.
