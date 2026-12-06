# Curated runtime image pipeline

The pipeline accepts only OCI image references pinned by a full @sha256 digest. Never use floating tags. The selected rootfs must provide /proc, /dev, /tmp and executable paths matching the manifest. The sandbox intentionally rejects symlinks and special files, so ordinary distribution images may need a reviewed, purpose-built rootfs.

Create reviewed rootfs directories under runtime-images/rootfs/<name> from digest-pinned OCI images. Record upstream digest and package-lock inputs in runtime-images/lock.json. Run scripts/package-runtime-rootfs.py with the runtime name, version, exact base image digest and executable map. Supply TOMOS_RUNTIME_SIGNING_PRIVATE_KEY as base64-encoded 32-byte Ed25519 private key through a CI secret only.

The package script rejects links and special files, computes the same tree digest as the runner, signs canonical JSON, and emits a normalized archive. Generate CycloneDX SBOMs with Syft. The GitHub Actions workflow attaches GitHub build-provenance attestations to archives. Configure the corresponding public key in TOMOS_RUNTIME_TRUSTED_ED25519_KEYS on the backend. Never put private signing keys in the repository or application host.

No third-party image digest is guessed or bundled. Add reviewed digest-pinned sources before running the release workflow.
