# Curated runtime image pipeline

The runtime builder accepts only OCI image references pinned with `@sha256:<64 lowercase hex>`. It exports each pinned image, safely extracts the root filesystem, computes the same deterministic tree digest as the sandbox, and emits a SLSA v1 provenance statement bound to that digest. The package is attested by GitHub Actions using OIDC-backed build provenance.

Run the **Curated runtime images** workflow manually and provide immutable digest references for the Python, Node, Rust and Go images. The builder identity recorded in each statement is the immutable workflow reference. The runner requires that exact identity in `TOMOS_RUNTIME_TRUSTED_BUILDERS`.

The workflow artifact is not automatically trusted merely because it exists. Before installation, verify the GitHub artifact attestation with the GitHub CLI (`gh attestation verify`) against this repository and the expected workflow identity. Then review the generated `provenance.json`, rootfs digest, and manifest. The workflow deliberately does not hold a signing private key and leaves manifests unsigned.

Generate an offline Ed25519 keypair and keep the private key in an operator-controlled secret store or offline signing environment. Sign each `runtime.json` with:

```sh
python scripts/sign-runtime-manifest.py /path/to/runtime.json --private-key /secure/path/runtime-ed25519.pem
```

Configure the backend with:
- `TOMOS_RUNTIME_TRUSTED_ED25519_KEYS`: comma-separated base64 raw 32-byte public keys
- `TOMOS_RUNTIME_TRUSTED_BUILDERS`: comma-separated exact SLSA builder IDs, normally the workflow ref recorded in the statement

Do not put signing private keys in the repository, build workflow, runtime image, or backend host. The manifest signature authenticates the rootfs digest and provenance statement together. SLSA fields are checked by the runner; cryptographic GitHub attestation verification remains a required provisioning/release gate before signing and installing the runtime package.

## Reproducibility notes

The OCI input digest pins all base-image layers. The export order, manifest serialization and package tar ordering are deterministic; archive timestamps are set from the source commit epoch and gzip timestamps are suppressed. A repeated build using the same immutable OCI digests and source revision should produce the same rootfs tree digest and package bytes, subject to the Podman/export implementation and host tooling. Compare output SHA-256 values across independent clean builders before declaring a runtime reproducible. This pipeline does not claim bit-for-bit reproducibility until that independent comparison is performed.
