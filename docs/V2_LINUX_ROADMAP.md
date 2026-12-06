# TomOS AI Command Centre — Version 2 Linux Roadmap

## Platform scope

Version 2 is Linux-only. Supported targets are Ubuntu/Debian-family, Fedora/RHEL-family and Arch-family distributions, subject to the existing installer and CI coverage. Windows support is paused: do not add Windows features, installers, packaging, CI jobs or sandbox implementations during this milestone. Existing Windows code is retained as dormant reference material and is not a supported V2 target.

Keep the current stable `main` branch intact. V2 work is developed on `v2/linux-first` and integrated through reviewed pull requests.

## V2 priorities

### 1. Linux platform quality and release engineering
- [ ] Define and test a supported distribution/version matrix for Ubuntu, Debian, Fedora and Arch.
- [ ] Make the Linux installer idempotent, safe on upgrades, and explicit about prerequisites and rollback.
- [ ] Add clean-install, upgrade, uninstall and service-recovery integration tests.
- [ ] Build reproducible Linux release artifacts and publish checksums and provenance.
- [ ] Add Linux desktop packaging, including a native Tauri application, only after the web/backend release path is stable.

### 2. Coding Workspace and Linux sandbox
- [ ] Complete sandbox threat-model documentation and executable-profile policy.
- [ ] Make mandatory cgroup v2 resource limits easy to provision and verify; clearly distinguish optional RLIMIT fallback.
- [ ] Add regression tests for bubblewrap namespace isolation, network denial, symlink/path traversal rejection and workspace/output separation.
- [ ] Verify immutable source snapshots and writable output directories under concurrent jobs and cancellation.
- [ ] Verify HMAC audit-chain continuity, rotation, crash recovery and external anchoring failure behaviour.
- [ ] Add operator-facing sandbox diagnostics without exposing secrets or host-sensitive paths.
- [ ] Keep arbitrary generated-skill execution and REA disabled until the same sandbox boundary is proven.

### 3. Runtime supply chain
- [ ] Maintain reviewed digest-pinned Linux runtime image definitions.
- [ ] Reproduce runtime archives from clean CI workers and compare deterministic digests.
- [ ] Verify Ed25519 runtime manifests before execution and test key rotation/revocation procedures.
- [ ] Publish CycloneDX SBOMs and GitHub build-provenance attestations for release artifacts.
- [ ] Add documented signing-key custody and recovery procedures; never store signing private keys in the repository.

### 4. Product reliability
- [ ] Add resumable coding sessions with safe interruption handling.
- [ ] Add patch-based diffs, per-hunk approval and conflict-aware rollback.
- [ ] Add skill schema validation, tests, policy review, versioning and rollback before activation.
- [ ] Add memory deduplication, confidence scoring, expiry/review controls and stronger local encryption.
- [ ] Add voice command intent routing with confirmation for consequential actions.
- [ ] Add Linux hardware and local-model compatibility diagnostics.

### 5. Test and release gates
- [ ] Backend unit and integration tests pass.
- [ ] Frontend lint/type checks and production build pass.
- [ ] Linux sandbox tests pass on a runner with user namespaces; restricted runners must report an explicit skip.
- [ ] Installer tests cover supported package-manager families.
- [ ] Security checks cover dependency advisories, secret scanning, runtime manifest verification and audit-log integrity.
- [ ] Release notes identify supported Linux distributions, known limitations and upgrade steps.

## Explicitly out of scope for V2

- Windows installer, Windows desktop packaging and Windows CI.
- Windows restricted-token, Job Object and AppContainer development.
- macOS support.
- Cloud GPU rental and remote inference through Vast.ai; PR #8 remains unmerged and deferred.
- Arbitrary generated-skill execution before sandbox review and approval controls are complete.

## Completion criteria

V2 is ready for release when the Linux install/upgrade path is repeatable, core dashboard workflows pass automated checks, the coding sandbox fails closed under required security controls, runtime artifacts have verifiable provenance, and the release documentation accurately describes the tested Linux support matrix.
