#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${TOMOS_RUNTIME_BUILD_DIR:-$ROOT/dist/runtime-images}"
SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$ROOT" show -s --format=%ct HEAD)}"
BUILDER_ID="${TOMOS_RUNTIME_BUILDER_ID:-}"
: "${BUILDER_ID:?Set TOMOS_RUNTIME_BUILDER_ID to the immutable CI builder identity}"
command -v podman >/dev/null || { echo "podman is required" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }

mkdir -p "$OUT"
build_runtime() {
  local name="$1" image_ref="$2" executable="$3"
  [[ "$image_ref" =~ @sha256:[0-9a-f]{64}$ ]] || {
    echo "$name image must be pinned by an immutable sha256 digest: $image_ref" >&2
    exit 1
  }
  podman pull "$image_ref"
  local container_id
  container_id="$(podman create "$image_ref")"
  local temp="$OUT/.tmp-$name"
  rm -rf "$temp"
  mkdir -p "$temp/rootfs"
  podman export --output "$temp/rootfs.tar" "$container_id"
  python3 -c 'import sys,tarfile; from pathlib import Path; destination=Path(sys.argv[1]); archive=tarfile.open(sys.argv[2], "r:*"); archive.extractall(destination, filter="data"); archive.close()' "$temp/rootfs" "$temp/rootfs.tar"
  rm "$temp/rootfs.tar"
  podman rm "$container_id" >/dev/null
  PYTHONPATH="$ROOT/backend" python3 - "$temp" "$name" "$image_ref" "$executable" "$BUILDER_ID" "$SOURCE_DATE_EPOCH" <<'PY'
import hashlib, json, os, sys, time
from pathlib import Path
from app.sandbox_runner import SandboxRunner
root, name, image_ref, executable, builder, epoch = Path(sys.argv[1]), *sys.argv[2:]
rootfs = root / "rootfs"
for mount in ("proc", "dev", "tmp"):
    (rootfs / mount).mkdir(parents=True, exist_ok=True)
digest = SandboxRunner._rootfs_sha256(rootfs)
builder_statement = {
    "_type": "https://in-toto.io/Statement/v1",
    "subject": [{"name": name + "/rootfs", "digest": {"sha256": digest}}],
    "predicateType": "https://slsa.dev/provenance/v1",
    "predicate": {
        "buildDefinition": {
            "buildType": "https://tomos.dev/runtime-image/v1",
            "externalParameters": {"runtime": name, "baseImage": image_ref,
                                   "sourceDateEpoch": int(epoch)},
            "resolvedDependencies": [
                {"uri": "oci://" + image_ref, "digest": {"sha256": image_ref.rsplit("@sha256:", 1)[1]}},
                {"uri": "git+https://github.com/" + os.environ.get("GITHUB_REPOSITORY", "Spruhantom/Tomos-ai-dasbord"),
                 "digest": {"gitCommit": os.environ.get("GITHUB_SHA", "local")}}
            ]
        },
        "runDetails": {"builder": {"id": builder},
                       "metadata": {"invocationId": os.environ.get("GITHUB_RUN_ID", "local"),
                                    "startedOn": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(epoch)))}}
    }
}
provenance = json.dumps(builder_statement, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
(root / "provenance.json").write_bytes(provenance)
manifest = {
    "name": name, "version": image_ref.rsplit("@", 1)[-1],
    "rootfs": "rootfs", "rootfs_sha256": digest,
    "provenance": "provenance.json", "provenance_sha256": hashlib.sha256(provenance).hexdigest(),
    "builder_id": builder, "executables": {name: executable}
}
(root / "runtime.json").write_text(json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
PY
  rm -rf "$OUT/$name"
  mv "$temp" "$OUT/$name"
}

: "${TOMOS_RUNTIME_IMAGE_PYTHON:?Set a digest-pinned Python OCI image}"
: "${TOMOS_RUNTIME_IMAGE_NODE:?Set a digest-pinned Node OCI image}"
: "${TOMOS_RUNTIME_IMAGE_RUST:?Set a digest-pinned Rust OCI image}"
: "${TOMOS_RUNTIME_IMAGE_GO:?Set a digest-pinned Go OCI image}"
build_runtime python "$TOMOS_RUNTIME_IMAGE_PYTHON" usr/local/bin/python3
build_runtime node "$TOMOS_RUNTIME_IMAGE_NODE" usr/local/bin/node
build_runtime rust "$TOMOS_RUNTIME_IMAGE_RUST" usr/local/cargo/bin/rustc
build_runtime go "$TOMOS_RUNTIME_IMAGE_GO" usr/local/go/bin/go

mkdir -p "$ROOT/dist"
tar --sort=name --mtime="@$SOURCE_DATE_EPOCH" --owner=0 --group=0 --numeric-owner -cf "$ROOT/dist/runtime-images.tar" -C "$OUT" python node rust go
gzip -n -f "$ROOT/dist/runtime-images.tar"
echo "Built reproducible runtime rootfs package: $ROOT/dist/runtime-images.tar.gz"
echo "Manifests are intentionally unsigned. Verify the GitHub build attestation, then sign runtime.json offline with scripts/sign-runtime-manifest.py."
