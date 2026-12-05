import base64, json, os, subprocess, sys
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

SCRIPT = Path(__file__).parents[2] / "scripts" / "package-runtime-rootfs.py"

def test_runtime_packager_emits_verifiable_manifest_and_stable_archive(tmp_path):
    root = tmp_path / "rootfs"
    for name in ("proc", "dev", "tmp", "usr/bin"):
        (root / name).mkdir(parents=True, exist_ok=True)
    executable = root / "usr/bin/python3"
    executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    executable.chmod(0o755)
    key = Ed25519PrivateKey.generate()
    raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                            serialization.NoEncryption())
    env = dict(os.environ, TOMOS_RUNTIME_SIGNING_PRIVATE_KEY=base64.b64encode(raw).decode())
    outputs = []
    for index in range(2):
        out = tmp_path / f"out{index}"
        subprocess.run([sys.executable, str(SCRIPT), "--name", "python", "--version", "3.12",
                        "--rootfs", str(root), "--base-image",
                        "example.invalid/python@sha256:" + "a" * 64, "--output", str(out),
                        "--executables", '{"python":"usr/bin/python3"}'], env=env, check=True,
                       capture_output=True, text=True)
        outputs.append(((out / "python" / "runtime.json").read_bytes(),
                        (out / "python-3.12.rootfs.tar.gz").read_bytes()))
    assert outputs[0] == outputs[1]
    manifest = json.loads(outputs[0][0])
    signature = base64.b64decode(manifest.pop("signature"))
    payload = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    key.public_key().verify(signature, payload)


def test_runtime_packager_rejects_symlinked_rootfs_entry(tmp_path):
    root = tmp_path / "rootfs"
    for name in ("proc", "dev", "tmp", "usr/bin"):
        (root / name).mkdir(parents=True, exist_ok=True)
    target = root / "usr/bin/tool"
    target.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    target.chmod(0o755)
    (root / "usr/bin/alias").symlink_to(target)
    result = subprocess.run([sys.executable, str(SCRIPT), "--name", "python", "--version", "3.12",
                             "--rootfs", str(root), "--base-image",
                             "example.invalid/python@sha256:" + "b" * 64, "--output", str(tmp_path / "out"),
                             "--executables", '{"python":"usr/bin/tool"}'],
                            env=os.environ.copy(), capture_output=True, text=True)
    assert result.returncode != 0
    assert "symlink" in (result.stderr + result.stdout).lower()


def test_rootfs_extractor_rejects_path_traversal(tmp_path):
    import tarfile
    import io
    script = Path(__file__).parents[2] / "scripts" / "extract-runtime-rootfs.py"
    archive = tmp_path / "unsafe.tar"
    with tarfile.open(archive, "w") as tar:
        item = tarfile.TarInfo("../escape")
        item.size = 1
        tar.addfile(item, io.BytesIO(b"x"))
    result = subprocess.run([sys.executable, str(script), "--archive", str(archive),
                             "--destination", str(tmp_path / "out")],
                            capture_output=True, text=True)
    assert result.returncode != 0
    assert "unsafe archive path" in (result.stderr + result.stdout).lower()
