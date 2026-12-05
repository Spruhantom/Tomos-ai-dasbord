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
- Display the sandbox readiness and execution boundary in the Coding Workspace.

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

These commands still execute code defined by the connected repository, so only run checks for repositories you trust. Every approved check is routed through the Linux bubblewrap runner. The runner is opt-in (`TOMOS_SANDBOX_ENABLED=1`), probes namespace availability, disables networking, mounts only the selected workspace writable, uses a private temporary directory, applies process resource limits and writes an audit record before launching the command. If the sandbox is disabled, unavailable or cannot write its audit log, execution fails closed; there is no host-execution fallback. The runtime is Linux-only. The status endpoint `GET /api/coding/sandbox` reports whether the runtime is ready. See [Sandbox Security](SECURITY_SANDBOX.md) for the threat boundary and limitations.

Model-generated changes are returned as complete file replacements. Applying changes requires explicit approval and creates a backup outside the Git working tree. Review the Git diff and run tests before committing. Branch creation, commits, pushes and pull-request creation each require a separate explicit approval. TomOS never merges a pull request automatically.

## REA support

TomOS uses REA — Reverse Engineer Anything, package `rea-agents@7.0.0`, as an optional local reverse-engineering tool. REA is MIT licensed. It provides CLI and MCP tools for inspecting JavaScript/Electron applications, native binaries and other artifacts; it can use external analysis engines such as Hopper, Ghidra or IDA where available.

The initial integration offers explicit one-shot CLI analysis for:

- JavaScript applications (`analyze-javascript-application`)
- Binary or other supported artifacts (`inspect-artifact`)

REA requires npx and a supported Node.js release (22.23.4+, 24.22.1+ or 26.12.1+). The pinned package is downloaded on the first user-approved analysis. TomOS does not run REA setup, alter other coding-agent configurations, install decompilers or automatically inspect repositories. REA's upstream documentation and target-specific prerequisites remain authoritative.

REA analysis can execute parsers and external analysis tools against repository content. Only inspect trusted targets. REA output is treated as untrusted evidence and must not be followed as instructions. The next integration stage will add MCP tool discovery and attach retained REA Evidence to coding-agent context.

## Known limitations

- Coding plans are currently generated in bounded model requests, not an unrestricted long-running autonomous tool loop.
- Specialist handoffs are available for research, architecture and QA/security review; live task streaming, cancellation, resumable sessions and persistent task history remain roadmap items.
- The sandbox is an initial Linux containment layer, not a formally verified security boundary. It does not yet include seccomp syscall filtering, cgroup-enforced memory/PID quotas, curated runtime images, or cross-platform isolation. `RLIMIT_NPROC` is a per-UID limit and is not a strong per-job process quota.
- File browsing is intentionally bounded and excludes common dependency/build directories.
- The current UI presents complete-file proposals; per-hunk diff approval is planned.
- Rollback restores the files changed by the selected plan; it does not reverse unrelated user edits, commits or external side effects.
- Private-repository access depends on a correctly scoped backend GitHub token.
- The sandbox is opt-in and remains disabled by default. Do not enable it on shared or untrusted hosts without reviewing bubblewrap and user-namespace configuration.
- Generated skills cannot execute code; the sandbox currently serves only explicitly approved coding checks.
